import asyncio
import shutil
from pathlib import Path

import pytest
from fastmcp import Client, FastMCP

from providers.namespaced_skills import NamespacedSkillsDirectoryProvider


def test_provider_realtime_e2e_with_fastmcp_client(tmp_path: Path) -> None:
    """
    End-to-end test:
    FastMCP + NamespacedSkillsDirectoryProvider + Client resource API.
    """
    local_a = tmp_path / "local" / "skill-a"
    local_a.mkdir(parents=True, exist_ok=True)
    (local_a / "SKILL.md").write_text("# Skill A\n", encoding="utf-8")

    provider = NamespacedSkillsDirectoryProvider(
        root=tmp_path,
        watch_enabled=True,
        watch_rescan_interval_seconds=3600,
    )
    mcp = FastMCP("provider-e2e")
    mcp.add_provider(provider)

    async def _run() -> None:
        async def _eventually(check, timeout: float = 2.0, interval: float = 0.05) -> bool:
            loop = asyncio.get_running_loop()
            deadline = loop.time() + timeout
            while loop.time() < deadline:
                if await check():
                    return True
                await asyncio.sleep(interval)
            return False

        async with Client(mcp) as client:
            initial = await client.list_resources()
            initial_uris = sorted(str(resource.uri) for resource in initial)
            assert initial_uris == ["skill://local/skill-a/SKILL.md"]

            # Add a skill after client/server startup.
            local_b = tmp_path / "local" / "skill-b"
            local_b.mkdir(parents=True, exist_ok=True)
            (local_b / "SKILL.md").write_text("# Skill B\n", encoding="utf-8")

            # Watch mode is eventual-consistent: first miss triggers background rescan.
            async def _new_skill_readable() -> bool:
                try:
                    added_contents = await client.read_resource("skill://local/skill-b/SKILL.md")
                    return getattr(added_contents[0], "text", "") == "# Skill B\n"
                except Exception:
                    return False

            assert await _eventually(_new_skill_readable)

            async def _new_skill_listed() -> bool:
                after_add = await client.list_resources()
                after_add_uris = sorted(str(resource.uri) for resource in after_add)
                return (
                    "skill://local/skill-a/SKILL.md" in after_add_uris
                    and "skill://local/skill-b/SKILL.md" in after_add_uris
                )

            assert await _eventually(_new_skill_listed)

            # Delete an existing skill and ensure it's no longer readable/listed.
            shutil.rmtree(local_a)

            async def _deleted_skill_unreadable() -> bool:
                try:
                    await client.read_resource("skill://local/skill-a/SKILL.md")
                    return False
                except Exception as exc:
                    return "Unknown resource" in str(exc)

            assert await _eventually(_deleted_skill_unreadable)

            async def _deleted_skill_unlisted() -> bool:
                after_delete = await client.list_resources()
                after_delete_uris = sorted(str(resource.uri) for resource in after_delete)
                return (
                    "skill://local/skill-a/SKILL.md" not in after_delete_uris
                    and "skill://local/skill-b/SKILL.md" in after_delete_uris
                )

            assert await _eventually(_deleted_skill_unlisted)

    try:
        asyncio.run(_run())
    finally:
        provider.close()
