"""
E2E (End-to-End) 集成测试

测试完整的 Skill 生命周期:
1. 从文件系统加载 skills
2. 注册到 SkillRegistry
3. 路由匹配
4. 激活 skill
5. TTL 管理
6. 停用 skill
"""
import pytest
import tempfile
import os
from pathlib import Path
from loaders import FilesystemSkillLoader
from loaders.registry import LoaderRegistry
from services.manager import (
    SkillRegistry,
    MCPRegistry,
    SkillManager,
    SkillRouter
)

if os.getenv("RUN_SERVICES_LIFECYCLE_E2E_TESTS", "0") != "1":
    pytest.skip(
        "Skipping lifecycle E2E tests. Set RUN_SERVICES_LIFECYCLE_E2E_TESTS=1 to enable.",
        allow_module_level=True,
    )


class TestE2ESkillLifecycle:
    """测试完整的 Skill 生命周期"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """每个测试前清空所有注册表"""
        SkillRegistry.clear()
        MCPRegistry.clear()
        LoaderRegistry._loaders.clear()
        SkillManager.reset()
        yield
        SkillRegistry.clear()
        MCPRegistry.clear()
        LoaderRegistry._loaders.clear()
        SkillManager.reset()

    @staticmethod
    def _register_router_skills(skills):
        class _FakeLoader:
            def __init__(self, items):
                self._items = list(items)

            async def sync_to_local(self, target_dir):
                return 0

            def list_skills(self):
                return self._items

            async def load_skill(self, skill_id, namespace: str = "default"):
                for item in self._items:
                    if item.id == skill_id:
                        return item
                return None

            async def get_version_history(self, skill_id: str, namespace: str = "default"):
                return []

        LoaderRegistry.register("test_lifecycle_loader", _FakeLoader(skills), "default")
    
    @pytest.mark.asyncio
    async def test_complete_lifecycle_markdown_skill(self):
        """测试 Markdown skill 的完整生命周期"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            
            # === 步骤 1: 创建 skill 文件 ===
            (base / "calculator" / "SKILL.md").parent.mkdir()
            (base / "calculator" / "SKILL.md").write_text("""---
id: calculator
name: Calculator
description: A simple calculator
when_to_use: calculate math arithmetic numbers
ttl: 3
---

# Calculator Skill

You are a calculator. Perform math operations.
""")
            
            # === 步骤 2: 加载 skill ===
            loader = FilesystemSkillLoader()
            skills = await loader.load_from_directory(str(base), recursive=True)
            for s in skills:
                SkillRegistry.register(s)
            self._register_router_skills(skills)
            
            assert len(skills) == 1
            assert skills[0].id == "calculator"
            
            # === 步骤 3: 验证自动注册 ===
            registered_skill = SkillRegistry.get("calculator")
            assert registered_skill is not None
            assert registered_skill.name == "Calculator"
            
            # === 步骤 4: 路由匹配 ===
            matched_id = await SkillRouter.match_skill("I need to calculate 2 + 2", namespace="default")
            assert matched_id == "calculator"
            
            # === 步骤 5: 激活 skill ===
            session_id = "test_session_1"
            await SkillManager.activate(session_id, "calculator", namespace="default")
            
            active_skill = SkillManager.get_active(session_id)
            assert active_skill is not None
            assert active_skill.id == "calculator"
            
            # === 步骤 6: TTL 管理 ===
            # TTL = 3 -> 2
            expired = await SkillManager.decrement_ttl(session_id)
            assert not expired
            assert SkillManager.get_active(session_id) is not None
            
            # TTL = 2 -> 1
            expired = await SkillManager.decrement_ttl(session_id)
            assert not expired
            
            # TTL = 1 -> 0 (过期)
            expired = await SkillManager.decrement_ttl(session_id)
            assert expired
            
            # === 步骤 7: 验证自动停用 ===
            assert SkillManager.get_active(session_id) is None
    
    @pytest.mark.asyncio
    async def test_multi_skill_workflow(self):
        """测试多个 skills 的工作流程"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            
            # === 创建多个 skills ===
            (base / "calculator" / "SKILL.md").parent.mkdir()
            (base / "calculator" / "SKILL.md").write_text("""---
id: calculator
name: Calculator
description: Math calculator
when_to_use: calculate math
ttl: 5
---
Calculator skill
""")
            
            (base / "translator" / "SKILL.md").parent.mkdir()
            (base / "translator" / "SKILL.md").write_text("""---
id: translator
name: Translator
description: Language translator
when_to_use: translate language
ttl: 5
---
Translator skill
""")
            
            (base / "weather" / "SKILL.md").parent.mkdir()
            (base / "weather" / "SKILL.md").write_text("""---
id: weather
name: Weather
description: Weather information
when_to_use: weather forecast temperature
ttl: 5
---
Weather skill
""")
            
            # === 加载所有 skills ===
            loader = FilesystemSkillLoader()
            skills = await loader.load_from_directory(str(base), recursive=True)
            for s in skills:
                SkillRegistry.register(s)
            self._register_router_skills(skills)
            
            assert len(skills) == 3
            skill_ids = {s.id for s in skills}
            assert skill_ids == {"calculator", "translator", "weather"}
            
            # === 测试路由到不同的 skills ===
            calc_match = await SkillRouter.match_skill("I need to calculate something", namespace="default")
            assert calc_match == "calculator"
            
            trans_match = await SkillRouter.match_skill("Please translate this", namespace="default")
            assert trans_match == "translator"
            
            weather_match = await SkillRouter.match_skill("What's the weather today?", namespace="default")
            assert weather_match == "weather"
            
            # === 测试多个 session ===
            await SkillManager.activate("session1", "calculator", namespace="default")
            await SkillManager.activate("session2", "translator", namespace="default")
            await SkillManager.activate("session3", "weather", namespace="default")
            
            assert SkillManager.get_active("session1").id == "calculator"
            assert SkillManager.get_active("session2").id == "translator"
            assert SkillManager.get_active("session3").id == "weather"
            
            # === 测试 session 隔离 ===
            await SkillManager.deactivate("session1")
            assert SkillManager.get_active("session1") is None
            assert SkillManager.get_active("session2") is not None
            assert SkillManager.get_active("session3") is not None
    
    @pytest.mark.asyncio
    async def test_skill_switching(self):
        """测试在同一 session 中切换 skills"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            
            # 创建两个 skills
            (base / "skill1" / "SKILL.md").parent.mkdir()
            (base / "skill1" / "SKILL.md").write_text("""---
id: skill1
name: Skill 1
description: First skill
when_to_use: first
ttl: 5
---
Skill 1
""")
            
            (base / "skill2" / "SKILL.md").parent.mkdir()
            (base / "skill2" / "SKILL.md").write_text("""---
id: skill2
name: Skill 2
description: Second skill
when_to_use: second
ttl: 5
---
Skill 2
""")
            
            # 加载
            loader = FilesystemSkillLoader()
            skills = await loader.load_from_directory(str(base), recursive=True)
            for s in skills:
                SkillRegistry.register(s)
            
            session_id = "switching_session"
            
            # === 激活第一个 skill ===
            await SkillManager.activate(session_id, "skill1", namespace="default")
            assert SkillManager.get_active(session_id).id == "skill1"
            
            # === 切换到第二个 skill ===
            await SkillManager.activate(session_id, "skill2", namespace="default")
            assert SkillManager.get_active(session_id).id == "skill2"
            
            # === 验证第一个被替换 ===
            active = SkillManager.get_active(session_id)
            assert active.id == "skill2"
    
    @pytest.mark.asyncio
    async def test_skill_with_infinite_ttl(self):
        """测试无限 TTL 的 skill"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            
            (base / "persistent_skill" / "SKILL.md").parent.mkdir(parents=True, exist_ok=True)
            (base / "persistent_skill" / "SKILL.md").write_text("""---
id: persistent_skill
name: Persistent Skill
description: Never expires
when_to_use: persistent
ttl: -1
---
Persistent skill
""")
            
            loader = FilesystemSkillLoader()
            skills = await loader.load_from_directory(str(base), recursive=True)
            for s in skills:
                SkillRegistry.register(s)
            
            session_id = "persistent_session"
            await SkillManager.activate(session_id, "persistent_skill", namespace="default")
            
            # === 多次递减 TTL,不应该过期 ===
            for i in range(100):
                expired = await SkillManager.decrement_ttl(session_id)
                assert not expired, f"Should not expire at iteration {i}"
            
            # === 验证仍然活跃 ===
            assert SkillManager.get_active(session_id) is not None


class TestE2EErrorHandling:
    """测试 E2E 错误处理"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        SkillRegistry.clear()
        LoaderRegistry._loaders.clear()
        SkillManager.reset()
        yield
        SkillRegistry.clear()
        LoaderRegistry._loaders.clear()
        SkillManager.reset()
    
    @pytest.mark.asyncio
    async def test_activate_nonexistent_skill(self):
        """测试激活不存在的 skill"""
        with pytest.raises(ValueError, match="not found"):
            await SkillManager.activate("session1", "nonexistent_skill", namespace="default")
    

    
    @pytest.mark.asyncio
    async def test_invalid_skill_file(self):
        """测试加载无效的 skill 文件"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            
            # 创建无效的 SKILL.md
            (base / "SKILL.md").write_text("""---
invalid yaml syntax: [
---
Content
""")
            
            loader = FilesystemSkillLoader()
            skills = await loader.load_from_directory(str(base))
            
            # 应该跳过无效文件
            assert len(skills) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
