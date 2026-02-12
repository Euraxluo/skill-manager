import io
import json

import pytest

from services.compactor import JournalCompactor


class _FakePaginator:
    def __init__(self, pages):
        self._pages = pages

    def paginate(self, Bucket: str, Prefix: str, Delimiter: str = "/"):
        return self._pages


class _FakeS3Client:
    def __init__(self, objects, pages):
        self._objects = objects
        self._pages = pages
        self.put_calls = []
        self.copy_calls = []
        self.delete_calls = []

    def get_object(self, Bucket: str, Key: str):
        if Key not in self._objects:
            raise KeyError(Key)
        return {"Body": io.BytesIO(self._objects[Key])}

    def get_paginator(self, name: str):
        assert name == "list_objects_v2"
        return _FakePaginator(self._pages)

    def put_object(self, **kwargs):
        self.put_calls.append(kwargs)

    def copy_object(self, **kwargs):
        self.copy_calls.append(kwargs)

    def delete_object(self, **kwargs):
        self.delete_calls.append(kwargs)


class _FakeLoader:
    def __init__(self, s3_client):
        self.s3_client = s3_client
        self.bucket_name = "bucket"
        self.prefix = ""


@pytest.mark.asyncio
async def test_compactor_skips_invalid_journal_and_continues():
    snapshot = {
        "version": "1",
        "generated_at": "2026-01-01T00:00:00Z",
        "total_skills": 0,
        "skills": [],
    }
    journals = {
        "system/journal/1_bad.json": {
            "action": "update",
            "skill_id": "demo",
            "namespace": "default",
            "timestamp": "2026-01-02T00:00:00Z",
            "payload": {
                "latest_version": ["bad-type"],
            },
        },
        "system/journal/2_good.json": {
            "action": "update",
            "skill_id": "demo",
            "namespace": "default",
            "timestamp": "2026-01-03T00:00:00Z",
            "payload": {
                "name": "Demo",
                "description": "desc",
                "when_to_use": "use",
                "tags": [],
                "latest_version": "v1.0.0",
                "s3_key": "skills/default/demo/latest/SKILL.md",
                "updated_at": "2026-01-03T00:00:00Z",
            },
        },
    }
    objects = {
        "system/index_snapshot.json": json.dumps(snapshot).encode("utf-8"),
        **{k: json.dumps(v).encode("utf-8") for k, v in journals.items()},
    }
    pages = [
        {
            "Contents": [
                {"Key": "system/journal/1_bad.json"},
                {"Key": "system/journal/2_good.json"},
            ]
        }
    ]
    fake_s3 = _FakeS3Client(objects=objects, pages=pages)
    loader = _FakeLoader(fake_s3)
    compactor = JournalCompactor(loader)

    processed_count = await compactor.compact()

    assert processed_count == 1
    assert len(fake_s3.put_calls) == 1  # new snapshot written
    copied = [call["CopySource"]["Key"] for call in fake_s3.copy_calls]
    assert copied == ["system/journal/2_good.json"]
    deleted = [call["Key"] for call in fake_s3.delete_calls]
    assert deleted == ["system/journal/2_good.json"]


@pytest.mark.asyncio
async def test_compactor_preserves_same_skill_id_across_namespaces():
    snapshot = {
        "version": "1",
        "generated_at": "2026-01-01T00:00:00Z",
        "total_skills": 2,
        "skills": [
            {
                "id": "same",
                "name": "Default Same",
                "namespace": "default",
                "description": "d",
                "when_to_use": "u",
                "tags": [],
                "latest_version": "v1.0.0",
                "s3_key": "skills/default/same/latest/SKILL.md",
                "updated_at": "2026-01-01T00:00:00Z",
            },
            {
                "id": "same",
                "name": "Team Same",
                "namespace": "team-a",
                "description": "d",
                "when_to_use": "u",
                "tags": [],
                "latest_version": "v1.0.0",
                "s3_key": "skills/team-a/same/latest/SKILL.md",
                "updated_at": "2026-01-01T00:00:00Z",
            },
        ],
    }
    journal = {
        "action": "update",
        "skill_id": "x",
        "namespace": "default",
        "timestamp": "2026-01-02T00:00:00Z",
        "payload": {
            "name": "X",
            "description": "dx",
            "when_to_use": "ux",
            "tags": [],
            "latest_version": "v1.0.0",
            "s3_key": "skills/default/x/latest/SKILL.md",
            "updated_at": "2026-01-02T00:00:00Z",
        },
    }
    objects = {
        "system/index_snapshot.json": json.dumps(snapshot).encode("utf-8"),
        "system/journal/1_update.json": json.dumps(journal).encode("utf-8"),
    }
    pages = [{"Contents": [{"Key": "system/journal/1_update.json"}]}]
    fake_s3 = _FakeS3Client(objects=objects, pages=pages)
    loader = _FakeLoader(fake_s3)
    compactor = JournalCompactor(loader)

    processed_count = await compactor.compact()
    assert processed_count == 1
    assert len(fake_s3.put_calls) == 1

    snapshot_payload = json.loads(fake_s3.put_calls[0]["Body"])
    assert snapshot_payload["total_skills"] == 3
    id_namespace_pairs = {(item["id"], item["namespace"]) for item in snapshot_payload["skills"]}
    assert ("same", "default") in id_namespace_pairs
    assert ("same", "team-a") in id_namespace_pairs
    assert ("x", "default") in id_namespace_pairs
