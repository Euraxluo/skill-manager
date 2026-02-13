import tempfile
import asyncio
from pathlib import Path

import pytest

from loaders.config import LoaderConfig
from loaders.registry import LoaderRegistry
from loaders.models import SkillDefinition


class DummyLoader:
    async def sync_to_local(self, target_dir: Path) -> int:
        return 0

    def list_skills(self):
        return []

    async def load_skill(self, skill_id: str, namespace: str = "default"):
        return None

    async def get_version_history(self, skill_id: str, namespace: str = "default"):
        return []


@pytest.fixture(autouse=True)
def _clear_registry():
    LoaderRegistry._loaders.clear()
    yield
    LoaderRegistry._loaders.clear()


def test_registry_rejects_duplicate_namespace():
    LoaderRegistry.register("loader_a", DummyLoader(), "default")
    with pytest.raises(ValueError, match="Only one loader is allowed per namespace"):
        LoaderRegistry.register("loader_b", DummyLoader(), "default")


def test_registry_rejects_rebinding_loader_name():
    LoaderRegistry.register("loader_a", DummyLoader(), "default")
    with pytest.raises(ValueError, match="cannot rebind"):
        LoaderRegistry.register("loader_a", DummyLoader(), "local")


def test_registry_normalizes_namespace_on_register():
    LoaderRegistry.register("loader_a", DummyLoader(), "  team-a  ")
    assert LoaderRegistry.list_namespaces() == ["team-a"]
    _, ns = LoaderRegistry.get_loader("loader_a")
    assert ns == "team-a"


def test_registry_rejects_blank_namespace():
    with pytest.raises(ValueError, match="namespace is required"):
        LoaderRegistry.register("loader_a", DummyLoader(), "   ")


def test_registry_rejects_multi_segment_namespace():
    with pytest.raises(ValueError, match="single path segment"):
        LoaderRegistry.register("loader_a", DummyLoader(), "team/a")


def test_registry_get_skill_works_with_normalized_namespace():
    class TeamLoader(DummyLoader):
        async def load_skill(self, skill_id: str, namespace: str = "default"):
            if skill_id == "s1" and namespace == "team-a":
                return SkillDefinition(
                    id="s1",
                    namespace=namespace,
                    name="S1",
                    description="desc",
                    instruction="inst",
                )
            return None

    LoaderRegistry.register("loader_a", TeamLoader(), "  team-a  ")
    skill = asyncio.run(LoaderRegistry.get_skill("s1", "team-a"))
    assert skill is not None
    assert skill.id == "s1"


def test_registry_groups_skills_by_skill_namespace_not_loader_namespace():
    from datetime import datetime, timezone
    from loaders.models import SkillSummary

    class MixedNamespaceLoader(DummyLoader):
        def list_skills(self):
            now = datetime.now(timezone.utc)
            return [
                SkillSummary(
                    id="skill-default",
                    name="Default Skill",
                    namespace="default",
                    description="d",
                    when_to_use="u",
                    latest_version="v1",
                    s3_key="k1",
                    updated_at=now,
                ),
                SkillSummary(
                    id="skill-team",
                    name="Team Skill",
                    namespace="team-a",
                    description="d",
                    when_to_use="u",
                    latest_version="v1",
                    s3_key="k2",
                    updated_at=now,
                ),
            ]

    LoaderRegistry.register("loader_mixed", MixedNamespaceLoader(), "default")
    grouped = LoaderRegistry.get_skills_by_namespace()

    assert "default" in grouped
    assert "team-a" in grouped
    assert any(s.id == "skill-default" for s in grouped["default"])
    assert any(s.id == "skill-team" for s in grouped["team-a"])


def test_loader_config_replace_env_vars_recursive(monkeypatch):
    monkeypatch.setenv("TOKEN", "abc123")
    monkeypatch.setenv("ENDPOINT", "http://127.0.0.1:9000")
    source = {
        "plain": "${TOKEN}",
        "nested": {
            "endpoint_url": "${ENDPOINT}",
        },
        "list": ["x", "${TOKEN}", {"inner": "${ENDPOINT}"}],
    }

    replaced = LoaderConfig._replace_env_vars(source)
    assert replaced["plain"] == "abc123"
    assert replaced["nested"]["endpoint_url"] == "http://127.0.0.1:9000"
    assert replaced["list"][1] == "abc123"
    assert replaced["list"][2]["inner"] == "http://127.0.0.1:9000"


@pytest.mark.asyncio
async def test_loader_config_empty_yaml_has_clear_error():
    with tempfile.TemporaryDirectory() as tmpdir:
        cfg = Path(tmpdir) / "loaders.yaml"
        cfg.write_text("", encoding="utf-8")

        with pytest.raises(ValueError, match="file is empty"):
            await LoaderConfig.load_from_file(str(cfg))


@pytest.mark.asyncio
async def test_loader_config_invalid_loaders_type_has_clear_error():
    with tempfile.TemporaryDirectory() as tmpdir:
        cfg = Path(tmpdir) / "loaders.yaml"
        cfg.write_text(
            """
skills_directory: .skills
loaders: {}
""".strip(),
            encoding="utf-8",
        )

        with pytest.raises(ValueError, match="'loaders' must be a list"):
            await LoaderConfig.load_from_file(str(cfg))


@pytest.mark.asyncio
async def test_loader_config_invalid_loader_item_type_has_clear_error():
    with tempfile.TemporaryDirectory() as tmpdir:
        cfg = Path(tmpdir) / "loaders.yaml"
        cfg.write_text(
            """
skills_directory: .skills
loaders:
  - "not-a-mapping"
""".strip(),
            encoding="utf-8",
        )

        with pytest.raises(ValueError, match=r"loaders\[0\] must be a mapping/object"):
            await LoaderConfig.load_from_file(str(cfg))


@pytest.mark.asyncio
async def test_loader_config_missing_required_loader_keys_has_clear_error():
    with tempfile.TemporaryDirectory() as tmpdir:
        cfg = Path(tmpdir) / "loaders.yaml"
        cfg.write_text(
            """
skills_directory: .skills
loaders:
  - name: test
    type: filesystem
""".strip(),
            encoding="utf-8",
        )

        with pytest.raises(ValueError, match=r"missing required keys: namespace"):
            await LoaderConfig.load_from_file(str(cfg))


@pytest.mark.asyncio
async def test_loader_config_unknown_loader_type_has_clear_error():
    with tempfile.TemporaryDirectory() as tmpdir:
        cfg = Path(tmpdir) / "loaders.yaml"
        cfg.write_text(
            """
skills_directory: .skills
loaders:
  - name: bad-loader
    type: unknown
    namespace: default
""".strip(),
            encoding="utf-8",
        )

        with pytest.raises(ValueError, match=r"unknown loader type 'unknown'"):
            await LoaderConfig.load_from_file(str(cfg))


@pytest.mark.asyncio
async def test_create_s3_loader_forwards_connection_config(monkeypatch):
    import loaders.s3.s3_loader as s3_loader_module

    captured = {}

    class FakeS3Loader:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        async def initialize(self):
            captured["initialized"] = True

    monkeypatch.setattr(s3_loader_module, "SplitBrainS3Loader", FakeS3Loader)

    loader = await LoaderConfig._create_s3_loader(
        {
            "bucket": "skills",
            "prefix": "data/",
            "cache_dir": "/tmp/cache",
            "cache_ttl_hours": 12,
            "max_concurrent_downloads": 7,
            "endpoint_url": "http://127.0.0.1:9000",
            "aws_access_key_id": "minioadmin",
            "aws_secret_access_key": "minioadmin",
            "region_name": "us-east-1",
        }
    )

    assert isinstance(loader, FakeS3Loader)
    assert captured["bucket_name"] == "skills"
    assert captured["prefix"] == "data/"
    assert captured["cache_dir"] == "/tmp/cache"
    assert captured["cache_ttl_hours"] == 12
    assert captured["max_concurrent_downloads"] == 7
    assert captured["endpoint_url"] == "http://127.0.0.1:9000"
    assert captured["aws_access_key_id"] == "minioadmin"
    assert captured["aws_secret_access_key"] == "minioadmin"
    assert captured["region_name"] == "us-east-1"
    assert captured["initialized"] is True
