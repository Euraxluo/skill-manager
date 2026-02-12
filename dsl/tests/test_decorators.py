import asyncio
import inspect
import sys

import pytest
from fastmcp import Client

from dsl import guard, prompt, resource, skill, tool
from dsl.decorators import _is_class_method
from services.manager import MCPRegistry, SkillRegistry


def _run(coro):
    return asyncio.run(coro)


def setup_function():
    SkillRegistry.clear()
    MCPRegistry.clear()
    module = sys.modules[__name__]
    for attr in (
        "mcp",
        "DemoSkillExec_mcp",
        "NamingSkillExec_mcp",
        "DecoratorOrderSkillExec_mcp",
    ):
        if hasattr(module, attr):
            delattr(module, attr)


class DummyRemoteTool:
    def __init__(self, server_name: str, tool_name: str):
        self.server_name = server_name
        self.tool_name = tool_name


class MissingToolNameRemoteTool:
    def __init__(self, server_name: str):
        self.server_name = server_name


class ModuleLevelClass:
    def method(self):
        return "ok"


def test_module_level_tool_registration():
    def ping(name: str = "world"):
        return f"pong {name}"

    ping.__qualname__ = "ping"
    ping = tool(ping)

    mcp = next(iter(MCPRegistry.get_all().values()))
    assert hasattr(sys.modules[__name__], "mcp")

    async def _assert():
        async with Client(mcp) as client:
            tools = await client.list_tools()
            assert "ping" in [item.name for item in tools]
            result = await client.call_tool("ping", {"name": "dsl"})
            assert result.content[0].text == "pong dsl"

    _run(_assert())


def test_module_level_prompt_registration():
    @prompt(name="hello_prompt")
    def hello(name: str = "world"):
        return f"hello {name}"

    mcp = next(iter(MCPRegistry.get_all().values()))

    async def _assert():
        async with Client(mcp) as client:
            prompts = await client.list_prompts()
            assert "hello_prompt" in [item.name for item in prompts]
            result = await client.get_prompt("hello_prompt", {"name": "dsl"})
            assert result.messages[0].content.text == "hello dsl"

    _run(_assert())


def test_module_level_resource_registration():
    @resource(uri="resource://demo", name="demo_resource")
    def get_resource():
        return "demo"

    mcp = next(iter(MCPRegistry.get_all().values()))

    async def _assert():
        async with Client(mcp) as client:
            resources = await client.list_resources()
            assert "demo_resource" in [item.name for item in resources]
            result = await client.read_resource("resource://demo")
            assert result[0].text == "demo"

    _run(_assert())


def test_skill_class_level_tool_prompt_resource_registration():
    ns = {"skill": skill, "tool": tool, "prompt": prompt, "resource": resource}
    exec(
        """
@skill(name="demo_skill", when_to_use="demo", ttl=3, version="1.2")
class DemoSkillExec:
    \"\"\"Demo instruction\"\"\"

    @staticmethod
    @tool
    def local_tool():
        return "ok"

    @classmethod
    @tool
    def class_tool(cls):
        return "class-ok"

    @prompt(name="demo_prompt")
    def local_prompt(self):
        return "prompt"

    @resource(uri="resource://demo/local", name="demo_resource")
    def local_resource(self):
        return "resource"
""",
        globals(),
        ns,
    )

    skill_def = SkillRegistry.get("demo_skill")
    assert skill_def is not None
    assert skill_def.id == "demo_skill"
    assert skill_def.version == "1.2"
    assert skill_def.ttl == 3
    assert skill_def.when_to_use == "demo"
    assert "Demo instruction" in skill_def.instruction
    assert len(skill_def.allowed_tools) == 2

    mcp = getattr(sys.modules[__name__], "DemoSkillExec_mcp")

    async def _assert():
        async with Client(mcp) as client:
            tools = await client.list_tools()
            prompts = await client.list_prompts()
            resources = await client.list_resources()

            assert "local_tool" in [item.name for item in tools]
            assert "class_tool" in [item.name for item in tools]
            assert "demo_prompt" in [item.name for item in prompts]
            assert "demo_resource" in [item.name for item in resources]

            tool_result = await client.call_tool("local_tool", {})
            assert tool_result.content[0].text == "ok"
            class_tool_result = await client.call_tool("class_tool", {})
            assert class_tool_result.content[0].text == "class-ok"
            prompt_result = await client.get_prompt("demo_prompt", {})
            assert prompt_result.messages[0].content.text == "prompt"
            resource_result = await client.read_resource("resource://demo/local")
            assert resource_result[0].text == "resource"

    _run(_assert())


def test_skill_class_level_registration_supports_outer_tool_prompt_resource_order():
    ns = {"skill": skill, "tool": tool, "prompt": prompt, "resource": resource}
    exec(
        """
@skill(name="decorator_order_skill", when_to_use="order")
class DecoratorOrderSkillExec:
    @tool
    @staticmethod
    def static_tool():
        return "static-ok"

    @tool
    @classmethod
    def class_tool(cls):
        return "class-ok"

    @prompt(name="order_prompt")
    @staticmethod
    def static_prompt():
        return "prompt-ok"

    @resource(uri="resource://order/resource", name="order_resource")
    @staticmethod
    def static_resource():
        return "resource-ok"
""",
        globals(),
        ns,
    )

    skill_def = SkillRegistry.get("decorator_order_skill")
    assert skill_def is not None
    assert {fn.__name__ for fn in skill_def.allowed_tools} == {"static_tool", "class_tool"}

    mcp = getattr(sys.modules[__name__], "DecoratorOrderSkillExec_mcp")

    async def _assert():
        async with Client(mcp) as client:
            tools = await client.list_tools()
            prompts = await client.list_prompts()
            resources = await client.list_resources()
            assert "static_tool" in [item.name for item in tools]
            assert "class_tool" in [item.name for item in tools]
            assert "order_prompt" in [item.name for item in prompts]
            assert "order_resource" in [item.name for item in resources]

            static_result = await client.call_tool("static_tool", {})
            class_result = await client.call_tool("class_tool", {})
            prompt_result = await client.get_prompt("order_prompt", {})
            resource_result = await client.read_resource("resource://order/resource")
            assert static_result.content[0].text == "static-ok"
            assert class_result.content[0].text == "class-ok"
            assert prompt_result.messages[0].content.text == "prompt-ok"
            assert resource_result[0].text == "resource-ok"

    _run(_assert())


def test_allowed_tools_string_list():
    @skill(name="string_tool_skill", when_to_use="test", allowed_tools=["read_file", "write_file"])
    class StringToolSkill:
        """Instruction"""

    skill_def = SkillRegistry.get("string_tool_skill")
    assert skill_def is not None
    assert skill_def.allowed_tools == ["read_file", "write_file"]


def test_allowed_tools_mixed_with_remote_and_local():
    @tool
    def read_file():
        return "x"

    @skill(
        name="mixed_allowed_tools",
        when_to_use="mix",
        allowed_tools=[
            "search_docs",
            read_file,
            DummyRemoteTool("remote_server", "remote_tool"),
        ],
    )
    class MixedAllowedToolsSkill:
        """Instruction"""

    skill_def = SkillRegistry.get("mixed_allowed_tools")
    assert skill_def is not None
    assert skill_def.allowed_tools[0] == "search_docs"
    assert skill_def.allowed_tools[1] is read_file
    remote = skill_def.allowed_tools[2]
    assert getattr(remote, "server_name", None) == "remote_server"
    assert getattr(remote, "tool_name", None) == "remote_tool"


def test_allowed_tools_omitted_auto_collects_class_tools():
    ns = {"skill": skill, "tool": tool}
    exec(
        """
@skill(name="auto_tool_skill", when_to_use="auto collect")
class AutoToolSkillExec:
    \"\"\"Instruction\"\"\"

    @staticmethod
    @tool
    def one():
        return 1

    @staticmethod
    @tool
    def two():
        return 2
""",
        globals(),
        ns,
    )

    skill_def = SkillRegistry.get("auto_tool_skill")
    assert skill_def is not None
    assert [fn.__name__ for fn in skill_def.allowed_tools] == ["one", "two"]


def test_allowed_tools_empty_string_raises_value_error():
    with pytest.raises(ValueError, match="empty tool name"):
        @skill(name="invalid_empty", when_to_use="test", allowed_tools=[""])
        class InvalidEmptySkill:
            """Instruction"""


def test_allowed_tools_plain_callable_raises_type_error():
    def not_tool():
        return "x"

    with pytest.raises(TypeError, match="Invalid item in allowed_tools"):
        @skill(name="invalid_callable", when_to_use="test", allowed_tools=[not_tool])
        class InvalidCallableSkill:
            """Instruction"""


def test_allowed_tools_unconfigured_remote_raises_value_error():
    with pytest.raises(ValueError, match="server is not configured"):
        @skill(
            name="invalid_remote",
            when_to_use="test",
            allowed_tools=[DummyRemoteTool("__unconfigured_server__", "x")],
        )
        class InvalidRemoteSkill:
            """Instruction"""


def test_allowed_tools_missing_remote_fields_raises_type_error():
    with pytest.raises(TypeError, match="Invalid item in allowed_tools"):
        @skill(
            name="invalid_remote_missing_field",
            when_to_use="test",
            allowed_tools=[MissingToolNameRemoteTool("server")],
        )
        class InvalidRemoteMissingFieldSkill:
            """Instruction"""


def test_guard_decorator_marks_wrapper():
    @guard("user.role == 'admin'")
    async def guarded():
        return "ok"

    assert inspect.iscoroutinefunction(guarded) is True
    assert getattr(guarded, "_guard_condition", "") == "user.role == 'admin'"


def test_guard_supports_sync_function():
    @guard("feature.enabled")
    def guarded_sync():
        return "ok-sync"

    result = _run(guarded_sync())
    assert result == "ok-sync"


def test_guard_with_tool_registration():
    @tool
    @guard("feature.enabled")
    async def guarded_tool():
        return "ok"

    mcp = next(iter(MCPRegistry.get_all().values()))

    async def _assert():
        async with Client(mcp) as client:
            tools = await client.list_tools()
            assert "guarded_tool" in [item.name for item in tools]
            result = await client.call_tool("guarded_tool", {})
            assert result.content[0].text == "ok"

    _run(_assert())


def test_class_static_defs_are_deferred_not_module_registered(monkeypatch):
    calls = {"count": 0}

    def _fake_get_or_create_mcp_for_func(fn):
        calls["count"] += 1
        raise AssertionError(f"class-scoped definition should not register as module function: {fn}")

    monkeypatch.setattr("dsl.decorators._get_or_create_mcp_for_func", _fake_get_or_create_mcp_for_func)

    ns = {"skill": skill, "tool": tool, "prompt": prompt, "resource": resource}
    exec(
        """
@skill(name="defer_static_defs", when_to_use="test")
class DeferStaticDefs:
    @staticmethod
    @tool
    def t():
        return "t"

    @staticmethod
    @prompt(name="p")
    def p():
        return "p"

    @staticmethod
    @resource(uri="resource://defer/r", name="r")
    def r():
        return "r"
""",
        globals(),
        ns,
    )

    assert calls["count"] == 0


def test_method_detection_for_local_function_and_class_method():
    def outer():
        def inner():
            return "x"

        return inner

    local_fn = outer()

    assert _is_class_method(local_fn) is False
    assert _is_class_method(ModuleLevelClass.method) is True


def test_method_detection_for_nested_local_class_method_current_behavior():
    def outer_instance_method():
        class Local:
            @tool
            def method(self):
                return "ok"

        return Local

    with pytest.raises(TypeError, match="@tool does not support instance methods"):
        outer_instance_method()

    def outer_class_method():
        class Local:
            @classmethod
            @tool
            def method(cls):
                return "ok"

        return Local

    local_cls = outer_class_method()
    assert getattr(local_cls.method, "_is_tool", False) is True


def test_method_detection_for_nested_local_class_function_is_not_method():
    def outer():
        def inner():
            return "x"

        return inner

    local_fn = outer()
    assert _is_class_method(local_fn) is False


def test_mcp_injection_naming_for_module_and_skill_class():
    def module_tool():
        return "ok"

    module_tool.__qualname__ = "module_tool"
    module_tool = tool(module_tool)

    ns = {"skill": skill, "tool": tool}
    exec(
        """
@skill(name="naming_skill", when_to_use="test")
class NamingSkillExec:
    \"\"\"Instruction\"\"\"

    @staticmethod
    @tool
    def run():
        return "run"
""",
        globals(),
        ns,
    )

    module = sys.modules[__name__]
    assert hasattr(module, "mcp")
    assert hasattr(module, "NamingSkillExec_mcp")
