import io
import json
from pathlib import Path
from typing import Any, Dict, List

import pytest

from loaders.models import SkillSummary
from loaders.s3.s3_loader import SplitBrainS3Loader


class _FakePaginator:
    def __init__(self, pages_by_prefix: Dict[str, List[Dict[str, Any]]]):
        self._pages_by_prefix = pages_by_prefix

    def paginate(self, Bucket: str, Prefix: str):
        return self._pages_by_prefix.get(Prefix, [])


class _FakeS3Client:
    def __init__(self, objects: Dict[str, bytes], pages_by_prefix: Dict[str, List[Dict[str, Any]]]):
        self._objects = objects
        self._pages_by_prefix = pages_by_prefix
        self.get_object_calls: List[str] = []

    def get_object(self, Bucket: str, Key: str):
        self.get_object_calls.append(Key)
        if Key not in self._objects:
            raise KeyError(Key)
        return {"Body": io.BytesIO(self._objects[Key])}

    def get_paginator(self, name: str):
        assert name == "list_objects_v2"
        return _FakePaginator(self._pages_by_prefix)


@pytest.mark.asyncio
async def test_merge_journals_allows_partial_update_and_continues_after_bad_entry(
    monkeypatch,
    tmp_path: Path,
):
    snapshot = {
        "version": "1",
        "generated_at": "2026-01-01T00:00:00Z",
        "total_skills": 1,
        "skills": [
            {
                "id": "demo",
                "name": "Demo Skill",
                "namespace": "default",
                "description": "demo desc",
                "when_to_use": "demo use",
                "tags": ["demo"],
                "latest_version": "v1.0.0",
                "s3_key": "skills/default/demo/latest/SKILL.md",
                "updated_at": "2026-01-01T00:00:00Z",
            }
        ],
    }
    journals = {
        "system/journal/1_switch.json": {
            "action": "update",
            "skill_id": "demo",
            "namespace": "default",
            "timestamp": "2026-01-02T00:00:00Z",
            "payload": {
                "latest_version": "v2.0.0",
                "s3_key": "skills/default/demo/latest/SKILL.md",
                "switch": True,
            },
        },
        "system/journal/2_bad.json": {
            "action": "update",
            "skill_id": "demo",
            "namespace": "default",
            "timestamp": "2026-01-03T00:00:00Z",
            "payload": {
                "latest_version": ["bad-version-type"],
            },
        },
        "system/journal/3_good.json": {
            "action": "update",
            "skill_id": "demo",
            "namespace": "default",
            "timestamp": "2026-01-04T00:00:00Z",
            "payload": {
                "latest_version": "v3.0.0",
            },
        },
    }

    objects = {
        "system/index_snapshot.json": json.dumps(snapshot).encode("utf-8"),
        **{k: json.dumps(v).encode("utf-8") for k, v in journals.items()},
    }
    pages = {
        "system/journal/": [
            {
                "Contents": [
                    {"Key": "system/journal/1_switch.json"},
                    {"Key": "system/journal/2_bad.json"},
                    {"Key": "system/journal/3_good.json"},
                ]
            }
        ]
    }

    fake_client = _FakeS3Client(objects=objects, pages_by_prefix=pages)
    monkeypatch.setattr("loaders.s3.s3_loader.boto3.client", lambda *args, **kwargs: fake_client)

    loader = SplitBrainS3Loader(bucket_name="skills", cache_dir=str(tmp_path))
    await loader.initialize()

    merged = loader.index[("default", "demo")]
    assert merged.name == "Demo Skill"
    assert merged.description == "demo desc"
    assert merged.when_to_use == "demo use"
    assert merged.latest_version == "v3.0.0"


@pytest.mark.asyncio
async def test_load_skill_lists_extra_files_with_pagination_and_metadata_only(
    monkeypatch,
    tmp_path: Path,
):
    skill_md = """---
name: Demo Skill
description: demo
when_to_use: test
---
demo instruction
"""
    objects = {
        "skills/default/demo/latest/SKILL.md": skill_md.encode("utf-8"),
        "skills/default/demo/latest/resources/a.txt": b"A",
        "skills/default/demo/latest/resources/b.txt": b"B",
    }
    pages = {
        "skills/default/demo/latest/": [
            {
                "Contents": [
                    {"Key": "skills/default/demo/latest/SKILL.md", "Size": len(skill_md)},
                    {"Key": "skills/default/demo/latest/resources/a.txt", "Size": 1},
                ]
            },
            {
                "Contents": [
                    {"Key": "skills/default/demo/latest/resources/b.txt", "Size": 1},
                ]
            },
        ]
    }
    fake_client = _FakeS3Client(objects=objects, pages_by_prefix=pages)
    monkeypatch.setattr("loaders.s3.s3_loader.boto3.client", lambda *args, **kwargs: fake_client)

    loader = SplitBrainS3Loader(bucket_name="skills", cache_dir=str(tmp_path))
    loader.index[("default", "demo")] = SkillSummary(
        id="demo",
        name="Demo Skill",
        namespace="default",
        description="demo",
        when_to_use="test",
        tags=[],
        latest_version="v1.0.0",
        s3_key="skills/default/demo/latest/SKILL.md",
        updated_at="2026-01-01T00:00:00Z",
    )

    result = await loader.load_skill("demo")

    assert result is not None
    files_by_path = {f.path: f for f in result.files}
    assert "SKILL.md" in files_by_path
    assert "resources/a.txt" in files_by_path
    assert "resources/b.txt" in files_by_path
    assert files_by_path["resources/a.txt"].content is None
    assert files_by_path["resources/b.txt"].content is None

    # Only SKILL.md content is fetched; extra files are listed without downloading bodies.
    assert fake_client.get_object_calls.count("skills/default/demo/latest/SKILL.md") == 1
    assert "skills/default/demo/latest/resources/a.txt" not in fake_client.get_object_calls
    assert "skills/default/demo/latest/resources/b.txt" not in fake_client.get_object_calls


@pytest.mark.asyncio
async def test_initialize_rebuilds_index_and_drops_stale_entries(
    monkeypatch,
    tmp_path: Path,
):
    snapshot = {
        "version": "1",
        "generated_at": "2026-01-01T00:00:00Z",
        "total_skills": 1,
        "skills": [
            {
                "id": "fresh",
                "name": "Fresh Skill",
                "namespace": "default",
                "description": "fresh desc",
                "when_to_use": "fresh use",
                "tags": [],
                "latest_version": "v1.0.0",
                "s3_key": "skills/default/fresh/latest/SKILL.md",
                "updated_at": "2026-01-01T00:00:00Z",
            }
        ],
    }

    objects = {
        "system/index_snapshot.json": json.dumps(snapshot).encode("utf-8"),
    }
    pages = {
        "system/journal/": [],
    }

    fake_client = _FakeS3Client(objects=objects, pages_by_prefix=pages)
    monkeypatch.setattr("loaders.s3.s3_loader.boto3.client", lambda *args, **kwargs: fake_client)

    loader = SplitBrainS3Loader(bucket_name="skills", cache_dir=str(tmp_path))
    loader.index[("default", "stale")] = SkillSummary(
        id="stale",
        name="Stale Skill",
        namespace="default",
        description="stale",
        when_to_use="stale",
        tags=[],
        latest_version="v0",
        s3_key="skills/default/stale/latest/SKILL.md",
        updated_at="2026-01-01T00:00:00Z",
    )

    await loader.initialize()

    assert ("default", "fresh") in loader.index
    assert ("default", "stale") not in loader.index


@pytest.mark.asyncio
async def test_load_skill_uses_namespace_key_for_same_id(
    monkeypatch,
    tmp_path: Path,
):
    default_md = """---
name: Default Demo
description: default
when_to_use: default flow
---
default instruction
"""
    team_md = """---
name: Team Demo
description: team
when_to_use: team flow
---
team instruction
"""

    objects = {
        "skills/default/demo/latest/SKILL.md": default_md.encode("utf-8"),
        "skills/team-a/demo/latest/SKILL.md": team_md.encode("utf-8"),
    }
    pages = {
        "skills/default/demo/latest/": [{"Contents": [{"Key": "skills/default/demo/latest/SKILL.md", "Size": len(default_md)}]}],
        "skills/team-a/demo/latest/": [{"Contents": [{"Key": "skills/team-a/demo/latest/SKILL.md", "Size": len(team_md)}]}],
    }
    fake_client = _FakeS3Client(objects=objects, pages_by_prefix=pages)
    monkeypatch.setattr("loaders.s3.s3_loader.boto3.client", lambda *args, **kwargs: fake_client)

    loader = SplitBrainS3Loader(bucket_name="skills", cache_dir=str(tmp_path))
    loader.index[("default", "demo")] = SkillSummary(
        id="demo",
        name="Default Demo",
        namespace="default",
        description="default",
        when_to_use="default flow",
        tags=[],
        latest_version="v1.0.0",
        s3_key="skills/default/demo/latest/SKILL.md",
        updated_at="2026-01-01T00:00:00Z",
    )
    loader.index[("team-a", "demo")] = SkillSummary(
        id="demo",
        name="Team Demo",
        namespace="team-a",
        description="team",
        when_to_use="team flow",
        tags=[],
        latest_version="v1.0.0",
        s3_key="skills/team-a/demo/latest/SKILL.md",
        updated_at="2026-01-01T00:00:00Z",
    )

    default_skill = await loader.load_skill("demo", namespace="default")
    team_skill = await loader.load_skill("demo", namespace="team-a")

    assert default_skill is not None
    assert team_skill is not None
    assert default_skill.namespace == "default"
    assert team_skill.namespace == "team-a"
    assert default_skill.name == "Default Demo"
    assert team_skill.name == "Team Demo"


@pytest.mark.asyncio
async def test_load_skill_does_not_cross_namespace_fallback(
    monkeypatch,
    tmp_path: Path,
):
    team_md = """---
name: Team Only
description: team
when_to_use: team flow
---
team instruction
"""
    objects = {
        "skills/team-a/same/latest/SKILL.md": team_md.encode("utf-8"),
    }
    pages = {
        "skills/team-a/same/latest/": [{"Contents": [{"Key": "skills/team-a/same/latest/SKILL.md", "Size": len(team_md)}]}],
    }
    fake_client = _FakeS3Client(objects=objects, pages_by_prefix=pages)
    monkeypatch.setattr("loaders.s3.s3_loader.boto3.client", lambda *args, **kwargs: fake_client)

    loader = SplitBrainS3Loader(bucket_name="skills", cache_dir=str(tmp_path))
    loader.index[("team-a", "same")] = SkillSummary(
        id="same",
        name="Team Only",
        namespace="team-a",
        description="team",
        when_to_use="team flow",
        tags=[],
        latest_version="v1.0.0",
        s3_key="skills/team-a/same/latest/SKILL.md",
        updated_at="2026-01-01T00:00:00Z",
    )

    # Explicit namespace miss should return None instead of falling back to team-a.
    result = await loader.load_skill("same", namespace="default")
    assert result is None


@pytest.mark.asyncio
async def test_sync_to_local_filters_by_inferred_target_namespace(
    monkeypatch,
    tmp_path: Path,
):
    fake_client = _FakeS3Client(objects={}, pages_by_prefix={})
    monkeypatch.setattr("loaders.s3.s3_loader.boto3.client", lambda *args, **kwargs: fake_client)

    loader = SplitBrainS3Loader(bucket_name="skills", cache_dir=str(tmp_path))
    loader.index[("default", "one")] = SkillSummary(
        id="one",
        name="One",
        namespace="default",
        description="d",
        when_to_use="u",
        tags=[],
        latest_version="v1.0.0",
        s3_key="skills/default/one/latest/SKILL.md",
        updated_at="2026-01-01T00:00:00Z",
    )
    loader.index[("team-a", "two")] = SkillSummary(
        id="two",
        name="Two",
        namespace="team-a",
        description="d",
        when_to_use="u",
        tags=[],
        latest_version="v1.0.0",
        s3_key="skills/team-a/two/latest/SKILL.md",
        updated_at="2026-01-01T00:00:00Z",
    )

    calls = []

    async def _fake_download(skill_id: str, local_dir: Path, namespace: str = "default"):
        calls.append((namespace, skill_id, str(local_dir)))
        return local_dir / skill_id

    monkeypatch.setattr(loader, "download_skill_to_local", _fake_download)

    default_dir = tmp_path / ".skills" / "default"
    synced = await loader.sync_to_local(default_dir)
    assert synced == 1
    assert calls == [("default", "one", str(default_dir))]


@pytest.mark.asyncio
async def test_sync_to_local_refuses_ambiguous_multi_namespace_target(
    monkeypatch,
    tmp_path: Path,
):
    fake_client = _FakeS3Client(objects={}, pages_by_prefix={})
    monkeypatch.setattr("loaders.s3.s3_loader.boto3.client", lambda *args, **kwargs: fake_client)

    loader = SplitBrainS3Loader(bucket_name="skills", cache_dir=str(tmp_path))
    loader.index[("default", "one")] = SkillSummary(
        id="one",
        name="One",
        namespace="default",
        description="d",
        when_to_use="u",
        tags=[],
        latest_version="v1.0.0",
        s3_key="skills/default/one/latest/SKILL.md",
        updated_at="2026-01-01T00:00:00Z",
    )
    loader.index[("team-a", "two")] = SkillSummary(
        id="two",
        name="Two",
        namespace="team-a",
        description="d",
        when_to_use="u",
        tags=[],
        latest_version="v1.0.0",
        s3_key="skills/team-a/two/latest/SKILL.md",
        updated_at="2026-01-01T00:00:00Z",
    )

    calls = []

    async def _fake_download(skill_id: str, local_dir: Path, namespace: str = "default"):
        calls.append((namespace, skill_id, str(local_dir)))
        return local_dir / skill_id

    monkeypatch.setattr(loader, "download_skill_to_local", _fake_download)

    # `.skills` is ambiguous for multi-namespace index; sync should be refused.
    root_dir = tmp_path / ".skills"
    synced = await loader.sync_to_local(root_dir)
    assert synced == 0
    assert calls == []
