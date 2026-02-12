import pytest

from dsl import skill, tool
from services.manager import SkillRegistry
from loaders.adapter import SkillMarkdownAdapter

# 1. Define via Python DSL
# Define a dummy tool
@tool
def tool_a():
    """Dummy tool"""
    pass

@pytest.mark.asyncio
async def test_skill_structure_unification(tmp_path):
    # 1. Define via Python DSL (Inside test to ensure fresh registration)
    @skill(
        name="unification_test_py",
        version="1.0",
        # description="Test Skill",  <-- Removed, uses docstring
        when_to_use="testing",
        allowed_tools=[tool_a], # Use the callable, not string
        ttl=5
    )
    class PySkill:
        """This is the instruction.""" # Matches MD content
        pass

    # 2. Define via Markdown
    MD_CONTENT = """---
name: unification_test_md
version: "1.0"
description: Test Skill
when_to_use: testing
allowed-tools:
  - tool_a
ttl: 5
---
This is the instruction."""

    # A. Register Python Skill (Auto-registered by decorator above)
    py_def = SkillRegistry.get("unification_test_py")
    assert py_def is not None
    
    # B. Load Markdown Skill using Adapter
    md_dir = tmp_path / "unification_test_md"
    md_dir.mkdir(parents=True, exist_ok=True)
    md_file = md_dir / "SKILL.md"
    md_file.write_text(MD_CONTENT, encoding="utf-8")
    
    adapter = SkillMarkdownAdapter()
    md_def = await adapter.load(md_file)
    SkillRegistry.register(md_def)
    
    # C. Compare
    print(f"\nPython Skill: {py_def}")
    print(f"Markdown Skill: {md_def}")
    
    assert py_def.version == md_def.version
    # Note: DSL uses docstring for both description (truncated) and instruction
    # MD uses YAML for description, Body for instruction
    # So we compare instruction primarily
    assert py_def.instruction.strip() == md_def.instruction.strip()
    assert py_def.when_to_use == md_def.when_to_use
    
    # Compare tool names (DSL has objects, MD has strings)
    py_tool_names = [t.__name__ if callable(t) else str(t) for t in py_def.allowed_tools]
    md_tool_names = md_def.allowed_tools # MD loader keeps them as strings
    assert py_tool_names == md_tool_names
    
    assert py_def.ttl == md_def.ttl
    assert py_def.instruction.strip() == md_def.instruction.strip()
    
    # Only ID differs (intentionally)
    assert py_def.id == "unification_test_py"
    assert md_def.id == "unification_test_md"
