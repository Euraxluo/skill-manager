# Create-Skill Agent 设计

## 目标

在编辑页右侧的 AI 助手区域，提供一个**对话式 Create-Skill Agent**：用户通过聊天描述需求，AI 直接在前端生成“待应用改动”（新增/修改/删除文件）；用户确认后应用到当前编辑状态并保存。

## 架构概览

```
┌─────────────────────────────────────────────────────────────────┐
│  RightPanel (编辑页右侧)                                          │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │ AI 助手：聊天消息列表 + 输入框                                  │ │
│  └─────────────────────────────────────────────────────────────┘ │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │ Pending Changes：A/M/D 文件改动列表 + +/− 行数                  │ │
│  │ [应用改动到当前 Skill] [丢弃]                                  │ │
│  └─────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
         │                                     
         │ chat + tool calls (前端直连模型)     
         ▼                                      
┌─────────────────────────────────────────────────────────────────┐
│ setYamlContent / setMdContent / setFiles / setFileContents       │
│ → 用户点击保存 → 调用 saveDraft → 技能创建/更新完成                 │
└─────────────────────────────────────────────────────────────────┘
```

## 前端

- **模型调用**: 前端直接请求模型 API（`VITE_OPENAI_API_KEY`、`VITE_OPENAI_MODEL`、可选 `VITE_OPENAI_BASE_URL`）
- **状态**:
  - `messages`: 对话历史
  - `pendingChanges`: 待应用改动（A/M/D + 行变更计数）
- **工具执行**: 在客户端实现 `create_file` / `edit_file` / `delete_file` / `list_files` / `read_file`，由模型 `tool_calls` 驱动
- **「应用改动到当前 Skill」**:
  1. 若改动包含 `SKILL.md`：用 `YamlHelper.extractFrontmatter` 得到 YAML + Markdown → `setYamlContent` / `setMdContent`
  2. 其余文件按 `A/M/D` 合并进 `files` 与 `fileContents`
  3. 用户再点「保存」即调用现有 `saveDraft`，完成创建/更新

## Agent 系统提示词（Create-Skill）

- 适配本平台 SKILL.md 格式：
  - Frontmatter 字段：`name`, `description`, `when_to_use`, `allowed_tools`（不包含 version/tags/author，与 yamlHelper 一致）
  - 正文：简洁、渐进式披露、可引用 references/、scripts/
- 明确要求：优先通过工具改文件，避免仅回复口头建议。

## 实现清单

- [x] 设计文档（本文）
- [x] 前端：自定义 `useCreateSkillChat`（前端直连模型、工具在客户端执行、pendingChanges 聚合）
- [x] RightPanel：聊天 UI、待应用改动列表、「应用改动/丢弃」
- [x] LeftPanel/FileTree：Files 内联展示 A/M/D 与 +/− 行数
