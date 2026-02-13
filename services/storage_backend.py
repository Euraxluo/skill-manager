from __future__ import annotations

import asyncio
import json
import logging
import base64
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Union

from loaders.adapter import SkillMarkdownAdapter
from loaders.models import (
    DraftRequest,
    DraftResult,
    JournalAction,
    JournalEntry,
    PublishRequest,
    PublishResult,
    SkillDefinition,
    SkillFile,
    SkillSummary,
    VersionRecord,
    normalize_namespace,
)
from .manager import SkillManager
from .errors import NamespaceNotRegisteredError
from .object_store import LocalObjectStore, ObjectStore, S3ObjectStore
from .types import LoaderRegistryLike

logger = logging.getLogger(__name__)

SKILLS_DIR = Path(__file__).resolve().parent.parent / ".skills"
LOCAL_OSS_ROOT = SKILLS_DIR / "_local_oss_db"
BackendSkill = Union[SkillSummary, SkillDefinition]


class SkillStorageBackend(ABC):
    @abstractmethod
    async def get_skill(self, skill_id: str, namespace: str) -> Optional[SkillDefinition]:
        pass

    @abstractmethod
    async def get_skill_version(self, skill_id: str, version: str, namespace: str) -> Optional[SkillDefinition]:
        pass

    @abstractmethod
    async def list_skills(self, namespace: str) -> List[BackendSkill]:
        pass

    @abstractmethod
    async def save_draft(self, request: DraftRequest) -> DraftResult:
        pass

    @abstractmethod
    async def publish_skill(self, request: PublishRequest) -> PublishResult:
        pass

    @abstractmethod
    async def switch_skill_version(self, skill_id: str, version: str, namespace: str) -> PublishResult:
        pass

    @abstractmethod
    async def delete_skill(self, skill_id: str, namespace: str) -> bool:
        pass

    @abstractmethod
    async def get_history(self, skill_id: str, namespace: str) -> List[VersionRecord]:
        pass

    @abstractmethod
    async def export_latest_to_directory(self, skill_id: str, namespace: str, target_dir: Path) -> bool:
        pass

    @abstractmethod
    async def read_skill_file(
        self,
        skill_id: str,
        namespace: str,
        file_path: str,
        version: Optional[str] = None,
    ) -> Optional[str]:
        pass


class OssLikeSkillStorageBackend(SkillStorageBackend):
    """
    One implementation for both S3 and filesystem object stores.
    Storage layout:
    - system/journal/*.json
    - skills/{ns}/{id}/{draft|latest|versions/*|history/*}
    """

    def __init__(self, store: ObjectStore):
        self.store = store
        # Per-event-loop, per-skill locks to serialize draft writes for the same namespace/skill_id.
        self._draft_locks: Dict[tuple[int, str, str], asyncio.Lock] = {}

    @staticmethod
    def _safe_namespace(namespace: Optional[str]) -> str:
        if namespace is None:
            raise ValueError("namespace is required")
        ns = str(namespace).strip()
        if not ns:
            raise ValueError("namespace is required")
        if ns in {".", ".."} or "/" in ns or "\\" in ns:
            raise ValueError("namespace must be a single path segment")
        return ns

    @staticmethod
    def _safe_relative_file_path(path: str) -> str:
        normalized = path.replace("\\", "/").strip("/")
        parts = [part for part in normalized.split("/") if part]
        if not parts or any(part in (".", "..") for part in parts):
            raise ValueError(f"Invalid file path: {path}")
        return "/".join(parts)

    def _skill_root(self, namespace: str, skill_id: str) -> str:
        return f"skills/{namespace}/{skill_id}"

    @staticmethod
    def _pending_delete_journal_key(ts: datetime, namespace: str, skill_id: str) -> str:
        ts_part = ts.strftime("%Y%m%d%H%M%S%f")
        rand = uuid.uuid4().hex[:8]
        safe_ns = str(namespace).replace("/", "_").replace("\\", "_")
        safe_skill_id = str(skill_id).replace("/", "_").replace("\\", "_")
        # Keep one json file per unique directory so we can remove it via delete_prefix.
        return f"system/pending_delete_journal/{ts_part}_{rand}_{safe_ns}_{safe_skill_id}/entry.json"

    def _draft_lock_for(self, namespace: str, skill_id: str) -> asyncio.Lock:
        loop_id = id(asyncio.get_running_loop())
        key = (loop_id, namespace, skill_id)
        lock = self._draft_locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._draft_locks[key] = lock
        return lock

    @staticmethod
    def _journal_key(ts: datetime, skill_id: str, action: str) -> str:
        # Include microseconds + random suffix to avoid key collisions within the same second.
        ts_part = ts.strftime("%Y%m%d%H%M%S%f")
        rand = uuid.uuid4().hex[:8]
        safe_skill_id = str(skill_id).replace("/", "_").replace("\\", "_")
        return f"system/journal/{ts_part}_{rand}_{safe_skill_id}_{action}.json"

    async def _put_file_item(self, prefix: str, file_item: Dict[str, Any]) -> None:
        file_path = file_item.get("path")
        if not file_path:
            raise ValueError("File item requires 'path'")
        rel = self._safe_relative_file_path(str(file_path))
        key = f"{prefix}/{rel}"

        if isinstance(file_item.get("content"), bytes):
            await self.store.put_bytes(key, file_item["content"])
            return

        if file_item.get("source_path"):
            src_path = Path(str(file_item["source_path"]))
            if src_path.exists() and src_path.is_file():
                await self.store.put_bytes(key, src_path.read_bytes())
                return

        if file_item.get("content_base64"):
            raw = base64.b64decode(str(file_item["content_base64"]))
            await self.store.put_bytes(key, raw)
            return

        content = file_item.get("content")
        if isinstance(content, str):
            if content.startswith("data:") and ";base64," in content:
                try:
                    encoded = content.split(";base64,", 1)[1]
                    raw = base64.b64decode(encoded)
                    await self.store.put_bytes(key, raw)
                    return
                except Exception:
                    raise ValueError(f"Invalid data URL payload for file: {rel}")
            await self.store.put_text(key, content)
            return

        if content is None:
            raise ValueError(
                f"File item '{rel}' must include one of: content, content_base64, source_path"
            )
        raise ValueError(
            f"Invalid content type for file '{rel}': {type(content).__name__}"
        )

    async def _copy_prefix(self, src_prefix: str, dest_prefix: str) -> None:
        src_files = await self.store.list_objects(src_prefix)
        src_base = src_prefix.rstrip("/") + "/"
        dest_base = dest_prefix.rstrip("/") + "/"
        for src_key in src_files:
            rel = src_key[len(src_base):]
            await self.store.copy_object(src_key, f"{dest_base}{rel}")

    async def _write_delete_journal(self, skill_id: str, namespace: str, ts: datetime) -> str:
        entry = JournalEntry(
            action=JournalAction.DELETE,
            skill_id=skill_id,
            namespace=namespace,
            timestamp=ts,
            payload={"__deleted": True},
        )
        journal_key = self._journal_key(ts, skill_id, "delete")
        await self.store.put_json(journal_key, entry.model_dump(mode="json", by_alias=True))
        return journal_key

    async def _enqueue_pending_delete_journal(
        self,
        skill_id: str,
        namespace: str,
        ts: datetime,
        reason: str,
    ) -> str:
        pending_key = self._pending_delete_journal_key(ts, namespace, skill_id)
        await self.store.put_json(
            pending_key,
            {
                "skill_id": skill_id,
                "namespace": namespace,
                "deleted_at": ts.isoformat(),
                "reason": reason,
                "attempts": 0,
                "last_retry_at": None,
                "last_error": reason,
            },
        )
        return pending_key

    async def replay_pending_delete_journals(self, limit: int = 200) -> int:
        pending_prefix = "system/pending_delete_journal/"
        keys = await self.store.list_objects(pending_prefix)
        pending_keys = [k for k in keys if k.endswith(".json")]
        if limit > 0:
            pending_keys = pending_keys[:limit]

        replayed = 0
        for key in pending_keys:
            payload: Dict[str, Any] = {}
            try:
                payload = json.loads(await self.store.read_text(key))
                skill_id = str(payload.get("skill_id") or "").strip()
                namespace = self._safe_namespace(payload.get("namespace"))
                if not skill_id:
                    raise ValueError("pending delete journal missing skill_id")

                ts_raw = payload.get("deleted_at")
                ts = datetime.now(timezone.utc)
                if isinstance(ts_raw, str) and ts_raw:
                    try:
                        ts = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
                        if ts.tzinfo is None:
                            ts = ts.replace(tzinfo=timezone.utc)
                    except Exception:
                        pass

                await self._write_delete_journal(skill_id, namespace, ts)
                pending_dir = key.rsplit("/", 1)[0]
                await self.store.delete_prefix(pending_dir)
                replayed += 1
            except Exception as e:
                logger.warning("Failed to replay pending delete journal %s: %s", key, e)
                try:
                    attempts = int(payload.get("attempts", 0)) + 1
                except Exception:
                    attempts = 1
                pending_payload = {
                    **payload,
                    "attempts": attempts,
                    "last_retry_at": datetime.now(timezone.utc).isoformat(),
                    "last_error": str(e),
                }
                try:
                    await self.store.put_json(key, pending_payload)
                except Exception as persist_error:
                    logger.warning("Failed to update pending delete journal %s: %s", key, persist_error)
        return replayed

    async def _replace_prefix_transactional(
        self,
        target_prefix: str,
        staged_prefix: str,
        backup_prefix: str,
    ) -> None:
        """
        Replace target prefix with staged content.
        Best-effort rollback is attempted if commit fails.
        """
        existing = await self.store.list_objects(target_prefix)
        has_existing = bool(existing)
        try:
            if has_existing:
                await self._copy_prefix(target_prefix, backup_prefix)

            await self.store.delete_prefix(target_prefix)
            await self._copy_prefix(staged_prefix, target_prefix)
        except Exception:
            try:
                await self.store.delete_prefix(target_prefix)
                if has_existing:
                    await self._copy_prefix(backup_prefix, target_prefix)
            except Exception as rollback_error:
                logger.error(
                    "Failed to rollback draft prefix '%s' from backup '%s': %s",
                    target_prefix,
                    backup_prefix,
                    rollback_error,
                )
            raise
        finally:
            await self.store.delete_prefix(staged_prefix)
            if has_existing:
                await self.store.delete_prefix(backup_prefix)

    async def get_skill(self, skill_id: str, namespace: str) -> Optional[SkillDefinition]:
        ns = self._safe_namespace(namespace)
        skill_root = self._skill_root(ns, skill_id)
        latest_prefix = f"{skill_root}/latest"
        draft_prefix = f"{skill_root}/draft"
        if await self.store.exists(f"{latest_prefix}/SKILL.md"):
            return await self._load_skill_from_prefix(skill_id, ns, latest_prefix)
        if await self.store.exists(f"{draft_prefix}/SKILL.md"):
            skill = await self._load_skill_from_prefix(skill_id, ns, draft_prefix)
            if skill:
                skill.version = "Draft"
            return skill
        return None

    async def get_skill_version(self, skill_id: str, version: str, namespace: str) -> Optional[SkillDefinition]:
        ns = self._safe_namespace(namespace)
        if str(version).strip().lower() == "draft":
            prefix = f"{self._skill_root(ns, skill_id)}/draft"
            skill = await self._load_skill_from_prefix(skill_id, ns, prefix)
            if skill is not None:
                skill.version = "Draft"
            return skill
        prefix = f"{self._skill_root(ns, skill_id)}/versions/{version}"
        return await self._load_skill_from_prefix(skill_id, ns, prefix)

    async def list_skills(self, namespace: str) -> List[SkillSummary]:
        ns = self._safe_namespace(namespace)
        prefix = f"skills/{ns}/"
        keys = await self.store.list_objects(prefix)
        latest_keys = [k for k in keys if k.endswith("/latest/SKILL.md")]
        draft_keys = [k for k in keys if k.endswith("/draft/SKILL.md")]

        def skill_id_from_key(key: str, suffix: str) -> str | None:
            # key: skills/{ns}/{skill_id}/latest/SKILL.md or .../draft/SKILL.md
            parts = key.split("/")
            if len(parts) < 5 or parts[0] != "skills" or parts[1] != ns:
                return None
            if not key.endswith(suffix):
                return None
            return parts[2]

        latest_ids = {skill_id_from_key(k, "/latest/SKILL.md") for k in latest_keys}
        latest_ids.discard(None)
        draft_only_ids = {skill_id_from_key(k, "/draft/SKILL.md") for k in draft_keys}
        draft_only_ids.discard(None)
        draft_only_ids -= latest_ids

        out: List[SkillSummary] = []

        for key in latest_keys:
            parts = key.split("/")
            if len(parts) < 5 or parts[0] != "skills" or parts[1] != ns:
                continue
            skill_id = parts[2]
            latest_dir = "/".join(parts[:-1])
            try:
                content = await self.store.read_text(key)
                parsed = SkillMarkdownAdapter.parse(
                    content,
                    location=self.store.location_for_key(key),
                    skill_id_fallback=skill_id,
                    namespace=ns,
                )
                if not parsed:
                    continue
                latest_version = "latest"
                meta_key = f"{latest_dir}/meta.json"
                if await self.store.exists(meta_key):
                    try:
                        meta = json.loads(await self.store.read_text(meta_key))
                        latest_version = meta.get("version") or latest_version
                    except Exception:
                        pass
                out.append(
                    SkillSummary(
                        id=skill_id,
                        name=parsed.name or skill_id,
                        namespace=ns,
                        description=parsed.description or "",
                        when_to_use=parsed.when_to_use or "",
                        tags=getattr(parsed, "tags", []),
                        latest_version=latest_version,
                        s3_key=key,
                        updated_at=datetime.now(timezone.utc),
                    )
                )
            except Exception as e:
                logger.warning(f"Failed to list/parse skill summary from {key}: {e}")

        for skill_id in draft_only_ids:
            draft_key = f"skills/{ns}/{skill_id}/draft/SKILL.md"
            if not await self.store.exists(draft_key):
                continue
            try:
                content = await self.store.read_text(draft_key)
                parsed = SkillMarkdownAdapter.parse(
                    content,
                    location=self.store.location_for_key(draft_key),
                    skill_id_fallback=skill_id,
                    namespace=ns,
                )
                if not parsed:
                    continue
                out.append(
                    SkillSummary(
                        id=skill_id,
                        name=parsed.name or skill_id,
                        namespace=ns,
                        description=parsed.description or "",
                        when_to_use=parsed.when_to_use or "",
                        tags=getattr(parsed, "tags", []),
                        latest_version="Draft",
                        s3_key=draft_key,
                        updated_at=datetime.now(timezone.utc),
                    )
                )
            except Exception as e:
                logger.warning(f"Failed to list/parse draft summary for {skill_id}: {e}")

        return out

    async def save_draft(self, request: DraftRequest) -> DraftResult:
        ts = datetime.now(timezone.utc)
        ns = self._safe_namespace(request.namespace)
        skill_root = self._skill_root(ns, request.id)
        draft_prefix = f"{skill_root}/draft"
        draft_key = f"{draft_prefix}/SKILL.md"
        temp_token = uuid.uuid4().hex
        staged_prefix = f"{skill_root}/_tmp/draft_stage_{temp_token}"
        backup_prefix = f"{skill_root}/_tmp/draft_backup_{temp_token}"

        lock = self._draft_lock_for(ns, request.id)
        async with lock:
            if not request.content and not request.files:
                raise ValueError("Content or files required for draft")

            try:
                if request.content:
                    await self.store.put_text(f"{staged_prefix}/SKILL.md", request.content)

                for file_item in request.files:
                    await self._put_file_item(staged_prefix, file_item)

                await self.store.put_json(
                    f"{staged_prefix}/meta.json",
                    {
                        "skill_id": request.id,
                        "namespace": ns,
                        "status": "draft",
                        "updated_at": ts.isoformat(),
                    },
                )
            except Exception:
                await self.store.delete_prefix(staged_prefix)
                raise

            # Draft is treated as a full snapshot. Commit staged snapshot into draft atomically-ish.
            await self._replace_prefix_transactional(
                target_prefix=draft_prefix,
                staged_prefix=staged_prefix,
                backup_prefix=backup_prefix,
            )

        return DraftResult(
            skill_id=request.id,
            draft_path=self.store.location_for_key(draft_key),
            message=f"Draft saved ({ns})",
        )

    async def publish_skill(self, request: PublishRequest) -> PublishResult:
        ts = datetime.now(timezone.utc)
        ns = self._safe_namespace(request.namespace)
        version = request.version or ts.strftime("%Y%m%d%H%M%S")

        skill_root = self._skill_root(ns, request.id)
        draft_prefix = f"{skill_root}/draft"
        version_prefix = f"{skill_root}/versions/{version}"
        latest_prefix = f"{skill_root}/latest"
        version_key = f"{version_prefix}/SKILL.md"
        latest_key = f"{latest_prefix}/SKILL.md"

        try:
            if not await self.store.exists(f"{draft_prefix}/SKILL.md"):
                return PublishResult(
                    success=False,
                    message=f"Cannot publish skill {request.id}: no draft found",
                )
            if await self.store.exists(version_key):
                return PublishResult(
                    success=False,
                    message=f"Version '{version}' already exists for this skill. Use a new version string or switch to the existing version from History.",
                )
            await self._copy_prefix(draft_prefix, version_prefix)

            await self.store.delete_prefix(latest_prefix)
            await self._copy_prefix(version_prefix, latest_prefix)

            meta_payload = {
                "skill_id": request.id,
                "namespace": ns,
                "version": version,
                "name": request.name or request.id,
                "description": request.description or "",
                "message": request.message,
                "author": request.author,
                "updated_at": ts.isoformat(),
            }
            await self.store.put_json(f"{version_prefix}/meta.json", meta_payload)
            await self.store.put_json(f"{latest_prefix}/meta.json", meta_payload)

            journal_key = self._journal_key(ts, request.id, "update")
            entry = JournalEntry(
                action=JournalAction.UPDATE,
                skill_id=request.id,
                namespace=ns,
                timestamp=ts,
                payload={
                    "name": request.name or request.id,
                    "description": request.description or "",
                    "s3_key": latest_key,
                    "latest_version": version,
                    "when_to_use": request.when_to_use or "",
                    "tags": request.tags,
                    "updated_at": ts.isoformat(),
                },
            )
            await self.store.put_json(journal_key, entry.model_dump(mode="json", by_alias=True))

            history_key = f"{skill_root}/history/{int(ts.timestamp())}_{version}.json"
            history_record = VersionRecord(
                version=version,
                published_at=ts,
                message=request.message or "Published",
                author=request.author,
                s3_path=version_key,
            )
            await self.store.put_json(history_key, history_record.model_dump(mode="json"))

            # Clear draft after publish: published content is now in latest/ and versions/; draft is gone until next save.
            await self.store.delete_prefix(draft_prefix)

            return PublishResult(
                success=True,
                skill_id=request.id,
                version=version,
                message="Published successfully",
                published_at=ts,
                journal_file=journal_key,
            )
        except Exception as e:
            logger.error(f"Publish failed for {request.id}: {e}")
            return PublishResult(success=False, message=str(e))

    async def switch_skill_version(self, skill_id: str, version: str, namespace: str) -> PublishResult:
        ts = datetime.now(timezone.utc)
        ns = self._safe_namespace(namespace)
        skill_root = self._skill_root(ns, skill_id)
        version_prefix = f"{skill_root}/versions/{version}"
        latest_prefix = f"{skill_root}/latest"
        version_key = f"{version_prefix}/SKILL.md"
        latest_key = f"{latest_prefix}/SKILL.md"

        if not await self.store.exists(version_key):
            return PublishResult(success=False, message=f"Version {version} not found for skill {skill_id}")

        try:
            await self.store.delete_prefix(latest_prefix)
            await self._copy_prefix(version_prefix, latest_prefix)

            if await self.store.exists(f"{version_prefix}/meta.json"):
                try:
                    version_meta = json.loads(await self.store.read_text(f"{version_prefix}/meta.json"))
                except Exception:
                    version_meta = {}
            else:
                version_meta = {}

            version_meta.update(
                {
                    "skill_id": skill_id,
                    "namespace": ns,
                    "version": version,
                    "updated_at": ts.isoformat(),
                }
            )
            await self.store.put_json(f"{latest_prefix}/meta.json", version_meta)

            summary_name = version_meta.get("name") or skill_id
            summary_description = version_meta.get("description") or ""
            summary_when_to_use = version_meta.get("when_to_use") or ""
            summary_tags = version_meta.get("tags")
            if not isinstance(summary_tags, list):
                summary_tags = []

            # Prefer parsing switched version SKILL.md for complete summary fields.
            try:
                switched_md = await self.store.read_text(version_key)
                switched_skill = SkillMarkdownAdapter.parse(
                    switched_md,
                    location=self.store.location_for_key(version_key),
                    skill_id_fallback=skill_id,
                    namespace=ns,
                )
                if switched_skill:
                    summary_name = switched_skill.name or summary_name
                    summary_description = switched_skill.description or summary_description
                    summary_when_to_use = switched_skill.when_to_use or summary_when_to_use
                    tags = getattr(switched_skill, "tags", [])
                    if isinstance(tags, list):
                        summary_tags = tags
            except Exception:
                pass

            entry = JournalEntry(
                action=JournalAction.UPDATE,
                skill_id=skill_id,
                namespace=ns,
                timestamp=ts,
                payload={
                    "s3_key": latest_key,
                    "latest_version": version,
                    "name": summary_name,
                    "description": summary_description,
                    "when_to_use": summary_when_to_use,
                    "tags": summary_tags,
                    "updated_at": ts.isoformat(),
                    "switch": True,
                },
            )
            journal_key = self._journal_key(ts, skill_id, "switch")
            await self.store.put_json(journal_key, entry.model_dump(mode="json", by_alias=True))

            return PublishResult(
                success=True,
                skill_id=skill_id,
                version=version,
                message=f"Switched latest to version {version}",
                published_at=ts,
                journal_file=journal_key,
            )
        except Exception as e:
            logger.error(f"Switch version failed for {skill_id}@{version}: {e}")
            return PublishResult(success=False, message=str(e))

    async def delete_skill(self, skill_id: str, namespace: str) -> bool:
        ns = self._safe_namespace(namespace)
        ts = datetime.now(timezone.utc)
        skill_prefix = self._skill_root(ns, skill_id)
        try:
            await self.store.delete_prefix(skill_prefix)
            try:
                await self._write_delete_journal(skill_id, ns, ts)
            except Exception as journal_error:
                logger.error(
                    "Delete succeeded but journal write failed for %s@%s: %s",
                    ns,
                    skill_id,
                    journal_error,
                )
                try:
                    pending_key = await self._enqueue_pending_delete_journal(
                        skill_id=skill_id,
                        namespace=ns,
                        ts=ts,
                        reason=str(journal_error),
                    )
                    logger.warning(
                        "Queued pending delete journal for %s@%s at %s",
                        ns,
                        skill_id,
                        pending_key,
                    )
                except Exception as enqueue_error:
                    logger.error(
                        "Failed to queue pending delete journal for %s@%s: %s",
                        ns,
                        skill_id,
                        enqueue_error,
                    )
            return True
        except Exception as e:
            logger.error(f"Delete failed for {skill_id}: {e}")
            return False

    async def get_history(self, skill_id: str, namespace: str) -> List[VersionRecord]:
        ns = self._safe_namespace(namespace)
        skill_root = self._skill_root(ns, skill_id)
        history_prefix = f"{skill_root}/history"
        keys = await self.store.list_objects(history_prefix)
        records: List[VersionRecord] = []
        for key in keys:
            if not key.endswith(".json"):
                continue
            try:
                payload = await self.store.read_text(key)
                records.append(VersionRecord(**json.loads(payload)))
            except Exception as e:
                logger.warning(f"Invalid history record {key}: {e}")

        # Include current draft in history so cross-tab/page clients can render it
        # even when there are no published versions yet.
        draft_prefix = f"{skill_root}/draft"
        draft_skill_key = f"{draft_prefix}/SKILL.md"
        if await self.store.exists(draft_skill_key):
            draft_published_at = datetime.now(timezone.utc)
            draft_meta_key = f"{draft_prefix}/meta.json"
            if await self.store.exists(draft_meta_key):
                try:
                    draft_meta = json.loads(await self.store.read_text(draft_meta_key))
                    raw_updated = draft_meta.get("updated_at")
                    if isinstance(raw_updated, str) and raw_updated:
                        parsed = datetime.fromisoformat(raw_updated.replace("Z", "+00:00"))
                        if parsed.tzinfo is None:
                            parsed = parsed.replace(tzinfo=timezone.utc)
                        draft_published_at = parsed
                except Exception:
                    pass

            records = [r for r in records if str(r.version).strip().lower() != "draft"]
            records.append(
                VersionRecord(
                    version="Draft",
                    published_at=draft_published_at,
                    message="Current working draft",
                    author=None,
                    s3_path=draft_skill_key,
                )
            )
        records.sort(key=lambda item: item.published_at, reverse=True)
        return records

    async def export_latest_to_directory(self, skill_id: str, namespace: str, target_dir: Path) -> bool:
        ns = self._safe_namespace(namespace)
        latest_prefix = f"{self._skill_root(ns, skill_id)}/latest"
        latest_skill_key = f"{latest_prefix}/SKILL.md"
        if not await self.store.exists(latest_skill_key):
            return False
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
            keys = await self.store.list_objects(latest_prefix)
            prefix_base = latest_prefix.rstrip("/") + "/"
            for key in keys:
                rel = key[len(prefix_base):]
                if not rel:
                    continue
                out_path = target_dir / rel
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(await self.store.read_bytes(key))
            return True
        except Exception as e:
            logger.error(f"Failed to export latest {skill_id}@{ns} to {target_dir}: {e}")
            return False

    async def read_skill_file(
        self,
        skill_id: str,
        namespace: str,
        file_path: str,
        version: Optional[str] = None,
    ) -> Optional[str]:
        ns = self._safe_namespace(namespace)
        try:
            rel = self._safe_relative_file_path(file_path)
        except ValueError:
            return None
        if version:
            if str(version).strip().lower() == "draft":
                prefix = f"{self._skill_root(ns, skill_id)}/draft"
            else:
                prefix = f"{self._skill_root(ns, skill_id)}/versions/{version}"
            key = f"{prefix}/{rel}"
            if not await self.store.exists(key):
                return None
            return await self._try_read_file(key)

        # Default read path: latest. Only when latest does not exist at all,
        # fallback to draft for draft-only skills.
        skill_root = self._skill_root(ns, skill_id)
        latest_prefix = f"{skill_root}/latest"
        latest_key = f"{latest_prefix}/{rel}"
        if await self.store.exists(latest_key):
            return await self._try_read_file(latest_key)
        if not await self.store.exists(f"{latest_prefix}/SKILL.md"):
            draft_key = f"{skill_root}/draft/{rel}"
            if await self.store.exists(draft_key):
                return await self._try_read_file(draft_key)
        return None

    async def _load_skill_from_prefix(self, skill_id: str, namespace: str, prefix: str) -> Optional[SkillDefinition]:
        skill_key = f"{prefix}/SKILL.md"
        if not await self.store.exists(skill_key):
            return None
        try:
            content = await self.store.read_text(skill_key)
            parsed = SkillMarkdownAdapter.parse(
                content,
                location=self.store.location_for_key(skill_key),
                skill_id_fallback=skill_id,
                namespace=namespace,
            )
            if not parsed:
                return None
            parsed.namespace = namespace
            meta_key = f"{prefix}/meta.json"
            if await self.store.exists(meta_key):
                try:
                    meta = json.loads(await self.store.read_text(meta_key))
                    meta_version = meta.get("version")
                    if isinstance(meta_version, str) and meta_version:
                        parsed.version = meta_version
                except Exception:
                    pass
            elif "/versions/" in prefix:
                parsed.version = prefix.split("/versions/", 1)[1].split("/", 1)[0]
            elif prefix.endswith("/latest"):
                parsed.version = "latest"

            listed = await self.store.list_objects(prefix)
            existing = {f.path for f in parsed.files}
            for key in listed:
                rel = key[len(prefix.rstrip("/") + "/"):]
                if not rel or rel in {"SKILL.md", "meta.json"} or rel in existing:
                    continue
                parsed.files.append(
                    SkillFile(
                        path=rel,
                        content=None,
                    )
                )
            return parsed
        except Exception as e:
            logger.error(f"Load skill failed for {skill_id} at {prefix}: {e}")
            return None

    async def _try_read_file(self, key: str) -> Optional[str]:
        try:
            raw = await self.store.read_bytes(key)
        except Exception:
            return None

        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            encoded = base64.b64encode(raw).decode("ascii")
            return f"data:application/octet-stream;base64,{encoded}"


class LocalSkillStorageBackend(OssLikeSkillStorageBackend):
    def __init__(self, root_dir: Path = LOCAL_OSS_ROOT):
        super().__init__(LocalObjectStore(root_dir))


class S3SkillStorageBackend(SkillStorageBackend):
    """
    S3 backend via the same OSS-like implementation.
    Lazily resolves S3 client/bucket/prefix from existing loader/publisher wiring.
    """

    def __init__(self):
        self._delegate_instance: Optional[OssLikeSkillStorageBackend] = None
        self._delegate_store_key: Optional[tuple[Any, ...]] = None

    def _resolve_s3_store(self) -> Optional[S3ObjectStore]:
        publisher = SkillManager.get_publisher()
        if publisher and hasattr(publisher, "s3_client") and hasattr(publisher, "bucket_name"):
            return S3ObjectStore(
                s3_client=publisher.s3_client,
                bucket_name=publisher.bucket_name,
                prefix=getattr(publisher, "prefix", ""),
            )

        loader = SkillManager.get_loader()
        if loader and hasattr(loader, "_loaders"):
            for _, (loader_inst, _) in loader._loaders.items():
                if hasattr(loader_inst, "s3_client") and hasattr(loader_inst, "bucket_name"):
                    return S3ObjectStore(
                        s3_client=loader_inst.s3_client,
                        bucket_name=loader_inst.bucket_name,
                        prefix=getattr(loader_inst, "prefix", ""),
                    )
        return None

    @staticmethod
    def _store_key(store: ObjectStore) -> tuple[Any, ...]:
        if isinstance(store, S3ObjectStore):
            return ("s3", id(store.s3_client), store.bucket_name, store.prefix)
        if isinstance(store, LocalObjectStore):
            return ("local", str(store.root_dir.resolve()))
        return ("object_store", id(store))

    def _delegate(self) -> Optional[OssLikeSkillStorageBackend]:
        store = self._resolve_s3_store()
        if not store:
            return None
        key = self._store_key(store)
        if self._delegate_instance is None or self._delegate_store_key != key:
            self._delegate_instance = OssLikeSkillStorageBackend(store)
            self._delegate_store_key = key
        return self._delegate_instance

    async def get_skill(self, skill_id: str, namespace: str) -> Optional[SkillDefinition]:
        delegate = self._delegate()
        if not delegate:
            return None
        return await delegate.get_skill(skill_id, namespace)

    async def get_skill_version(self, skill_id: str, version: str, namespace: str) -> Optional[SkillDefinition]:
        delegate = self._delegate()
        if not delegate:
            return None
        return await delegate.get_skill_version(skill_id, version, namespace)

    async def list_skills(self, namespace: str) -> List[BackendSkill]:
        delegate = self._delegate()
        if not delegate:
            return []
        return await delegate.list_skills(namespace)

    async def save_draft(self, request: DraftRequest) -> DraftResult:
        delegate = self._delegate()
        if not delegate:
            raise RuntimeError("S3 backend unavailable")
        return await delegate.save_draft(request)

    async def publish_skill(self, request: PublishRequest) -> PublishResult:
        delegate = self._delegate()
        if not delegate:
            return PublishResult(success=False, message="S3 backend unavailable")
        return await delegate.publish_skill(request)

    async def switch_skill_version(self, skill_id: str, version: str, namespace: str) -> PublishResult:
        delegate = self._delegate()
        if not delegate:
            return PublishResult(success=False, message="S3 backend unavailable")
        return await delegate.switch_skill_version(skill_id, version, namespace)

    async def delete_skill(self, skill_id: str, namespace: str) -> bool:
        delegate = self._delegate()
        if not delegate:
            return False
        return await delegate.delete_skill(skill_id, namespace)

    async def replay_pending_delete_journals(self, limit: int = 200) -> int:
        delegate = self._delegate()
        if not delegate:
            return 0
        return await delegate.replay_pending_delete_journals(limit=limit)

    async def get_history(self, skill_id: str, namespace: str) -> List[VersionRecord]:
        delegate = self._delegate()
        if not delegate:
            return []
        return await delegate.get_history(skill_id, namespace)

    async def export_latest_to_directory(self, skill_id: str, namespace: str, target_dir: Path) -> bool:
        delegate = self._delegate()
        if not delegate:
            return False
        return await delegate.export_latest_to_directory(skill_id, namespace, target_dir)

    async def read_skill_file(
        self,
        skill_id: str,
        namespace: str,
        file_path: str,
        version: Optional[str] = None,
    ) -> Optional[str]:
        delegate = self._delegate()
        if not delegate:
            return None
        return await delegate.read_skill_file(skill_id, namespace, file_path, version)


class NamespaceBackendRouter:
    def __init__(
        self,
        default_backend: SkillStorageBackend,
        namespace_backends: Optional[Dict[str, SkillStorageBackend]] = None,
    ):
        self.default_backend = default_backend
        self.namespace_backends = namespace_backends or {}

    def backend_for(self, namespace: Optional[str]) -> SkillStorageBackend:
        ns = normalize_namespace(namespace)
        if ns == "default":
            return self.namespace_backends.get("default", self.default_backend)

        backend = self.namespace_backends.get(ns)
        if backend is None:
            raise NamespaceNotRegisteredError(ns)
        return backend

    def list_backends(self) -> Dict[str, SkillStorageBackend]:
        out: Dict[str, SkillStorageBackend] = dict(self.namespace_backends)
        out["*"] = self.default_backend
        return out


def build_namespace_backend_router_from_registry(
    loader_registry: LoaderRegistryLike,
    local_oss_root: Path = LOCAL_OSS_ROOT,
) -> NamespaceBackendRouter:
    """
    Build namespace -> backend mapping from LoaderRegistry._loaders.
    This allows initializing multiple namespace backends at startup.
    """
    namespace_backends: Dict[str, SkillStorageBackend] = {}

    # name -> (loader, namespace)
    loaders_raw = getattr(loader_registry, "_loaders", {}) or {}
    if not isinstance(loaders_raw, Mapping):
        loaders_raw = {}

    for loader_info in loaders_raw.values():
        if not isinstance(loader_info, tuple) or len(loader_info) != 2:
            continue
        loader_inst, namespace = loader_info
        ns = normalize_namespace(namespace if namespace is not None else "default")

        # S3-like loader: has s3_client + bucket_name
        if hasattr(loader_inst, "s3_client") and hasattr(loader_inst, "bucket_name"):
            store = S3ObjectStore(
                s3_client=loader_inst.s3_client,
                bucket_name=loader_inst.bucket_name,
                prefix=getattr(loader_inst, "prefix", ""),
            )
            namespace_backends[ns] = OssLikeSkillStorageBackend(store)
            continue

        # Filesystem-like loader: map to namespace-local OSS root
        if hasattr(loader_inst, "source_dir"):
            namespace_backends[ns] = LocalSkillStorageBackend(root_dir=local_oss_root / ns)
            continue

    # Keep sane fallbacks
    default_backend = namespace_backends.get("default")
    if default_backend is None:
        default_backend = S3SkillStorageBackend()

    if "local" not in namespace_backends:
        namespace_backends["local"] = LocalSkillStorageBackend(root_dir=local_oss_root / "local")

    return NamespaceBackendRouter(
        default_backend=default_backend,
        namespace_backends=namespace_backends,
    )
