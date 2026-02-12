"""
Full DSL example covering all major runtime branches in dsl.decorators.
"""

from dsl import guard, prompt, resource, skill, tool


# 1) Module-level decorators: immediate registration path.
@tool
def read_file(path: str) -> str:
    return f"read: {path}"


@prompt(name="ask_for_number")
def ask_for_number() -> str:
    return "Please provide a number."


@resource(uri="skill://calculator/default-config", name="calculator_config")
def calculator_config() -> str:
    return '{"precision": 2}'


# 2) Guard + tool behavior (guard only wraps/marks currently).
@tool
@guard("user.role == 'admin'")
async def guarded_delete(path: str) -> str:
    return f"delete: {path}"


class DemoRemoteTool:
    """
    Minimal RemoteTool duck-typing object.
    Must provide `server_name` and `tool_name`.
    """

    def __init__(self, server_name: str, tool_name: str):
        self.server_name = server_name
        self.tool_name = tool_name


# 3) Skill with explicit allowed_tools:
#    - plain strings
#    - local @tool function
#    - RemoteTool duck-typing object
@skill(
    name="calculator_skill",
    when_to_use="math or arithmetic requests",
    allowed_tools=[
        "read_file",
        read_file,
        DemoRemoteTool("math_server", "sqrt"),
    ],
    ttl=5,
    version="1.0.0",
)
class CalculatorSkill:
    """
    You are a calculator skill.
    Solve arithmetic problems and explain briefly.
    """

    @staticmethod
    @tool
    def add(a: float, b: float) -> float:
        return a + b

    @prompt(name="calculator_help")
    def help_prompt(self) -> str:
        return "I can add, subtract and explain steps."

    @resource(uri="skill://calculator/help", name="calculator_help_resource")
    def help_resource(self) -> str:
        return "Calculator help document."


# 4) Skill with implicit allowed_tools (auto-collected from class @tool methods).
@skill(
    name="auto_tools_skill",
    when_to_use="auto collect class tools",
    ttl=1,
    version="1.0.1",
)
class AutoToolsSkill:
    """Demonstrates automatic tool collection when allowed_tools is omitted."""

    @staticmethod
    @tool
    def multiply(a: int, b: int) -> int:
        return a * b


# 5) Nested local function/class behavior (<locals>) demonstration.
def make_nested_objects():
    @tool
    def nested_local_tool(value: str) -> str:
        return value.upper()

    # Local class staticmethod/classmethod works with @tool.
    class LocalMath:
        @staticmethod
        @tool
        def twice2(n: int) -> int:
            return n * 2

        @classmethod
        @tool
        def twice3(cls, n: int) -> int:
            return n * 2

    return nested_local_tool, LocalMath


# 6) Failure examples kept executable via try/except.
def show_failure_examples():
    errors = []

    try:
        # Nested local class instance method with @tool triggers immediate
        # registration path and fails in FastMCP because function has `self`.
        def make_bad_local_class():
            class BadLocalMath:
                @tool
                def twice(self, n: int) -> int:
                    return n * 2

            return BadLocalMath

        make_bad_local_class()
    except Exception as exc:  # noqa: BLE001
        errors.append(("nested_local_instance_method", type(exc).__name__, str(exc)))

    try:
        @skill(name="invalid_empty_tool_name", when_to_use="demo", allowed_tools=[""])
        class InvalidEmptyToolNameSkill:
            """invalid"""
    except Exception as exc:  # noqa: BLE001
        errors.append(("empty_tool_name", type(exc).__name__, str(exc)))

    try:
        def not_a_tool():
            return "x"

        @skill(name="invalid_callable", when_to_use="demo", allowed_tools=[not_a_tool])
        class InvalidCallableSkill:
            """invalid"""
    except Exception as exc:  # noqa: BLE001
        errors.append(("invalid_callable", type(exc).__name__, str(exc)))

    try:
        @skill(
            name="invalid_remote_tool",
            when_to_use="demo",
            allowed_tools=[DemoRemoteTool("__unconfigured_server__", "x")],
        )
        class InvalidRemoteToolSkill:
            """invalid"""
    except Exception as exc:  # noqa: BLE001
        errors.append(("invalid_remote_tool", type(exc).__name__, str(exc)))

    return errors


if __name__ == "__main__":
    nested_tool, nested_cls = make_nested_objects()
    print(nested_tool("ok"))
    print(nested_cls().twice2(3))
    print(nested_cls().twice3(3))
    for item in show_failure_examples():
        print(item)
