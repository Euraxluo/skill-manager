from datetime import datetime, timezone

import pytest

from loaders.models import JournalAction, JournalDeletePayload, JournalEntry, JournalUpdatePayload


def _ts() -> datetime:
    return datetime.now(timezone.utc)


def test_journal_entry_update_requires_object_payload():
    with pytest.raises(Exception):
        JournalEntry(
            action=JournalAction.UPDATE,
            skill_id="demo",
            namespace="default",
            timestamp=_ts(),
            payload="bad-payload",
        )


def test_journal_entry_delete_requires_deleted_flag_payload():
    with pytest.raises(Exception):
        JournalEntry(
            action=JournalAction.DELETE,
            skill_id="demo",
            namespace="default",
            timestamp=_ts(),
            payload={},
        )


def test_journal_entry_payload_namespace_shadow_is_rejected():
    with pytest.raises(Exception):
        JournalEntry(
            action=JournalAction.UPDATE,
            skill_id="demo",
            namespace="default",
            timestamp=_ts(),
            payload={"namespace": "team-a"},
        )


def test_journal_entry_payload_dict_uses_delete_alias():
    entry = JournalEntry(
        action=JournalAction.DELETE,
        skill_id="demo",
        namespace="default",
        timestamp=_ts(),
        payload={"__deleted": True},
    )

    assert isinstance(entry.payload, JournalDeletePayload)
    assert entry.payload_dict() == {"__deleted": True}


def test_journal_entry_update_payload_is_typed():
    entry = JournalEntry(
        action=JournalAction.UPDATE,
        skill_id="demo",
        namespace="default",
        timestamp=_ts(),
        payload={
            "name": "Demo",
            "latest_version": "v1.0.0",
            "s3_key": "skills/default/demo/latest/SKILL.md",
        },
    )

    assert isinstance(entry.payload, JournalUpdatePayload)
    dumped = entry.payload_dict()
    assert dumped["name"] == "Demo"
    assert dumped["latest_version"] == "v1.0.0"
