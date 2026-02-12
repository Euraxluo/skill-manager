# 后端变更清单 (Backend Changelog)

本文档记录对后端的重要变更：涉及文件、行号、修改原因与设计、影响面。

---

## 重要项：仅保存未发布技能在列表中展示并标记为 DRAFT

**变更日期**：2026-02-12  
**需求来源**：用户新建 Skill 后只点击「保存」、不点击「发布」时，希望该技能仍出现在技能列表中，并能通过 DRAFT 标记区分「仅草稿、未发布」与「已发布」技能。

### 1. `services/storage_backend.py` — `get_skill`

| 项目 | 说明 |
|------|------|
| **行号** | 第 **226–237** 行（原为 226–229 行，仅从 `latest/` 加载） |
| **修改前** | 仅从 `{skill_root}/latest` 前缀加载技能；若不存在则返回 `None`。 |
| **修改后** | ① 若存在 `{skill_root}/latest/SKILL.md`，则从 `latest/` 加载（行为不变）。② 若不存在 `latest/` 但存在 `{skill_root}/draft/SKILL.md`，则从 `draft/` 加载，并将返回的 `SkillDefinition.version` 设为 `"Draft"`。③ 两者都不存在则返回 `None`。 |
| **修改原因与设计** | 列表接口会返回「仅草稿」技能（见下），用户点击进入编辑时需通过 `GET /v1/skills/{id}` 拉取详情。此前仅从 `latest/` 读，草稿技能无 `latest/` 会 404。增加对 `draft/` 的回退，使「只保存未发布」的技能也能被打开；用 `version="Draft"` 与已发布技能区分。 |
| **影响面** | **API**：`GET /v1/skills/{skill_id}?namespace=...` 对「仅有 draft、无 latest」的技能现在返回 200 且内容来自 `draft/`，`version` 为 `"Draft"`。**依赖方**：前端编辑页、任何直接调用该接口的客户端；若依赖「无 latest 即 404」的假设需调整。**存储**：仅读 `draft/`，无写入或结构变更。 |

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

## 变更文件与行号汇总

| 文件 | 行号 | 变更类型 |
|------|------|----------|
| `services/storage_backend.py` | 226–237 | `get_skill`：增加 draft 回退与 `version="Draft"` |
| `services/storage_backend.py` | 244–335 | `list_skills`：纳入仅草稿技能并设 `latest_version="Draft"` |

---

## 依赖与兼容说明

- **loaders.models.SkillSummary**：未改字段；`latest_version` 与 `s3_key` 已存在，仅对草稿项赋予 `"Draft"` 与 draft 路径。
- **前端**：需配合使用「仅当 `version === 'Draft'` 时显示 DRAFT 标签」的逻辑（见前端变更），并支持从列表打开仅草稿技能进入编辑。
- **其他后端调用方**：若依赖「list 仅含已发布」或「get_skill 对无 latest 必 404」，需按上文影响面做兼容或文档说明。
