"""
Tests for the current in-service plugin facade (no-op implementation).
"""

from loaders.models import SkillDefinition
from services.manager import HookPoint, PluginSystem, SkillManager, SkillRegistry


class DummyInput:
    def __init__(self, value: str):
        self.value = value


async def test_plugin_trigger_returns_initial_output_when_provided():
    input_data = DummyInput("in")
    initial_output = {"value": "out"}

    result = await PluginSystem.trigger(HookPoint.SKILL_BEFORE_ACTIVATE, input_data, initial_output)

    assert result == initial_output


async def test_plugin_trigger_returns_input_data_without_initial_output():
    input_data = DummyInput("in")

    result = await PluginSystem.trigger(HookPoint.SKILL_AFTER_ACTIVATE, input_data)

    assert result is input_data


async def test_skill_manager_flow_is_stable_with_noop_plugin_system():
    SkillRegistry.clear()
    SkillManager.reset()

    skill = SkillDefinition(
        id="plugin-flow-skill",
        namespace="default",
        name="Plugin Flow Skill",
        description="test",
        instruction="do things",
        ttl=1,
    )
    SkillRegistry.register(skill)

    await SkillManager.activate("session-1", "plugin-flow-skill", namespace="default")
    active = SkillManager.get_active("session-1")
    assert active is not None
    assert active.id == "plugin-flow-skill"

    expired = await SkillManager.decrement_ttl("session-1")
    assert expired is True
    assert SkillManager.get_active("session-1") is None
