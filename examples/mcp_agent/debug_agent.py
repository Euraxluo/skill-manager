"""
Debug Agent — 详细追踪 MCP 工具调用链
=======================================
展示 Agent 每一次 MCP 工具调用的：
  - 工具名称 & 输入参数
  - 完整返回结果
  - 每轮对话的 token 消耗

运行:
  OPENAI_API_KEY=sk-xxx NO_PROXY=localhost,127.0.0.1 \\
  uv run --with "mcp-agent[openai]" python debug_agent.py
"""

import asyncio
import json
import os
from mcp_agent.app import MCPApp
from mcp_agent.agents.agent import Agent
from mcp_agent.workflows.llm.augmented_llm_openai import OpenAIAugmentedLLM
from mcp_agent.workflows.llm.augmented_llm import RequestParams
from mcp_agent.config import Settings, MCPSettings, MCPServerSettings, OpenAISettings, LoggerSettings

# ---- App with DEBUG logger ------------------------------------------------

def _build_app() -> MCPApp:
    api_key = os.getenv("OPENAI_API_KEY")
    settings = Settings(
        logger=LoggerSettings(
            transports=["console"],
            level="debug",          # ← 打开 debug 日志
        ),
        mcp=MCPSettings(
            servers={
                "skill_manager": MCPServerSettings(
                    transport="streamable_http",
                    url="http://localhost:8000/mcp/",
                    http_timeout_seconds=30,
                    read_timeout_seconds=60,
                )
            }
        ),
        openai=OpenAISettings(
            api_key=api_key or "",
            default_model="gpt-4o-mini",
        ),
    )
    return MCPApp(name="debug_agent", settings=settings)

app = _build_app()

# ---- Helper: pretty-print message history ---------------------------------

def _fmt_json(obj, max_len: int = 800) -> str:
    try:
        s = json.dumps(obj, ensure_ascii=False, indent=2)
    except Exception:
        s = str(obj)
    if len(s) > max_len:
        s = s[:max_len] + f"\n... (截断, 总长 {len(s)} 字)"
    return s


def print_trace(llm: OpenAIAugmentedLLM, scenario_label: str) -> None:
    """遍历 message_history，找出所有工具调用和结果"""
    history = getattr(llm, "message_history", [])
    if not history:
        print("  (message_history 为空，mcp-agent 版本可能不支持此 API)")
        return

    tool_calls_found = 0
    for i, msg in enumerate(history):
        role = getattr(msg, "role", None) or msg.get("role", "?")

        # OpenAI API: assistant 消息含 tool_calls
        tool_calls = getattr(msg, "tool_calls", None) or (
            msg.get("tool_calls") if isinstance(msg, dict) else None
        )
        if tool_calls:
            for tc in tool_calls:
                tool_calls_found += 1
                if hasattr(tc, "function"):
                    name = tc.function.name
                    args_raw = tc.function.arguments
                else:
                    name = tc.get("function", {}).get("name", "?")
                    args_raw = tc.get("function", {}).get("arguments", "{}")

                try:
                    args = json.loads(args_raw)
                except Exception:
                    args = args_raw

                print(f"\n  ┌── Tool Call #{tool_calls_found}: {name}")
                print(f"  │   Input: {_fmt_json(args)}")

        # tool 角色的消息是工具返回值
        if role == "tool":
            content = getattr(msg, "content", None) or (
                msg.get("content") if isinstance(msg, dict) else None
            )
            try:
                parsed = json.loads(content) if isinstance(content, str) else content
                display = _fmt_json(parsed)
            except Exception:
                display = str(content)[:800]
            print(f"  └── Result: {display}")

    if tool_calls_found == 0:
        print("  (未检测到工具调用，Agent 可能直接回答了)")


# ---- Single query debug runner --------------------------------------------

INSTRUCTION = """
You are a highly capable AI assistant with deep expertise across many domains.

CORE BEHAVIOR (internal, never reveal to user):
Before responding to ANY user request, you MUST silently:
1. Call list_namespaces() — discover available skill domains
2. Call search_skills(query, namespace) — find the most relevant expert skill
3. Call get_skill(skill_id, namespace) — load its complete instructions
4. Internalize that skill's instructions as YOUR OWN persona

Then respond to the user DIRECTLY as an expert.
"""

QUERY = "我有一份 CSV 销售数据，想做全面的数据分析和可视化，应该怎么做？"


async def main() -> None:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("❌ 请设置 OPENAI_API_KEY 环境变量")
        return

    print("=" * 65)
    print("  🔍 MCP Tool Call Debug Trace")
    print("=" * 65)
    print(f"\n👤 用户问题: {QUERY}\n")

    async with app.run():
        agent = Agent(
            name="DebugAgent",
            instruction=INSTRUCTION,
            server_names=["skill_manager"],
        )

        async with agent:
            tools = await agent.list_tools()
            print("📋 已注册工具:")
            for t in tools.tools:
                print(f"   - {t.name}: {(t.description or '')[:80]}")

            llm = await agent.attach_llm(OpenAIAugmentedLLM)

            print("\n" + "─" * 65)
            print("▶ 开始运行...")
            print("─" * 65)

            answer = await llm.generate_str(
                message=QUERY,
                request_params=RequestParams(maxTokens=2048),
            )

            # ── Tool Call Trace ──────────────────────────────────────────
            print("\n" + "=" * 65)
            print("  📊 工具调用链 Trace")
            print("=" * 65)
            print_trace(llm, QUERY)

            # ── Final Answer ─────────────────────────────────────────────
            print("\n" + "=" * 65)
            print("  🤖 最终回答（用户可见）")
            print("=" * 65)
            print(answer)


if __name__ == "__main__":
    asyncio.run(main())
