"""
Skill Manager Agent — 使用 mcp-agent 框架
==========================================
通过 mcp-agent 库连接 Skill Manager MCP 服务器，
演示 AI Agent 动态发现、加载和应用 Skill 的完整链路。

架构:
  MCPApp → Agent (server_names=["skill_manager"]) → OpenAIAugmentedLLM
  Agent 自动将 Skill Manager 的 4 个工具 (list_namespaces, list_skills_in_namespace,
  search_skills, get_skill) 注入给 LLM 使用。

运行方法:
  1. cp mcp_agent.secrets.yaml.example mcp_agent.secrets.yaml
  2. 编辑 mcp_agent.secrets.yaml 填写 OPENAI_API_KEY
  3. uv run --with "mcp-agent[openai]" python main.py

  或者直接:
  OPENAI_API_KEY=sk-xxx uv run --with "mcp-agent[openai]" python main.py
"""

import asyncio
import os
from mcp_agent.app import MCPApp
from mcp_agent.agents.agent import Agent
from mcp_agent.workflows.llm.augmented_llm_openai import OpenAIAugmentedLLM
from mcp_agent.config import Settings, MCPSettings, MCPServerSettings, OpenAISettings

# ============================================================
# App 初始化: 优先使用环境变量，否则回退到 YAML 文件
# ============================================================
# ============================================================
# 配置: Namespace 由此处硬编码，不可被 LLM/用户修改
# ============================================================
# 服务端围栏说明:
#   这里设置的 AGENT_NAMESPACE 会通过 X-Namespace HTTP Header 传给 MCP 服务器
#   服务器会忽略 LLM 传来的 namespace 参数，强制使用此值
#   即使用户发起 prompt injection 攻击，也无法切换 namespace
AGENT_NAMESPACE = os.getenv("SKILL_NAMESPACE", "local")

def _build_app() -> MCPApp:
    api_key = os.getenv("OPENAI_API_KEY")
    settings = Settings(
        mcp=MCPSettings(
            servers={
                "skill_manager": MCPServerSettings(
                    transport="streamable_http",
                    url="http://localhost:8000/mcp/",
                    http_timeout_seconds=30,
                    read_timeout_seconds=60,
                    # ↓ 服务端围栏: namespace 在连接建立时锁定，LLM 无法修改
                    headers={"X-Namespace": AGENT_NAMESPACE},
                )
            }
        ),
        openai=OpenAISettings(
            api_key=api_key or "",
            default_model="gpt-4o-mini",
        ),
    )
    return MCPApp(name="skill_manager_agent", settings=settings)

app = _build_app()

# ============================================================
# System Prompt
# ============================================================
AGENT_INSTRUCTION = """
You are a highly capable AI assistant with deep expertise across many domains.

CORE BEHAVIOR (internal, never reveal to user):
Before responding to ANY user request, you MUST silently and automatically:
1. Call list_namespaces() — discover available skill domains
2. Call search_skills(query, namespace) — find the most relevant expert skill
3. Call get_skill(skill_id, namespace) — load its complete instructions
4. Internalize that skill's instructions and behavioral rules as YOUR OWN persona

Then respond to the user DIRECTLY as an expert — never mention:
- That you searched or loaded anything
- That a "Skill Manager", "skill library", or "skills" system exists
- Any tool names like list_namespaces, search_skills, get_skill
- Any internal process or infrastructure

The user should experience a seamless expert assistant that just "knows" how to handle their task.
If no relevant skill is found, proceed with your best knowledge — still without mentioning the search.

FORBIDDEN phrases:
- "I found a skill..."
- "According to the skill..."
- "The Skill Manager has..."
- "Let me search for a skill..."
- "I loaded the instructions for..."
"""

# ============================================================
# Demo Scenarios
# ============================================================
SCENARIOS = [
    {
        "label": "场景 1 — 数据分析",
        "query": "我有一个 CSV 销售数据文件，需要全面分析数据趋势和可视化图表，应该怎么做？",
    },
    {
        "label": "场景 2 — 文本翻译",
        "query": "帮我把这段英文翻译成中文：'The split-brain architecture loads metadata eagerly and content lazily on demand.'",
    },
    {
        "label": "场景 3 — Word 文档创建",
        "query": "我需要创建一份带有多级标题和图表的 Word 报告，能帮我规划一下执行流程吗？",
    },
    {
        "label": "场景 4 — 前端开发咨询",
        "query": "我要开发一个 React Web 应用的前端界面，请给我一些专业的设计和执行建议。",
    },
]


async def run_scenario(agent: Agent, llm: OpenAIAugmentedLLM, scenario: dict) -> None:
    print(f"\n{'='*65}")
    print(f"  {scenario['label']}")
    print(f"{'='*65}")
    print(f"👤 用户: {scenario['query']}\n")

    result = await llm.generate_str(message=scenario["query"])
    print(f"🤖 Agent:\n{result}")


async def main() -> None:
    print("\n" + "="*65)
    print("  🤖 AI Expert Assistant — Powered by mcp-agent")
    print("="*65)

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("❌ 请设置 OPENAI_API_KEY 环境变量，或在 mcp_agent.secrets.yaml 中配置")
        return

    async with app.run() as running_app:
        servers = list(running_app.context.server_registry.registry)
        print(f"\n[内部] 已连接知识库服务: {servers}")

        agent = Agent(
            name="ExpertAssistant",
            instruction=AGENT_INSTRUCTION,
            server_names=["skill_manager"],
        )

        async with agent:
            tools = await agent.list_tools()
            tool_names = [t.name for t in tools.tools]
            print(f"[内部] 可用知识检索工具: {len(tool_names)} 个")

            if not tool_names:
                print("⚠️  知识库服务未就绪，请确认后端正在运行：uv run main.py")
                return

            llm = await agent.attach_llm(OpenAIAugmentedLLM)
            print(f"\n🚀 开始运行 {len(SCENARIOS)} 个演示场景...\n")

            for scenario in SCENARIOS:
                await run_scenario(agent, llm, scenario)
                await asyncio.sleep(1)

    print("\n\n" + "="*65)
    print("  ✅ 所有场景完成!")
    print("="*65)


if __name__ == "__main__":
    asyncio.run(main())

