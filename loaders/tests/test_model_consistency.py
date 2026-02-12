"""
测试 Skill 文件和装饰器的模型一致性

验证:
1. SKILL.md 文件可以正确解析为 SkillDefinition
2. @skill 装饰器定义的 skill 也是 SkillDefinition
3. 两种方式定义的 skill 具有相同的模型结构
"""
import pytest
import tempfile
from pathlib import Path
from loaders.models import SkillDefinition
from loaders.adapter import SkillMarkdownAdapter
from services.manager import SkillRegistry


class TestSkillModelConsistency:
    """测试 Skill 模型一致性"""
    
    @pytest.mark.asyncio
    async def test_markdown_skill_creates_valid_model(self):
        """测试 Markdown skill 创建有效的 SkillDefinition"""
        # 创建临时 SKILL.md
        with tempfile.TemporaryDirectory() as tmpdir:
            skill_dir = Path(tmpdir) / "test_calculator"
            skill_dir.mkdir(parents=True, exist_ok=True)
            skill_file = skill_dir / "SKILL.md"
            skill_file.write_text("""---
id: test_calculator
name: Calculator
description: A simple calculator
when_to_use: calculate math arithmetic
ttl: 5
---

# Calculator Skill

You are a calculator. Perform math operations.
""")
            
            # 使用 adapter 加载
            adapter = SkillMarkdownAdapter()
            skill = await adapter.load(skill_file)
            
            # 验证是 SkillDefinition 实例
            assert isinstance(skill, SkillDefinition)
            assert skill.id == "test_calculator"
            assert skill.name == "Calculator"
            assert skill.description == "A simple calculator"
            assert skill.when_to_use == "calculate math arithmetic"
            assert skill.ttl == 5
            assert "Calculator Skill" in skill.instruction

    
    @pytest.mark.asyncio
    async def test_markdown_skill_with_all_fields(self):
        """测试 Markdown skill 支持所有字段"""
        with tempfile.TemporaryDirectory() as tmpdir:
            skill_dir = Path(tmpdir) / "full_skill"
            skill_dir.mkdir(parents=True, exist_ok=True)
            skill_file = skill_dir / "SKILL.md"
            skill_file.write_text("""---
id: full_skill
name: Full Skill
version: "2.0"
description: A skill with all fields
context: production
agent: custom_agent
when_to_use: full test
allowed_tools:
  - tool1
  - tool2
params_override:
  param1: value1
ttl: 100
---

Full instruction text
""")
            
            adapter = SkillMarkdownAdapter()
            skill = await adapter.load(skill_file)
            
            # 验证所有字段
            assert skill.id == "full_skill"
            assert skill.name == "Full Skill"
            # version is backend-owned, frontmatter version is ignored by loader.
            assert skill.version == "1.0"
            assert skill.description == "A skill with all fields"
            assert skill.context == "production"
            assert skill.agent == "custom_agent"
            assert skill.when_to_use == "full test"
            assert skill.allowed_tools == ["tool1", "tool2"]
            assert skill.params_override == {"param1": "value1"}
            assert skill.ttl == 100
            assert skill.instruction == "Full instruction text"

    @pytest.mark.asyncio
    async def test_frontmatter_version_is_ignored(self):
        """前置定义中的 version 字段应被忽略，避免与后端版本状态漂移。"""
        with tempfile.TemporaryDirectory() as tmpdir:
            skill_dir = Path(tmpdir) / "version_ignored"
            skill_dir.mkdir(parents=True, exist_ok=True)
            skill_file = skill_dir / "SKILL.md"
            skill_file.write_text("""---
name: Version Ignored
version: "9.9.9"
description: test
when_to_use: test
---
Body
""")

            adapter = SkillMarkdownAdapter()
            skill = await adapter.load(skill_file)

            assert skill.version == "1.0"

    @pytest.mark.asyncio
    async def test_frontmatter_unknown_fields_are_ignored(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            skill_dir = Path(tmpdir) / "unknown_ignored"
            skill_dir.mkdir(parents=True, exist_ok=True)
            skill_file = skill_dir / "SKILL.md"
            skill_file.write_text("""---
name: Unknown Ignored
version: v2.0.0
license: MIT
metadata:
  foo: bar
description: demo
when_to_use: test
---
Body
""")

            adapter = SkillMarkdownAdapter()
            skill = await adapter.load(skill_file)

            dumped = skill.model_dump()
            assert "license" not in dumped
            assert "metadata" not in dumped
            assert skill.version == "1.0"
    
    @pytest.mark.asyncio
    async def test_field_aliases_work(self):
        """测试字段别名正常工作"""
        with tempfile.TemporaryDirectory() as tmpdir:
            skill_dir = Path(tmpdir) / "alias_test"
            skill_dir.mkdir(parents=True, exist_ok=True)
            skill_file = skill_dir / "SKILL.md"
            skill_file.write_text("""---
id: alias_test
name: Alias Test
description: Test aliases
when_to_use: test
allowed-tools:
  - tool1
params-override:
  key: value
---

Instruction
""")
            
            adapter = SkillMarkdownAdapter()
            skill = await adapter.load(skill_file)
            
            # 验证别名被正确转换
            assert skill.allowed_tools == ["tool1"]
            assert skill.params_override == {"key": "value"}


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
