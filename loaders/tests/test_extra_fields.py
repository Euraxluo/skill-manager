import pytest
from loaders.adapter import SkillMarkdownAdapter

@pytest.mark.asyncio
async def test_extra_fields_in_markdown(tmp_path):
    md_content = """---
name: extra_fields_test
description: Test Desc
extra_param_1: value1
extra_param_2: 123
nested_extra:
  key: value
---
Instruction text
"""
    skill_dir = tmp_path / "extra_fields_test"
    skill_dir.mkdir(parents=True, exist_ok=True)
    md_path = skill_dir / "SKILL.md"
    md_path.write_text(md_content, encoding="utf-8")
    
    adapter = SkillMarkdownAdapter()
    skill = await adapter.load(md_path)
    
    assert skill is not None
    assert skill.id == "extra_fields_test"
    # Verify undefined frontmatter fields are ignored
    dumped = skill.model_dump()
    assert "extra_param_1" not in dumped
    assert "extra_param_2" not in dumped
    assert "nested_extra" not in dumped
    
    # Verify standard fields
    assert skill.instruction.strip() == "Instruction text"
