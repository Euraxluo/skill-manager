import json

import pytest

from services.object_store import ObjectStore
from services.storage_backend import OssLikeSkillStorageBackend


class _PrefixStore(ObjectStore):
    """
    Minimal in-memory store with S3-like prefix matching semantics.
    """

    def __init__(self):
        self._data: dict[str, bytes] = {}

    async def exists(self, key: str) -> bool:
        return key in self._data

    async def put_text(self, key: str, content: str) -> None:
        self._data[key] = content.encode("utf-8")

    async def put_bytes(self, key: str, content: bytes) -> None:
        self._data[key] = content

    async def put_json(self, key: str, data: dict) -> None:
        self._data[key] = json.dumps(data).encode("utf-8")

    async def read_text(self, key: str) -> str:
        return self._data[key].decode("utf-8")

    async def read_bytes(self, key: str) -> bytes:
        return self._data[key]

    async def copy_object(self, src_key: str, dest_key: str) -> None:
        self._data[dest_key] = self._data[src_key]

    async def delete_prefix(self, prefix: str) -> None:
        for key in [k for k in self._data if k.startswith(prefix)]:
            self._data.pop(key, None)

    async def list_objects(self, prefix: str) -> list[str]:
        return sorted([k for k in self._data if k.startswith(prefix)])

    def location_for_key(self, key: str) -> str:
        return key


def _skill_md(name: str) -> str:
    return (
        "---\n"
        f"name: {name}\n"
        "description: test\n"
        "when-to-use: test\n"
        "---\n"
        "body\n"
    )


@pytest.mark.asyncio
async def test_list_skills_does_not_leak_prefix_overlapping_namespace():
    store = _PrefixStore()
    backend = OssLikeSkillStorageBackend(store)

    await store.put_text("skills/team/s-team/latest/SKILL.md", _skill_md("Team Skill"))
    await store.put_text("skills/team-a/s-teama/latest/SKILL.md", _skill_md("TeamA Skill"))
    await store.put_json("skills/team/s-team/latest/meta.json", {"version": "v1.0.0"})
    await store.put_json("skills/team-a/s-teama/latest/meta.json", {"version": "v1.0.0"})

    team_items = await backend.list_skills("team")
    assert [(item.namespace, item.id) for item in team_items] == [("team", "s-team")]
