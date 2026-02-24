# Skill Manager
管理和加载 Skill 的核心框架。Skill 封装了特定的能力（如翻译、数据分析），包含系统提示词 (Instruction)、元数据以及可选的 MCP 工具。

## 1. System Architecture

The system is built on three pillars: **Loading**, **Management**, and **Routing**.

```mermaid
graph TB
    %% ================= Users & Entry Points =================
    User([End User]) --> |"How do I analyze this CSV?"| API[Application API]
    API --> |"Health Check"| RouterCheck["SkillRouter.is_healthy?"]
    
    %% ================= Skill Manager (The Core) =================
    subgraph Core [Skill Manager Layer]
        API --> |match_skill| Router[SkillRouter]
        API --> |activate| Manager[SkillManager]
        Manager --> |get/register| Registry[SkillRegistry]
    end

    %% ================= Routing Pipeline (Two-Stage) =================
    subgraph Routing [Search & Routing Engine]
        direction TB
        Router --> |"1. Recall (Top-10)"| VectorEngine[VectorSkillSearchEngine]
        Router --> |"2. Rerank (Top-1)"| Reranker[SkillReranker]
        
        VectorEngine -.-> |Load Model| Model1[("Bi-Encoder Model")]
        Reranker -.-> |Load Model| Model2[("Cross-Encoder Model")]
        VectorEngine -.-> |Index| SkillIndex[("Memory Index")]
    end

    %% ================= Loader System (Progressive) =================
    subgraph Loader [Progressive Loading System]
        direction TB
        
        subgraph S3Loader [S3 Skill Loader]
            queue[Priority Download Queue]
            worker((BG Worker))
            cache[Local Disk Cache]
        end
        
        Init[Initialize] --> |1. List Objects| Index[Skill Metadata Index]
        Init --> |2. Eager Load| queue
        
        queue --> |"Priority=0 (Urgent)"| worker
        queue --> |"Priority=3 (Background)"| worker
        
        worker --> |3. Download| S3[("S3 Bucket")]
        S3 --> |Content + Assets| cache
        cache --> |4. Register & Index| Registry
    end

    %% ================= Relationships =================
    Registry --> |Update Index| VectorEngine
    Manager --> |TTL/Session| SessionState[Session Store]
```

### Skill Router Deep Dive

This detailed view shows the decision logic from user query to skill selection.

```mermaid
graph TD
    User([User says: 'Analyze Data']) --> Router{Ready?}
    
    Router -- No --> Keyword[Keyword Match]
    Router -- Yes --> Vector[Vector Search]
    
    Vector --> |Top-10| Rerank[Smart Reranker]
    
    Rerank --> |Top-1| Check{Score > Threshold?}
    
    Check -- Yes --> Skill([Execute Skill])
    Check -- No --> Keyword
    
    Keyword --> Final([Output Result])
```

## 2. Key Components

*   **`SkillDefinition`**: The data model representing a skill (id, name, instruction, tools, etc.).
*   **`SkillManager` / `SkillRegistry`**: Manages the lifecycle and registration of skills.
*   **`SkillRouter`**: Handles intent recognition using Vector Search + Reranking.
*   **`Loader`**: Responsible for discovering files from a source.
    *   `FilesystemSkillLoader`: Scans local directories for `SKILL.md`.
    *   `S3SkillLoader`: Downloads and caches `SKILL.md` from S3 with **Priority Queues** and **Eager Indexing**.
*   **`Adapter`**: Handles parsing of specific file formats.
*   **`DSL`**: Python decorators (`@skill`, `@tool`) for defining skills in code.

## 3. Skill Definition Formats

You can define skills in two ways: **Markdown (`SKILL.md`)** or **Python DSL**.

### Markdown Format (`SKILL.md`)

Preferred for prompts and static configurations.

```markdown
---
id: translator-en
name: Translator (EN)
description: Translates text to English
when_to_use: user asks for translation
allowed-tools:
  - lookup_word
params-override:
  temperature: 0.3
category: utility 
---
You are a professional translator. 
Translate the user's input into fluent English.
```

### Python DSL

For skills that require complex logic or dynamic tool definitions.
The snippet below is quick start only. For full DSL scenarios, see
`dsl/examples/skill_definition_example.py`.
DSL complete guide: `dsl/README.md`.

```python
from skill.dsl import skill, tool

@skill(name="calculator", when_to_use="math calculations", ttl=5)
class CalculatorSkill:
    @staticmethod
    @tool
    def add(a: int, b: int) -> int:
        return a + b
```

## 4. Usage Guide

### System Initialization

```python
# main.py
from loaders import load_skills_from_s3
from services.manager import SkillRouter

async def startup_event():
    # 1. Start Loader (Non-blocking background download)
    await load_skills_from_s3(
        bucket_name="my-skills", 
        auto_register=True
    )
    
    # 2. (Optional) Wait for core search readiness
    while not SkillRouter.is_healthy():
        await asyncio.sleep(1)
        
    print("Skill System Ready! 🚀")
```

### Runtime Routing

```python
from services.manager import SkillRouter, SkillManager

async def chat_endpoint(user_message: str, session_id: str):
    
    # 1. Check Active Context
    active_skill = SkillManager.get_active(session_id)
    if active_skill:
        await SkillManager.decrement_ttl(session_id)
        return execute_skill(active_skill, user_message)
    
    # 2. Route New Intent
    skill_id = await SkillRouter.match_skill(user_message)
    
    if skill_id:
        # 3. Activate New Skill
        await SkillManager.activate(session_id, skill_id)
        skill = SkillRegistry.get(skill_id)
        return execute_skill(skill, user_message)
    
    else:
        # 4. Fallback
        return llm_chat(user_message)
```

## 5. Project Structure

- `services/`, `loaders/`, `search/`, `dsl/`: 核心逻辑。
  - `main.py`: 后端应用入口。
- `scripts/`: 管理和测试脚本。
- `tests/`: 测试套件。
- `docs/`: 设计和规划文档。

## 6. 快速开始 (本地开发)

### 环境准备
- Python 3.10+ (推荐使用 [uv](https://github.com/astral-sh/uv))
- Node.js 18+ & pnpm (前端)
- Docker (用于运行 MinIO)

### 步骤
1. **启动存储 (MinIO)**
   ```bash
   docker-compose up -d minio
   ```
   访问 [http://localhost:9001](http://localhost:9001) (minioadmin / minioadmin) 并创建一个名为 `skills` 的 Bucket。

2. **配置环境**
   ```bash
   cp .env.example .env
   # 根据需要修改 .env 中的配置
   ```

3. **安装并运行后端**
   ```bash
   uv sync
   uv run main.py
   ```
   后端运行在 [http://localhost:8000](http://localhost:8000)。

4. **安装并运行前端**
   ```bash
   cd frontend
   pnpm install
   pnpm dev
   ```
   前端运行在 [http://localhost:3000](http://localhost:3000)。

## 7. Docker 部署指南 (推荐)

这是最简单、最快的一键部署方式，集成了 MinIO、后端和前端。

### 1. 准备环境
确保你的系统已安装 **Docker** 和 **Docker Compose**。

### 2. 获取代码与配置
```bash
git clone <your-repo-url>
cd skill-manager
cp .env.example .env
```

### 3. 一键启动
```bash
docker-compose up -d
```
Docker Compose 将会自动：
- 启动 **MinIO** 并自动创建 `skills` 存储桶。
- 构建并启动 **Backend** 服务（自动加载 NLP 模型）。
- 构建并启动 **Frontend** 服务（并通过 Nginx 进行反向代理）。

### 4. 访问服务
- **Skill Manager 界面**: [http://localhost](http://localhost) (默认 80 端口)
- **API 文档 (Swagger)**: [http://localhost/api/docs](http://localhost/api/docs)
- **MinIO 管理后台**: [http://localhost:9001](http://localhost:9001)

### 5. 导入初始技能
你可以使用以下命令将本地 `library` 中的技能导入到系统中：
```bash
docker-compose exec backend python scripts/import_library_skills.py
```

## 8. 高级配置

### Namespace 隔离 (Guardrail)
Skill Manager 支持多租户/场景隔离。如果你希望为特定的 Agent 锁定 Namespace，可以在连接 MCP 时发送 `X-Namespace` Header：

```bash
# 在 mcp-agent 配置中
headers:
  X-Namespace: "customer-service"
```
服务端会自动忽略 LLM 传入的 namespace 参数，并强制锁定在 `customer-service` 下。

## 9. 项目结构

- `services/`: 核心业务逻辑（Skill 管理、路由、向量库）。
- `loaders/`: 技能加载器（支持 S3 和本地文件系统）。
- `search/`: 向量搜索引擎与文本重排序逻辑。
- `frontend/`: 基于 React + Vite 的管理界面。
- `examples/`: 包含 `mcp_agent` 的使用示例。
- `library/`: 预置的基础技能库。
