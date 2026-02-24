"""
S3 Split-Brain Loader implementation
Implements the Read-Repair and Lazy Loading architecture described in SKILL_BACKEND_IMPLEMENTATION.md
"""
import logging
import asyncio
import json
import time
import os
import shutil
from pathlib import Path
from typing import Optional, List, Dict, Set, Any
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

try:
    import boto3
    from botocore.config import Config
    from botocore.exceptions import ClientError
    BOTO3_AVAILABLE = True
except ImportError:
    BOTO3_AVAILABLE = False
    Config = None

from .models import DownloadTask
from ..models import (
    SkillDefinition, 
    SkillSummary, 
    SkillFile,
    VersionRecord,
    JournalEntry, 
    JournalAction, 
    IndexSnapshot
)

from ..adapter import SkillMarkdownAdapter

logger = logging.getLogger("skill.s3_loader")

# Storage path layout: logical path under bucket is always skills/{namespace}/{skill_id}/...
# (see storage_backend._skill_root). This is NOT the S3 config prefix (self.prefix).
SKILLS_LOGICAL_PREFIX = "skills/"

# Reuse PriorityDownloadQueue from s3_loader.py
class PriorityDownloadQueue:
    
    def __init__(self, loader: 'SplitBrainS3Loader'):
        self.loader = loader
        self.queue: asyncio.PriorityQueue = asyncio.PriorityQueue()
        self.in_progress: Set[tuple[str, str]] = set()  # (namespace, skill_id)
        self.completed: Set[tuple[str, str]] = set()    # (namespace, skill_id)
        self.worker_task: Optional[asyncio.Task] = None
        self.running = False
        
        logger.info("Initialized priority download queue")

    def _current_index_keys(self) -> Set[tuple[str, str]]:
        return {
            (
                (getattr(skill, "namespace", "default") or "default").strip() or "default",
                skill.id,
            )
            for skill in self.loader.list_skills()
        }

    def reconcile_with_current_index(self) -> None:
        current_keys = self._current_index_keys()
        self.completed.intersection_update(current_keys)
        self.in_progress.intersection_update(current_keys)
    
    async def start_background_download(self):
        if self.running:
            logger.warning("Background download already running")
            return
        
        self.running = True
        
        # Reconcile state with latest index before queueing.
        self.reconcile_with_current_index()

        # 将所有未下载的 skills 加入队列 (低优先级)
        # Note: list_skills returns SkillSummary objects, we need IDs
        all_skills = self.loader.list_skills()
        for skill in all_skills:
            task_key = (skill.namespace, skill.id)
            if task_key not in self.completed:
                # 优先级 3 = 后台下载
                task = DownloadTask(
                    skill_id=skill.id,
                    namespace=skill.namespace,
                    priority=3,
                    future=None
                )
                await self.queue.put(task)
        
        # 启动工作线程
        self.worker_task = asyncio.create_task(self._worker())
        logger.info(f"Started background download for {len(all_skills)} skills")
    
    async def request_urgent(self, skill_id: str, namespace: str = "default") -> Optional[SkillDefinition]:
        self.reconcile_with_current_index()
        ns = (namespace or "default").strip() or "default"
        task_key = (ns, skill_id)
        # 检查是否已完成
        if task_key in self.completed:
            return await self.loader.load_skill(skill_id, namespace=ns)
        
        # 检查是否正在下载
        if task_key in self.in_progress:
            # 等待当前下载完成
            logger.info(f"Skill '{ns}/{skill_id}' is already downloading, waiting...")
            while task_key in self.in_progress:
                await asyncio.sleep(0.01)
            return await self.loader.load_skill(skill_id, namespace=ns)

        # 队列未启动时，直接同步处理紧急请求，避免 future 永久等待。
        if not self.running:
            logger.info(f"Priority queue not running; serving urgent request directly for '{ns}/{skill_id}'")
            self.in_progress.add(task_key)
            try:
                skill = await self.loader.load_skill(skill_id, namespace=ns)
                if skill is not None:
                    self.completed.add(task_key)
                return skill
            finally:
                self.in_progress.discard(task_key)
        
        # 插入高优先级任务
        logger.info(f"Urgent request for '{ns}/{skill_id}', inserting to front of queue")
        future = asyncio.Future()
        task = DownloadTask(
            skill_id=skill_id,
            namespace=ns,
            priority=0,  # 优先级 0 = 紧急
            future=future
        )
        await self.queue.put(task)
        
        # 等待下载完成
        return await future
    
    async def _worker(self):
        logger.info("Download worker started")
        
        while self.running:
            try:
                # 从队列获取任务
                task: DownloadTask = await asyncio.wait_for(
                    self.queue.get(),
                    timeout=1.0
                )
                
                # 跳过已完成的
                task_key = (task.namespace, task.skill_id)
                if task_key not in self._current_index_keys():
                    if task.future:
                        task.future.set_result(None)
                    continue
                if task_key in self.completed:
                    if task.future:
                        result = await self.loader.load_skill(task.skill_id, namespace=task.namespace)
                        task.future.set_result(result)
                    continue
                
                # 标记为进行中
                self.in_progress.add(task_key)
                
                # 下载
                try:
                    skill = await self.loader.load_skill(task.skill_id, namespace=task.namespace)
                    
                    # 标记完成
                    self.completed.add(task_key)
                    self.in_progress.remove(task_key)
                    
                    # 通知等待者
                    if task.future:
                        task.future.set_result(skill)
                    
                    # priority_name = {0: "URGENT", 1: "HIGH", 2: "NORMAL", 3: "BACKGROUND"}
                    # logger.debug(
                    #     f"Downloaded '{task.skill_id}' (priority={priority_name.get(task.priority, task.priority)})"
                    # )
                    
                except Exception as e:
                    logger.error(f"Failed to download '{task.namespace}/{task.skill_id}': {e}")
                    self.in_progress.discard(task_key)
                    if task.future:
                        task.future.set_exception(e)
                
            except asyncio.TimeoutError:
                # 队列为空,继续等待
                continue
            except Exception as e:
                logger.error(f"Worker error: {e}")
        
        logger.info("Download worker stopped")
    
    def get_progress(self):
        current_keys = self._current_index_keys()
        total = len(current_keys)
        completed = len(self.completed.intersection(current_keys))
        in_progress = len(self.in_progress.intersection(current_keys))
        return {
            "total": total,
            "completed": completed,
            "in_progress": in_progress,
            "queued": self.queue.qsize(),
            "progress": completed / total if total > 0 else 0
        }
    
    async def stop(self):
        self.running = False
        if self.worker_task:
            await self.worker_task
        logger.info("Stopped background download")


class SplitBrainS3Loader:
    
    def __init__(
        self,
        bucket_name: str,
        prefix: str = "",
        cache_dir: str = "/tmp/skill_manager_skills",
        # NOTE:
        # `cache_ttl_hours` is reserved for upper-layer context/session lifecycle policies.
        # It is intentionally NOT used to evict local skill cache files in this loader.
        # Loader cache invalidation is version-key based (skill_id + version).
        cache_ttl_hours: int = 24,
        max_concurrent_downloads: int = 10,
        aws_access_key_id: Optional[str] = None,
        aws_secret_access_key: Optional[str] = None,
        region_name: Optional[str] = None,
        endpoint_url: Optional[str] = None
    ):
        if not BOTO3_AVAILABLE:
            raise ImportError("boto3 is required")
        
        self.bucket_name = bucket_name
        # Ensure prefix doesn't start with / but ends with /
        self.prefix = prefix.strip('/') + '/' if prefix else ''
        self.cache_dir = Path(cache_dir)
        # Keep field for compatibility and upper-layer policies; do not apply to loader cache eviction.
        self.cache_ttl = timedelta(hours=cache_ttl_hours)
        self.max_concurrent = max_concurrent_downloads
        
        self.cache_dir.mkdir(parents=True, exist_ok=True)
    


        
        session_kwargs = {}
        if aws_access_key_id:
            session_kwargs['aws_access_key_id'] = aws_access_key_id
        if aws_secret_access_key:
            session_kwargs['aws_secret_access_key'] = aws_secret_access_key
        if region_name:
            session_kwargs['region_name'] = region_name
        if endpoint_url:
            session_kwargs['endpoint_url'] = endpoint_url

        s3_host = ""
        if endpoint_url:
            try:
                s3_host = (urlparse(endpoint_url).hostname or "").strip().lower()
            except Exception:
                s3_host = ""
        disable_proxy_for_local_endpoint = s3_host in {"127.0.0.1", "localhost", "::1"}

        max_pool_connections = max(32, max_concurrent_downloads * 4)
        if Config is not None:
            config_kwargs: Dict[str, Any] = {"max_pool_connections": max_pool_connections}
            if disable_proxy_for_local_endpoint:
                config_kwargs["proxies"] = {}
                logger.info(
                    "Detected local S3 endpoint '%s'; disabling proxy for boto3 S3 client.",
                    endpoint_url,
                )
            session_kwargs["config"] = Config(**config_kwargs)
        elif disable_proxy_for_local_endpoint and (
            os.getenv("HTTP_PROXY") or os.getenv("HTTPS_PROXY")
        ):
            logger.warning(
                "Local S3 endpoint '%s' with proxy env detected, but botocore Config is unavailable. "
                "Consider unsetting HTTP(S)_PROXY / ALL_PROXY or setting NO_PROXY for localhost.",
                endpoint_url,
            )

        self.s3_client = boto3.client('s3', **session_kwargs)
            
        # Memory Index (Merged View of Snapshot + Journal)
        self.index: Dict[tuple[str, str], SkillSummary] = {}
        
        # Metadata regarding the sync state
        self.last_sync_time = datetime.min
        self.snapshot_version = ""
        
        # Concurrency
        self.semaphore = asyncio.Semaphore(max_concurrent_downloads)
        
        
        
        logger.info(
            "Initialized SplitBrainS3Loader: bucket=%s prefix=%r",
            bucket_name,
            self.prefix or "(empty)",
        )
        
        # Priority Queue
        self.download_queue = PriorityDownloadQueue(self)
        
        # Local Skills Directory (for MCP Provider)
        self.local_skills_dir: Optional[Path] = None

    def clear_cache(self):
        """Clean all files in cache dir"""
        if self.cache_dir.exists():
            shutil.rmtree(self.cache_dir)
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            logger.info("Cache cleared")
            
    async def start_background_download(self):
        await self.download_queue.start_background_download()
        
    async def stop_background_download(self):
        await self.download_queue.stop()
        
    def get_download_progress(self):
        return self.download_queue.get_progress()
        
    def get_metrics(self):
        return {} # Not implemented yet
        
    async def get_skill_urgent(self, skill_id: str, namespace: str = "default") -> Optional[SkillDefinition]:
        return await self.download_queue.request_urgent(skill_id, namespace=namespace)

    async def initialize(self) -> int:
        """
        Initialization: Load Snapshot -> Load Journals -> Merge
        """
        start = time.time()
        logger.info("Initializing via Split-Brain Loading...")

        # Always rebuild memory index from snapshot+journal to avoid stale entries across re-init.
        self.index = {}
        self.snapshot_version = ""
        
        # 1. Load Snapshot (system/index_snapshot.json)
        await self._load_snapshot()
        
        # 2. Load & Merge Journals (system/journal/*.json)
        await self._merge_journals()

        # Keep queue state consistent with rebuilt index.
        self.download_queue.reconcile_with_current_index()
        
        elapsed = time.time() - start
        logger.info(f"Initialized {len(self.index)} skills in {elapsed*1000:.0f}ms")
        return len(self.index)

    async def _load_snapshot(self):
        key = f"{self.prefix}system/index_snapshot.json"
        try:
            # Use run_in_executor for blocking boto3 calls if needed, 
            # but for simplicity assuming we can call it (it blocks the loop briefly)
            # Better to use a thread pool for S3 calls
            response = await asyncio.to_thread(
                self.s3_client.get_object,
                Bucket=self.bucket_name,
                Key=key
            )
            content = await asyncio.to_thread(lambda: response['Body'].read().decode('utf-8'))
            data = json.loads(content)
            
            self.snapshot_version = data.get('version', '')
            for skill_data in data.get('skills', []):
                try:
                    summary = SkillSummary(**skill_data)
                except Exception as e:
                    logger.warning(f"Skipping invalid snapshot summary entry: {e}")
                    continue
                self.index[self._index_key(summary.namespace, summary.id)] = summary
                
            logger.info(f"Loaded snapshot v{self.snapshot_version} with {len(data.get('skills', []))} skills")
            
        except ClientError as e:
            if e.response['Error']['Code'] == 'NoSuchKey':
                logger.warning("No index snapshot found, starting empty")
            else:
                logger.error(f"Failed to load snapshot: {e}")

    @staticmethod
    def _normalize_namespace(namespace: Optional[str]) -> str:
        return (namespace or "default").strip() or "default"

    @classmethod
    def _index_key(cls, namespace: Optional[str], skill_id: str) -> tuple[str, str]:
        return (cls._normalize_namespace(namespace), skill_id)

    def _resolve_summary_s3_key(self, key: str) -> str:
        """
        Resolve s3_key from index to the full bucket key.
        - Stored s3_key may be logical path (SKILLS_LOGICAL_PREFIX + ns/id/...) or
          already full key (config prefix + logical path).
        - When self.prefix (from config) is set, full key = prefix + logical path.
          Only prepend if the key is not already the full key.
        """
        normalized = key.lstrip("/")
        if not self.prefix:
            return normalized
        # Already full key? (full key = config prefix + SKILLS_LOGICAL_PREFIX + ...)
        if normalized.startswith(self.prefix + SKILLS_LOGICAL_PREFIX):
            return normalized
        return f"{self.prefix}{normalized}"

    def _default_latest_s3_key(self, namespace: str, skill_id: str) -> str:
        base = f"{SKILLS_LOGICAL_PREFIX}{namespace}/{skill_id}/latest/SKILL.md"
        return self._resolve_summary_s3_key(base)

    def _merge_summary_from_journal(self, entry: JournalEntry) -> SkillSummary:
        payload = entry.payload_dict()
        namespace = self._normalize_namespace(entry.namespace)
        existing = self.index.get(self._index_key(namespace, entry.skill_id))

        merged: Dict[str, Any] = {}
        if existing:
            merged.update(existing.model_dump(mode="json"))
        merged.update(payload)

        namespace = self._normalize_namespace(entry.namespace)
        merged["id"] = entry.skill_id
        merged["namespace"] = namespace

        if not merged.get("name"):
            merged["name"] = existing.name if existing else entry.skill_id
        if not merged.get("description"):
            merged["description"] = existing.description if existing else ""
        if not merged.get("when_to_use"):
            merged["when_to_use"] = existing.when_to_use if existing else ""
        if "tags" not in merged or merged["tags"] is None:
            merged["tags"] = list(existing.tags) if existing else []
        if not merged.get("latest_version"):
            merged["latest_version"] = existing.latest_version if existing else "latest"

        s3_key = merged.get("s3_key")
        if isinstance(s3_key, str) and s3_key:
            merged["s3_key"] = self._resolve_summary_s3_key(s3_key)
        else:
            merged["s3_key"] = (
                existing.s3_key if existing else self._default_latest_s3_key(namespace, entry.skill_id)
            )

        if "updated_at" not in merged or not merged["updated_at"]:
            merged["updated_at"] = (
                existing.updated_at.isoformat() if existing else datetime.now(timezone.utc).isoformat()
            )

        return SkillSummary(**merged)

    async def _merge_journals(self):
        prefix = f"{self.prefix}system/journal/"
        try:
            # List all journal files
            paginator = self.s3_client.get_paginator('list_objects_v2')
            
            # Use asyncio.to_thread for blocking generator
            def list_keys():
                keys = []
                for page in paginator.paginate(Bucket=self.bucket_name, Prefix=prefix):
                    if 'Contents' in page:
                        for obj in page['Contents']:
                            keys.append(obj['Key'])
                return keys
                
            journal_keys = await asyncio.to_thread(list_keys)
            
            # Download concurrently
            async def fetch_journal(key: str) -> Optional[JournalEntry]:
                try:
                    resp = await asyncio.to_thread(
                        self.s3_client.get_object, 
                        Bucket=self.bucket_name, 
                        Key=key
                    )
                    content = await asyncio.to_thread(lambda: resp['Body'].read().decode('utf-8'))
                    return JournalEntry(**json.loads(content))
                except Exception as e:
                    logger.warning(f"Failed to load journal {key}: {e}")
                    return None

            # Batch download
            tasks = [fetch_journal(k) for k in journal_keys]
            # Simple gather all
            entries = await asyncio.gather(*tasks)
            
            # Sort by timestamp to ensure correct replay order
            valid_entries = [e for e in entries if e]
            valid_entries.sort(key=lambda x: x.timestamp)
            
            applied = 0
            for entry in valid_entries:
                try:
                    if entry.action == JournalAction.DELETE:
                        ns = self._normalize_namespace(entry.namespace)
                        self.index.pop(self._index_key(ns, entry.skill_id), None)
                    else:
                        summary = self._merge_summary_from_journal(entry)
                        self.index[self._index_key(summary.namespace, summary.id)] = summary
                    applied += 1
                except Exception as e:
                    logger.warning(
                        "Skipping invalid journal entry for skill '%s' (%s): %s",
                        entry.skill_id,
                        entry.action,
                        e,
                    )
                
            logger.info(f"Applied {applied} journal entries")
            
        except Exception as e:
            logger.error(f"Failed to merge journals: {e}")

    async def load_skill(self, skill_id: str, namespace: str = "default") -> Optional[SkillDefinition]:
        """
        Lazy Load: Only download SKILL.md when requested
        """
        ns = self._normalize_namespace(namespace)
        summary = self.index.get(self._index_key(ns, skill_id))
        if not summary:
            return None
            
        # Check cache
        # Using version in filename for O(1) validation
        cached = self._load_from_cache(skill_id, summary.latest_version, summary.namespace)
        if cached:
             return cached
        
        # Download from S3 (using s3_key from summary)
        skill_key = self._resolve_summary_s3_key(summary.s3_key)
        logger.info(
            "Downloading skill content: skill_id=%s bucket=%s prefix=%r index_s3_key=%r resolved_key=%r",
            skill_id,
            self.bucket_name,
            self.prefix or "(empty)",
            summary.s3_key,
            skill_key,
        )
        try:
            async with self.semaphore:
                resp = await asyncio.to_thread(
                    self.s3_client.get_object,
                    Bucket=self.bucket_name,
                    Key=skill_key
                )
                content = await asyncio.to_thread(lambda: resp['Body'].read().decode('utf-8'))
            
            # Parse SKILL.md content; runtime version/namespace are enforced from index metadata.
            skill_def = SkillMarkdownAdapter.parse(
                content, 
                location=f"s3://{self.bucket_name}/{skill_key}",
                skill_id_fallback=skill_id,
                namespace=summary.namespace,
            )
            
            if skill_def:
                # Inject namespace from summary
                skill_def.namespace = summary.namespace
                # Version is source-of-truth from index/latest pointer, not markdown frontmatter.
                skill_def.version = summary.latest_version

                await self._populate_extra_files(skill_def, parent_prefix=skill_key.rsplit('/', 1)[0] + '/')

                # Cache it
                self._save_to_cache(
                    skill_def,
                    cache_version=summary.latest_version,
                    namespace=summary.namespace,
                )
                return skill_def
                
        except Exception as e:
            logger.error(
                "Failed to download skill: skill_id=%s bucket=%s resolved_key=%r error=%s",
                skill_id,
                self.bucket_name,
                skill_key,
                e,
            )
            return None

    def list_skills(self) -> List[SkillSummary]:
        return list(self.index.values())
        
    def list_skill_ids(self) -> List[str]:
        return sorted({summary.id for summary in self.index.values()})

    def _infer_sync_namespace(self, local_dir: Path) -> Optional[str]:
        """
        Infer namespace for sync target directory.
        Preferred mode is namespace-scoped sync where local_dir ends with namespace,
        e.g. .skills/{namespace}. If it cannot be inferred, fallback to syncing all.
        """
        namespaces = {self._normalize_namespace(summary.namespace) for summary in self.index.values()}
        if not namespaces:
            return None
        candidate = (local_dir.name or "").strip()
        if candidate in namespaces:
            return candidate
        if len(namespaces) == 1:
            return next(iter(namespaces))
        return None

    # Cache helpers (simplified)
    def _get_cache_path(self, skill_id: str, version: str = "", namespace: str = "default") -> Path:
        safe_ns = (namespace or "default").replace("/", "_")
        safe_id = skill_id.replace('/', '_')
        if version:
            return self.cache_dir / f"{safe_ns}__{safe_id}_{version}.json"
        return self.cache_dir / f"{safe_ns}__{safe_id}.json"

    def _load_from_cache(
        self,
        skill_id: str,
        version: str = "",
        namespace: str = "default",
    ) -> Optional[SkillDefinition]:
        path = self._get_cache_path(skill_id, version, namespace)
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
                if "namespace" not in data or not str(data.get("namespace") or "").strip():
                    data["namespace"] = self._normalize_namespace(namespace)
                return SkillDefinition(**data)
            except Exception as e:
                logger.warning(f"Failed to load cache file {path}: {e}")
        return None

    def _save_to_cache(
        self,
        skill: SkillDefinition,
        cache_version: str = "",
        namespace: Optional[str] = None,
    ):
        version = cache_version or skill.version
        ns = namespace or getattr(skill, "namespace", "default") or "default"
        path = self._get_cache_path(skill.id, version, ns)
        path.write_text(skill.model_dump_json(), encoding='utf-8')

    async def sync_to_local(self, local_dir: Path) -> int:
        """
        同步所有 skills 到本地文件系统，供 SkillsDirectoryProvider 使用
        
        创建目录结构：
        local_dir/
            skill-id-1/
                SKILL.md
                other-files...
            skill-id-2/
                SKILL.md
        
        Returns:
            同步的 skills 数量
        """
        self.local_skills_dir = local_dir
        local_dir.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"Syncing skills to local directory: {local_dir}")

        namespaces = {self._normalize_namespace(summary.namespace) for summary in self.index.values()}
        target_namespace = self._infer_sync_namespace(local_dir)
        if target_namespace:
            summaries = [
                summary
                for summary in self.index.values()
                if self._normalize_namespace(summary.namespace) == target_namespace
            ]
        else:
            if len(namespaces) > 1:
                logger.warning(
                    "Refusing cross-namespace sync into '%s': cannot infer namespace from target dir and "
                    "index contains multiple namespaces (%s). Use a namespace-scoped target like .skills/{namespace}.",
                    local_dir,
                    ", ".join(sorted(namespaces)),
                )
                return 0
            summaries = list(self.index.values())
        
        synced_count = 0
        for skill_summary in summaries:
            try:
                synced = await self.download_skill_to_local(
                    skill_summary.id,
                    local_dir,
                    namespace=skill_summary.namespace,
                )
                if synced is not None:
                    synced_count += 1
                else:
                    logger.warning(
                        "Skipped syncing %s/%s because SKILL.md could not be downloaded.",
                        skill_summary.namespace,
                        skill_summary.id,
                    )
            except Exception as e:
                logger.error(f"Failed to sync skill {skill_summary.namespace}/{skill_summary.id}: {e}")
        
        logger.info(f"Synced {synced_count} skills to {local_dir}")
        return synced_count
    
    async def download_skill_to_local(
        self,
        skill_id: str,
        local_dir: Path,
        namespace: str = "default",
    ) -> Optional[Path]:
        """
        下载单个 skill 到本地文件系统
        
        优先级：
        1. 先下载 SKILL.md
        2. 然后下载其他支持文件
        
        Returns:
            skill 目录路径
        """
        ns = self._normalize_namespace(namespace)
        summary = self.index.get(self._index_key(ns, skill_id))
        if not summary:
            logger.warning(f"Skill {ns}/{skill_id} not found in index")
            return None
        
        # 创建 skill 目录
        skill_dir = local_dir / skill_id
        skill_dir.mkdir(parents=True, exist_ok=True)
        
        # 1. 下载 SKILL.md (高优先级)
        skill_key = self._resolve_summary_s3_key(summary.s3_key)
        logger.info(
            "Downloading SKILL.md: skill_id=%s namespace=%s bucket=%s prefix=%r index_s3_key=%r resolved_key=%r",
            skill_id,
            ns,
            self.bucket_name,
            self.prefix or "(empty)",
            summary.s3_key,
            skill_key,
        )
        try:
            async with self.semaphore:
                resp = await asyncio.to_thread(
                    self.s3_client.get_object,
                    Bucket=self.bucket_name,
                    Key=skill_key
                )
                content = await asyncio.to_thread(lambda: resp['Body'].read().decode('utf-8'))
            
            # 保存 SKILL.md
            skill_md_path = skill_dir / "SKILL.md"
            skill_md_path.write_text(content, encoding='utf-8')
            logger.debug(f"Saved SKILL.md for {skill_id}")
            
        except Exception as e:
            logger.error(
                "Failed to download SKILL.md: skill_id=%s bucket=%s resolved_key=%r error=%s",
                skill_id,
                self.bucket_name,
                skill_key,
                e,
            )
            shutil.rmtree(skill_dir, ignore_errors=True)
            return None
        
        # 2. 下载其他支持文件 (低优先级)
        try:
            # 列出 skill 目录下的所有文件
            skill_key = self._resolve_summary_s3_key(summary.s3_key)
            parent_prefix = skill_key.rsplit('/', 1)[0] + '/'

            paginator = self.s3_client.get_paginator('list_objects_v2')

            def list_objects_under_prefix() -> List[Dict[str, Any]]:
                out: List[Dict[str, Any]] = []
                for page in paginator.paginate(Bucket=self.bucket_name, Prefix=parent_prefix):
                    out.extend(page.get('Contents', []))
                return out

            objs = await asyncio.to_thread(list_objects_under_prefix)

            for obj in objs:
                key = obj.get('Key')
                if not isinstance(key, str):
                    continue
                if key.endswith('/'):
                    continue
                
                # 获取相对路径
                rel_path = key[len(parent_prefix):] if key.startswith(parent_prefix) else None
                if not rel_path or rel_path == "SKILL.md":
                    continue
                
                # 下载文件
                try:
                    async with self.semaphore:
                        resp = await asyncio.to_thread(
                            self.s3_client.get_object,
                            Bucket=self.bucket_name,
                            Key=key
                        )
                        file_content = await asyncio.to_thread(lambda: resp['Body'].read())
                    
                    # 保存到本地
                    file_path = skill_dir / rel_path
                    file_path.parent.mkdir(parents=True, exist_ok=True)
                    
                    # 尝试以文本模式保存，失败则用二进制
                    try:
                        file_path.write_text(file_content.decode('utf-8'), encoding='utf-8')
                    except UnicodeDecodeError:
                        file_path.write_bytes(file_content)
                    
                    logger.debug(f"Downloaded {rel_path} for {skill_id}")
                    
                except Exception as e:
                    logger.warning(f"Failed to download {rel_path} for {skill_id}: {e}")

        except Exception as e:
            logger.warning(f"Failed to list additional files for {skill_id}: {e}")
        
        logger.info(f"Downloaded skill {skill_id} to {skill_dir}")
        return skill_dir
    
    def delete_cache(self, skill_id: str, version: str = "", namespace: Optional[str] = None):
        """
        Delete cache file(s) for a skill.
        If version is provided, delete that specific version.
        If version is empty, delete ALL cache files for that skill ID.
        If namespace is provided, only delete cache entries in that namespace.
        """
        safe_id = skill_id.replace('/', '_')
        ns_prefix = f"{(namespace or '').replace('/', '_')}__" if namespace else "*__"

        if version:
            for path in self.cache_dir.glob(f"{ns_prefix}{safe_id}_{version}.json"):
                path.unlink(missing_ok=True)
            logger.info(f"Deleted cache for {skill_id} v{version} namespace={namespace or '*'}")
        else:
            for path in self.cache_dir.glob(f"{ns_prefix}{safe_id}_*.json"):
                path.unlink(missing_ok=True)
            for path in self.cache_dir.glob(f"{ns_prefix}{safe_id}.json"):
                path.unlink(missing_ok=True)
            logger.info(f"Deleted all cache files for {skill_id} namespace={namespace or '*'}")

    async def get_version_history(self, skill_id: str, namespace: str = "default") -> List[VersionRecord]:
        """
        Get all versions for a skill from history/ prefix
        """
        prefix = f"{self.prefix}skills/{namespace}/{skill_id}/history/"
        
        try:
            paginator = self.s3_client.get_paginator('list_objects_v2')
            
            def list_history():
                keys = []
                for page in paginator.paginate(Bucket=self.bucket_name, Prefix=prefix):
                    if 'Contents' in page:
                        keys.extend([obj['Key'] for obj in page['Contents']])
                return keys

            keys = await asyncio.to_thread(list_history)
            
            if not keys:
                return []

            async def fetch_record(key):
                try:
                    r = await asyncio.to_thread(self.s3_client.get_object, Bucket=self.bucket_name, Key=key)
                    c = await asyncio.to_thread(lambda: r['Body'].read().decode('utf-8'))
                    return VersionRecord(**json.loads(c))
                except Exception as e:
                    logger.warning(f"Failed to read history version {key}: {e}")
                    return None

            tasks = [fetch_record(k) for k in keys]
            records = await asyncio.gather(*tasks)
            
            # Filter None and Sort
            valid = [r for r in records if r]
            valid.sort(key=lambda x: x.published_at, reverse=True)
            return valid
            
        except Exception as e:
            logger.error(f"Failed to get version history for {skill_id}: {e}")
            return []

    async def load_skill_version(self, skill_id: str, version: str, namespace: str = "default") -> Optional[SkillDefinition]:
        """
        Load specific version of a skill
        Key: skills/{ns}/{id}/versions/{version}/SKILL.md
        """
        # Check cache
        cached = self._load_from_cache(skill_id, version, namespace)
        if cached:
            return cached
            
        key = f"{self.prefix}skills/{namespace}/{skill_id}/versions/{version}/SKILL.md"
        
        try:
            logger.info(f"Downloading version {version} for {skill_id}")
            async with self.semaphore:
                resp = await asyncio.to_thread(
                    self.s3_client.get_object,
                    Bucket=self.bucket_name,
                    Key=key
                )
                content = await asyncio.to_thread(lambda: resp['Body'].read().decode('utf-8'))
            
            skill_def = SkillMarkdownAdapter.parse(
                content,
                location=f"s3://{self.bucket_name}/{key}",
                skill_id_fallback=skill_id,
                namespace=namespace,
            )
            
            if skill_def:
                # Align with load_skill() behavior: runtime namespace/version are derived from path context.
                skill_def.namespace = namespace
                skill_def.version = version
                await self._populate_extra_files(skill_def, parent_prefix=key.rsplit('/', 1)[0] + '/')
                self._save_to_cache(skill_def, cache_version=version, namespace=namespace)
                return skill_def
                
        except Exception as e:
            logger.error(f"Failed to load version {version} of {skill_id}: {e}")
            return None

    async def _populate_extra_files(self, skill_def: SkillDefinition, parent_prefix: str) -> None:
        """
        List non-SKILL.md files under parent_prefix and append metadata-only SkillFile entries.
        """
        try:
            paginator = self.s3_client.get_paginator('list_objects_v2')

            def list_objects_under_prefix() -> List[Dict[str, Any]]:
                out: List[Dict[str, Any]] = []
                for page in paginator.paginate(Bucket=self.bucket_name, Prefix=parent_prefix):
                    out.extend(page.get('Contents', []))
                return out

            objs = await asyncio.to_thread(list_objects_under_prefix)
            existing_paths = {f.path for f in skill_def.files}

            for obj in objs:
                key = obj.get('Key')
                if not isinstance(key, str) or key.endswith('/'):
                    continue
                rel_path = key[len(parent_prefix):] if key.startswith(parent_prefix) else None
                if not rel_path or rel_path in {"SKILL.md", "meta.json"} or rel_path in existing_paths:
                    continue
                skill_def.files.append(
                    SkillFile(
                        path=rel_path,
                        content=None,
                    )
                )
        except Exception as e:
            logger.warning(f"Failed to list additional files for {skill_def.id}: {e}")
