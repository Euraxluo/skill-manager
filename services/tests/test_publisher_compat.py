import asyncio

from loaders.models import PublishRequest, PublishResult
from services.publisher import S3SkillPublisher


class _FakeBackend:
    async def publish_skill(self, request: PublishRequest) -> PublishResult:
        return PublishResult(success=True, skill_id=request.id, version=request.version, message="ok")

    async def delete_skill(self, skill_id: str, namespace: str = "default") -> bool:
        return True


class _FakeLoader:
    def __init__(self):
        self.index = {
            ("default", "shared"): {"id": "shared", "namespace": "default"},
            ("team-a", "shared"): {"id": "shared", "namespace": "team-a"},
        }
        self.delete_cache_calls: list[tuple[str, str]] = []

    def delete_cache(self, skill_id: str, namespace: str | None = None):
        self.delete_cache_calls.append((skill_id, namespace or "default"))


def _build_publisher() -> tuple[S3SkillPublisher, _FakeLoader]:
    loader = _FakeLoader()
    publisher = S3SkillPublisher.__new__(S3SkillPublisher)
    publisher.loader = loader
    publisher.backend = _FakeBackend()
    return publisher, loader


def test_s3_publisher_publish_invalidates_namespace_cache_only():
    publisher, loader = _build_publisher()
    req = PublishRequest(
        id="shared",
        namespace="team-a",
        version="v1.0.0",
        message="publish",
    )

    result = asyncio.run(publisher.publish_skill(req))
    assert result.success is True
    assert loader.delete_cache_calls == [("shared", "team-a")]


def test_s3_publisher_delete_removes_tuple_index_for_target_namespace_only():
    publisher, loader = _build_publisher()

    ok = asyncio.run(publisher.delete_skill("shared", namespace="team-a"))
    assert ok is True
    assert ("team-a", "shared") not in loader.index
    assert ("default", "shared") in loader.index
    assert loader.delete_cache_calls == [("shared", "team-a")]
