# 流程验证清单：已跑通 vs 建议再验证

## 已跑通（近期验证过）

| 流程 | 说明 |
|------|------|
| **仅保存不发布 → 列表显示 DRAFT** | 新建技能 → 修改内容 → 只点 Save → 回到列表（或刷新）→ 该技能出现且带 DRAFT 标签、版本列为 "Draft"。后端重启后整条链路已跑通。 |
| **列表 API 返回仅草稿技能** | `GET /v1/skills/?namespace=local` 会包含仅有 `draft/`、无 `latest/` 的技能，且 `latest_version="Draft"`。 |
| **从列表点进仅草稿技能** | 后端 `get_skill` 已支持：无 `latest/` 时从 `draft/` 加载并返回 `version="Draft"`。列表里带 DRAFT 的项可点击进入编辑。 |
| **保存 → 发布 → draft 清除** | 发布成功后后端删除 `draft/`，前端 `removeDraft(id)` 清除本地 draft 状态；列表不再显示该技能的 DRAFT。 |
| **Bound Tools 勾选落盘** | 右侧 Bound Tools 勾选工具后保存，`draft/SKILL.md` 中 `allowed_tools` 正确写入。 |
| **发布版本号重复** | 使用已存在版本号发布时，后端返回错误、不删 draft；改用新版本号后可正常发布。 |

---

## 建议再跑一遍 / 尚未完整验证

### 1. 完整「发布 + 切换版本」流程（同一会话）

- **步骤**：新建 skill → 保存 → 发布 v1.0.0 → 再发布 v1.0.1（或 v2.0.0）→ 在 History 里「切换到 v1.0.0」。
- **验证**：每步后执行  
  `uv run python scripts/verify_draft_and_latest_flow.py --skill-id=<id> --step=draft|after-v1|after-v2|after-switch-v1`  
  确认磁盘上 `draft/`、`latest/`、`versions/` 与脚本预期一致。
- **注意**：中途不要重启后端，否则 bootstrap 可能清空 `_local_oss_db`，新建的 skill 会丢。

### 2. Quick Metadata「When To Use」落盘

- **步骤**：在编辑页右侧 Quick Metadata 的「When To Use」里填写内容 → 点 Save（不发布）。
- **验证**：查看 `.skills/_local_oss_db/local/skills/local/<skill_id>/draft/SKILL.md`，frontmatter 里 `when_to_use` 应有刚填的值。
- **说明**：前端通过 `updateMetadataField('when_to_use', value)` 更新 `yamlContent`，保存时用该 state 拼进 SKILL.md，理论上是通的；若曾出现落盘为空，建议再跑一次确认。

### 3. 语义搜索是否包含仅草稿技能

- **步骤**：列表页在搜索框输入关键词（例如技能名或 when_to_use 里的词），看结果列表。
- **待确认**：搜索接口（如 `POST /v1/skills/query`）依赖的索引/数据源是否包含「仅草稿」技能；若索引只基于已发布技能，则仅草稿不会出现在搜索结果中（是否为预期行为需产品确认）。

### 4. 多文件技能全流程（模板 + New File + 发布）

- **步骤**：新建 → 用 Blueprint 模板添加文件 → New File 增加自定义文件 → 必要时 Overwrite 确认 → Bound Tools 勾选 → 保存 → 发布。
- **验证**：发布后 `latest/` 与 `versions/<version>/` 下应包含 SKILL.md 及所有额外文件，与预期一致。
- **说明**：早期会话跑过类似流程；若后端/前端有改动，建议在「不重启后端」的前提下再跑一整遍并检查磁盘。

### 5. 发布失败时 draft 保留

- **步骤**：对已发布过的技能再点 Publish，版本号填已存在的（如 v1.0.0）。
- **预期**：后端返回「版本已存在」类错误，不删除 `draft/`；前端可修改版本号后再次发布。
- **说明**：逻辑上已实现；若有异常可单独再测一次。

---

## 小结

- **已明确跑通**：仅保存不发布 → 列表 DRAFT 显示、列表 API 含 Draft、点进仅草稿技能编辑、保存/发布/draft 清除、Bound Tools 落盘、版本重复报错。
- **建议补测**：同一会话内的「保存 → 发布 v1 → 发布 v2 → 切换回 v1」+ 每步 verify 脚本；When To Use 落盘；可选：语义搜索是否含仅草稿、多文件全流程、发布失败保留 draft。
