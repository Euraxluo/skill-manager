"""
测试 manager.py 中的所有核心功能

包括:
- SkillRegistry
- MCPRegistry
- SkillManager
- SkillRouter
"""
import pytest
from loaders.registry import LoaderRegistry
from services.manager import (
    SkillRegistry,
    MCPRegistry,
    SkillManager,
    SkillRouter
)
from loaders.models import SkillDefinition, SkillMatch
import services.skill as skill_module


# 辅助函数:创建测试用的 SkillDefinition
def create_test_skill(
    skill_id: str,
    name: str = "Test Skill",
    description: str = "A test skill",
    when_to_use: str = "test",
    instruction: str = "Test instruction",
    ttl: int = 5
) -> SkillDefinition:
    """创建测试用的 SkillDefinition"""
    return SkillDefinition(
        id=skill_id,
        namespace="default",
        name=name,
        description=description,
        when_to_use=when_to_use,
        instruction=instruction,
        location="/test/path",
        ttl=ttl
    )


class TestSkillRegistry:
    """测试 SkillRegistry"""
    
    def setup_method(self):
        """每个测试前清空注册表"""
        SkillRegistry.clear()
    
    def test_register_and_get(self):
        """测试注册和获取 skill"""
        skill = create_test_skill("test_skill", name="Test Skill")
        
        # 注册
        SkillRegistry.register(skill)
        
        # 获取
        retrieved = SkillRegistry.get("test_skill")
        assert retrieved is not None
        assert retrieved.id == "test_skill"
        assert retrieved.name == "Test Skill"
    
    def test_get_nonexistent(self):
        """测试获取不存在的 skill"""
        result = SkillRegistry.get("nonexistent")
        assert result is None
    
    def test_list_skills(self):
        """测试列出所有 skills"""
        skill1 = create_test_skill("skill1", name="Skill 1")
        skill2 = create_test_skill("skill2", name="Skill 2")
        
        SkillRegistry.register(skill1)
        SkillRegistry.register(skill2)
        
        skills = SkillRegistry.list_skills()
        assert len(skills) == 2
        assert any(s.id == "skill1" for s in skills)
        assert any(s.id == "skill2" for s in skills)
    
    def test_register_duplicate(self):
        """测试注册重复的 skill (应该覆盖)"""
        skill1 = create_test_skill("duplicate", name="First")
        skill2 = create_test_skill("duplicate", name="Second")
        
        SkillRegistry.register(skill1)
        SkillRegistry.register(skill2)
        
        retrieved = SkillRegistry.get("duplicate")
        assert retrieved.name == "Second"
    
    def test_clear(self):
        """测试清空注册表"""
        skill = create_test_skill("test")
        
        SkillRegistry.register(skill)
        assert len(SkillRegistry.list_skills()) == 1
        
        SkillRegistry.clear()
        assert len(SkillRegistry.list_skills()) == 0


class TestMCPRegistry:
    """测试 MCPRegistry"""
    
    def setup_method(self):
        """每个测试前清空注册表"""
        MCPRegistry.clear()
    
    def test_register_and_get(self):
        """测试注册和获取 MCP"""
        # 创建一个模拟的 MCP 对象
        mock_mcp = type('MockMCP', (), {'name': 'test_mcp'})()
        
        MCPRegistry.register("test_mcp", mock_mcp)
        
        retrieved = MCPRegistry.get("test_mcp")
        assert retrieved is not None
        assert retrieved.name == 'test_mcp'
    
    def test_get_nonexistent(self):
        """测试获取不存在的 MCP"""
        result = MCPRegistry.get("nonexistent")
        assert result is None
    
    def test_get_all(self):
        """测试获取所有 MCP"""
        mock_mcp1 = type('MockMCP1', (), {'name': 'mcp1'})()
        mock_mcp2 = type('MockMCP2', (), {'name': 'mcp2'})()
        
        MCPRegistry.register("mcp1", mock_mcp1)
        MCPRegistry.register("mcp2", mock_mcp2)
        
        all_mcps = MCPRegistry.get_all()
        assert len(all_mcps) == 2
        assert "mcp1" in all_mcps
        assert "mcp2" in all_mcps
    
    def test_register_duplicate(self):
        """测试注册重复的 MCP (应该跳过)"""
        mock_mcp1 = type('MockMCP1', (), {'name': 'first'})()
        mock_mcp2 = type('MockMCP2', (), {'name': 'second'})()
        
        MCPRegistry.register("duplicate", mock_mcp1)
        MCPRegistry.register("duplicate", mock_mcp2)
        
        retrieved = MCPRegistry.get("duplicate")
        # 应该保留第一个
        assert retrieved.name == 'first'
    
    def test_clear(self):
        """测试清空注册表"""
        mock_mcp = type('MockMCP', (), {'name': 'test'})()
        
        MCPRegistry.register("test", mock_mcp)
        assert len(MCPRegistry.get_all()) == 1
        
        MCPRegistry.clear()
        assert len(MCPRegistry.get_all()) == 0


class TestSkillManager:
    """测试 SkillManager"""
    
    def setup_method(self):
        """每个测试前清空"""
        SkillRegistry.clear()
        SkillManager.reset()
    
    @pytest.mark.asyncio
    async def test_activate_skill(self):
        """测试激活 skill"""
        skill = create_test_skill("calculator", name="Calculator", ttl=5)
        SkillRegistry.register(skill)
        
        await SkillManager.activate("session1", "calculator", namespace="default")
        
        active = SkillManager.get_active("session1")
        assert active is not None
        assert active.id == "calculator"
    
    @pytest.mark.asyncio
    async def test_activate_nonexistent_skill(self):
        """测试激活不存在的 skill"""
        with pytest.raises(ValueError, match="not found"):
            await SkillManager.activate("session1", "nonexistent", namespace="default")

    @pytest.mark.asyncio
    async def test_activate_with_namespace_aware_loader_signature(self):
        """支持 load_skill(skill_id, namespace) 风格 loader（如 LoaderRegistry 适配层）。"""
        class NamespaceAwareLoader:
            async def load_skill(self, skill_id, namespace="default"):
                if skill_id == "remote-skill" and namespace == "team-a":
                    return create_test_skill("remote-skill", name="Remote Skill")
                return None

        SkillManager.set_loader(NamespaceAwareLoader())
        await SkillManager.activate("session-x", "remote-skill", namespace="team-a")

        active = SkillManager.get_active("session-x")
        assert active is not None
        assert active.id == "remote-skill"

    @pytest.mark.asyncio
    async def test_activate_with_loader_registry_compatibility(self):
        """SkillManager 注入 LoaderRegistry 时也能按 namespace 懒加载。"""
        LoaderRegistry._loaders.clear()

        skill = create_test_skill("registry-skill", name="Registry Skill")

        class _FakeLoader:
            async def sync_to_local(self, target_dir):  # pragma: no cover - not used in this test
                return 0

            def list_skills(self):
                return [skill]

            async def load_skill(self, skill_id, namespace: str = "default"):
                return skill if skill_id == "registry-skill" else None

            async def get_version_history(self, skill_id: str, namespace: str = "default"):
                return []

        LoaderRegistry.register("registry_loader", _FakeLoader(), "team-a")
        SkillManager.set_loader(LoaderRegistry)

        await SkillManager.activate("session-reg", "registry-skill", namespace="team-a")

        active = SkillManager.get_active("session-reg")
        assert active is not None
        assert active.id == "registry-skill"

    @pytest.mark.asyncio
    async def test_activate_does_not_mask_internal_typeerror_from_loader(self):
        """loader 内部 TypeError 应原样抛出，不应被签名兼容逻辑吞掉/改写。"""
        class BrokenLoader:
            async def load_skill(self, skill_id, namespace):
                raise TypeError("internal loader type error")

        SkillManager.set_loader(BrokenLoader())

        with pytest.raises(TypeError, match="internal loader type error"):
            await SkillManager.activate("session-err", "x", namespace="default")
    
    def test_get_active_no_skill(self):
        """测试获取未激活的 session"""
        active = SkillManager.get_active("session_without_skill")
        assert active is None
    
    @pytest.mark.asyncio
    async def test_decrement_ttl(self):
        """测试递减 TTL"""
        skill = create_test_skill("test", ttl=3)
        SkillRegistry.register(skill)
        
        await SkillManager.activate("session1", "test", namespace="default")
        
        # TTL = 3 -> 2
        expired = await SkillManager.decrement_ttl("session1")
        assert not expired
        
        # TTL = 2 -> 1
        expired = await SkillManager.decrement_ttl("session1")
        assert not expired
        
        # TTL = 1 -> 0 (过期)
        expired = await SkillManager.decrement_ttl("session1")
        assert expired
        
        # Skill 应该已被移除
        active = SkillManager.get_active("session1")
        assert active is None
    
    @pytest.mark.asyncio
    async def test_infinite_ttl(self):
        """测试无限 TTL (-1)"""
        skill = create_test_skill("test", ttl=-1)
        SkillRegistry.register(skill)
        
        await SkillManager.activate("session1", "test", namespace="default")
        
        # 多次递减,不应该过期
        for _ in range(10):
            expired = await SkillManager.decrement_ttl("session1")
            assert not expired
        
        active = SkillManager.get_active("session1")
        assert active is not None
    
    @pytest.mark.asyncio
    async def test_deactivate(self):
        """测试手动停用 skill"""
        skill = create_test_skill("test", ttl=5)
        SkillRegistry.register(skill)
        
        await SkillManager.activate("session1", "test", namespace="default")
        assert SkillManager.get_active("session1") is not None
        
        await SkillManager.deactivate("session1", reason="manual")
        assert SkillManager.get_active("session1") is None
    
    @pytest.mark.asyncio
    async def test_multiple_sessions(self):
        """测试多个 session"""
        skill1 = create_test_skill("skill1", name="Skill 1")
        skill2 = create_test_skill("skill2", name="Skill 2")
        SkillRegistry.register(skill1)
        SkillRegistry.register(skill2)
        
        await SkillManager.activate("session1", "skill1", namespace="default")
        await SkillManager.activate("session2", "skill2", namespace="default")
        
        assert SkillManager.get_active("session1").id == "skill1"
        assert SkillManager.get_active("session2").id == "skill2"


class TestSkillRouter:
    """测试 SkillRouter"""
    
    def setup_method(self):
        """每个测试前清空注册表"""
        SkillRegistry.clear()
        SkillManager.reset()
        LoaderRegistry._loaders.clear()
    
    @pytest.mark.asyncio
    async def test_match_skill_simple(self, monkeypatch):
        """测试简单的关键词匹配"""
        skill = create_test_skill(
            "calculator",
            name="Calculator",
            when_to_use="calculate math arithmetic"
        )
        SkillRegistry.register(skill)

        class _FakeLoader:
            async def sync_to_local(self, target_dir):  # pragma: no cover - not used in this test
                return 0

            def list_skills(self):
                return [skill]

            async def load_skill(self, skill_id, namespace: str = "default"):
                return skill if skill_id == "calculator" else None

            async def get_version_history(self, skill_id: str, namespace: str = "default"):
                return []

        LoaderRegistry.register("test_router_loader", _FakeLoader(), "default")

        # 应该匹配
        # Force legacy keyword fallback path for deterministic unit behavior.
        monkeypatch.setattr(
            SkillRouter,
            "_ensure_engines",
            classmethod(lambda cls: (False, False)),
        )
        result = await SkillRouter.match_skill("I need to calculate 2 + 2", namespace="default")
        assert result == "calculator"
        
        result = await SkillRouter.match_skill("Can you help me with some math?", namespace="default")
        assert result == "calculator"

    @pytest.mark.asyncio
    async def test_match_skill_backend_fallback_for_backend_only_skill(self, monkeypatch):
        monkeypatch.setattr(
            SkillRouter,
            "_ensure_engines",
            classmethod(lambda cls: (False, False)),
        )
        monkeypatch.setattr(LoaderRegistry, "get_skills_by_namespace", classmethod(lambda cls: {}))

        class _FakeService:
            async def search_skills(self, query: str, namespace: str, limit: int = 1):
                return [
                    SkillMatch(
                        skill_id="backend-only",
                        name="Backend Only",
                        description="from backend",
                        score=0.99,
                        when_to_use="backend fallback",
                        required_tools=[],
                        namespace=namespace,
                    )
                ]

        monkeypatch.setattr(skill_module, "_service_instance", _FakeService(), raising=False)

        result = await SkillRouter.match_skill("backend fallback", namespace="team-x")
        assert result == "backend-only"
    



if __name__ == "__main__":
    # 运行测试
    pytest.main([__file__, "-v"])
