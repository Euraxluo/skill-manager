from __future__ import annotations

from pathlib import Path
from typing import Mapping, Optional, Protocol, Union

from loaders.models import SkillDefinition

try:
    from botocore.client import BaseClient as BotocoreBaseClient
except Exception:  # pragma: no cover - optional dependency path
    class BotocoreBaseClient(Protocol):
        pass


class SkillLoaderLike(Protocol):
    async def load_skill(self, skill_id: str, namespace: str = "default") -> Optional[SkillDefinition]:
        ...


class S3StoreProviderLike(Protocol):
    s3_client: BotocoreBaseClient
    bucket_name: str
    prefix: str


class RegistryLoaderEntry(Protocol):
    s3_client: BotocoreBaseClient
    bucket_name: str
    prefix: str
    source_dir: Union[str, Path]


class LoaderRegistryLike(Protocol):
    _loaders: Mapping[str, tuple[RegistryLoaderEntry, str]]
