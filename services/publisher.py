"""
Skill Publisher Module
Compatibility wrapper over unified OSS-like storage backend.
"""

from abc import ABC, abstractmethod
from typing import Optional
import logging

from loaders.models import DraftRequest, DraftResult, PublishRequest, PublishResult
from loaders.s3.s3_loader import SplitBrainS3Loader

from .object_store import S3ObjectStore
from .storage_backend import OssLikeSkillStorageBackend

logger = logging.getLogger("skill.publisher")


class BaseSkillPublisher(ABC):
    """Abstract Base Class for Skill Publishers."""

    @abstractmethod
    async def save_draft(self, request: DraftRequest) -> DraftResult:
        pass

    @abstractmethod
    async def publish_skill(self, request: PublishRequest) -> PublishResult:
        pass

    @abstractmethod
    async def delete_skill(self, skill_id: str, namespace: str = "default") -> bool:
        pass

    @abstractmethod
    async def should_compact(self) -> bool:
        pass


class S3SkillPublisher(BaseSkillPublisher):
    """
    Backward-compatible publisher facade.
    Actual publish/delete/draft logic is implemented in OssLikeSkillStorageBackend.
    """

    def __init__(self, loader: SplitBrainS3Loader, bucket_name: Optional[str] = None):
        self.loader = loader
        self.s3_client = loader.s3_client
        self.bucket_name = bucket_name or loader.bucket_name
        self.prefix = loader.prefix

        self.store = S3ObjectStore(
            s3_client=self.s3_client,
            bucket_name=self.bucket_name,
            prefix=self.prefix,
        )
        self.backend = OssLikeSkillStorageBackend(self.store)

    async def save_draft(self, request: DraftRequest) -> DraftResult:
        return await self.backend.save_draft(request)

    async def publish_skill(self, request: PublishRequest) -> PublishResult:
        result = await self.backend.publish_skill(request)
        if result.success and self.loader:
            # Keep old behavior: drop cache for this skill to avoid stale reads.
            try:
                self.loader.delete_cache(request.id, namespace=request.namespace)
            except Exception:
                pass
        return result

    async def delete_skill(self, skill_id: str, namespace: str = "default") -> bool:
        ok = await self.backend.delete_skill(skill_id, namespace)
        if ok and self.loader:
            try:
                ns = (namespace or "default").strip() or "default"
                self.loader.index.pop((ns, skill_id), None)
                self.loader.delete_cache(skill_id, namespace=ns)
            except Exception:
                pass
        return ok

    async def should_compact(self) -> bool:
        try:
            keys = await self.store.list_objects("system/journal")
            count = sum(1 for key in keys if key.endswith(".json") and "/archive/" not in key)
            return count > 5
        except Exception as e:
            logger.warning(f"Failed to check compaction status: {e}")
            return False
