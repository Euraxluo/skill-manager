import asyncio
import shutil
import time
from pathlib import Path

import pytest
from fastmcp.resources import TextResource
from fastmcp.resources.types import BinaryResource

from providers.namespaced_skills import NamespacedSkillProvider, NamespacedSkillsDirectoryProvider


def _build_skill_tree(root: Path) -> None:
    # local skill
    local_skill = root / "local" / "csv-skill"
    (local_skill / "resources").mkdir(parents=True, exist_ok=True)
    (local_skill / "SKILL.md").write_text("# CSV Skill\n", encoding="utf-8")
    (local_skill / "resources" / "sample.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (local_skill / "blob.bin").write_bytes(b"\x00\xff\x01")

    # team skill
    team_skill = root / "team-a" / "report-skill"
    team_skill.mkdir(parents=True, exist_ok=True)
    (team_skill / "SKILL.md").write_text("# Report Skill\n", encoding="utf-8")

    # invalid skill dir (missing SKILL.md), should be ignored
    ignored = root / "team-a" / "ignored"
    ignored.mkdir(parents=True, exist_ok=True)
    (ignored / "README.md").write_text("ignore", encoding="utf-8")


def test_directory_provider_scan_and_list_resources(tmp_path: Path) -> None:
    _build_skill_tree(tmp_path)
    provider = NamespacedSkillsDirectoryProvider(root=tmp_path, watch_enabled=False)

    assert sorted(provider.providers.keys()) == ["local/csv-skill", "team-a/report-skill"]

    resources = asyncio.run(provider.list_resources())
    uris = sorted(str(resource.uri) for resource in resources)
    assert "skill://local/csv-skill/SKILL.md" in uris
    assert "skill://local/csv-skill/resources/sample.csv" in uris
    assert "skill://local/csv-skill/blob.bin" in uris
    assert "skill://team-a/report-skill/SKILL.md" in uris


def test_get_resource_text_and_binary(tmp_path: Path) -> None:
    _build_skill_tree(tmp_path)
    provider = NamespacedSkillsDirectoryProvider(root=tmp_path, watch_enabled=False)

    text_resource = asyncio.run(provider.get_resource("skill://local/csv-skill/SKILL.md"))
    assert isinstance(text_resource, TextResource)
    assert "# CSV Skill" in text_resource.text

    binary_resource = asyncio.run(provider.get_resource("skill://local/csv-skill/blob.bin"))
    assert isinstance(binary_resource, BinaryResource)
    assert binary_resource.data == b"\x00\xff\x01"


def test_directory_provider_invalid_uri_cases(tmp_path: Path) -> None:
    _build_skill_tree(tmp_path)
    provider = NamespacedSkillsDirectoryProvider(root=tmp_path, watch_enabled=False)

    with pytest.raises(ValueError, match="Invalid URI"):
        asyncio.run(provider.get_resource("skill://local"))

    with pytest.raises(ValueError, match="Skill not found"):
        asyncio.run(provider.get_resource("skill://missing/skill/SKILL.md"))


def test_skill_provider_rejects_cross_skill_and_traversal(tmp_path: Path) -> None:
    _build_skill_tree(tmp_path)
    skill_provider = NamespacedSkillProvider(
        skill_path=tmp_path / "local" / "csv-skill",
        namespace="local",
    )

    with pytest.raises(ValueError, match="does not belong"):
        asyncio.run(skill_provider.get_resource("skill://team-a/report-skill/SKILL.md"))

    with pytest.raises(ValueError, match="Path traversal"):
        asyncio.run(skill_provider.get_resource("skill://local/csv-skill/../report-skill/SKILL.md"))


def test_single_skill_provider_methods(tmp_path: Path) -> None:
    _build_skill_tree(tmp_path)
    skill_provider = NamespacedSkillProvider(
        skill_path=tmp_path / "local" / "csv-skill",
        namespace="local",
    )

    assert skill_provider.get_uri() == "skill://local/csv-skill/"
    assert skill_provider.get_uri("SKILL.md") == "skill://local/csv-skill/SKILL.md"
    assert skill_provider.get_uri("resources/sample.csv") == "skill://local/csv-skill/resources/sample.csv"

    resources = asyncio.run(skill_provider.list_resources())
    uris = sorted(str(resource.uri) for resource in resources)
    assert uris == [
        "skill://local/csv-skill/SKILL.md",
        "skill://local/csv-skill/blob.bin",
        "skill://local/csv-skill/resources/sample.csv",
    ]

    text_resource = asyncio.run(skill_provider.get_resource("skill://local/csv-skill/resources/sample.csv"))
    assert isinstance(text_resource, TextResource)
    assert "a,b" in text_resource.text

    with pytest.raises(ValueError, match="Invalid URI scheme"):
        asyncio.run(skill_provider.get_resource("http://local/csv-skill/SKILL.md"))

    with pytest.raises(FileNotFoundError, match="File not found"):
        asyncio.run(skill_provider.get_resource("skill://local/csv-skill/missing.txt"))


def test_directory_provider_realtime_view_add_and_remove(tmp_path: Path) -> None:
    local_a = tmp_path / "local" / "skill-a"
    local_a.mkdir(parents=True, exist_ok=True)
    (local_a / "SKILL.md").write_text("# Skill A\n", encoding="utf-8")

    provider = NamespacedSkillsDirectoryProvider(root=tmp_path, watch_enabled=False)
    assert sorted(provider.providers.keys()) == ["local/skill-a"]

    # Add a new skill after provider initialization.
    local_b = tmp_path / "local" / "skill-b"
    local_b.mkdir(parents=True, exist_ok=True)
    (local_b / "SKILL.md").write_text("# Skill B\n", encoding="utf-8")

    added_resource = asyncio.run(provider.get_resource("skill://local/skill-b/SKILL.md"))
    assert isinstance(added_resource, TextResource)
    assert "Skill B" in added_resource.text
    assert sorted(provider.providers.keys()) == ["local/skill-a", "local/skill-b"]

    # Remove an existing skill and ensure it disappears immediately.
    shutil.rmtree(local_a)
    with pytest.raises(ValueError, match="Skill not found"):
        asyncio.run(provider.get_resource("skill://local/skill-a/SKILL.md"))

    resources = asyncio.run(provider.list_resources())
    uris = sorted(str(resource.uri) for resource in resources)
    assert "skill://local/skill-a/SKILL.md" not in uris
    assert "skill://local/skill-b/SKILL.md" in uris


def test_watch_mode_cache_miss_fallback(tmp_path: Path) -> None:
    local_a = tmp_path / "local" / "skill-a"
    local_a.mkdir(parents=True, exist_ok=True)
    (local_a / "SKILL.md").write_text("# Skill A\n", encoding="utf-8")

    provider = NamespacedSkillsDirectoryProvider(
        root=tmp_path,
        watch_enabled=True,
        watch_rescan_interval_seconds=3600,
    )
    try:
        local_b = tmp_path / "local" / "skill-b"
        local_b.mkdir(parents=True, exist_ok=True)
        (local_b / "SKILL.md").write_text("# Skill B\n", encoding="utf-8")

        # Simulate missed watch event; cache-miss path should force a full rescan.
        provider._set_dirty(False)

        # In watch mode, refresh is eventually consistent:
        # first miss triggers background scan, then later requests observe new snapshot.
        deadline = time.time() + 2.0
        resource = None
        while time.time() < deadline:
            try:
                resource = asyncio.run(provider.get_resource("skill://local/skill-b/SKILL.md"))
                break
            except ValueError:
                time.sleep(0.05)

        assert resource is not None
        assert isinstance(resource, TextResource)
        assert "Skill B" in resource.text
    finally:
        provider.close()


def test_watch_mode_refresh_after_dirty_marker(tmp_path: Path) -> None:
    local_a = tmp_path / "local" / "skill-a"
    local_a.mkdir(parents=True, exist_ok=True)
    (local_a / "SKILL.md").write_text("# Skill A\n", encoding="utf-8")

    provider = NamespacedSkillsDirectoryProvider(
        root=tmp_path,
        watch_enabled=True,
        watch_rescan_interval_seconds=3600,
    )
    try:
        local_b = tmp_path / "local" / "skill-b"
        local_b.mkdir(parents=True, exist_ok=True)
        (local_b / "SKILL.md").write_text("# Skill B\n", encoding="utf-8")

        # Simulate watch event arriving by marking provider dirty.
        provider._set_dirty()

        deadline = time.time() + 2.0
        uris = []
        while time.time() < deadline:
            resources = asyncio.run(provider.list_resources())
            uris = sorted(str(resource.uri) for resource in resources)
            if "skill://local/skill-b/SKILL.md" in uris:
                break
            time.sleep(0.05)

        assert "skill://local/skill-b/SKILL.md" in uris
    finally:
        provider.close()


def test_watch_mode_scan_error_keeps_dirty_for_retry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    local_a = tmp_path / "local" / "skill-a"
    local_a.mkdir(parents=True, exist_ok=True)
    (local_a / "SKILL.md").write_text("# Skill A\n", encoding="utf-8")

    provider = NamespacedSkillsDirectoryProvider(
        root=tmp_path,
        watch_enabled=True,
        watch_rescan_interval_seconds=3600,
    )
    original_iterdir = Path.iterdir

    def _broken_iterdir(path_self: Path):
        if path_self == provider.root:
            raise PermissionError("scan denied")
        return original_iterdir(path_self)

    monkeypatch.setattr(Path, "iterdir", _broken_iterdir, raising=True)
    provider._set_dirty(True)

    try:
        with pytest.raises(PermissionError, match="scan denied"):
            provider._scan_skills()
        assert provider._dirty is True
        assert provider._scan_next_retry_monotonic > 0.0
        # Cooldown prevents immediate retry storm.
        assert provider._should_rescan() is False
        # After cooldown window, retry should be allowed.
        provider._scan_next_retry_monotonic = 0.0
        assert provider._should_rescan() is True
    finally:
        provider.close()


def test_provider_init_scan_failure_does_not_crash_startup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_iterdir = Path.iterdir

    def _broken_iterdir(path_self: Path):
        if path_self == tmp_path:
            raise PermissionError("scan denied")
        return original_iterdir(path_self)

    monkeypatch.setattr(Path, "iterdir", _broken_iterdir, raising=True)
    provider = NamespacedSkillsDirectoryProvider(root=tmp_path, watch_enabled=False)
    try:
        # Startup should not crash even when the first scan fails.
        assert provider.providers == {}
        assert provider._dirty is True
        assert provider._scan_next_retry_monotonic > 0.0
    finally:
        provider.close()


def test_non_watch_scan_failure_serves_stale_snapshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    local_a = tmp_path / "local" / "skill-a"
    local_a.mkdir(parents=True, exist_ok=True)
    (local_a / "SKILL.md").write_text("# Skill A\n", encoding="utf-8")

    provider = NamespacedSkillsDirectoryProvider(root=tmp_path, watch_enabled=False)
    original_iterdir = Path.iterdir

    def _broken_iterdir(path_self: Path):
        if path_self == provider.root:
            raise PermissionError("scan denied")
        return original_iterdir(path_self)

    monkeypatch.setattr(Path, "iterdir", _broken_iterdir, raising=True)
    provider._set_dirty(True)

    try:
        resources = asyncio.run(provider.list_resources())
        uris = sorted(str(resource.uri) for resource in resources)
        assert "skill://local/skill-a/SKILL.md" in uris
    finally:
        provider.close()


def test_non_watch_init_failure_requests_do_not_raise_scan_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_iterdir = Path.iterdir

    def _broken_iterdir(path_self: Path):
        if path_self == tmp_path:
            raise PermissionError("scan denied")
        return original_iterdir(path_self)

    monkeypatch.setattr(Path, "iterdir", _broken_iterdir, raising=True)
    provider = NamespacedSkillsDirectoryProvider(root=tmp_path, watch_enabled=False)
    try:
        resources = asyncio.run(provider.list_resources())
        assert resources == []
        with pytest.raises(ValueError, match="Skill not found"):
            asyncio.run(provider.get_resource("skill://local/missing/SKILL.md"))
    finally:
        provider.close()


def test_non_watch_file_retry_converts_file_not_found_to_value_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    local_a = tmp_path / "local" / "skill-a"
    local_a.mkdir(parents=True, exist_ok=True)
    skill_md = local_a / "SKILL.md"
    skill_md.write_text("# Skill A\n", encoding="utf-8")

    provider = NamespacedSkillsDirectoryProvider(root=tmp_path, watch_enabled=False)
    original_iterdir = Path.iterdir

    def _broken_iterdir(path_self: Path):
        if path_self == provider.root:
            raise PermissionError("scan denied")
        return original_iterdir(path_self)

    # Make cached provider stale and force rescan attempts to fail.
    skill_md.unlink()
    monkeypatch.setattr(Path, "iterdir", _broken_iterdir, raising=True)
    provider._set_dirty(True)

    try:
        with pytest.raises(ValueError, match="Resource not found"):
            asyncio.run(provider.get_resource("skill://local/skill-a/SKILL.md"))
    finally:
        provider.close()
