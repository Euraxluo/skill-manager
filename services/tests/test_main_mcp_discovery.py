import asyncio
import tempfile
from pathlib import Path

import pytest

import main
import services.skill as skill_module
from loaders.models import DraftRequest, PublishRequest
from loaders.registry import LoaderRegistry
from services.skill import SkillService
from services.storage_backend import LocalSkillStorageBackend, NamespaceBackendRouter


@pytest.mark.asyncio
async def test_mcp_list_namespaces_includes_backend_only_namespace(monkeypatch: pytest.MonkeyPatch):
    tmp_root = Path(tempfile.mkdtemp())
    mcp_root = tmp_root / "mcp"
    service = SkillService(mcp_skills_root=mcp_root)
    backend = LocalSkillStorageBackend(root_dir=tmp_root / "store")
    service._backends = NamespaceBackendRouter(default_backend=backend, namespace_backends={"team-x": backend})

    monkeypatch.setattr(skill_module, "_service_instance", service, raising=False)
    monkeypatch.setattr(main, "SKILLS_DIR", mcp_root, raising=False)
    monkeypatch.setattr(LoaderRegistry, "_loaders", {}, raising=False)

    await service.save_draft(
        DraftRequest(
            id="backend-only",
            namespace="team-x",
            content=(
                "---\n"
                "name: Backend Only\n"
                "description: backend skill\n"
                "when-to-use: backend-only\n"
                "---\n"
                "body\n"
            ),
        )
    )
    pub = await service.publish_skill(
        PublishRequest(
            id="backend-only",
            namespace="team-x",
            version="v1.0.0",
            message="init",
        )
    )
    assert pub.success is True

    namespaces = await main.list_namespaces()
    assert namespaces["ok"] is True
    assert "team-x" in namespaces["data"]


@pytest.mark.asyncio
async def test_mcp_list_skills_in_namespace_reads_backend_only_skill(monkeypatch: pytest.MonkeyPatch):
    tmp_root = Path(tempfile.mkdtemp())
    mcp_root = tmp_root / "mcp"
    service = SkillService(mcp_skills_root=mcp_root)
    backend = LocalSkillStorageBackend(root_dir=tmp_root / "store")
    service._backends = NamespaceBackendRouter(default_backend=backend, namespace_backends={"team-x": backend})

    monkeypatch.setattr(skill_module, "_service_instance", service, raising=False)
    monkeypatch.setattr(main, "SKILLS_DIR", mcp_root, raising=False)
    monkeypatch.setattr(LoaderRegistry, "_loaders", {}, raising=False)

    await service.save_draft(
        DraftRequest(
            id="s1",
            namespace="team-x",
            content=(
                "---\n"
                "name: Team Skill\n"
                "description: team backend\n"
                "when-to-use: team use\n"
                "---\n"
                "body\n"
            ),
        )
    )
    pub = await service.publish_skill(
        PublishRequest(
            id="s1",
            namespace="team-x",
            version="v1.0.0",
            message="init",
        )
    )
    assert pub.success is True

    skills = await main.list_skills_in_namespace("team-x", limit=20)
    assert skills["ok"] is True
    assert any(item["id"] == "s1" for item in skills["data"])


@pytest.mark.asyncio
async def test_mcp_list_skills_in_namespace_limit_zero_returns_empty(monkeypatch: pytest.MonkeyPatch):
    tmp_root = Path(tempfile.mkdtemp())
    mcp_root = tmp_root / "mcp"
    service = SkillService(mcp_skills_root=mcp_root)
    backend = LocalSkillStorageBackend(root_dir=tmp_root / "store")
    service._backends = NamespaceBackendRouter(default_backend=backend, namespace_backends={"team-x": backend})

    monkeypatch.setattr(skill_module, "_service_instance", service, raising=False)
    monkeypatch.setattr(main, "SKILLS_DIR", mcp_root, raising=False)
    monkeypatch.setattr(LoaderRegistry, "_loaders", {}, raising=False)

    skills = await main.list_skills_in_namespace("team-x", limit=0)
    assert skills == {"ok": True, "data": [], "error": None}


@pytest.mark.asyncio
async def test_mcp_tools_return_explicit_namespace_error(monkeypatch: pytest.MonkeyPatch):
    tmp_root = Path(tempfile.mkdtemp())
    mcp_root = tmp_root / "mcp"
    service = SkillService(mcp_skills_root=mcp_root)
    backend = LocalSkillStorageBackend(root_dir=tmp_root / "store")
    service._backends = NamespaceBackendRouter(default_backend=backend, namespace_backends={})

    monkeypatch.setattr(skill_module, "_service_instance", service, raising=False)
    monkeypatch.setattr(main, "SKILLS_DIR", mcp_root, raising=False)
    monkeypatch.setattr(LoaderRegistry, "_loaders", {}, raising=False)

    search_res = await main.search_skills("x", "   ", 5)
    assert search_res["ok"] is False
    assert search_res["error"]["code"] == "invalid_namespace"
    assert search_res["error"]["message"] == "namespace is required"

    list_res = await main.list_skills_in_namespace("   ", limit=10)
    assert list_res["ok"] is False
    assert list_res["error"]["code"] == "invalid_namespace"
    assert list_res["error"]["message"] == "namespace is required"

    get_res = await main.get_skill("s1", "   ")
    assert get_res["ok"] is False
    assert get_res["error"]["code"] == "invalid_namespace"
    assert get_res["error"]["message"] == "namespace is required"


@pytest.mark.asyncio
async def test_mcp_search_masks_internal_error(monkeypatch: pytest.MonkeyPatch):
    class BrokenService:
        async def search_skills(self, query: str, limit: int, namespace: str):
            raise RuntimeError("internal/path/secret")

    monkeypatch.setattr(skill_module, "_service_instance", BrokenService(), raising=False)

    res = await main.search_skills("x", "default", 5)
    assert res == {
        "ok": False,
        "data": None,
        "error": {"code": "internal_error", "message": "search failed"},
    }


@pytest.mark.asyncio
async def test_mcp_get_skill_rejects_bare_directory_without_skill_md(monkeypatch: pytest.MonkeyPatch):
    tmp_root = Path(tempfile.mkdtemp())
    mcp_root = tmp_root / "mcp"
    service = SkillService(mcp_skills_root=mcp_root)
    backend = LocalSkillStorageBackend(root_dir=tmp_root / "store")
    service._backends = NamespaceBackendRouter(default_backend=backend, namespace_backends={})

    # Create a bare directory that is not a valid skill mirror (no SKILL.md).
    (mcp_root / "default" / "weird").mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(skill_module, "_service_instance", service, raising=False)
    monkeypatch.setattr(main, "SKILLS_DIR", mcp_root, raising=False)
    monkeypatch.setattr(LoaderRegistry, "_loaders", {}, raising=False)

    res = await main.get_skill("weird", "default")
    assert res["ok"] is False
    assert res["error"]["code"] == "not_found"


@pytest.mark.asyncio
async def test_mcp_list_skills_returns_internal_error_on_service_failure(monkeypatch: pytest.MonkeyPatch):
    class BrokenService:
        async def list_skills(self, namespace: str, limit: int = 20):
            raise RuntimeError("boom")

    monkeypatch.setattr(skill_module, "_service_instance", BrokenService(), raising=False)
    res = await main.list_skills_in_namespace("default", limit=10)
    assert res == {
        "ok": False,
        "data": None,
        "error": {"code": "internal_error", "message": "list skills failed"},
    }


@pytest.mark.asyncio
async def test_mcp_get_skill_returns_internal_error_on_service_failure(monkeypatch: pytest.MonkeyPatch):
    class BrokenService:
        async def get_skill(self, skill_id: str, namespace: str):
            raise RuntimeError("boom")

    monkeypatch.setattr(skill_module, "_service_instance", BrokenService(), raising=False)
    res = await main.get_skill("s1", "default")
    assert res == {
        "ok": False,
        "data": None,
        "error": {"code": "internal_error", "message": "get skill failed"},
    }


@pytest.mark.asyncio
async def test_mcp_get_skill_returns_internal_error_when_resource_scan_fails(monkeypatch: pytest.MonkeyPatch):
    tmp_root = Path(tempfile.mkdtemp())
    mcp_root = tmp_root / "mcp"
    skill_dir = mcp_root / "default" / "s1"
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: S1\ndescription: test\nwhen-to-use: test\n---\nbody\n",
        encoding="utf-8",
    )

    class EmptyService:
        async def get_skill(self, skill_id: str, namespace: str):
            return None

    monkeypatch.setattr(skill_module, "_service_instance", EmptyService(), raising=False)
    monkeypatch.setattr(main, "SKILLS_DIR", mcp_root, raising=False)

    original_rglob = Path.rglob

    def broken_rglob(self: Path, pattern: str):
        if self == skill_dir:
            raise PermissionError("denied")
        return original_rglob(self, pattern)

    monkeypatch.setattr(Path, "rglob", broken_rglob, raising=True)

    res = await main.get_skill("s1", "default")
    assert res == {
        "ok": False,
        "data": None,
        "error": {"code": "internal_error", "message": "get skill failed"},
    }


@pytest.mark.asyncio
async def test_mcp_list_skills_fallback_returns_internal_error_when_iterdir_fails(monkeypatch: pytest.MonkeyPatch):
    tmp_root = Path(tempfile.mkdtemp())
    mcp_root = tmp_root / "mcp"
    ns_dir = mcp_root / "default"
    ns_dir.mkdir(parents=True, exist_ok=True)

    class EmptyService:
        async def list_skills(self, namespace: str, limit: int = 20):
            return []

    monkeypatch.setattr(skill_module, "_service_instance", EmptyService(), raising=False)
    monkeypatch.setattr(main, "SKILLS_DIR", mcp_root, raising=False)

    original_iterdir = Path.iterdir

    def broken_iterdir(self: Path):
        if self == ns_dir:
            raise PermissionError("denied")
        return original_iterdir(self)

    monkeypatch.setattr(Path, "iterdir", broken_iterdir, raising=True)

    res = await main.list_skills_in_namespace("default", limit=20)
    assert res == {
        "ok": False,
        "data": None,
        "error": {"code": "internal_error", "message": "list skills failed"},
    }


@pytest.mark.asyncio
async def test_mcp_get_skill_rejects_path_traversal_skill_id(monkeypatch: pytest.MonkeyPatch):
    tmp_root = Path(tempfile.mkdtemp())
    mcp_root = tmp_root / "mcp"
    (mcp_root / "default").mkdir(parents=True, exist_ok=True)

    class EmptyService:
        async def get_skill(self, skill_id: str, namespace: str):
            return None

    monkeypatch.setattr(skill_module, "_service_instance", EmptyService(), raising=False)
    monkeypatch.setattr(main, "SKILLS_DIR", mcp_root, raising=False)

    res = await main.get_skill("../outside", "default")
    assert res == {
        "ok": False,
        "data": None,
        "error": {"code": "invalid_skill_id", "message": "skill_id must be a single path segment"},
    }


@pytest.mark.asyncio
async def test_mcp_list_skills_rejects_path_traversal_namespace(monkeypatch: pytest.MonkeyPatch):
    class EmptyService:
        async def list_skills(self, namespace: str, limit: int = 20):
            return []

    monkeypatch.setattr(skill_module, "_service_instance", EmptyService(), raising=False)

    res = await main.list_skills_in_namespace("../outside", limit=20)
    assert res == {
        "ok": False,
        "data": None,
        "error": {"code": "invalid_namespace", "message": "namespace must be a single path segment"},
    }
