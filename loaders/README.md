# Skill Loaders 模块文档

## 概述

`loaders` 负责从不同后端（本地文件系统、S3/MinIO）发现并加载 Skill，统一输出 `SkillDefinition` / `SkillSummary` 等模型，供 service 层与后续发布流程使用。

当前公开入口在 `loaders/__init__.py`：
- `FilesystemSkillLoader`
- `S3SkillLoader`（`SplitBrainS3Loader` 的兼容别名）
- `PriorityDownloadQueue`

## 设计要点

### 1. 统一解析链（Adapter Chain）
- 文件解析由 `SkillAdapterChain` 驱动，默认包含 `SkillMarkdownAdapter`。
- 当前主格式是 `SKILL.md`（含 frontmatter）。
- 非 `SKILL.md` 的其他文件不做内容解析，只作为附带文件元数据进入 `files/assets`。
- `SKILL.md` frontmatter 规范不包含 `version` 字段；版本以后端上下文（索引/meta/请求版本）为准。解析器会忽略该字段（若历史文件中存在）。

### 2. S3 Split-Brain（索引快 + 内容懒加载）
`SplitBrainS3Loader`（即 `S3SkillLoader`）分两条路径：
- `Fast Path`：启动时加载 `system/index_snapshot.json` + `system/journal/*.json`，快速构建内存索引。
- `Lazy Path`：具体 skill 内容按需下载；可启动后台下载，也支持 `get_skill_urgent()` 插队优先下载。

这套机制的目标是：冷启动快、读取最终一致、并发请求可控。

### 3. 本地缓存与同步
- S3 loader 将内容缓存到本地 `cache_dir`。
- Filesystem loader 可通过 `sync_to_local()` 将源目录镜像到目标目录（复制或符号链接，且会删除目标侧已陈旧文件）。

### 4. Registry 约束
`LoaderRegistry` 负责多 loader 管理，关键约束：
- 一个 namespace 只允许绑定一个 loader。
- 同名 loader 不能改绑到另一个 namespace。
- 可统一查询技能、按 namespace 获取技能、同步到本地目录。

## 模块结构

```bash
loaders/
├── __init__.py
├── adapter.py
├── config.py
├── models.py
├── registry.py
├── filesystem/
│   └── filesystem_loader.py
├── s3/
│   ├── models.py
│   └── s3_loader.py
└── tests/
```

## 快速使用

### 1. S3/MinIO Loader

```python
from loaders import S3SkillLoader

loader = S3SkillLoader(
    bucket_name="skills",
    prefix="data/",
    endpoint_url="http://127.0.0.1:9000",
    aws_access_key_id="minioadmin",
    aws_secret_access_key="minioadmin",
    region_name="us-east-1",
)

await loader.initialize()                 # 先加载索引
await loader.start_background_download()  # 可选：后台预热内容

summaries = loader.list_skills()          # SkillSummary 列表
skill = await loader.load_skill("my-skill-id")
# 或高优先级请求：
# skill = await loader.get_skill_urgent("my-skill-id")
```

### 2. Filesystem Loader

```python
from loaders import FilesystemSkillLoader

loader = FilesystemSkillLoader(source_dir=".skills/local")
await loader.initialize()

skills = loader.list_skills()
skill = await loader.load_skill("my-skill-id")

# 或直接扫描目录：
# loaded = await loader.load_from_directory("./library", recursive=True)
```

### 3. LoaderRegistry（多 namespace）

```python
from pathlib import Path
from loaders.registry import LoaderRegistry
from loaders import FilesystemSkillLoader, S3SkillLoader

LoaderRegistry.register("local_loader", FilesystemSkillLoader(source_dir=".skills/local"), "local")
LoaderRegistry.register("oss_loader", S3SkillLoader(bucket_name="skills", prefix="data/"), "prod")

skills_by_ns = LoaderRegistry.get_skills_by_namespace()
skill = await LoaderRegistry.get_skill("csv-analyzer", namespace="prod")
sync_result = await LoaderRegistry.sync_all(Path(".skills"))
```

## 测试

### 常规测试

```bash
uv run --with pytest python -m pytest loaders/tests -q
```

### S3 集成测试（优先级下载）

`loaders/tests/test_priority_download.py` 默认会 skip，需显式打开：

```bash
RUN_S3_INTEGRATION_TESTS=1 \
NO_PROXY=127.0.0.1,localhost \
uv run --with pytest python -m pytest loaders/tests/test_priority_download.py -q
```

可选环境变量：
- `S3_ENDPOINT_URL`（默认 `http://127.0.0.1:9000`）
- `S3_BUCKET_NAME`（默认 `skills`）
- `S3_PREFIX`（默认 `data/`）
- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`

`loaders.yaml` 的 S3 配置同样支持这些字段（`endpoint_url/aws_access_key_id/aws_secret_access_key/region_name`），可直接用于本地 MinIO。

## 注意事项

- loader 层不对“文件类型”做业务判定；除 `SKILL.md` 外，其他文件按普通文件处理并透传元数据。
- 若本机配置了全局代理，连接本地 MinIO 时建议设置 `NO_PROXY=127.0.0.1,localhost`。
