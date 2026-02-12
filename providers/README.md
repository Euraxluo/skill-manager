# Providers 模块文档

## 概述

`providers` 负责把本地技能目录（`.skills/{namespace}/{skill}/...`）暴露为 FastMCP 资源。

当前核心实现是 `providers/namespaced_skills.py`：
- `NamespacedSkillProvider`：单个 skill 的资源提供器
- `NamespacedSkillsDirectoryProvider`：扫描整个 `.skills` 根目录并聚合多 namespace

## 目录约定

```text
.skills/
  local/
    csv-skill/
      SKILL.md
      resources/sample.csv
  team-a/
    report-skill/
      SKILL.md
```

只有包含主文件（默认 `SKILL.md`）的目录会被识别为 skill。

## URI 规范

- 资源 URI：`skill://{namespace}/{skill_name}/{relative_file_path}`
- 例子：
  - `skill://local/csv-skill/SKILL.md`
  - `skill://local/csv-skill/resources/sample.csv`

## 行为说明

### 1. 资源发现
- `list_resources()` 会递归列出 skill 目录内所有文件（含子目录）。
- `mime_type` 由 `mimetypes.guess_type` 推断，未知类型回退 `application/octet-stream`。
- 默认模式下在每次 `list_resources()` / `get_resource()` 前重扫目录，保证实时目录视图。
- 开启 watch 后，Provider 使用文件系统事件驱动刷新，仅在变更时重扫（并保留周期性兜底重扫）。

### 2. 资源读取
- 文本资源返回 `TextResource`（UTF-8 可解码）。
- 其他资源返回 `BinaryResource`。

### 3. 安全约束
- `get_resource()` 要求 URI 必须匹配当前 provider 的 `namespace/skill_name`。
- 拒绝路径穿越（例如 `../` 跳出 skill 根目录）。

## 测试

默认推荐只跑 provider 的独立单测（不依赖 service）：

```bash
uv run --with pytest python -m pytest providers/tests/test_namespaced_skills_provider.py -q
```

跑全部 provider 测试：

```bash
uv run --with pytest python -m pytest providers/tests -q
```

E2E（FastMCP + Provider + Client）：

```bash
uv run --with pytest python -m pytest providers/tests/test_provider_e2e.py -q
```

`test_mcp_client.py` 属于集成测试，默认跳过。需要时显式开启：

```bash
RUN_PROVIDER_INTEGRATION_TESTS=1 uv run --with pytest python -m pytest providers/tests/test_mcp_client.py -q
```

## Demo

可运行演示脚本（不依赖 service）：

```bash
uv run python scripts/demo_provider_watch_e2e.py
```

## Watch 配置

- `SKILL_PROVIDER_WATCH`：`1` 开启 watch（推荐线上），`0` 关闭。  
  说明：`NamespacedSkillsDirectoryProvider` 构造器默认值是 `0`，但 `main.py` 启动时默认按 `1` 读取。
- `SKILL_PROVIDER_RESCAN_INTERVAL_SECONDS`：watch 模式下的兜底全量重扫间隔，默认 `10` 秒。
