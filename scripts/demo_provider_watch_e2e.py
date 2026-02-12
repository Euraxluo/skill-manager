"""
Minimal demo for NamespacedSkillsDirectoryProvider realtime behavior.

Run:
  uv run python scripts/demo_provider_watch_e2e.py
"""

import asyncio
import shutil
import tempfile
import sys
from pathlib import Path

from fastmcp import Client, FastMCP

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from providers.namespaced_skills import NamespacedSkillsDirectoryProvider


async def main() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        local_a = root / "local" / "skill-a"
        local_a.mkdir(parents=True, exist_ok=True)
        (local_a / "SKILL.md").write_text("# Skill A\n", encoding="utf-8")

        provider = NamespacedSkillsDirectoryProvider(
            root=root,
            watch_enabled=True,
            watch_rescan_interval_seconds=3600,
        )
        mcp = FastMCP("provider-watch-demo")
        mcp.add_provider(provider)

        try:
            async with Client(mcp) as client:
                resources = await client.list_resources()
                print("Initial resources:", [str(resource.uri) for resource in resources])

                local_b = root / "local" / "skill-b"
                local_b.mkdir(parents=True, exist_ok=True)
                (local_b / "SKILL.md").write_text("# Skill B\n", encoding="utf-8")

                added = await client.read_resource("skill://local/skill-b/SKILL.md")
                print("Read added skill:", getattr(added[0], "text", "")[:40])

                resources = await client.list_resources()
                print("After add:", [str(resource.uri) for resource in resources])

                shutil.rmtree(local_a)
                try:
                    await client.read_resource("skill://local/skill-a/SKILL.md")
                except Exception as exc:
                    print("Read deleted skill failed as expected:", exc)

                resources = await client.list_resources()
                print("After delete:", [str(resource.uri) for resource in resources])
        finally:
            provider.close()


if __name__ == "__main__":
    asyncio.run(main())
