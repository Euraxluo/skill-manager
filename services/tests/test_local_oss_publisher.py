from pathlib import Path
import asyncio

import pytest

from loaders.models import DraftRequest, PublishRequest
from services.storage_backend import LocalSkillStorageBackend


def _skill_markdown(name: str, version: str = "v1.0.0") -> str:
    return f"""---
name: {name}
version: {version}
description: test skill
when_to_use: test
---
Use this skill.
"""


def test_local_oss_draft_publish_and_history(tmp_path: Path):
    backend = LocalSkillStorageBackend(root_dir=tmp_path)

    draft_req = DraftRequest(
        id="local-skill",
        namespace="local",
        content=_skill_markdown("Local Skill", "v0.1.0"),
        files=[{"path": "scripts/run.sh", "content": "echo hi"}],
    )
    draft_result = asyncio.run(backend.save_draft(draft_req))
    assert "Draft saved" in draft_result.message
    assert (tmp_path / "skills/local/local-skill/draft/SKILL.md").exists()

    publish_req = PublishRequest(
        id="local-skill",
        namespace="local",
        version="v1.0.0",
        message="initial publish",
        author="tester",
    )
    result = asyncio.run(backend.publish_skill(publish_req))
    assert result.success is True
    assert result.version == "v1.0.0"

    assert (tmp_path / "skills/local/local-skill/versions/v1.0.0/SKILL.md").exists()
    assert (tmp_path / "skills/local/local-skill/versions/v1.0.0/meta.json").exists()
    assert (tmp_path / "skills/local/local-skill/latest/SKILL.md").exists()
    assert (tmp_path / "skills/local/local-skill/latest/meta.json").exists()
    assert (tmp_path / "skills/local/local-skill/latest/scripts/run.sh").exists()

    history = asyncio.run(backend.get_history("local-skill", "local"))
    assert len(history) == 1
    assert history[0].version == "v1.0.0"

    latest = asyncio.run(backend.get_skill("local-skill", "local"))
    assert latest is not None
    assert latest.id == "local-skill"
    assert any(file.path == "scripts/run.sh" for file in latest.files)

    versioned = asyncio.run(backend.get_skill_version("local-skill", "v1.0.0", "local"))
    assert versioned is not None
    assert versioned.id == "local-skill"

    journal_files = asyncio.run(backend.store.list_objects("system/journal"))
    assert any(item.endswith("_local-skill_update.json") for item in journal_files)


def test_local_oss_publish_from_draft_and_delete(tmp_path: Path):
    backend = LocalSkillStorageBackend(root_dir=tmp_path)

    draft_req = DraftRequest(
        id="inline-skill",
        namespace="local",
        content=_skill_markdown("Inline Skill", "v2.0.0"),
        files=[{"path": "config/settings.json", "content": '{"ok": true}'}],
    )
    _ = asyncio.run(backend.save_draft(draft_req))

    publish_req = PublishRequest(
        id="inline-skill",
        namespace="local",
        version="v2.0.0",
        message="publish from draft",
    )
    result = asyncio.run(backend.publish_skill(publish_req))
    assert result.success is True
    assert (tmp_path / "skills/local/inline-skill/latest/config/settings.json").exists()

    deleted = asyncio.run(backend.delete_skill("inline-skill", "local"))
    assert deleted is True
    assert not (tmp_path / "skills/local/inline-skill/latest").exists()

    journal_files = asyncio.run(backend.store.list_objects("system/journal"))
    assert any(item.endswith("_inline-skill_delete.json") for item in journal_files)


def test_local_oss_save_draft_rejects_path_only_file_item(tmp_path: Path):
    backend = LocalSkillStorageBackend(root_dir=tmp_path)

    draft_req = DraftRequest(
        id="bad-draft",
        namespace="local",
        content=_skill_markdown("Bad Draft", "v1.0.0"),
        files=[{"path": "resources/data.bin"}],
    )

    try:
        asyncio.run(backend.save_draft(draft_req))
        raise AssertionError("Expected ValueError for path-only file item")
    except ValueError as e:
        assert "must include one of" in str(e)


def test_local_oss_save_draft_replaces_previous_file_set(tmp_path: Path):
    backend = LocalSkillStorageBackend(root_dir=tmp_path)

    # First draft includes an attachment.
    first_draft = DraftRequest(
        id="replace-draft",
        namespace="local",
        content=_skill_markdown("Replace Draft", "v1.0.0"),
        files=[{"path": "resources/legacy.txt", "content": "legacy"}],
    )
    asyncio.run(backend.save_draft(first_draft))

    # Second draft intentionally removes the attachment.
    second_draft = DraftRequest(
        id="replace-draft",
        namespace="local",
        content=_skill_markdown("Replace Draft", "v1.0.1"),
        files=[],
    )
    asyncio.run(backend.save_draft(second_draft))

    publish_req = PublishRequest(
        id="replace-draft",
        namespace="local",
        version="v1.0.1",
        message="replace draft snapshot",
    )
    result = asyncio.run(backend.publish_skill(publish_req))
    assert result.success is True

    latest_legacy = tmp_path / "skills/local/replace-draft/latest/resources/legacy.txt"
    assert not latest_legacy.exists()


def test_local_oss_save_draft_failure_keeps_previous_snapshot(tmp_path: Path):
    backend = LocalSkillStorageBackend(root_dir=tmp_path)

    first_draft = DraftRequest(
        id="safe-draft",
        namespace="local",
        content=_skill_markdown("Safe Draft", "v1.0.0"),
        files=[{"path": "resources/keep.txt", "content": "keep-me"}],
    )
    asyncio.run(backend.save_draft(first_draft))

    bad_draft = DraftRequest(
        id="safe-draft",
        namespace="local",
        content=_skill_markdown("Safe Draft", "v1.0.1"),
        files=[{"path": "resources/bad.txt"}],
    )
    try:
        asyncio.run(backend.save_draft(bad_draft))
        raise AssertionError("Expected ValueError for invalid file payload")
    except ValueError as e:
        assert "must include one of" in str(e)

    keep_file = tmp_path / "skills/local/safe-draft/draft/resources/keep.txt"
    assert keep_file.exists()
    assert keep_file.read_text(encoding="utf-8") == "keep-me"


def test_local_oss_journal_keys_are_unique_for_fast_consecutive_publishes(tmp_path: Path):
    backend = LocalSkillStorageBackend(root_dir=tmp_path)
    draft_req = DraftRequest(
        id="fast-journal",
        namespace="local",
        content=_skill_markdown("Fast Journal", "v1.0.0"),
    )
    asyncio.run(backend.save_draft(draft_req))
    v1 = PublishRequest(id="fast-journal", namespace="local", version="v1.0.0", message="v1")
    v2 = PublishRequest(id="fast-journal", namespace="local", version="v1.0.1", message="v2")
    assert asyncio.run(backend.publish_skill(v1)).success is True
    assert asyncio.run(backend.publish_skill(v2)).success is True

    journal_files = asyncio.run(backend.store.list_objects("system/journal"))
    updates = [item for item in journal_files if item.endswith("_fast-journal_update.json")]
    assert len(updates) == 2


def test_local_oss_backend_rejects_empty_namespace_on_direct_calls(tmp_path: Path):
    backend = LocalSkillStorageBackend(root_dir=tmp_path)

    with pytest.raises(ValueError, match="namespace is required"):
        asyncio.run(backend.list_skills("   "))

    with pytest.raises(ValueError, match="namespace is required"):
        asyncio.run(backend.get_skill("any-skill", None))  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_local_oss_save_draft_serializes_concurrent_writes_for_same_skill(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    backend = LocalSkillStorageBackend(root_dir=tmp_path)
    original_replace = backend._replace_prefix_transactional

    in_flight = 0
    max_in_flight = 0

    async def wrapped_replace(*args, **kwargs):
        nonlocal in_flight, max_in_flight
        in_flight += 1
        max_in_flight = max(max_in_flight, in_flight)
        try:
            # Force overlap window if lock is missing.
            await asyncio.sleep(0.05)
            return await original_replace(*args, **kwargs)
        finally:
            in_flight -= 1

    monkeypatch.setattr(backend, "_replace_prefix_transactional", wrapped_replace)

    req_a = DraftRequest(
        id="concurrent-skill",
        namespace="local",
        content=_skill_markdown("Concurrent A", "v1.0.0"),
        files=[{"path": "a.txt", "content": "A"}],
    )
    req_b = DraftRequest(
        id="concurrent-skill",
        namespace="local",
        content=_skill_markdown("Concurrent B", "v1.0.1"),
        files=[{"path": "b.txt", "content": "B"}],
    )

    await asyncio.gather(
        backend.save_draft(req_a),
        backend.save_draft(req_b),
    )

    # Critical section must be serialized for same namespace/skill_id.
    assert max_in_flight == 1
