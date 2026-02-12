"""
Tests for current download-status behavior in PriorityDownloadQueue.
"""

from typing import Dict, List

from loaders.s3.s3_loader import PriorityDownloadQueue


class _DummySummary:
    def __init__(self, skill_id: str, namespace: str = "default"):
        self.id = skill_id
        self.namespace = namespace


class _DummyLoader:
    def __init__(self):
        self._loaded: Dict[str, dict] = {}
        self._ids: List[str] = ["skill-a", "skill-b", "skill-c"]

    def list_skills(self):
        return [_DummySummary(skill_id) for skill_id in self._ids]

    def list_skill_ids(self):
        return list(self._ids)

    async def load_skill(self, skill_id: str, namespace: str = "default"):
        payload = {"id": skill_id}
        self._loaded[skill_id] = payload
        return payload


async def test_request_urgent_directly_serves_when_queue_not_running():
    loader = _DummyLoader()
    queue = PriorityDownloadQueue(loader)

    assert queue.running is False

    result = await queue.request_urgent("skill-a")

    assert result == {"id": "skill-a"}
    assert ("default", "skill-a") in queue.completed
    assert ("default", "skill-a") not in queue.in_progress


async def test_get_progress_reports_completed_and_total_counts():
    loader = _DummyLoader()
    queue = PriorityDownloadQueue(loader)

    await queue.request_urgent("skill-a")

    progress = queue.get_progress()
    assert progress["total"] == 3
    assert progress["completed"] == 1
    assert progress["in_progress"] == 0
    assert progress["queued"] == 0
    assert abs(progress["progress"] - (1.0 / 3.0)) < 1e-9


async def test_get_progress_reconciles_stale_completed_entries():
    loader = _DummyLoader()
    queue = PriorityDownloadQueue(loader)

    await queue.request_urgent("skill-a")
    await queue.request_urgent("skill-b")

    # Simulate index shrink after re-initialize/rebuild.
    loader._ids = ["skill-a"]

    progress = queue.get_progress()
    assert progress["total"] == 1
    assert progress["completed"] == 1
    assert progress["in_progress"] == 0
    assert progress["progress"] == 1.0
