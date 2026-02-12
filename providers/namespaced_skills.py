"""
NamespacedSkillsDirectoryProvider - FastMCP Provider for namespace-organized skills
"""

import os
import time
import threading
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator, List, Optional
import logging
import mimetypes
import mcp.types
from fastmcp.server.providers import Provider
from fastmcp.resources.resource import Resource as FastMCPResource
from fastmcp.resources import TextResource
from fastmcp.resources.types import BinaryResource
from fastmcp.utilities.versions import VersionSpec

try:
    from watchfiles import watch as watch_changes
    WATCHFILES_AVAILABLE = True
except ImportError:
    watch_changes = None
    WATCHFILES_AVAILABLE = False

logger = logging.getLogger(__name__)


class NamespacedSkillProvider(Provider):
    """
    单个skill的Provider,URI包含namespace
    
    URI格式: skill://{namespace}/{skill_name}/SKILL.md
    """
    
    def __init__(self, skill_path: Path, namespace: str, main_file: str = "SKILL.md"):
        super().__init__()
        self.skill_path = skill_path
        self.namespace = namespace
        self.main_file = main_file
        self.skill_name = skill_path.name
    
    def get_uri(self, file_name: str = None) -> str:
        """生成URI"""
        if file_name:
            return f"skill://{self.namespace}/{self.skill_name}/{Path(file_name).as_posix()}"
        return f"skill://{self.namespace}/{self.skill_name}/"
    
    async def list_resources(self) -> List[FastMCPResource]:
        """列出该skill的所有资源（包括子目录）"""
        resources = []
        
        # 递归获取所有文件
        for file_path in sorted(self.skill_path.rglob('*')):
            if file_path.is_file():
                # 计算相对路径
                rel_path = file_path.relative_to(self.skill_path).as_posix()
                uri = self.get_uri(rel_path)
                
                # 自动检测MIME类型
                mime_type, _ = mimetypes.guess_type(str(file_path))
                if not mime_type:
                    mime_type = "application/octet-stream"
                
                resources.append(FastMCPResource(
                    uri=uri,
                    name=f"{self.skill_name}/{rel_path}",
                    mime_type=mime_type
                ))
        
        return resources
    
    async def get_resource(self, uri: str, version: VersionSpec | None = None) -> TextResource | BinaryResource:
        """读取资源内容"""
        # 解析URI: skill://{namespace}/{skill_name}/{file_path}
        uri_str = str(uri)
        if not uri_str.startswith("skill://"):
            raise ValueError(f"Invalid URI scheme: {uri}")

        path_part = uri_str.replace("skill://", "", 1)
        namespace, skill_name, file_rel_path = (path_part.split("/", 2) + ["", ""])[:3]
        if not namespace or not skill_name or not file_rel_path:
            raise ValueError(f"Invalid URI: {uri}")

        if namespace != self.namespace or skill_name != self.skill_name:
            raise ValueError(
                f"URI does not belong to provider '{self.namespace}/{self.skill_name}': {uri}"
            )

        requested_path = (self.skill_path / file_rel_path).resolve()
        skill_root = self.skill_path.resolve()
        try:
            requested_path.relative_to(skill_root)
        except ValueError as exc:
            raise ValueError(f"Path traversal is not allowed: {uri}") from exc

        if not requested_path.exists() or not requested_path.is_file():
            raise FileNotFoundError(f"File not found: {requested_path}")
        
        # 使用mimetypes自动检测MIME类型
        mime_type, _ = mimetypes.guess_type(str(requested_path))
        if not mime_type:
            mime_type = "application/octet-stream"
        
        # 判断是否为文本类型
        is_text = mime_type.startswith('text/') or mime_type in [
            'application/json',
            'application/xml',
            'application/javascript',
            'application/x-sh',
        ]
        
        # 如果MIME类型指示是文本，尝试读取为文本
        if is_text:
            try:
                content = requested_path.read_text(encoding='utf-8')
                return TextResource(
                    uri=uri,
                    name=f"{self.skill_name}/{file_rel_path}",
                    text=content,
                    mime_type=mime_type
                )
            except UnicodeDecodeError:
                # 如果读取失败，当作二进制处理
                pass
        
        # 作为二进制文件处理
        data = requested_path.read_bytes()
        return BinaryResource(
            uri=uri,
            name=f"{self.skill_name}/{file_rel_path}",
            data=data,
            mime_type=mime_type
        )


class NamespacedSkillsDirectoryProvider(Provider):
    """
    支持namespace的Skills目录Provider
    
    扫描.skills/目录,自动发现所有namespace
    目录结构:
        .skills/
            default/
                skill-a/SKILL.md
            team-a/
                skill-b/SKILL.md
    
    生成URI:
        skill://default/skill-a/SKILL.md
        skill://team-a/skill-b/SKILL.md
    """
    
    def __init__(
        self,
        root: Path,
        main_file: str = "SKILL.md",
        watch_enabled: Optional[bool] = None,
        watch_rescan_interval_seconds: float = 10.0,
    ):
        super().__init__()
        self.root = Path(root)
        self.main_file = main_file
        self.providers: dict[str, NamespacedSkillProvider] = {}

        self._providers_lock = threading.RLock()
        self._state_lock = threading.Lock()
        self._scan_lock = threading.Lock()
        self._dirty = True
        self._last_scan_monotonic = 0.0
        self._scan_worker_running = False
        self._scan_thread: Optional[threading.Thread] = None
        self._scan_stop_event = threading.Event()
        self._closed = False
        self._scan_failure_count = 0
        self._scan_next_retry_monotonic = 0.0
        self._scan_backoff_base_seconds = 0.5
        self._scan_backoff_max_seconds = 30.0

        if watch_enabled is None:
            watch_enabled = os.getenv("SKILL_PROVIDER_WATCH", "0") == "1"
        self.watch_enabled = bool(watch_enabled)
        self.watch_rescan_interval_seconds = max(0.0, float(watch_rescan_interval_seconds))
        self._watch_thread: Optional[threading.Thread] = None
        self._watch_stop_event = threading.Event()
        self._watch_started = False

        try:
            self._scan_skills()
        except Exception as exc:
            # Do not fail server startup on first scan errors.
            # The provider keeps dirty/backoff state and will retry on next refresh.
            logger.warning(f"Initial skill scan failed, provider will retry in background: {exc}")
    
    def _scan_skills(self):
        """扫描所有namespace下的skills"""
        with self._scan_lock:
            # Consume dirty marker before this pass; if new changes arrive during scan,
            # watcher will set dirty=True again and worker can run another pass.
            with self._state_lock:
                self._dirty = False
            try:
                discovered: dict[str, NamespacedSkillProvider] = {}
                skill_count = 0
                if self.root.exists():
                    for ns_dir in sorted(self.root.iterdir()):
                        if not ns_dir.is_dir():
                            continue

                        namespace = ns_dir.name

                        for skill_dir in sorted(ns_dir.iterdir()):
                            if not skill_dir.is_dir():
                                continue

                            skill_md = skill_dir / self.main_file
                            if not skill_md.exists():
                                continue

                            provider = NamespacedSkillProvider(
                                skill_path=skill_dir,
                                namespace=namespace,
                                main_file=self.main_file
                            )

                            key = f"{namespace}/{skill_dir.name}"
                            discovered[key] = provider
                            skill_count += 1
                else:
                    logger.warning(f"Skills directory does not exist: {self.root}")

                with self._providers_lock:
                    self.providers = discovered
                self._mark_scan_success()

                namespace_count = len({key.split("/", 1)[0] for key in discovered})
                logger.info(f"✅ Discovered {skill_count} skills across {namespace_count} namespaces")
            except Exception:
                delay = self._mark_scan_failure()
                logger.warning(f"Skill scan failed, will retry after backoff ({delay:.2f}s)")
                raise

    async def _scan_skills_async(self) -> None:
        """
        Run filesystem scan off the event loop thread.
        """
        await asyncio.to_thread(self._scan_skills)

    def _mark_scan_success(self) -> None:
        with self._state_lock:
            self._last_scan_monotonic = time.monotonic()
            self._scan_failure_count = 0
            self._scan_next_retry_monotonic = 0.0

    def _mark_scan_failure(self) -> float:
        with self._state_lock:
            self._dirty = True
            self._scan_failure_count += 1
            delay = min(
                self._scan_backoff_max_seconds,
                self._scan_backoff_base_seconds * (2 ** (self._scan_failure_count - 1)),
            )
            self._scan_next_retry_monotonic = time.monotonic() + delay
            return delay

    def _scan_worker_loop(self) -> None:
        try:
            while True:
                if self._scan_stop_event.is_set():
                    with self._state_lock:
                        self._scan_worker_running = False
                        self._scan_thread = None
                    return
                self._scan_skills()
                with self._state_lock:
                    if not self._dirty:
                        self._scan_worker_running = False
                        self._scan_thread = None
                        return
        except Exception as exc:
            logger.warning(f"Skill background scan error: {exc}")
            with self._state_lock:
                # _scan_skills() already records failure backoff; avoid double increments.
                self._scan_worker_running = False
                self._scan_thread = None

    def _trigger_background_scan(self) -> None:
        with self._state_lock:
            if self._closed or self._scan_worker_running:
                return
            if time.monotonic() < self._scan_next_retry_monotonic:
                return
            self._scan_worker_running = True
            self._scan_stop_event.clear()
            worker = threading.Thread(
                target=self._scan_worker_loop,
                name="skill-provider-scan",
                daemon=True,
            )
            self._scan_thread = worker
        worker.start()

    def _set_dirty(self, value: bool = True) -> None:
        with self._state_lock:
            self._dirty = value

    def _should_rescan(self) -> bool:
        with self._state_lock:
            now = time.monotonic()
            if now < self._scan_next_retry_monotonic:
                return False
            if self._dirty:
                return True
            if not self.watch_enabled:
                return True
            if self.watch_rescan_interval_seconds <= 0:
                return False
            elapsed = now - self._last_scan_monotonic
            return elapsed >= self.watch_rescan_interval_seconds

    def _is_relevant_change(self, changed_path: str) -> bool:
        root_path = self.root.resolve(strict=False)
        path = Path(changed_path).resolve(strict=False)
        return path == root_path or root_path in path.parents

    def _watch_target(self) -> Path:
        return self.root if self.root.exists() else self.root.parent

    def _watch_loop(self) -> None:
        if not WATCHFILES_AVAILABLE or watch_changes is None:
            return

        while not self._watch_stop_event.is_set():
            target = self._watch_target()
            if not target.exists():
                time.sleep(0.2)
                continue

            try:
                for changes in watch_changes(
                    target,
                    stop_event=self._watch_stop_event,
                    recursive=True,
                    yield_on_timeout=True,
                    rust_timeout=1000,
                ):
                    if self._watch_stop_event.is_set():
                        break
                    if not changes:
                        continue
                    if any(self._is_relevant_change(path) for _, path in changes):
                        self._set_dirty(True)
            except Exception as exc:
                logger.warning(f"Skill directory watch loop error: {exc}")
                time.sleep(0.5)

    def _ensure_watch_started(self) -> None:
        if self._closed or not self.watch_enabled or self._watch_started:
            return
        if not WATCHFILES_AVAILABLE:
            logger.warning("watchfiles not installed, falling back to scan-on-access mode.")
            self.watch_enabled = False
            return

        self._watch_stop_event.clear()
        self._watch_thread = threading.Thread(
            target=self._watch_loop,
            name="skill-provider-watch",
            daemon=True,
        )
        self._watch_thread.start()
        self._watch_started = True
        logger.info(f"✅ Skill provider watch enabled for {self.root}")

    def _stop_watch(self) -> None:
        if not self._watch_started:
            return
        self._watch_stop_event.set()
        if self._watch_thread and self._watch_thread.is_alive():
            self._watch_thread.join(timeout=2)
        self._watch_thread = None
        self._watch_started = False

    def close(self) -> None:
        with self._state_lock:
            self._closed = True
        self._scan_stop_event.set()
        self._stop_watch()
        scan_thread: Optional[threading.Thread]
        with self._state_lock:
            scan_thread = self._scan_thread
        if scan_thread and scan_thread.is_alive():
            scan_thread.join(timeout=2)

    async def _refresh_skills(self):
        """
        Refresh skill index from disk for real-time directory view.
        """
        self._ensure_watch_started()
        if self._should_rescan():
            if self.watch_enabled:
                # Watch mode: trigger background refresh and serve from current snapshot.
                self._trigger_background_scan()
            else:
                # Non-watch mode also uses eventual consistency semantics on scan errors:
                # keep serving last snapshot instead of failing the current request.
                try:
                    await self._scan_skills_async()
                except Exception as exc:
                    logger.warning(f"Skill refresh scan failed (serving stale snapshot): {exc}")
    
    async def list_resources(self) -> List[FastMCPResource]:
        """列出所有资源"""
        await self._refresh_skills()
        with self._providers_lock:
            providers_snapshot = list(self.providers.values())
        all_resources = []
        for provider in providers_snapshot:
            resources = await provider.list_resources()
            all_resources.extend(resources)
        return all_resources
    
    async def get_resource(self, uri: str, version: VersionSpec | None = None) -> TextResource | BinaryResource:
        """读取资源"""
        await self._refresh_skills()
        # 解析URI找到对应的provider
        # URI格式: skill://{namespace}/{skill_name}/...
        uri_str = str(uri)
        if not uri_str.startswith("skill://"):
            raise ValueError(f"Invalid URI scheme: {uri}")

        path_part = uri_str.replace("skill://", "", 1)
        parts = path_part.split("/")
        
        if len(parts) < 2 or not parts[0] or not parts[1]:
            raise ValueError(f"Invalid URI: {uri}")
        
        namespace = parts[0]
        skill_name = parts[1]
        key = f"{namespace}/{skill_name}"

        with self._providers_lock:
            provider = self.providers.get(key)
        if not provider and self.watch_enabled:
            # Fallback for missed watch events.
            self._set_dirty(True)
            self._trigger_background_scan()
            with self._providers_lock:
                provider = self.providers.get(key)

        if not provider:
            raise ValueError(f"Skill not found: {namespace}/{skill_name}")

        try:
            return await provider.get_resource(uri, version)
        except FileNotFoundError:
            # Skill/file may have been deleted while provider cache is stale.
            if self.watch_enabled:
                self._set_dirty(True)
                self._trigger_background_scan()
            else:
                try:
                    await self._scan_skills_async()
                except Exception as exc:
                    logger.warning(f"Skill refresh scan failed during file retry: {exc}")
            with self._providers_lock:
                provider = self.providers.get(key)
            if not provider:
                raise ValueError(f"Skill not found: {namespace}/{skill_name}")
            try:
                return await provider.get_resource(uri, version)
            except FileNotFoundError as exc:
                raise ValueError(f"Resource not found: {uri}") from exc
    
    def list_resource_templates(self) -> List[mcp.types.ResourceTemplate]:
        """列出资源模板"""
        return []

    @asynccontextmanager
    async def lifespan(self) -> AsyncIterator[None]:
        self._ensure_watch_started()
        try:
            yield
        finally:
            self.close()
