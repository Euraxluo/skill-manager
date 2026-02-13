import asyncio
import io
from pathlib import Path

import pytest

from loaders.models import SkillDefinition
from loaders.s3.s3_loader import PriorityDownloadQueue, SplitBrainS3Loader


class _DummyPaginator:
    def __init__(self, skill_md: str):
        self._skill_md = skill_md

    def paginate(self, Bucket: str, Prefix: str):
        return [{"Contents": [{"Key": f"{Prefix}SKILL.md", "Size": len(self._skill_md)}]}]


class _DummyS3Client:
    def __init__(self, skill_md: str):
        self._skill_md = skill_md
        self.last_get_key = None

    def get_object(self, Bucket: str, Key: str):
        self.last_get_key = Key
        return {"Body": io.BytesIO(self._skill_md.encode("utf-8"))}

    def list_objects_v2(self, Bucket: str, Prefix: str):
        return {"Contents": [{"Key": f"{Prefix}SKILL.md", "Size": len(self._skill_md)}]}

    def get_paginator(self, name: str):
        assert name == "list_objects_v2"
        return _DummyPaginator(self._skill_md)


@pytest.mark.asyncio
async def test_save_to_cache_supports_cache_version_override(monkeypatch, tmp_path: Path):
    monkeypatch.setattr("loaders.s3.s3_loader.boto3.client", lambda *args, **kwargs: _DummyS3Client(""))

    loader = SplitBrainS3Loader(bucket_name="skills", cache_dir=str(tmp_path))
    skill = SkillDefinition(
        id="demo-skill",
        namespace="default",
        name="Demo Skill",
        description="demo",
        version="v1.0.0",
        instruction="demo instruction",
    )

    loader._save_to_cache(skill, cache_version="v2.0.0")

    assert loader._get_cache_path("demo-skill", "v2.0.0").exists()
    assert not loader._get_cache_path("demo-skill", "v1.0.0").exists()


@pytest.mark.asyncio
async def test_load_skill_version_forces_requested_version_for_cache(monkeypatch, tmp_path: Path):
    # Deliberately mismatch frontmatter version to verify requested version wins.
    skill_md = """---
name: Demo Skill
version: v0.0.1
description: demo
when_to_use: test
---
demo instruction
"""
    dummy_client = _DummyS3Client(skill_md)
    monkeypatch.setattr("loaders.s3.s3_loader.boto3.client", lambda *args, **kwargs: dummy_client)

    loader = SplitBrainS3Loader(bucket_name="skills", cache_dir=str(tmp_path))
    result = await loader.load_skill_version("demo-skill", "v2.3.4", namespace="default")

    assert result is not None
    assert result.namespace == "default"
    assert result.version == "v2.3.4"
    assert dummy_client.last_get_key == "skills/default/demo-skill/versions/v2.3.4/SKILL.md"
    assert loader._get_cache_path("demo-skill", "v2.3.4").exists()


@pytest.mark.asyncio
async def test_load_skill_uses_summary_latest_version_over_frontmatter(monkeypatch, tmp_path: Path):
    skill_md = """---
name: Demo Skill
version: v0.0.1
description: demo
when_to_use: test
---
demo instruction
"""
    monkeypatch.setattr("loaders.s3.s3_loader.boto3.client", lambda *args, **kwargs: _DummyS3Client(skill_md))

    loader = SplitBrainS3Loader(bucket_name="skills", cache_dir=str(tmp_path))
    loader.index[("default", "demo-skill")] = {
        "id": "demo-skill",
        "name": "Demo Skill",
        "namespace": "default",
        "description": "demo",
        "when_to_use": "test",
        "latest_version": "v7.0.0",
        "s3_key": "skills/default/demo-skill/latest/SKILL.md",
        "updated_at": "2025-01-01T00:00:00Z",
    }
    # normalize into SkillSummary model through existing path
    from loaders.models import SkillSummary
    loader.index[("default", "demo-skill")] = SkillSummary(**loader.index[("default", "demo-skill")])

    result = await loader.load_skill("demo-skill")
    assert result is not None
    assert result.version == "v7.0.0"
    assert loader._get_cache_path("demo-skill", "v7.0.0").exists()


@pytest.mark.asyncio
async def test_request_urgent_without_background_worker_does_not_hang():
    class _FakeLoader:
        def list_skills(self):
            return []

        def list_skill_ids(self):
            return []

        async def load_skill(self, skill_id: str, namespace: str = "default"):
            return SkillDefinition(
                id=skill_id,
                namespace=namespace,
                name="Urgent",
                description="demo",
                version="v1.0.0",
                instruction="demo instruction",
            )

    queue = PriorityDownloadQueue(_FakeLoader())
    result = await asyncio.wait_for(queue.request_urgent("urgent-skill"), timeout=0.5)
    assert result is not None
    assert result.id == "urgent-skill"
