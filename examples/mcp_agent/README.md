# mcp-agent Skill Manager Examples

使用 [mcp-agent](https://github.com/lastmile-ai/mcp-agent) 框架连接 Skill Manager MCP 服务器的完整示例。

## 快速开始

```bash
cd examples/mcp_agent

# 1. 配置 secrets (两种方式选一)
# 方式 A: 环境变量 (推荐)
export OPENAI_API_KEY=sk-xxx

# 方式 B: secrets 文件
cp mcp_agent.secrets.yaml.example mcp_agent.secrets.yaml
# 编辑 mcp_agent.secrets.yaml 填入 api_key

# 2. 确认后端运行 (在 skill-manager 根目录)
# uv run main.py

# 3. 运行示例
uv run --with "mcp-agent[openai]" python main.py
```

## 验证场景

| 场景 | 验证能力 |
|------|---------|
| CSV 数据分析发现 | `search_skills` → `get_skill` 完整加载 |
| 翻译技能语义搜索 | 跨命名空间搜索 + 技能内容内化 |
| Office 文档技能 | 无匹配时的智能降级处理 |
| 全命名空间探索 | `list_namespaces` → `list_skills_in_namespace` 全量遍历 |

## 架构说明

```
MCPApp (读取 mcp_agent.config.yaml)
  └── Agent (server_names=["skill_manager"])
         ├── MCP Tool: list_namespaces()
         ├── MCP Tool: list_skills_in_namespace(namespace, limit)
         ├── MCP Tool: search_skills(query, namespace, limit)
         └── MCP Tool: get_skill(skill_id, namespace)
                └─ 返回完整 SKILL.md 系统提示词 + 资源列表
```

mcp-agent 会自动将 Skill Manager MCP 服务器暴露的所有工具注入给 LLM，
Agent 无需手动定义 function schema — 这正是 MCP 协议的价值所在。
