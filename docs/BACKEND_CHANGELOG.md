# 后端变更清单 (Backend Changelog)

本文档记录对后端的重要变更：涉及文件、行号、修改原因与设计、影响面。

---

## 重要项：仅保存未发布技能在列表中展示并标记为 DRAFT

**变更日期**：2026-02-12  
**需求来源**：用户新建 Skill 后只点击「保存」、不点击「发布」时，希望该技能仍出现在技能列表中，并能通过 DRAFT 标记区分「仅草稿、未发布」与「已发布」技能。

### 1. `services/storage_backend.py` — `get_skill`（无 latest 时从 draft 加载）

**「回退到 draft」含义**：当该技能**没有已发布版本**（存储上没有 `latest/`）时，不再直接返回 404，而是**改为从 `draft/` 目录读取**并返回草稿内容，并把返回对象的 `version` 设为 `"Draft"`。这样从列表点进「仅草稿」技能时，`GET /v1/skills/{id}` 能正常返回内容，编辑页可以打开。

| 项目 | 说明 |
|------|------|
| **行号** | 第 **226–237** 行（原为 226–229 行，仅从 `latest/` 加载） |
| **修改前** | 仅从 `{skill_root}/latest` 前缀加载技能；若不存在则返回 `None`。 |
| **修改后** | ① 若存在 `{skill_root}/latest/SKILL.md`，则从 `latest/` 加载（行为不变）。② **若无 `latest/` 但存在 `{skill_root}/draft/SKILL.md`，则从 `draft/` 加载（回退到 draft）**，并将返回的 `SkillDefinition.version` 设为 `"Draft"`。③ 两者都不存在则返回 `None`。 |
| **修改原因与设计** | 列表接口会返回「仅草稿」技能（见下），用户点击进入编辑时需通过 `GET /v1/skills/{id}` 拉取详情。此前只读 `latest/`，草稿技能没有 `latest/` 会 404。增加「无 latest 时从 draft 加载」的兜底逻辑，使只保存未发布的技能也能被打开；用 `version="Draft"` 与已发布技能区分。 |
| **影响面** | **API**：`GET /v1/skills/{skill_id}?namespace=...` 对「仅有 draft、无 latest」的技能现在返回 200，内容来自 `draft/`，`version` 为 `"Draft"`。**依赖方**：前端编辑页、任何直接调用该接口的客户端；若依赖「无 latest 即 404」的假设需调整。**存储**：仅读 `draft/`，无写入或结构变更。 |

---

### 2. `services/storage_backend.py` — `list_skills`

| 项目 | 说明 |
|------|------|
| **行号** | 第 **244–335** 行（整段 `list_skills` 重写/扩展） |
| **修改前** | 仅列出存在 `skills/{ns}/{skill_id}/latest/SKILL.md` 的技能；仅保存未发布的技能（只有 `draft/SKILL.md`）不会出现在列表中。 |
| **修改后** | ① 在 `skills/{ns}/` 下 `list_objects`，同时收集以 `/latest/SKILL.md` 结尾的 key 和以 `/draft/SKILL.md` 结尾的 key。② 由这两类 key 解析出 `skill_id`，得到「有 latest 的 id 集合」和「有 draft 的 id 集合」；`draft_only_ids = draft_ids - latest_ids`。③ 先按原逻辑处理所有 `latest/SKILL.md`，生成 `SkillSummary`（`latest_version` 从 `meta.json` 或默认 `"latest"`，`s3_key` 为 latest 路径）。④ 再对 `draft_only_ids` 逐个读取 `skills/{ns}/{id}/draft/SKILL.md`，解析后追加 `SkillSummary`，其中 `latest_version="Draft"`，`s3_key` 为 draft 路径。 |
| **修改原因与设计** | 产品上需要「只保存不发布」的技能也出现在列表，且能与已发布技能区分。后端此前只认 `latest/`，导致草稿技能「看不见」。设计上保持「已发布」优先（有 latest 的只展示 latest），仅当没有 latest 时才用 draft 代表该技能，并通过 `latest_version="Draft"` 和 `s3_key` 指向 draft 路径，供前端展示 DRAFT 标签及正确打开详情。 |
| **影响面** | **API**：`GET /v1/skills/?namespace=...` 返回的 `items` 可能增多（包含仅草稿技能）；这些项的 `latest_version` 为 `"Draft"`，`s3_key` 形如 `skills/{ns}/{id}/draft/SKILL.md`。**前端**：列表需根据 `latest_version === "Draft"`（或归一化后的 `version === "Draft"`）显示 DRAFT 标签；版本列可显示为 "Draft"。**Router/Service**：未改接口签名，仍为 `SkillSummary` 列表；下游若依赖「列表中只有已发布」需适配。**性能**：多一次对 `draft/` 的扫描与解析，在技能数量不大时影响可接受。 |

---

## 重要项：新建技能时校验 Skill ID（格式与是否已被占用）

**变更日期**：2026-02-12  
**需求来源**：新建技能时需用户填写 Skill ID（路径标识），并由后端校验格式及是否已存在，避免重名与非法 ID。

### 3. `services/router.py` — `GET /v1/skills/validate-id`

| 项目 | 说明 |
|------|------|
| **行号** | 约 **98–138** 行（新增路由与 `_validate_skill_id_format` 辅助函数） |
| **接口** | `GET /v1/skills/validate-id?skill_id=xxx&namespace=local` |
| **行为** | ① **格式校验**：非空、单一路径段、仅允许字母/数字/连字符/下划线、长度 ≤ 128。② **可用性校验**：调用 `get_skill(skill_id, namespace)`，若已存在则视为不可用。③ 返回 `{ "valid": bool, "available": bool, "message": string }`（格式错误或已占用时 `message` 为中文说明）。 |
| **修改原因与设计** | 前端「新建 Skill」弹窗需先填 ID 再点「校验」；后端统一做格式与唯一性检查，与路径安全规则一致（无 `/`、`\`、`.`、`..`）。 |
| **影响面** | **API**：新增只读接口，无破坏性。**前端**：新建流程改为「输入 ID → 校验 → 创建」后跳转编辑。 |

---

## 变更文件与行号汇总

| 文件 | 行号 | 变更类型 |
|------|------|----------|
| `services/storage_backend.py` | 226–237 | `get_skill`：无 latest 时从 draft 加载（回退到 draft），并设 `version="Draft"` |
| `services/storage_backend.py` | 244–335 | `list_skills`：纳入仅草稿技能并设 `latest_version="Draft"` |
| `services/router.py` | 98–138 | 新增 `GET /validate-id` 及 `_validate_skill_id_format` |

---

## 依赖与兼容说明

- **loaders.models.SkillSummary**：未改字段；`latest_version` 与 `s3_key` 已存在，仅对草稿项赋予 `"Draft"` 与 draft 路径。
- **前端**：需配合使用「仅当 `version === 'Draft'` 时显示 DRAFT 标签」的逻辑，并支持从列表打开仅草稿技能进入编辑；新建流程需调用 `GET /v1/skills/validate-id` 校验 ID 后再跳转编辑。
- **其他后端调用方**：若依赖「list 仅含已发布」或「get_skill 对无 latest 必 404」，需按上文影响面做兼容或文档说明。
