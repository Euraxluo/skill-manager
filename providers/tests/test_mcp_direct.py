import asyncio
from pathlib import Path

from providers.namespaced_skills import NamespacedSkillsDirectoryProvider


def test_provider_methods_smoke(tmp_path: Path):
    skill_dir = tmp_path / "local" / "test-skill"
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text("# Test Skill\n", encoding="utf-8")

    provider = NamespacedSkillsDirectoryProvider(root=tmp_path, watch_enabled=False)

    templates = provider.list_resource_templates()
    assert isinstance(templates, list)

    resources = asyncio.run(provider.list_resources())
    assert isinstance(resources, list)
    assert len(resources) == 1

    resource = asyncio.run(provider.get_resource(str(resources[0].uri)))
    assert hasattr(resource, "mime_type")
