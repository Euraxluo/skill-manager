# OpenCode Skill Module

The `opencode.skill` module provides the core framework for defining, loading, and managing "Skills" in the OpenCode system. A Skill encapsulates a specific capability (e.g., translation, data analysis) with a system prompt (Instruction), metadata, and optional MCP tools.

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
from opencode.skill.dsl import skill, tool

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
from opencode.skill.loaders import load_skills_from_s3
from opencode.skill.manager import SkillRouter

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
from opencode.skill.manager import SkillRouter, SkillManager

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

- `opencode/skill/`: Core package.
  - `api.py`: FastAPI application entry point.
  - `models.py`, `manager.py`, `search/`: Core logic and data models.
- `scripts/`: Utility scripts for management and testing.
  - `import_library_skills.py`: Import skills from `library/`.
  - `demo_search.py`: Interactive search demo.
- `tests/`: Test suite.
  - `test_hybrid_search.py`: Quality verification script.
- `docs/`: Design and planning documentation.

## 6. Running Scripts

Since scripts are now in the `scripts/` package, run them as modules from the `backend/src` directory:

```bash
# Import skills
uv run python -m opencode.skill.scripts.import_library_skills

# Run search demo
uv run python -m opencode.skill.scripts.demo_search
```
