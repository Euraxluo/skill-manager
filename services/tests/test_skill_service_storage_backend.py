import asyncio
import json
import shutil
from pathlib import Path
from typing import Any, List, Optional

import pytest

from loaders.models import DraftRequest, PublishRequest, PublishResult, DraftResult, VersionRecord, SkillSummary
from loaders.registry import LoaderRegistry
from services.manager import SkillManager
from services.skill import SkillService
from services.storage_backend import (
    LocalSkillStorageBackend,
    NamespaceBackendRouter,
    OssLikeSkillStorageBackend,
    S3SkillStorageBackend,
    SkillStorageBackend,
)


class DummyDefaultBackend(SkillStorageBackend):
    def __init__(self):
        self.calls: List[str] = []

    async def get_skill(self, skill_id: str, namespace: str):
        self.calls.append(f"get_skill:{namespace}:{skill_id}")
        return None

    async def get_skill_version(self, skill_id: str, version: str, namespace: str):
        self.calls.append(f"get_skill_version:{namespace}:{skill_id}:{version}")
        return None

    async def list_skills(self, namespace: str) -> List[Any]:
        self.calls.append(f"list_skills:{namespace}")
        return []

    async def save_draft(self, request: DraftRequest) -> DraftResult:
        self.calls.append(f"save_draft:{request.namespace}:{request.id}")
        return DraftResult(skill_id=request.id, draft_path="dummy", message="ok")

    async def publish_skill(self, request: PublishRequest) -> PublishResult:
        self.calls.append(f"publish_skill:{request.namespace}:{request.id}")
        return PublishResult(success=True, skill_id=request.id, version=request.version, message="ok")

    async def switch_skill_version(self, skill_id: str, version: str, namespace: str) -> PublishResult:
        self.calls.append(f"switch_skill_version:{namespace}:{skill_id}:{version}")
        return PublishResult(success=True, skill_id=skill_id, version=version, message="ok")

    async def delete_skill(self, skill_id: str, namespace: str) -> bool:
        self.calls.append(f"delete_skill:{namespace}:{skill_id}")
        return True

    async def get_history(self, skill_id: str, namespace: str) -> List[VersionRecord]:
        self.calls.append(f"get_history:{namespace}:{skill_id}")
        return []

    async def export_latest_to_directory(self, skill_id: str, namespace: str, target_dir: Path) -> bool:
        self.calls.append(f"export_latest_to_directory:{namespace}:{skill_id}:{target_dir}")
        return False

    async def read_skill_file(self, skill_id: str, namespace: str, file_path: str, version: Optional[str] = None):
        self.calls.append(f"read_skill_file:{namespace}:{skill_id}:{file_path}:{version}")
        return None


class ReplayAwareBackend(DummyDefaultBackend):
    def __init__(self, replay_count: int):
        super().__init__()
        self.replay_count = replay_count

    async def replay_pending_delete_journals(self, limit: int = 200) -> int:
        self.calls.append(f"replay_pending_delete_journals:{limit}")
        return self.replay_count


def _skill_markdown(name: str, version: str = "v1.0.0") -> str:
    return f"""---
name: {name}
version: {version}
description: test
when_to_use: test
---
hello
"""


def _write_skill_dir(root: Path, skill_id: str, name: str, version: str) -> Path:
    skill_dir = root / skill_id
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(_skill_markdown(name, version), encoding="utf-8")
    return skill_dir


def test_skill_service_uses_local_backend_for_local_namespace(tmp_path: Path):
    service = SkillService()
    default_backend = DummyDefaultBackend()
    local_backend = LocalSkillStorageBackend(root_dir=tmp_path / "local_store")
    service._backends = NamespaceBackendRouter(
        default_backend=default_backend,
        namespace_backends={"local": local_backend},
    )

    draft_req = DraftRequest(
        id="svc-local",
        namespace="local",
        content=_skill_markdown("Svc Local", "v0.1.0"),
    )
    draft_res = asyncio.run(service.save_draft(draft_req))
    assert "Draft saved" in draft_res.message

    publish_res = asyncio.run(
        service.publish_skill(
            PublishRequest(
                id="svc-local",
                namespace="local",
                version="v1.0.0",
                message="publish",
            )
        )
    )
    assert publish_res.success is True

    skill = asyncio.run(service.get_skill("svc-local", "local"))
    assert skill is not None
    assert skill.id == "svc-local"

    history = asyncio.run(service.get_history("svc-local", "local"))
    assert len(history) == 1
    assert history[0].version == "v1.0.0"

    assert default_backend.calls == []


def test_skill_service_uses_default_backend_for_non_local():
    service = SkillService()
    default_backend = DummyDefaultBackend()
    service._backends = NamespaceBackendRouter(
        default_backend=default_backend,
        namespace_backends={},
    )

    _ = asyncio.run(
        service.save_draft(
            DraftRequest(
                id="svc-default",
                namespace="default",
                content=_skill_markdown("Svc Default"),
            )
        )
    )
    _ = asyncio.run(
        service.publish_skill(
            PublishRequest(
                id="svc-default",
                namespace="default",
                version="v1.0.0",
                message="publish",
            )
        )
    )
    _ = asyncio.run(service.delete_skill("svc-default", "default"))

    assert any(item.startswith("save_draft:default:svc-default") for item in default_backend.calls)
    assert any(item.startswith("publish_skill:default:svc-default") for item in default_backend.calls)
    assert any(item.startswith("delete_skill:default:svc-default") for item in default_backend.calls)


def test_skill_service_rejects_unregistered_namespace():
    service = SkillService()
    default_backend = DummyDefaultBackend()
    service._backends = NamespaceBackendRouter(
        default_backend=default_backend,
        namespace_backends={"local": LocalSkillStorageBackend()},
    )

    with pytest.raises(ValueError, match="namespace 'team-x' is not registered"):
        asyncio.run(
            service.save_draft(
                DraftRequest(
                    id="svc-unregistered",
                    namespace="team-x",
                    content=_skill_markdown("Svc Unregistered"),
                )
            )
        )


def test_skill_service_replays_pending_delete_journals_once_per_unique_backend():
    service = SkillService()
    default_backend = ReplayAwareBackend(replay_count=2)
    local_backend = ReplayAwareBackend(replay_count=3)
    service._backends = NamespaceBackendRouter(
        default_backend=default_backend,
        namespace_backends={
            "default": default_backend,  # Same object as default_backend, should not be replayed twice.
            "local": local_backend,
        },
    )

    replayed = asyncio.run(service.replay_pending_delete_journals(limit_per_backend=50))
    assert replayed == 5
    assert default_backend.calls.count("replay_pending_delete_journals:50") == 1
    assert local_backend.calls.count("replay_pending_delete_journals:50") == 1


def test_configure_backends_from_registry_builds_multiple_namespaces():
    class FakeS3Loader:
        s3_client = object()
        bucket_name = "bucket-a"
        prefix = "skills/"

    class FakeFilesystemLoader:
        source_dir = "./library"

    class FakeRegistry:
        _loaders = {
            "s3-default": (FakeS3Loader(), "default"),
            "s3-team": (FakeS3Loader(), "team-a"),
            "fs-local": (FakeFilesystemLoader(), "local"),
        }

    service = SkillService()
    service.configure_backends_from_registry(FakeRegistry)

    assert isinstance(service._backends.backend_for("default"), OssLikeSkillStorageBackend)
    assert isinstance(service._backends.backend_for("team-a"), OssLikeSkillStorageBackend)
    assert isinstance(service._backends.backend_for("local"), LocalSkillStorageBackend)


def test_s3_backend_reuses_delegate_for_same_store_and_rotates_on_store_change():
    class PublisherA:
        s3_client = object()
        bucket_name = "bucket-a"
        prefix = "skills/"

    class PublisherB:
        s3_client = object()
        bucket_name = "bucket-b"
        prefix = "skills/"

    SkillManager.set_loader(None)
    SkillManager.set_publisher(PublisherA())
    backend = S3SkillStorageBackend()
    first = backend._delegate()
    second = backend._delegate()
    assert first is not None
    assert first is second

    SkillManager.set_publisher(PublisherB())
    third = backend._delegate()
    assert third is not None
    assert third is not first

    SkillManager.set_publisher(None)


def test_bootstrap_filesystem_backend_seeds_local_oss_storage(tmp_path: Path):
    source_root = tmp_path / "source"
    _write_skill_dir(source_root, "boot-local", "Bootstrap Local", "v1.2.3")

    class FakeFilesystemLoader:
        source_dir = str(source_root)

    class FakeRegistry:
        _loaders = {"fs-local": (FakeFilesystemLoader(), "local")}

    service = SkillService(mcp_skills_root=tmp_path / "mcp_skills")
    service._backends = NamespaceBackendRouter(
        default_backend=DummyDefaultBackend(),
        namespace_backends={"local": LocalSkillStorageBackend(root_dir=tmp_path / "local_store")},
    )

    seeded = asyncio.run(service.bootstrap_filesystem_backends(FakeRegistry))
    assert seeded.get("local") == 1

    loaded = asyncio.run(service.get_skill("boot-local", "local"))
    assert loaded is not None
    assert loaded.id == "boot-local"


def test_bootstrap_filesystem_backend_copies_binary_assets(tmp_path: Path):
    source_root = tmp_path / "source"
    src_dir = _write_skill_dir(source_root, "boot-binary", "Bootstrap Binary", "v2.0.0")
    binary_bytes = b"PK\x03\x04binary-zip-content"
    (src_dir / "bundle.zip").write_bytes(binary_bytes)

    class FakeFilesystemLoader:
        source_dir = str(source_root)

    class FakeRegistry:
        _loaders = {"fs-local": (FakeFilesystemLoader(), "local")}

    local_store_root = tmp_path / "local_store"
    service = SkillService(mcp_skills_root=tmp_path / "mcp_skills")
    service._backends = NamespaceBackendRouter(
        default_backend=DummyDefaultBackend(),
        namespace_backends={"local": LocalSkillStorageBackend(root_dir=local_store_root)},
    )

    seeded = asyncio.run(service.bootstrap_filesystem_backends(FakeRegistry))
    assert seeded.get("local") == 1

    latest_skill = asyncio.run(service.get_skill("boot-binary", "local"))
    assert latest_skill is not None
    boot_version = latest_skill.version

    latest_zip = local_store_root / "skills/local/boot-binary/latest/bundle.zip"
    version_zip = local_store_root / f"skills/local/boot-binary/versions/{boot_version}/bundle.zip"
    assert latest_zip.read_bytes() == binary_bytes
    assert version_zip.read_bytes() == binary_bytes


def test_bootstrap_includes_dotfiles_and_dotdirs(tmp_path: Path):
    source_root = tmp_path / "source"
    src_dir = _write_skill_dir(source_root, "boot-dotfiles", "Bootstrap Dotfiles", "v1.0.0")
    (src_dir / ".env.example").write_text("HELLO=world", encoding="utf-8")
    (src_dir / ".meta").mkdir(parents=True, exist_ok=True)
    (src_dir / ".meta" / "config.json").write_text('{"k":"v"}', encoding="utf-8")

    class FakeFilesystemLoader:
        source_dir = str(source_root)

    class FakeRegistry:
        _loaders = {"fs-local": (FakeFilesystemLoader(), "local")}

    service = SkillService(mcp_skills_root=tmp_path / "mcp_skills")
    service._backends = NamespaceBackendRouter(
        default_backend=DummyDefaultBackend(),
        namespace_backends={"local": LocalSkillStorageBackend(root_dir=tmp_path / "local_store")},
    )

    seeded = asyncio.run(service.bootstrap_filesystem_backends(FakeRegistry))
    assert seeded.get("local") == 1

    detail = asyncio.run(service.get_skill("boot-dotfiles", "local"))
    assert detail is not None
    paths = {f.path for f in detail.files}
    assert ".env.example" in paths
    assert ".meta/config.json" in paths

    env_content = asyncio.run(
        service.get_skill_file_content("boot-dotfiles", ".env.example", namespace="local")
    )
    meta_content = asyncio.run(
        service.get_skill_file_content("boot-dotfiles", ".meta/config.json", namespace="local")
    )
    assert env_content == "HELLO=world"
    assert meta_content == '{"k":"v"}'


def test_bootstrap_reconciles_binary_for_existing_skill(tmp_path: Path):
    source_root = tmp_path / "source"
    src_dir = _write_skill_dir(source_root, "existing-binary", "Existing Binary", "v3.0.0")
    binary_bytes = b"PK\x03\x04existing-binary"
    (src_dir / "artifact.zip").write_bytes(binary_bytes)

    class FakeFilesystemLoader:
        source_dir = str(source_root)

    class FakeRegistry:
        _loaders = {"fs-local": (FakeFilesystemLoader(), "local")}

    local_store_root = tmp_path / "local_store"
    local_backend = LocalSkillStorageBackend(root_dir=local_store_root)
    service = SkillService(mcp_skills_root=tmp_path / "mcp_skills")
    service._backends = NamespaceBackendRouter(
        default_backend=DummyDefaultBackend(),
        namespace_backends={"local": local_backend},
    )

    # Seed existing skill without binary asset first.
    _ = asyncio.run(
        local_backend.save_draft(
            DraftRequest(
                id="existing-binary",
                namespace="local",
                content=_skill_markdown("Existing Binary", "v3.0.0"),
            )
        )
    )
    seed_result = asyncio.run(
        local_backend.publish_skill(
            PublishRequest(
                id="existing-binary",
                namespace="local",
                version="v3.0.0",
                message="seed-existing",
            )
        )
    )
    assert seed_result.success is True

    seeded = asyncio.run(service.bootstrap_filesystem_backends(FakeRegistry))
    assert seeded.get("local", 0) == 1

    latest_skill = asyncio.run(service.get_skill("existing-binary", "local"))
    assert latest_skill is not None
    boot_version = latest_skill.version

    latest_zip = local_store_root / "skills/local/existing-binary/latest/artifact.zip"
    version_zip = local_store_root / f"skills/local/existing-binary/versions/{boot_version}/artifact.zip"
    assert latest_zip.read_bytes() == binary_bytes
    assert version_zip.read_bytes() == binary_bytes


def test_bootstrap_reseeds_on_every_startup_after_local_reset(tmp_path: Path):
    source_root = tmp_path / "source"
    src_dir = _write_skill_dir(source_root, "unchanged-skill", "Unchanged Skill", "v1.0.0")
    (src_dir / "resources").mkdir(parents=True, exist_ok=True)
    (src_dir / "resources" / "notes.txt").write_text("same-content", encoding="utf-8")

    class FakeFilesystemLoader:
        source_dir = str(source_root)

    class FakeRegistry:
        _loaders = {"fs-local": (FakeFilesystemLoader(), "local")}

    service = SkillService(mcp_skills_root=tmp_path / "mcp_skills")
    service._backends = NamespaceBackendRouter(
        default_backend=DummyDefaultBackend(),
        namespace_backends={"local": LocalSkillStorageBackend(root_dir=tmp_path / "local_store")},
    )

    seeded_first = asyncio.run(service.bootstrap_filesystem_backends(FakeRegistry))
    assert seeded_first.get("local") == 1

    seeded_second = asyncio.run(service.bootstrap_filesystem_backends(FakeRegistry))
    assert seeded_second.get("local") == 1


def test_bootstrap_only_resets_filesystem_namespaces(tmp_path: Path):
    source_root = tmp_path / "source"
    _write_skill_dir(source_root, "local-skill", "Local Skill", "v1.0.0")

    class FakeFilesystemLoader:
        source_dir = str(source_root)

    class FakeRegistry:
        _loaders = {"fs-local": (FakeFilesystemLoader(), "local")}

    mcp_root = tmp_path / "mcp_skills"
    # Simulate pre-synced non-filesystem namespace data (e.g. S3 sync result).
    remote_skill_md = mcp_root / "default" / "remote-skill" / "SKILL.md"
    remote_skill_md.parent.mkdir(parents=True, exist_ok=True)
    remote_skill_md.write_text("remote-content", encoding="utf-8")

    default_backend = LocalSkillStorageBackend(root_dir=tmp_path / "default_store")
    default_sentinel = default_backend.store.root_dir / "sentinel.txt"
    default_sentinel.parent.mkdir(parents=True, exist_ok=True)
    default_sentinel.write_text("keep", encoding="utf-8")

    service = SkillService(mcp_skills_root=mcp_root)
    service._backends = NamespaceBackendRouter(
        default_backend=default_backend,
        namespace_backends={"local": LocalSkillStorageBackend(root_dir=tmp_path / "local_store")},
    )

    seeded = asyncio.run(service.bootstrap_filesystem_backends(FakeRegistry))
    assert seeded.get("local") == 1

    # Non-filesystem namespace mirror must remain untouched.
    assert remote_skill_md.exists()
    assert remote_skill_md.read_text(encoding="utf-8") == "remote-content"
    # Default backend data must not be reset when only local namespace is bootstrapped.
    assert default_sentinel.exists()
    assert default_sentinel.read_text(encoding="utf-8") == "keep"


def test_bootstrap_reset_removes_stale_local_oss_skills(tmp_path: Path):
    source_root = tmp_path / "source"
    _write_skill_dir(source_root, "old-skill", "Old Skill", "v1.0.0")

    class FakeFilesystemLoader:
        source_dir = str(source_root)

    class FakeRegistry:
        _loaders = {"fs-local": (FakeFilesystemLoader(), "local")}

    mcp_root = tmp_path / "mcp_skills"
    service = SkillService(mcp_skills_root=mcp_root)
    service._backends = NamespaceBackendRouter(
        default_backend=DummyDefaultBackend(),
        namespace_backends={"local": LocalSkillStorageBackend(root_dir=tmp_path / "local_store")},
    )

    seeded_first = asyncio.run(service.bootstrap_filesystem_backends(FakeRegistry))
    assert seeded_first.get("local") == 1
    assert asyncio.run(service.get_skill("old-skill", "local")) is not None
    assert (mcp_root / "local" / "old-skill" / "SKILL.md").exists()

    shutil.rmtree(source_root / "old-skill")
    _write_skill_dir(source_root, "new-skill", "New Skill", "v1.0.0")

    seeded_second = asyncio.run(service.bootstrap_filesystem_backends(FakeRegistry))
    assert seeded_second.get("local") == 1
    assert asyncio.run(service.get_skill("old-skill", "local")) is None
    assert asyncio.run(service.get_skill("new-skill", "local")) is not None
    assert not (mcp_root / "local" / "old-skill").exists()
    assert (mcp_root / "local" / "new-skill" / "SKILL.md").exists()


def test_bootstrap_republishes_when_file_content_changed_but_paths_same(tmp_path: Path):
    source_root = tmp_path / "source"
    src_dir = _write_skill_dir(source_root, "content-update-skill", "Content Update Skill", "v1.0.0")
    (src_dir / "resources").mkdir(parents=True, exist_ok=True)
    (src_dir / "resources" / "notes.txt").write_text("new-content", encoding="utf-8")
    (src_dir / "SKILL.md").write_text(
        _skill_markdown("Content Update Skill", "v1.0.0") + "\nSOURCE-NEW",
        encoding="utf-8",
    )

    class FakeFilesystemLoader:
        source_dir = str(source_root)

    class FakeRegistry:
        _loaders = {"fs-local": (FakeFilesystemLoader(), "local")}

    local_backend = LocalSkillStorageBackend(root_dir=tmp_path / "local_store")
    service = SkillService(mcp_skills_root=tmp_path / "mcp_skills")
    service._backends = NamespaceBackendRouter(
        default_backend=DummyDefaultBackend(),
        namespace_backends={"local": local_backend},
    )

    # Seed old content with the same path set.
    _ = asyncio.run(
        local_backend.save_draft(
            DraftRequest(
                id="content-update-skill",
                namespace="local",
                content=_skill_markdown("Content Update Skill", "v1.0.0") + "\nSOURCE-OLD",
                files=[{"path": "resources/notes.txt", "content": "old-content"}],
            )
        )
    )
    seed_result = asyncio.run(
        local_backend.publish_skill(
            PublishRequest(
                id="content-update-skill",
                namespace="local",
                version="v1.0.0",
                message="seed-old",
            )
        )
    )
    assert seed_result.success is True

    seeded = asyncio.run(service.bootstrap_filesystem_backends(FakeRegistry))
    assert seeded.get("local", 0) == 1

    notes_content = asyncio.run(
        service.get_skill_file_content(
            "content-update-skill",
            "resources/notes.txt",
            namespace="local",
        )
    )
    assert notes_content == "new-content"

    detail = asyncio.run(service.get_skill("content-update-skill", "local"))
    assert detail is not None
    skill_md = next(f.content for f in detail.files if f.path == "SKILL.md")
    assert skill_md is not None
    assert "SOURCE-NEW" in skill_md


def test_switch_version_updates_latest_and_mcp_directory(tmp_path: Path):
    service = SkillService(mcp_skills_root=tmp_path / "mcp_skills")
    local_backend = LocalSkillStorageBackend(root_dir=tmp_path / "local_store")
    service._backends = NamespaceBackendRouter(
        default_backend=DummyDefaultBackend(),
        namespace_backends={"local": local_backend},
    )

    v1_md = _skill_markdown("Switch Test", "v1.0.0") + "\nV1"
    v2_md = _skill_markdown("Switch Test", "v2.0.0") + "\nV2"

    publish_v1 = asyncio.run(
        service.save_draft(
            DraftRequest(
                id="switch-skill",
                namespace="local",
                content=v1_md,
            )
        )
    )
    assert "Draft saved" in publish_v1.message
    publish_v1_result = asyncio.run(
        service.publish_skill(
            PublishRequest(
                id="switch-skill",
                namespace="local",
                version="v1.0.0",
                message="v1",
            )
        )
    )
    assert publish_v1_result.success is True

    save_v2 = asyncio.run(
        service.save_draft(
            DraftRequest(
                id="switch-skill",
                namespace="local",
                content=v2_md,
            )
        )
    )
    assert "Draft saved" in save_v2.message
    publish_v2_result = asyncio.run(
        service.publish_skill(
            PublishRequest(
                id="switch-skill",
                namespace="local",
                version="v2.0.0",
                message="v2",
            )
        )
    )
    assert publish_v2_result.success is True

    switched = asyncio.run(service.switch_skill_version("switch-skill", "v1.0.0", "local"))
    assert switched.success is True

    latest = asyncio.run(service.get_skill("switch-skill", "local"))
    assert latest is not None
    assert latest.version == "v1.0.0"

    mcp_skill_md = (tmp_path / "mcp_skills" / "local" / "switch-skill" / "SKILL.md").read_text(encoding="utf-8")
    assert "version: v1.0.0" in mcp_skill_md
    assert "V1" in mcp_skill_md

    switch_journals = sorted((tmp_path / "local_store" / "system" / "journal").glob("*_switch.json"))
    assert switch_journals
    switch_payload = json.loads(switch_journals[-1].read_text(encoding="utf-8"))["payload"]
    assert switch_payload["name"] == "Switch Test"
    assert switch_payload["description"] == "test"
    assert switch_payload["when_to_use"] == "test"


def test_get_skill_returns_skill_md_content_only_and_reads_other_file_on_demand(tmp_path: Path):
    service = SkillService()
    local_backend = LocalSkillStorageBackend(root_dir=tmp_path / "local_store")
    service._backends = NamespaceBackendRouter(
        default_backend=DummyDefaultBackend(),
        namespace_backends={"local": local_backend},
    )

    save_res = asyncio.run(
        service.save_draft(
            DraftRequest(
                id="file-content-skill",
                namespace="local",
                content=_skill_markdown("File Content Skill", "v1.0.0"),
                files=[{"path": "resources/notes.txt", "content": "hello world"}],
            )
        )
    )
    assert "Draft saved" in save_res.message
    pub_res = asyncio.run(
        service.publish_skill(
            PublishRequest(
                id="file-content-skill",
                namespace="local",
                version="v1.0.0",
                message="init",
            )
        )
    )
    assert pub_res.success is True

    detail = asyncio.run(service.get_skill("file-content-skill", "local"))
    assert detail is not None
    by_path = {f.path: f for f in detail.files}
    assert isinstance(by_path["SKILL.md"].content, str)
    assert "File Content Skill" in by_path["SKILL.md"].content
    assert by_path["resources/notes.txt"].content is None

    file_content = asyncio.run(
        service.get_skill_file_content(
            "file-content-skill",
            "resources/notes.txt",
            namespace="local",
        )
    )
    assert file_content == "hello world"


def test_write_operations_refresh_search_indexes(tmp_path: Path, monkeypatch):
    service = SkillService(mcp_skills_root=tmp_path / "mcp_skills")
    local_backend = LocalSkillStorageBackend(root_dir=tmp_path / "local_store")
    service._backends = NamespaceBackendRouter(
        default_backend=DummyDefaultBackend(),
        namespace_backends={"local": local_backend},
    )

    class RefreshingLoader:
        def __init__(self):
            self.initialize_calls = 0

        async def initialize(self):
            self.initialize_calls += 1
            return 0

    refreshing_loader = RefreshingLoader()
    monkeypatch.setattr(
        LoaderRegistry,
        "_loaders",
        {"local-refresh": (refreshing_loader, "local")},
    )

    reset_calls: List[int] = []
    monkeypatch.setattr("services.skill.SkillRouter.reset", lambda: reset_calls.append(1))

    _ = asyncio.run(
        service.save_draft(
            DraftRequest(
                id="refresh-skill",
                namespace="local",
                content=_skill_markdown("Refresh Skill", "v1.0.0"),
            )
        )
    )
    pub_v1 = asyncio.run(
        service.publish_skill(
            PublishRequest(
                id="refresh-skill",
                namespace="local",
                version="v1.0.0",
                message="v1",
            )
        )
    )
    assert pub_v1.success is True

    _ = asyncio.run(
        service.save_draft(
            DraftRequest(
                id="refresh-skill",
                namespace="local",
                content=_skill_markdown("Refresh Skill", "v2.0.0"),
            )
        )
    )
    pub_v2 = asyncio.run(
        service.publish_skill(
            PublishRequest(
                id="refresh-skill",
                namespace="local",
                version="v2.0.0",
                message="v2",
            )
        )
    )
    assert pub_v2.success is True

    switched = asyncio.run(service.switch_skill_version("refresh-skill", "v1.0.0", "local"))
    assert switched.success is True

    deleted = asyncio.run(service.delete_skill("refresh-skill", "local"))
    assert deleted is True

    # publish(v1) + publish(v2) + switch + delete
    assert refreshing_loader.initialize_calls == 4
    assert len(reset_calls) == 4


@pytest.mark.asyncio
async def test_search_skills_includes_backend_only_skill_without_loader_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    service = SkillService(mcp_skills_root=tmp_path / "mcp_skills")
    default_backend = LocalSkillStorageBackend(root_dir=tmp_path / "default_store")
    service._backends = NamespaceBackendRouter(
        default_backend=default_backend,
        namespace_backends={},
    )

    # Simulate loader index unavailable / empty.
    monkeypatch.setattr("services.skill.SkillRouter._ensure_engines", classmethod(lambda cls: (False, False)))
    monkeypatch.setattr(LoaderRegistry, "_loaders", {})

    await service.save_draft(
        DraftRequest(
            id="backend-only",
            namespace="default",
            content=(
                "---\n"
                "name: Backend Only\n"
                "description: only in backend\n"
                "when-to-use: backend only scenario\n"
                "---\n"
                "backend only body\n"
            ),
        )
    )
    pub = await service.publish_skill(
        PublishRequest(
            id="backend-only",
            namespace="default",
            version="v1.0.0",
            message="init",
        )
    )
    assert pub.success is True

    matches = await service.search_skills("backend only scenario", limit=5, namespace="default")
    assert any(m.skill_id == "backend-only" and m.namespace == "default" for m in matches)


@pytest.mark.asyncio
async def test_search_skills_namespace_isolated_for_same_skill_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    service = SkillService(mcp_skills_root=tmp_path / "mcp_skills")
    default_backend = LocalSkillStorageBackend(root_dir=tmp_path / "default_store")
    team_backend = LocalSkillStorageBackend(root_dir=tmp_path / "team_store")
    service._backends = NamespaceBackendRouter(
        default_backend=default_backend,
        namespace_backends={"team-a": team_backend},
    )

    monkeypatch.setattr("services.skill.SkillRouter._ensure_engines", classmethod(lambda cls: (False, False)))
    monkeypatch.setattr(LoaderRegistry, "_loaders", {})

    default_md = (
        "---\n"
        "name: Shared Skill Default\n"
        "description: default variant\n"
        "when-to-use: default payment flow\n"
        "---\n"
        "default body\n"
    )
    team_md = (
        "---\n"
        "name: Shared Skill Team\n"
        "description: team variant\n"
        "when-to-use: team alpha deployment\n"
        "---\n"
        "team body\n"
    )

    await service.save_draft(DraftRequest(id="shared-id", namespace="default", content=default_md))
    await service.publish_skill(
        PublishRequest(id="shared-id", namespace="default", version="v1.0.0", message="init default")
    )

    await service.save_draft(DraftRequest(id="shared-id", namespace="team-a", content=team_md))
    await service.publish_skill(
        PublishRequest(id="shared-id", namespace="team-a", version="v1.0.0", message="init team")
    )

    team_hits = await service.search_skills("team alpha deployment", limit=5, namespace="team-a")
    assert team_hits
    assert team_hits[0].skill_id == "shared-id"
    assert team_hits[0].namespace == "team-a"


@pytest.mark.asyncio
async def test_search_skills_uses_grouped_namespace_keys_from_registry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    service = SkillService(mcp_skills_root=tmp_path / "mcp_skills")
    default_backend = LocalSkillStorageBackend(root_dir=tmp_path / "default_store")
    service._backends = NamespaceBackendRouter(
        default_backend=default_backend,
        namespace_backends={},
    )

    summary = SkillSummary(
        id="grouped-team-skill",
        name="Grouped Team Skill",
        namespace="team-a",
        description="team grouped",
        when_to_use="team grouped flow",
        tags=[],
        latest_version="v1.0.0",
        s3_key="skills/team-a/grouped-team-skill/latest/SKILL.md",
        updated_at="2026-01-01T00:00:00Z",
    )
    searched_namespaces: List[str] = []

    class FakeVectorEngine:
        def search(self, query: str, namespace: str, top_k: int = 5):
            searched_namespaces.append(namespace)
            if namespace == "team-a":
                return [{"skill": summary, "score": 0.91, "namespace": "team-a"}]
            return []

        def list_namespaces(self):
            return []

    monkeypatch.setattr(
        "services.skill.SkillRouter._ensure_engines",
        classmethod(lambda cls: (FakeVectorEngine(), False)),
    )
    monkeypatch.setattr(LoaderRegistry, "list_namespaces", classmethod(lambda cls: ["default"]))
    monkeypatch.setattr(
        LoaderRegistry,
        "get_skills_by_namespace",
        classmethod(lambda cls: {"team-a": [summary]}),
    )

    async def _no_backend_skills(namespace, limit=None):
        return []

    monkeypatch.setattr(service, "list_skills", _no_backend_skills)

    hits = await service.search_skills("team grouped flow", limit=5, namespace="team-a")
    assert "team-a" in searched_namespaces
    assert any(h.skill_id == "grouped-team-skill" and h.namespace == "team-a" for h in hits)
