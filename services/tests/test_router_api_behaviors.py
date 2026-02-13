import httpx
from fastapi import HTTPException

from loaders.models import SkillSummary
from services.manager import SkillManager


async def test_save_draft_invalid_file_path_returns_400(api_test_app):
    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        response = await client.post(
            "/v1/skills/",
            json={
                "id": "invalid-path-skill",
                "namespace": "test",
                "content": "---\nname: Invalid Path\n---\nBody",
                "files": [{"path": "../secret.txt", "content": "x"}],
            },
        )

    assert response.status_code == 400
    assert "Invalid file path" in response.json()["detail"]


async def test_save_draft_path_only_file_item_returns_400(api_test_app):
    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        response = await client.post(
            "/v1/skills/",
            json={
                "id": "path-only-skill",
                "namespace": "test",
                "content": "---\nname: Path Only\n---\nBody",
                "files": [{"path": "resources/a.txt"}],
            },
        )

    assert response.status_code == 400
    assert "must include one of" in response.json()["detail"]


async def test_list_skills_rejects_invalid_pagination(api_test_app):
    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        bad_skip = await client.get("/v1/skills/", params={"namespace": "default", "skip": -1})
        bad_limit = await client.get("/v1/skills/", params={"namespace": "default", "limit": 0})

    assert bad_skip.status_code == 422
    assert bad_limit.status_code == 422


async def test_namespace_required_for_skill_endpoints(api_test_app):
    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        r_get = await client.get("/v1/skills/missing-skill")
        r_delete = await client.delete("/v1/skills/missing-skill")
        r_versions = await client.get("/v1/skills/missing-skill/versions")
        r_version = await client.get("/v1/skills/missing-skill/versions/v1.0.0")
        r_switch = await client.post("/v1/skills/missing-skill/versions/v1.0.0/switch")
        r_file = await client.get(
            "/v1/skills/missing-skill/files/content",
            params={"path": "SKILL.md"},
        )

    assert r_get.status_code == 422
    assert r_delete.status_code == 422
    assert r_versions.status_code == 422
    assert r_version.status_code == 422
    assert r_switch.status_code == 422
    assert r_file.status_code == 422


async def test_delete_skill_is_idempotent_for_missing_skill(api_test_app):
    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        first = await client.delete("/v1/skills/not-exists", params={"namespace": "test"})
        second = await client.delete("/v1/skills/not-exists", params={"namespace": "test"})

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["id"] == "not-exists"
    assert second.json()["id"] == "not-exists"


async def test_namespace_required_for_write_endpoints(api_test_app):
    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        r_draft = await client.post(
            "/v1/skills/",
            json={
                "id": "no-ns-draft",
                "content": "---\nname: No Namespace\n---\nBody",
            },
        )
        r_publish = await client.post(
            "/v1/skills/publish",
            json={
                "id": "no-ns-publish",
                "version": "v1.0.0",
                "message": "init",
            },
        )

    assert r_draft.status_code == 422
    assert r_publish.status_code == 422


async def test_namespace_must_not_be_whitespace_in_query(api_test_app):
    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        r_list = await client.get("/v1/skills/", params={"namespace": "   "})
        r_get = await client.get("/v1/skills/missing-skill", params={"namespace": "   "})
        r_versions = await client.get("/v1/skills/missing-skill/versions", params={"namespace": "   "})

    assert r_list.status_code == 422
    assert r_get.status_code == 422
    assert r_versions.status_code == 422


async def test_namespace_must_be_single_path_segment_in_query(api_test_app):
    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        r_list = await client.get("/v1/skills/", params={"namespace": "team/a"})
        r_get = await client.get("/v1/skills/missing-skill", params={"namespace": "team/a"})
        r_versions = await client.get("/v1/skills/missing-skill/versions", params={"namespace": "team/a"})

    assert r_list.status_code == 422
    assert r_get.status_code == 422
    assert r_versions.status_code == 422


async def test_namespace_must_not_be_whitespace_in_write_payload(api_test_app):
    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        r_draft = await client.post(
            "/v1/skills/",
            json={
                "id": "white-ns-draft",
                "namespace": "   ",
                "content": "---\nname: bad\n---\nbody",
            },
        )
        r_publish = await client.post(
            "/v1/skills/publish",
            json={
                "id": "white-ns-publish",
                "namespace": "   ",
                "version": "v1.0.0",
                "message": "init",
            },
        )

    assert r_draft.status_code == 422
    assert r_publish.status_code == 422


async def test_namespace_must_be_single_path_segment_in_write_payload(api_test_app):
    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        r_draft = await client.post(
            "/v1/skills/",
            json={
                "id": "slash-ns-draft",
                "namespace": "team/a",
                "content": "---\nname: bad\n---\nbody",
            },
        )
        r_publish = await client.post(
            "/v1/skills/publish",
            json={
                "id": "slash-ns-publish",
                "namespace": "team/a",
                "version": "v1.0.0",
                "message": "init",
            },
        )

    assert r_draft.status_code == 422
    assert r_publish.status_code == 422


async def test_unregistered_namespace_returns_422(api_test_app):
    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        r_list = await client.get("/v1/skills/", params={"namespace": "team-x"})
        r_draft = await client.post(
            "/v1/skills/",
            json={
                "id": "unknown-ns-draft",
                "namespace": "team-x",
                "content": "---\nname: unknown\n---\nbody",
            },
        )

    assert r_list.status_code == 422
    assert r_draft.status_code == 422
    assert "not registered" in r_list.json()["detail"]
    assert "not registered" in r_draft.json()["detail"]


async def test_list_skills_requests_unbounded_service_fetch(api_test_app, monkeypatch):
    captured = {"limit": "unset", "namespace": "unset"}

    class FakeService:
        async def list_skills(self, namespace, limit=None):
            captured["limit"] = limit
            captured["namespace"] = namespace
            return [
                SkillSummary(
                    id="s1",
                    name="S1",
                    namespace=namespace,
                    description="d",
                    when_to_use="w",
                    tags=[],
                    latest_version="v1.0.0",
                    s3_key="skills/default/s1/latest/SKILL.md",
                    updated_at="2026-02-11T00:00:00Z",
                )
            ]

    monkeypatch.setattr("services.router.get_skill_service", lambda: FakeService())

    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        response = await client.get("/v1/skills/", params={"namespace": "default"})

    assert response.status_code == 200
    assert captured["limit"] is None
    assert captured["namespace"] == "default"


async def test_compaction_endpoint_uses_current_compactor(api_test_app, monkeypatch):
    class DummyLoader:
        s3_client = object()
        bucket_name = "bucket"
        prefix = "root/"

    class DummyCompactor:
        def __init__(self, loader):
            assert loader.bucket_name == "bucket"

        async def compact(self):
            return 7

    SkillManager.set_loader(DummyLoader())
    monkeypatch.setattr("services.compactor.JournalCompactor", DummyCompactor)

    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        response = await client.post("/v1/skills/admin/compact")

    SkillManager.set_loader(None)

    assert response.status_code == 200
    payload = response.json()
    assert payload["processed_count"] == 7
    assert payload["message"] == "Compaction successful"


async def test_publish_preserves_service_http_exception_status(api_test_app, monkeypatch):
    class FakeService:
        async def publish_skill(self, request):
            raise HTTPException(status_code=404, detail="missing-skill")

    monkeypatch.setattr("services.router.get_skill_service", lambda: FakeService())

    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        response = await client.post(
            "/v1/skills/publish",
            json={
                "id": "x",
                "namespace": "default",
                "version": "v1.0.0",
                "message": "m",
            },
        )

    assert response.status_code == 404
    assert response.json()["detail"] == "missing-skill"


async def test_validate_skill_id_rejects_trailing_whitespace_without_availability_lookup(
    api_test_app,
    monkeypatch,
):
    called = {"lookup": False}

    class FakeService:
        async def get_skill(self, skill_id, namespace):
            called["lookup"] = True
            return None

    monkeypatch.setattr("services.router.get_skill_service", lambda: FakeService())

    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        response = await client.get(
            "/v1/skills/validate-id",
            params={"skill_id": "demo ", "namespace": "default"},
        )

    assert response.status_code == 422
    payload = response.json()
    assert "空格" in payload["detail"]
    assert called["lookup"] is False


async def test_validate_skill_id_checks_availability_with_normalized_value(api_test_app, monkeypatch):
    captured = {"skill_id": None, "namespace": None}

    class FakeService:
        async def get_skill(self, skill_id, namespace):
            captured["skill_id"] = skill_id
            captured["namespace"] = namespace
            return None

    monkeypatch.setattr("services.router.get_skill_service", lambda: FakeService())

    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        response = await client.get(
            "/v1/skills/validate-id",
            params={"skill_id": "demo", "namespace": "default"},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["valid"] is True
    assert payload["available"] is True
    assert captured["skill_id"] == "demo"
    assert captured["namespace"] == "default"
