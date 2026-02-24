# Skill Management Center 后端实现文档

本文档详细描述了 Skill Manager Skill Platform 的后端架构设计与实现细节。该平台旨在提供一个健壮的、基于对象存储（OSS）的无服务器数据库架构，用于管理、发现和执行 AI 技能。

## 目录

1. [概述](#1-概述)
   1.1 [平台介绍](#11-平台介绍)
   1.2 [核心设计理念](#12-核心设计理念)
   1.3 [架构总览](#13-架构总览)
2. [存储架构设计](#2-存储架构设计)
   2.1 [OSS-Native Serverless Database 原理](#21-oss-native-serverless-database-原理)
   2.2 [S3 存储目录结构](#22-s3-存储目录结构)
   2.3 [核心优化策略](#23-核心优化策略)
3. [数据模型定义](#3-数据模型定义)
   3.1 [Skill 元数据模型](#31-skill-元数据模型)
   3.2 [版本历史模型](#32-版本历史模型)
   3.3 [索引文件结构（index.json）](#33-索引文件结构-indexjson)
   3.4 [Journal 日志结构](#34-journal-日志结构)
4. [API 接口设计](#4-api-接口设计)
   4.1 [Discovery APIs（内存搜索）](#41-discovery-apis-内存搜索)
   4.2 [Management APIs（元数据操作）](#42-management-apis-元数据操作)
   4.3 [Content APIs（内容读取）](#43-content-apis-内容读取)
5. [核心工作流实现](#5-核心工作流实现)
   5.1 [发布流程（Publish Workflow）](#51-发布流程-publish-workflow)
   5.2 [内容读取流程（Get Content Workflow）](#52-内容读取流程-get-content-workflow)
   5.3 [版本历史流程（Version History Workflow）](#53-版本历史流程-version-history-workflow)
   5.4 [列表查询流程（List Skills Workflow）](#54-列表查询流程-list-skills-workflow)
6. [语义搜索引擎](#6-语义搜索引擎)
   6.1 [Split-Brain Loading 架构](#61-split-brain-loading-架构)
   6.2 [SkillRouter 向量索引](#62-skillrouter-向量索引)
   6.3 [POST /query 接口实现](#63-post-query-接口实现)
   6.4 [混合搜索与重排序](#64-混合搜索与重排序)
7. [并发与一致性](#7-并发与一致性)
   7.1 [Append-Only 写入模式](#71-append-only-写入模式)
   7.2 [Journal Compaction 压缩机制](#72-journal-compaction-压缩机制)
   7.3 [Race Condition 防护](#73-race-condition-防护)
8. [生命周期管理](#8-生命周期管理)
   8.1 [Soft Delete 软删除机制](#81-soft-delete-软删除机制)
   8.2 [Schema Validation 数据校验](#82-schema-validation-数据校验)
   8.3 [分页与流量保护](#83-分页与流量保护)
9. [缓存策略](#9-缓存策略)
   9.1 [内存缓存设计](#91-内存缓存设计)
   9.2 [HTTP 强缓存（Immutable）](#92-http-强缓存-immutable)
   9.3 [ETag 与条件请求](#93-etag-与条件请求)
10. [部署与运维](#10-部署与运维)
    10.1 [启动流程](#101-启动流程)
    10.2 [健康检查](#102-健康检查)
    10.3 [性能指标](#103-性能指标)

---

## 1. 概述

### 1.1 平台介绍

Skill Manager Skill Platform 是现有 `skill-manager` 后端的扩展与升级。其核心目标是提供一个对开发者友好、高性能且易于维护的技能管理中心。

**主要功能：**
*   **可视化管理**：提供用于管理、编辑和发现技能的前端界面支持。
*   **版本控制**：支持技能的多版本管理、草稿、发布、回滚及差异对比。
*   **语义搜索**：基于向量的语义检索能力，支持自然语言查找技能（如 "帮我清洗销售数据"）。
*   **独立部署**：后端架构设计为可独立部署的服务，不依赖传统的关系型数据库（如 MySQL/PostgreSQL），而是采用基于对象存储（OSS/S3）的无服务数据库架构。

### 1.2 核心设计理念

为了在仅仅使用 OSS 的情况下实现高并发、低延迟的数据库特性，本架构引入了 **LSM-Tree (Log-Structured Merge-Tree)** 的思想，将 "写" 操作转换为 "追加 (Append)"，将 "合并 (Merge)" 操作后置或在读取时进行。

**三大核心原则：**

1.  **以空间换时间 (Space for Time)**
    *   OSS 存储成本低廉但网络 IO 延迟较高。
    *   策略：不仅存储原始数据，还存储"预计算结果"。例如，发布新版本时，直接物理复制一份到 `latest` 目录，而不是存储指针。这使得读取最新版本始终只需 1 次 OSS 请求。

2.  **增量日志 (Append-Only Journaling)**
    *   解决并发写冲突和锁竞争问题。
    *   策略：发布时不再锁定并重写巨大的全局索引文件 (`index.json`)，而是写入一个微小的、带时间戳的 JSON 文件（Delta）到 `system/journal/` 目录。
    *   效果：写操作变为 O(1)，且天然支持并发（文件名唯一）。

3.  **双脑加载与读时合并 (Split-Brain Loading & Read-Repair)**
    *   解决启动速度与数据一致性问题。
    *   **Split-Brain Loading**：
        *   **Router (快)**：启动时仅下载轻量级的 `index.json`（元数据+向量），在此基础上构建内存索引，实现毫秒级启动。
        *   **Executor (懒)**：只有在真正需要执行某个技能时，才去下载沉重的 `SKILL.md` 内容。
    *   **Read-Repair**：列表查询 API 在内存中合并 "基准快照 (Snapshot)" 和 "增量日志 (Journal)"，向用户呈现最新的视图。

### 1.3 架构总览

系统采用分层架构，核心围绕 OSS 存储布局展开。

```mermaid
graph TD
    subgraph OSS ["Object Storage Layer (S3)"]
        Index["system/index.json<br/>(Global Metadata)"]
        Journal["system/journal/*.json<br/>(Write-Ahead Logs)"]
        Files["skills/{id}/versions/*<br/>(Immutable Content)"]
    end

    subgraph Backend ["Backend Service"]
        direction TB
        Loader["S3SkillLoader<br/>(Data Ingestion)"]
        Router["SkillRouter<br/>(Vector Search Engine)"]
        Manager["SkillManager<br/>(Execution & Lifecycle)"]
        Compactor["Journal Compactor<br/>(Background Merge)"]
    end

    subgraph Clients
        User["User / Agent"]
    end

    %% Data Flow
    Index --> |"1. Fast Load (Metadata)"| Loader
    Loader --> |"2. Ingest"| Router
    Journal --> |"Merge on Read"| Manager
    
    User --> |"Search (Memory)"| Router
    User --> |"Publish (Append)"| Journal
    User --> |"Get Content (Lazy)"| Manager
    Manager --> |"Fetch (On-demand)"| Files
    
    %% Compaction
    Journal -.-> |"Async Merge"| Compactor
    Compactor -.-> |"Update"| Index
```

**关键组件：**

*   **OSS Layer**: 唯一的持久化存储层，承担数据库角色。
*   **S3SkillLoader**: 负责与 S3 交互，实现 Split-Brain Loading 策略，区分元数据加载和内容加载。
*   **SkillRouter**: 基于内存的向量搜索引擎，处理语义查询。
*   **SkillManager**: 处理具体的 CRUD 业务逻辑，负责合并 Journal 和 Snapshot。
*   **Journal Compactor**: 后台任务，定期将零散的日志文件合并为全量索引，防止读放大。

---

## 2. 存储架构设计

本章详细描述了基于 OSS 实现 "无服务数据库" 的底层结构。该设计严格区分"元数据"与"内容数据"，并利用 OSS 的特性（高吞吐、低成本、强一致性 Put/Copy）来优化读写性能。

### 2.1 OSS-Native Serverless Database 原理

传统的数据库使用 B-Tree 或 LSM-Tree 将数据存储在本地磁盘或块存储上，通过复杂的锁机制保证 ACID。而在 OSS 环境下，文件对象（Object）一旦写入即不可修改（Immutable），且 List/Put 操作延迟远高于本地磁盘。

因此，我们的架构遵循 **Read-Heavy, Write-Append** 模式：

*   **Read-Heavy (读密集)**：绝大多数流量是 Skill 的查询和执行。必须将这部分流量优化到极致（O(1) 复杂度），利用 OSS 的 CDN 或缓存特性。
*   **Write-Append (追加写)**：所有的"更新"操作（如发布新版本、修改 Tag）都不去直接修改原文件，而是写入一个新的、不可变的 "Journal（日志）" 文件。
*   **Lazy Merge (懒合并)**：系统不在写入时立即合并索引（这会阻塞写入），而是在读取时（Read-Repair）或后台异步（Compaction）进行合并。

### 2.2 S3 存储目录结构

我们设计了清晰的目录结构来支撑上述原理。核心分为 `system`（元数据区）和 `skills`（内容数据区）。

```text
s3://skill-bucket/
├── system/
│   ├── index_snapshot.json     # [基准快照] 全量索引（只读，定期更新），包含截至某时刻的所有 Skill 元数据。
│   └── journal/                # [增量日志] 存放最近发布的变更，代替数据库的 WAL (Write-Ahead Log)。
│       ├── 1709880001_skill-a_update.json
│       ├── 1709880005_skill-b_create.json
│       └── ...
├── skills/
│   ├── {namespace}/
│   │   ├── {skill_id}/
│   │   │   ├── latest/         # [优化点1: O(1)读取] 直接存储最新版本的实际内容，而非指针。
│   │   │   │   ├── SKILL.md    # 执行器直接读取此文件
│   │   │   │   └── meta.json   # 该版本的元数据
│   │   │   ├── history/        # [优化点2: 无锁历史] 存放版本历史碎片，而非单个大 JSON。
│   │   │   │   ├── 1700000001_v1.0.0.json
│   │   │   │   ├── 1700000050_v1.0.1.json
│   │   │   │   └── ...
│   │   │   ├── versions/       # [不可变版本库] 存放所有历史版本的实际内容。
│   │   │   │   ├── v1.0.0/
│   │   │   │   │   ├── SKILL.md
│   │   │   │   │   └── meta.json
│   │   │   │   ├── v1.0.1/
│   │   │   │   └── ...
│   │   │   └── draft/          # [草稿区] 允许随意读写的临时区域。
│   │   │       ├── SKILL.md
│   │   │       └── meta.json
```

### 2.3 核心优化策略

为了解决 OSS 的局限性，我们采用了以下三个核心优化策略：

#### A. Space for Time (空间换时间)
**问题**：读取一个 Skill 的最新版本通常需要两步：1. 读取指针文件知道最新版本号；2. 读取对应版本的目录。
**优化**：在 `skills/{id}/latest/` 目录下**物理复制**一份最新版本的 `SKILL.md`。
**收益**：
*   **执行器 (Executor)** 读取最新版本只需 **1 次请求**。
*   利用 OSS `CopyObject` 接口，复制操作在云端内部完成，不消耗服务器带宽。

#### B. Append-Only History (目录级版本历史)
**问题**：如果维护一个单一的 `history.json` 记录版本列表，多用户同时发布时会发生 Race Condition（互相覆盖数据），需要复杂的分布式锁。
**优化**：将 `history` 设计为一个**目录**，每个版本发布时，只向该目录 **Put (上传)** 一个带时间戳的独立小 JSON 文件（如 `1700000050_v1.0.1.json`）。
**收益**：
*   **零锁 (Zero-Lock)**：OSS 保证文件名为唯一键，互不干扰。
*   **并发安全**：User A 和 User B 可以毫秒级同时发布，系统天然保证最终一致性。

#### C. Split-Brain Loading (双脑加载)
**问题**：OSS 遍历大量文件极慢。如果启动时扫描所有 Skill 的 `SKILL.md` 来构建索引，系统启动时间将随 Skill 数量线性增长（数分钟）。
**优化**：
*   **Router (路由脑)**：只加载 `system/index_snapshot.json` + `system/journal/`，数据量极小（几百 KB），启动仅需毫秒。
*   **Executor (执行脑)**：仅在 Router 匹配到 Skill ID 后，才去 OSS 下载对应的 `SKILL.md`。
**收益**：
*   系统启动时间与 Skill 内容大小**完全解耦**。
*   实现 "启动即服务 (Ready-on-Start)"。

---

## 3. 数据模型定义

本章定义了系统中所有核心数据结构的 Pydantic 模型和 JSON Schema。这些模型确保类型安全、运行时校验，并作为 API 文档的 Source of Truth。

### 3.1 Skill 元数据模型

元数据模型分为两类：**轻量级摘要 (SkillSummary)** 用于 Router 内存索引，**完整定义 (SkillDefinition)** 用于 Executor 执行。

#### SkillSummary (路由用元数据)

```python
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime

class SkillSummary(BaseModel):
    """
    轻量级 Skill 元数据，用于 Router 构建向量索引。
    从 system/index_snapshot.json 加载。
    """
    id: str = Field(..., description="Skill 唯一标识符，如 'csv-analyzer'")
    name: str = Field(..., description="显示名称")
    namespace: str = Field(default="default", description="命名空间，用于权限隔离")
    description: str = Field(..., description="功能描述 (50-200 字)")
    when_to_use: str = Field(..., description="适用场景说明，用于语义匹配")
    
    tags: List[str] = Field(default_factory=list, description="标签列表，如 ['data', 'csv']")
    category: Optional[str] = Field(None, description="分类：utility, data-analysis, reporting")
    
    latest_version: str = Field(..., description="最新版本号，如 'v1.0.1'")
    s3_key: str = Field(..., description="S3 路径: skills/{ns}/{id}/latest/SKILL.md")
    
    # 可选：预计算的向量 (发布时生成，加载时直接使用)
    embedding_vector: Optional[List[float]] = Field(None, description="384/768 维向量")
    
    updated_at: datetime = Field(..., description="最后更新时间 (UTC)")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "csv-analyzer",
                "name": "CSV Data Analyzer",
                "namespace": "default",
                "description": "分析 CSV 文件的数据分布、缺失值、异常值",
                "when_to_use": "用户上传了 CSV 文件并需要进行数据探索",
                "tags": ["data", "csv", "analysis"],
                "category": "data-analysis",
                "latest_version": "v1.0.1",
                "s3_key": "skills/default/csv-analyzer/latest/SKILL.md",
                "updated_at": "2025-02-03T17:12:00Z"
            }
        }
```

#### SkillDefinition (完整定义)

```python
from typing import Dict, Any

class SkillDefinition(BaseModel):
    """
    完整的 Skill 定义，包含执行所需的所有信息。
    从 SKILL.md 解析而来。
    """
    # 基础元数据 (继承 SkillSummary 的字段)
    id: str
    name: str
    namespace: str
    description: str
    when_to_use: str
    version: str
    
    # 执行指令 (核心部分)
    instruction: str = Field(..., description="System Prompt / Expert Instruction")
    
    # 工具与数据依赖
    allowed_tools: List[str] = Field(default_factory=list, description="允许调用的 MCP 工具列表")
    required_data: List[str] = Field(default_factory=list, description="需要的表/Schema 名称")
    
    # LLM 参数覆盖
    params_override: Optional[Dict[str, Any]] = Field(None, description="如 {'temperature': 0.3}")
    
    # 生命周期控制
    ttl: Optional[int] = Field(None, description="会话中激活后的有效轮次")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "csv-analyzer",
                "name": "CSV Data Analyzer",
                "version": "v1.0.1",
                "instruction": "You are an expert data analyst...",
                "allowed_tools": ["read_csv", "plot_chart"],
                "params_override": {"temperature": 0.2}
            }
        }
```

### 3.2 版本历史模型

#### VersionRecord (历史碎片)

```python
class VersionRecord(BaseModel):
    """
    单个版本的历史记录，对应 history/{timestamp}_{version}.json 文件。
    """
    version: str = Field(..., description="语义化版本号，如 'v1.0.1'")
    published_at: datetime = Field(..., description="发布时间 (UTC)")
    message: str = Field(..., description="发布说明 / Changelog")
    author: Optional[str] = Field(None, description="发布者 ID")
    s3_path: str = Field(..., description="versions/v1.0.1/SKILL.md 的完整 S3 Key")
    
    class Config:
        json_schema_extra = {
            "example": {
                "version": "v1.0.1",
                "published_at": "2025-02-03T17:00:00Z",
                "message": "修复 CSV 编码问题",
                "author": "user_123",
                "s3_path": "skills/default/csv-analyzer/versions/v1.0.1/SKILL.md"
            }
        }
```

**存储格式**：每个文件名为 `{timestamp}_{version}.json`，例如：

```json
// skills/default/csv-analyzer/history/1709880050_v1.0.1.json
{
  "version": "v1.0.1",
  "published_at": "2025-02-03T17:00:00Z",
  "message": "Fixed CSV encoding issue",
  "author": "user_123",
  "s3_path": "skills/default/csv-analyzer/versions/v1.0.1/SKILL.md"
}
```

### 3.3 索引文件结构 (index.json)

`system/index_snapshot.json` 是**全局真理源 (Source of Truth)**，包含所有 Skill 的摘要信息。

#### JSON Schema

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "type": "object",
  "properties": {
    "version": {
      "type": "string",
      "description": "索引文件版本号"
    },
    "generated_at": {
      "type": "string",
      "format": "date-time",
      "description": "生成时间 (UTC)"
    },
    "total_skills": {
      "type": "integer",
      "description": "技能总数"
    },
    "skills": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "id": { "type": "string" },
          "name": { "type": "string" },
          "namespace": { "type": "string" },
          "description": { "type": "string" },
          "when_to_use": { "type": "string" },
          "tags": { "type": "array", "items": { "type": "string" } },
          "category": { "type": "string" },
          "latest_version": { "type": "string" },
          "path": { "type": "string" },
          "embedding_vector": { 
            "type": "array", 
            "items": { "type": "number" },
            "description": "可选：预计算向量"
          },
          "updated_at": { "type": "string", "format": "date-time" }
        },
        "required": ["id", "name", "description", "when_to_use", "latest_version", "path"]
      }
    }
  },
  "required": ["version", "generated_at", "total_skills", "skills"]
}
```

#### 示例

```json
{
  "version": "2025.02.03.001",
  "generated_at": "2025-02-03T17:12:00Z",
  "total_skills": 2,
  "skills": [
    {
      "id": "csv-analyzer",
      "name": "CSV Data Analyzer",
      "namespace": "default",
      "description": "分析 CSV 文件的数据分布、缺失值、异常值",
      "when_to_use": "用户上传了 CSV 文件并需要进行数据探索",
      "tags": ["data", "csv", "analysis"],
      "category": "data-analysis",
      "latest_version": "v1.0.1",
      "path": "skills/default/csv-analyzer/latest/SKILL.md",
      "updated_at": "2025-02-03T17:00:00Z"
    },
    {
      "id": "translator-en",
      "name": "English Translator",
      "namespace": "default",
      "description": "将任意语言文本翻译为英文",
      "when_to_use": "用户需要翻译文本",
      "tags": ["translation", "nlp"],
      "category": "utility",
      "latest_version": "v1.0.0",
      "path": "skills/default/translator-en/latest/SKILL.md",
      "updated_at": "2025-02-01T10:00:00Z"
    }
  ]
}
```

### 3.4 Journal 日志结构

`system/journal/` 下的每个文件代表一次变更操作（增、改、删）。

#### JournalEntry Model

```python
from enum import Enum

class JournalAction(str, Enum):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"

class JournalEntry(BaseModel):
    """
    Journal 日志条目，对应 system/journal/{timestamp}_{skill_id}_{action}.json
    """
    action: JournalAction
    skill_id: str
    namespace: str = "default"
    timestamp: datetime
    
    # Payload: 根据 action 不同而变化
    payload: Dict[str, Any] = Field(..., description="具体的变更数据")
    
    class Config:
        json_schema_extra = {
            "example_create": {
                "action": "create",
                "skill_id": "new-skill",
                "namespace": "default",
                "timestamp": "2025-02-03T17:15:00Z",
                "payload": {
                    "name": "New Skill",
                    "description": "A new skill",
                    "version": "v1.0.0",
                    "path": "skills/default/new-skill/latest/SKILL.md"
                }
            },
            "example_delete": {
                "action": "delete",
                "skill_id": "old-skill",
                "namespace": "default",
                "timestamp": "2025-02-03T17:20:00Z",
                "payload": {
                    "__deleted": True
                }
            }
        }
```

#### 具体示例

**Create/Update 操作**：
```json
// system/journal/1709880900_csv-analyzer_update.json
{
  "action": "update",
  "skill_id": "csv-analyzer",
  "namespace": "default",
  "timestamp": "2025-02-03T17:15:00Z",
  "payload": {
    "name": "CSV Data Analyzer",
    "description": "Enhanced CSV analysis with statistical insights",
    "latest_version": "v1.0.2",
    "tags": ["data", "csv", "analysis", "statistics"],
    "path": "skills/default/csv-analyzer/latest/SKILL.md",
    "updated_at": "2025-02-03T17:15:00Z"
  }
}
```

**Delete 操作 (软删除)**：
```json
// system/journal/1709881000_old-skill_delete.json
{
  "action": "delete",
  "skill_id": "old-skill",
  "namespace": "default",
  "timestamp": "2025-02-03T17:20:00Z",
  "payload": {
    "__deleted": true
  }
}
```


---

## 4. API 接口设计

本章详细定义了所有 RESTful API 端点。接口设计遵循 **OSS-Only 约束**，严格区分内存操作（Discovery）和 OSS 操作（Management/Content）。

### 4.1 Discovery APIs（内存搜索）

这些接口完全基于内存中的 `index.json` + `journal` 合并结果，**零 OSS IO**，响应时间 < 50ms。

#### POST /api/v1/skills/query

**功能**：语义搜索 Skill（核心接口）

**请求体**：
```json
{
  "query": "帮我分析一下这个CSV文件的数据趋势",
  "top_k": 5,
  "threshold": 0.6,
  "filters": {
    "category": "data-analysis",
    "tags": ["csv"]
  }
}
```

**响应体**：
```json
{
  "matches": [
    {
      "skill_id": "csv-analyzer",
      "name": "CSV Data Analyzer",
      "description": "分析 CSV 文件的数据分布、缺失值、异常值",
      "score": 0.89,
      "when_to_use": "用户上传了 CSV 文件并需要进行数据探索",
      "required_tools": ["read_csv", "plot_chart"]
    }
  ],
  "total_candidates": 120,
  "inference_time_ms": 23.5
}
```

**实现要点**：
- 向量计算在内存中进行（NumPy/FAISS）
- 结果直接从 `metadata_store` 字典读取
- 支持混合搜索（向量 + 关键词）

#### GET /api/v1/skills

**功能**：列出所有 Skill（支持分页和过滤）

**查询参数**：
- `page`: 页码（默认 1）
- `page_size`: 每页数量（默认 20，最大 100）
- `category`: 分类过滤
- `tags`: 标签过滤（逗号分隔）
- `namespace`: 命名空间过滤

**响应体**：
```json
{
  "skills": [
    {
      "id": "csv-analyzer",
      "name": "CSV Data Analyzer",
      "description": "分析 CSV 文件的数据分布",
      "category": "data-analysis",
      "tags": ["data", "csv"],
      "latest_version": "v1.0.1",
      "updated_at": "2025-02-03T17:00:00Z"
    }
  ],
  "total": 120,
  "page": 1,
  "page_size": 20,
  "total_pages": 6
}
```

**实现要点**：
- 先合并 `index_snapshot.json` 和 `journal/*.json`（Read-Repair）
- 过滤和分页在内存中完成（Python list comprehension）
- 结果缓存 1 分钟

### 4.2 Management APIs（元数据操作）

这些接口涉及 OSS 读写，但仅操作元数据文件（小文件，KB级别）。

#### POST /api/v1/skills

**功能**：创建或更新草稿

**请求体**：
```json
{
  "id": "new-skill",
  "namespace": "default",
  "name": "New Skill",
  "description": "A new skill for testing",
  "instruction": "You are an expert...",
  "allowed_tools": ["tool1"],
  "tags": ["test"]
}
```

**响应体**：
```json
{
  "skill_id": "new-skill",
  "draft_path": "skills/default/new-skill/draft/SKILL.md",
  "message": "Draft saved successfully"
}
```

**实现逻辑**：
1. 校验：Pydantic Model 验证
2. 生成 SKILL.md（YAML frontmatter + Markdown）
3. 上传到 `skills/{ns}/{id}/draft/SKILL.md`

#### PUT /api/v1/skills/{id}/publish

**功能**：发布草稿为新版本（核心写操作）

**请求体**：
```json
{
  "version": "v1.0.1",
  "message": "Fixed encoding issue"
}
```

**响应体**：
```json
{
  "skill_id": "csv-analyzer",
  "version": "v1.0.1",
  "published_at": "2025-02-03T17:15:00Z",
  "journal_file": "system/journal/1709880900_csv-analyzer_update.json"
}
```

**实现流程**（关键优化）：
```python
async def publish_skill(skill_id: str, version: str, message: str):
    # 1. Pre-flight Check: 校验草稿格式
    draft_content = await s3.get_object(f"skills/{ns}/{skill_id}/draft/SKILL.md")
    skill_def = parse_skill_md(draft_content)  # 抛异常则拒绝发布
    
    # 2. Copy Object (OSS 内部操作，极快)
    await s3.copy_object(
        src=f"skills/{ns}/{skill_id}/draft/SKILL.md",
        dest=f"skills/{ns}/{skill_id}/versions/{version}/SKILL.md"
    )
    
    # 3. Update Latest (覆盖)
    await s3.copy_object(
        src=f"skills/{ns}/{skill_id}/draft/SKILL.md",
        dest=f"skills/{ns}/{skill_id}/latest/SKILL.md"
    )
    
    # 4. Write History Fragment (Append-Only)
    history_entry = {
        "version": version,
        "published_at": datetime.utcnow().isoformat(),
        "message": message,
        "s3_path": f"skills/{ns}/{skill_id}/versions/{version}/SKILL.md"
    }
    timestamp = int(time.time())
    await s3.put_object(
        key=f"skills/{ns}/{skill_id}/history/{timestamp}_{version}.json",
        body=json.dumps(history_entry)
    )
    
    # 5. Write Journal (Append-Only)
    journal_entry = {
        "action": "update",
        "skill_id": skill_id,
        "timestamp": datetime.utcnow().isoformat(),
        "payload": {
            "name": skill_def.name,
            "description": skill_def.description,
            "latest_version": version,
            "path": f"skills/{ns}/{skill_id}/latest/SKILL.md"
        }
    }
    journal_key = f"system/journal/{timestamp}_{skill_id}_update.json"
    await s3.put_object(key=journal_key, body=json.dumps(journal_entry))
    
    # 6. (可选) 触发 Compaction 检查
    if await should_compact():
        asyncio.create_task(compact_journals())
    
    return {"version": version, "journal_file": journal_key}
```

#### DELETE /api/v1/skills/{id}

**功能**：软删除 Skill

**响应体**：
```json
{
  "skill_id": "old-skill",
  "deleted_at": "2025-02-03T17:20:00Z",
  "message": "Skill marked as deleted"
}
```

**实现逻辑**：
- 向 Journal 写入 `{"action": "delete", "__deleted": true}`
- **不删除** OSS 上的实际文件（保留历史）
- Router 在 `ingest_metadata` 时看到 `__deleted` 标记，自动跳过

### 4.3 Content APIs（内容读取）

这些接口读取具体的 SKILL.md 文件内容。

#### GET /api/v1/skills/{id}

**功能**：获取 Skill 的最新版本完整定义

**响应体**：
```json
{
  "id": "csv-analyzer",
  "name": "CSV Data Analyzer",
  "version": "v1.0.1",
  "instruction": "You are an expert data analyst. When the user uploads a CSV file...",
  "allowed_tools": ["read_csv", "plot_chart"],
  "params_override": {"temperature": 0.2}
}
```

**实现逻辑**：
```python
async def get_skill(skill_id: str):
    # 1. 从 latest 读取（O(1)）
    content = await s3.get_object(f"skills/{ns}/{skill_id}/latest/SKILL.md")
    
    # 2. 解析并返回
    skill_def = parse_skill_md(content)
    return skill_def.dict()
```

**缓存策略**：
- 内存 LRU Cache（最多缓存 100 个 Skill）
- TTL = 5 分钟（`latest` 可能被更新）

#### GET /api/v1/skills/{id}/versions

**功能**：获取版本历史列表

**响应体**：
```json
{
  "skill_id": "csv-analyzer",
  "versions": [
    {
      "version": "v1.0.1",
      "published_at": "2025-02-03T17:00:00Z",
      "message": "Fixed encoding issue"
    },
    {
      "version": "v1.0.0",
      "published_at": "2025-02-01T10:00:00Z",
      "message": "Initial release"
    }
  ]
}
```

**实现逻辑**：
```python
async def get_version_history(skill_id: str):
    # 1. List history/ 目录
    objects = await s3.list_objects(prefix=f"skills/{ns}/{skill_id}/history/")
    
    # 2. 并发下载所有 JSON 文件
    tasks = [s3.get_object(obj.key) for obj in objects]
    contents = await asyncio.gather(*tasks)
    
    # 3. 解析并按时间排序
    records = [json.loads(c) for c in contents]
    records.sort(key=lambda x: x['published_at'], reverse=True)
    
    return {"versions": records}
```

#### GET /api/v1/skills/{id}/versions/{version}

**功能**：获取特定版本的内容

**响应体**：与 `GET /api/v1/skills/{id}` 相同，但读取特定版本。

**实现逻辑**：
```python
async def get_skill_version(skill_id: str, version: str):
    # 读取不可变版本
    content = await s3.get_object(
        f"skills/{ns}/{skill_id}/versions/{version}/SKILL.md"
    )
    skill_def = parse_skill_md(content)
    return skill_def.dict()
```

**缓存策略**：
- **强缓存**（版本不可变）
- 响应头：`Cache-Control: public, max-age=31536000, immutable`
- 后端内存永久缓存

### 4.4 API 性能指标

| 接口 | 目标延迟 | OSS 交互次数 | 缓存策略 |
|------|---------|-------------|---------|
| `POST /query` | < 50ms | 0 | 内存索引（启动时加载） |
| `GET /skills` | < 100ms | 0 | 内存合并 + 1 分钟缓存 |
| `POST /skills` (草稿) | < 200ms | 1 次 Put | 无 |
| `PUT /publish` | < 500ms | 3 次 Copy + 2 次 Put | 无 |
| `GET /skills/{id}` | < 150ms | 1 次 Get (首次) | LRU 5 分钟 |
| `GET /versions` | < 300ms | N 次 Get (并发) | 按需 |
| `GET /versions/{ver}` | < 100ms | 1 次 Get (首次) | 永久缓存 |


---

## 5. 核心工作流实现

本章通过序列图和伪代码详细描述四个核心工作流的实现细节。

### 5.1 发布流程（Publish Workflow）

**目标**：将草稿发布为不可变版本，同时更新全局索引，实现零锁并发。

#### 流程图

```mermaid
sequenceDiagram
    participant User
    participant API
    participant Validator
    participant S3
    participant Journal

    User->>API: PUT /skills/{id}/publish
    API->>Validator: 校验草稿格式
    Validator->>S3: GET draft/SKILL.md
    S3-->>Validator: 返回草稿内容
    Validator->>Validator: 解析 & 校验 (Pydantic)
    
    alt 校验失败
        Validator-->>User: 400 Bad Request
    else 校验通过
        Validator->>S3: COPY draft → versions/v1.0.1/
        Validator->>S3: COPY draft → latest/
        Validator->>S3: PUT history/{ts}_v1.0.1.json
        Validator->>Journal: PUT journal/{ts}_{id}_update.json
        
        Journal->>API: 检查 Journal 数量
        alt Journal 文件 > 50
            API->>API: 触发后台 Compaction
        end
        
        API-->>User: 200 OK (发布成功)
    end
```

#### 伪代码实现

```python
async def publish_skill(
    skill_id: str, 
    namespace: str,
    version: str, 
    message: str,
    author: str
) -> PublishResult:
    """
    发布流程核心实现
    """
    draft_key = f"skills/{namespace}/{skill_id}/draft/SKILL.md"
    version_key = f"skills/{namespace}/{skill_id}/versions/{version}/SKILL.md"
    latest_key = f"skills/{namespace}/{skill_id}/latest/SKILL.md"
    
    # === Step 1: Pre-flight Validation ===
    try:
        draft_content = await s3_client.get_object(Bucket=bucket, Key=draft_key)
        skill_def = SkillDefinition.parse_from_md(draft_content)
    except ValidationError as e:
        raise HTTPException(400, f"Draft validation failed: {e}")
    except S3Error:
        raise HTTPException(404, "Draft not found")
    
    # === Step 2: Copy to Versioned Storage (Immutable) ===
    await s3_client.copy_object(
        CopySource={'Bucket': bucket, 'Key': draft_key},
        Bucket=bucket,
        Key=version_key
    )
    
    # === Step 3: Update Latest (Atomic Replacement) ===
    await s3_client.copy_object(
        CopySource={'Bucket': bucket, 'Key': draft_key},
        Bucket=bucket,
        Key=latest_key
    )
    
    # === Step 4: Append History Fragment ===
    timestamp = int(time.time())
    history_entry = VersionRecord(
        version=version,
        published_at=datetime.utcnow(),
        message=message,
        author=author,
        s3_path=version_key
    )
    history_key = f"skills/{namespace}/{skill_id}/history/{timestamp}_{version}.json"
    await s3_client.put_object(
        Bucket=bucket,
        Key=history_key,
        Body=history_entry.json()
    )
    
    # === Step 5: Append Journal Entry ===
    journal_entry = JournalEntry(
        action=JournalAction.UPDATE,
        skill_id=skill_id,
        namespace=namespace,
        timestamp=datetime.utcnow(),
        payload={
            "name": skill_def.name,
            "description": skill_def.description,
            "when_to_use": skill_def.when_to_use,
            "tags": skill_def.tags,
            "latest_version": version,
            "path": latest_key,
            "updated_at": datetime.utcnow().isoformat()
        }
    )
    journal_key = f"system/journal/{timestamp}_{skill_id}_update.json"
    await s3_client.put_object(
        Bucket=bucket,
        Key=journal_key,
        Body=journal_entry.json()
    )
    
    # === Step 6: Trigger Compaction if Needed ===
    journal_count = await count_journal_files()
    if journal_count > COMPACTION_THRESHOLD:
        asyncio.create_task(run_compaction())
    
    return PublishResult(
        skill_id=skill_id,
        version=version,
        published_at=datetime.utcnow(),
        journal_file=journal_key
    )
```

### 5.2 内容读取流程（Get Content Workflow）

**目标**：以最少的 OSS 请求次数获取 Skill 内容，利用缓存优化性能。

#### 流程图

```mermaid
sequenceDiagram
    participant User
    participant API
    participant Cache
    participant S3

    User->>API: GET /skills/{id}
    API->>Cache: 检查 LRU Cache
    
    alt 缓存命中
        Cache-->>API: 返回缓存内容
        API-->>User: 200 OK (from cache)
    else 缓存未命中
        API->>S3: GET latest/SKILL.md
        S3-->>API: 返回内容
        API->>API: 解析 Markdown
        API->>Cache: 写入缓存 (TTL=5min)
        API-->>User: 200 OK (from S3)
    end
```

#### 伪代码实现

```python
from cachetools import TTLCache

# 全局 LRU 缓存
skill_cache = TTLCache(maxsize=100, ttl=300)  # 100个Skill, 5分钟过期

async def get_skill_content(skill_id: str, namespace: str = "default") -> SkillDefinition:
    """
    获取 Skill 最新版本内容
    """
    cache_key = f"{namespace}:{skill_id}"
    
    # === Step 1: Check Cache ===
    if cache_key in skill_cache:
        logger.debug(f"Cache hit for {cache_key}")
        return skill_cache[cache_key]
    
    # === Step 2: Fetch from S3 ===
    latest_key = f"skills/{namespace}/{skill_id}/latest/SKILL.md"
    try:
        response = await s3_client.get_object(Bucket=bucket, Key=latest_key)
        content = response['Body'].read().decode('utf-8')
    except S3Error as e:
        if e.code == 'NoSuchKey':
            raise HTTPException(404, f"Skill '{skill_id}' not found")
        raise
    
    # === Step 3: Parse & Validate ===
    skill_def = SkillDefinition.parse_from_md(content)
    
    # === Step 4: Write to Cache ===
    skill_cache[cache_key] = skill_def
    
    return skill_def
```

### 5.3 版本历史流程（Version History Workflow）

**目标**：快速列出所有版本，无需扫描 OSS 目录。

#### 流程图

```mermaid
sequenceDiagram
    participant User
    participant API
    participant S3

    User->>API: GET /skills/{id}/versions
    API->>S3: LIST history/ (prefix scan)
    S3-->>API: 返回文件列表 [1.json, 2.json, ...]
    
    par 并发下载
        API->>S3: GET history/1.json
        API->>S3: GET history/2.json
        API->>S3: GET history/3.json
    end
    
    S3-->>API: 返回所有 JSON 内容
    API->>API: 合并 & 排序 (by timestamp)
    API-->>User: 200 OK (完整历史列表)
```

#### 伪代码实现

```python
async def get_version_history(skill_id: str, namespace: str = "default") -> List[VersionRecord]:
    """
    获取版本历史（基于 history/ 目录碎片）
    """
    history_prefix = f"skills/{namespace}/{skill_id}/history/"
    
    # === Step 1: List Objects ===
    response = await s3_client.list_objects_v2(
        Bucket=bucket,
        Prefix=history_prefix
    )
    
    if 'Contents' not in response:
        return []  # 没有历史记录
    
    keys = [obj['Key'] for obj in response['Contents']]
    
    # === Step 2: Concurrent Download ===
    async def fetch_history(key: str) -> VersionRecord:
        obj = await s3_client.get_object(Bucket=bucket, Key=key)
        data = json.loads(obj['Body'].read().decode('utf-8'))
        return VersionRecord(**data)
    
    tasks = [fetch_history(key) for key in keys]
    records = await asyncio.gather(*tasks)
    
    # === Step 3: Sort by Timestamp (Descending) ===
    records.sort(key=lambda r: r.published_at, reverse=True)
    
    return records
```

### 5.4 列表查询流程（List Skills Workflow）

**目标**：合并 Index Snapshot 和 Journal，在内存中完成过滤和分页。

#### 流程图

```mermaid
sequenceDiagram
    participant User
    participant API
    participant MemCache
    participant S3

    User->>API: GET /skills?category=data&page=1
    API->>MemCache: 检查合并缓存 (1分钟TTL)
    
    alt 缓存命中
        MemCache-->>API: 返回合并后列表
    else 缓存未命中
        API->>S3: GET system/index_snapshot.json
        S3-->>API: 返回基准索引
        
        API->>S3: LIST system/journal/
        S3-->>API: 返回 Journal 文件列表
        
        par 并发下载 Journals
            API->>S3: GET journal/1.json
            API->>S3: GET journal/2.json
        end
        
        S3-->>API: 返回 Journal 内容
        API->>API: Merge (Snapshot + Journals)
        API->>MemCache: 写入缓存
    end
    
    API->>API: Filter (category=data)
    API->>API: Paginate (page=1, size=20)
    API-->>User: 200 OK (filtered & paginated)
```

#### 伪代码实现

```python
from datetime import datetime, timedelta

# 全局缓存
merged_index_cache = None
merged_index_cache_time = None
CACHE_TTL = timedelta(minutes=1)

async def list_skills(
    category: Optional[str] = None,
    tags: Optional[List[str]] = None,
    page: int = 1,
    page_size: int = 20
) -> PaginatedResponse:
    """
    列表查询 (Read-Repair 模式)
    """
    global merged_index_cache, merged_index_cache_time
    
    # === Step 1: Check Cache ===
    now = datetime.utcnow()
    if merged_index_cache and (now - merged_index_cache_time) < CACHE_TTL:
        skills = merged_index_cache
    else:
        # === Step 2: Load Snapshot ===
        snapshot_key = "system/index_snapshot.json"
        snapshot_obj = await s3_client.get_object(Bucket=bucket, Key=snapshot_key)
        snapshot_data = json.loads(snapshot_obj['Body'].read().decode('utf-8'))
        
        # 构建基础索引字典 {skill_id: SkillSummary}
        index_dict = {
            item['id']: SkillSummary(**item)
            for item in snapshot_data['skills']
        }
        
        # === Step 3: Load & Merge Journals ===
        journal_response = await s3_client.list_objects_v2(
            Bucket=bucket,
            Prefix="system/journal/"
        )
        
        if 'Contents' in journal_response:
            journal_keys = [obj['Key'] for obj in journal_response['Contents']]
            
            # 并发下载
            async def fetch_journal(key: str) -> JournalEntry:
                obj = await s3_client.get_object(Bucket=bucket, Key=key)
                return JournalEntry(**json.loads(obj['Body'].read().decode('utf-8')))
            
            journals = await asyncio.gather(*[fetch_journal(k) for k in journal_keys])
            
            # 合并逻辑
            for entry in journals:
                if entry.action == JournalAction.DELETE:
                    # 软删除：从索引中移除
                    index_dict.pop(entry.skill_id, None)
                else:
                    # 创建/更新：覆盖或新增
                    payload = entry.payload
                    index_dict[entry.skill_id] = SkillSummary(
                        id=entry.skill_id,
                        namespace=entry.namespace,
                        **payload
                    )
        
        # 转为列表并缓存
        skills = list(index_dict.values())
        merged_index_cache = skills
        merged_index_cache_time = now
    
    # === Step 4: Filter ===
    filtered = skills
    if category:
        filtered = [s for s in filtered if s.category == category]
    if tags:
        filtered = [s for s in filtered if any(t in s.tags for t in tags)]
    
    # === Step 5: Paginate ===
    total = len(filtered)
    offset = (page - 1) * page_size
    paginated = filtered[offset:offset + page_size]
    
    return PaginatedResponse(
        skills=paginated,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size
    )
```


---

## 6. 语义搜索引擎

本章详细描述向量搜索的实现，这是系统的核心竞争力。

### 6.1 Split-Brain Loading 架构

**问题陈述**：如果在启动时下载所有 SKILL.md 文件（可能 100MB+），系统启动时间将达到数分钟，且 Router 无法使用。

**解决方案**：将数据加载分为两个独立的"大脑"：

```mermaid
graph LR
    subgraph Startup["启动阶段 (< 1s)"]
        Index[system/index.json<br/>200KB] --> Router[SkillRouter<br/>向量索引]
    end
    
    subgraph Runtime["运行时 (按需)"]
        Query[用户查询] --> Router
        Router --> SkillID[匹配到 skill_id]
        SkillID --> Loader[S3SkillLoader]
        Loader --> Download[下载 SKILL.md<br/>仅在需要时]
    end
    
    Index -.->|"轻量级元数据"| Startup
    Download -.->|"重量级内容"| Runtime
```

**核心设计**：
- **Router Brain (路由脑)**：只需要 `id`, `description`, `when_to_use`, `embedding_vector`
- **Executor Brain (执行脑)**：需要完整的 `instruction`, `allowed_tools`

### 6.2 SkillRouter 向量索引

#### 数据结构

```python
import numpy as np
from sentence_transformers import SentenceTransformer

class SkillRouter:
    def __init__(self, encoder_model: str = "all-MiniLM-L6-v2"):
        # Embedding 模型 (384 维)
        self.encoder = SentenceTransformer(encoder_model)
        
        # 核心索引
        self.ids: List[str] = []
        self.vectors: Optional[np.ndarray] = None  # Shape: (N, 384)
        self.metadata_store: Dict[str, SkillSummary] = {}
        
        # 状态标记
        self._is_ready = False
    
    async def ingest_metadata(self, summaries: List[SkillSummary]):
        """
        启动时调用：构建向量索引
        """
        texts = []
        self.ids = []
        self.metadata_store = {}
        
        for summary in summaries:
            # 构造语义文本 (权重技巧：重复重要字段)
            semantic_text = (
                f"{summary.name} {summary.name}. "
                f"{summary.description}. "
                f"Use when: {summary.when_to_use}. "
                f"Tags: {', '.join(summary.tags)}"
            )
            
            texts.append(semantic_text)
            self.ids.append(summary.id)
            self.metadata_store[summary.id] = summary
        
        # 批量计算向量 (或直接加载预计算向量)
        if hasattr(summaries[0], 'embedding_vector') and summaries[0].embedding_vector:
            # 使用预计算向量 (极速启动)
            self.vectors = np.array([s.embedding_vector for s in summaries])
        else:
            # 实时计算 (首次启动或无预计算)
            embeddings = self.encoder.encode(texts, show_progress_bar=False)
            # 归一化 (用于余弦相似度)
            norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
            self.vectors = embeddings / norms
        
        self._is_ready = True
        logger.info(f"Router ready with {len(self.ids)} skills")
    
    async def match(
        self, 
        query: str, 
        top_k: int = 5, 
        threshold: float = 0.5
    ) -> List[SkillMatch]:
        """
        语义匹配 (纯内存操作, < 50ms)
        """
        if not self._is_ready:
            raise RuntimeError("Router not initialized")
        
        # 1. 计算查询向量
        q_vec = self.encoder.encode([query])[0]
        q_vec = q_vec / np.linalg.norm(q_vec)
        
        # 2. 向量点积 (余弦相似度)
        scores = np.dot(self.vectors, q_vec)  # Shape: (N,)
        
        # 3. Top-K 索引
        top_indices = np.argsort(scores)[-top_k:][::-1]
        
        # 4. 构造结果
        results = []
        for idx in top_indices:
            score = float(scores[idx])
            if score < threshold:
                continue
            
            skill_id = self.ids[idx]
            meta = self.metadata_store[skill_id]
            
            results.append(SkillMatch(
                skill_id=skill_id,
                name=meta.name,
                description=meta.description,
                score=score,
                when_to_use=meta.when_to_use,
                required_tools=meta.allowed_tools if hasattr(meta, 'allowed_tools') else []
            ))
        
        return results
```

### 6.3 POST /query 接口实现

#### API 模型

```python
class SkillQueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    top_k: int = Field(5, ge=1, le=20)
    threshold: float = Field(0.5, ge=0.0, le=1.0)
    filters: Optional[Dict[str, Any]] = None

class SkillMatch(BaseModel):
    skill_id: str
    name: str
    description: str
    score: float
    when_to_use: str
    required_tools: List[str] = []

class SkillQueryResponse(BaseModel):
    matches: List[SkillMatch]
    total_candidates: int
    inference_time_ms: float
```

#### FastAPI 端点

```python
from fastapi import APIRouter, Depends
import time

api = APIRouter()

# 全局单例 Router
router_instance: SkillRouter = None

@api.post("/skills/query", response_model=SkillQueryResponse)
async def query_skills(payload: SkillQueryRequest):
    """
    语义搜索接口 (核心功能)
    
    性能目标: < 50ms
    OSS 交互: 0 次
    """
    start_time = time.perf_counter()
    
    # 执行向量搜索
    matches = await router_instance.match(
        query=payload.query,
        top_k=payload.top_k,
        threshold=payload.threshold
    )
    
    # 可选：应用过滤器
    if payload.filters:
        matches = apply_filters(matches, payload.filters)
    
    elapsed_ms = (time.perf_counter() - start_time) * 1000
    
    return SkillQueryResponse(
        matches=matches,
        total_candidates=len(router_instance.ids),
        inference_time_ms=elapsed_ms
    )

def apply_filters(matches: List[SkillMatch], filters: Dict) -> List[SkillMatch]:
    """
    后置过滤 (基于元数据)
    """
    filtered = matches
    
    if 'category' in filters:
        category = filters['category']
        filtered = [
            m for m in filtered 
            if router_instance.metadata_store[m.skill_id].category == category
        ]
    
    if 'tags' in filters:
        required_tags = set(filters['tags'])
        filtered = [
            m for m in filtered
            if required_tags & set(router_instance.metadata_store[m.skill_id].tags)
        ]
    
    return filtered
```

### 6.4 混合搜索与重排序

单纯的向量搜索有时会错过精确匹配（如用户直接输入 Skill ID）。

#### 混合搜索策略

```python
async def hybrid_match(query: str, top_k: int = 5) -> List[SkillMatch]:
    """
    混合搜索: 向量搜索 + 关键词加分
    """
    # === Stage 1: 向量搜索 ===
    vector_results = await router_instance.match(query, top_k=top_k * 2)
    
    # === Stage 2: 关键词 Boost ===
    query_lower = query.lower()
    for result in vector_results:
        meta = router_instance.metadata_store[result.skill_id]
        
        # 精确 ID 匹配 +0.3
        if query_lower == result.skill_id.lower():
            result.score = min(result.score + 0.3, 1.0)
        
        # 名称包含 +0.15
        if query_lower in meta.name.lower():
            result.score = min(result.score + 0.15, 1.0)
        
        # 标签精确匹配 +0.1
        if query_lower in [t.lower() for t in meta.tags]:
            result.score = min(result.score + 0.1, 1.0)
    
    # === Stage 3: Rerank & Limit ===
    vector_results.sort(key=lambda x: x.score, reverse=True)
    return vector_results[:top_k]
```

#### 可选：Cross-Encoder Reranking

对于极高精度要求的场景，可在 Top-10 结果上使用 Cross-Encoder 重排序：

```python
from sentence_transformers import CrossEncoder

class AdvancedRouter(SkillRouter):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Cross-Encoder 模型 (更慢但更准确)
        self.reranker = CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')
    
    async def match_with_rerank(self, query: str, top_k: int = 5):
        # 1. 向量召回 Top-20
        candidates = await self.match(query, top_k=20, threshold=0.3)
        
        if not candidates:
            return []
        
        # 2. 构造 Query-Doc Pairs
        pairs = [
            [query, c.description + ". " + c.when_to_use]
            for c in candidates
        ]
        
        # 3. Rerank
        scores = self.reranker.predict(pairs)
        
        # 4. 重新排序
        for i, candidate in enumerate(candidates):
            candidate.score = float(scores[i])
        
        candidates.sort(key=lambda x: x.score, reverse=True)
        return candidates[:top_k]
```


---

## 7. 并发与一致性

本章解决 OSS-Only 架构下的并发写问题和数据一致性保证。

### 7.1 Append-Only 写入模式

**传统问题**：多用户同时发布不同 Skill 时，若都需要更新 `system/index.json`，会产生 Race Condition。

**解决方案**：每次写操作都生成一个**唯一文件名**的 Journal 文件，OSS 保证文件名唯一性。

#### 并发写场景分析

```mermaid
sequenceDiagram
    participant UserA
    participant UserB
    participant S3

    Note over UserA, S3: 场景：同时发布不同 Skill
    
    par UserA 发布 Skill-A
        UserA->>S3: PUT journal/1001_skill-a_update.json
    and UserB 发布 Skill-B
        UserB->>S3: PUT journal/1002_skill-b_update.json
    end
    
    S3-->>UserA: 200 OK
    S3-->>UserB: 200 OK
    
    Note over S3: 两个文件都成功写入，互不冲突
```

**关键点**：
- 文件名包含 `timestamp` 和 `skill_id`，保证唯一性
- 即使毫秒级并发，时间戳也不同（或加随机后缀）

#### 文件名生成策略

```python
import time
import uuid

def generate_journal_key(skill_id: str, action: str) -> str:
    """
    生成唯一的 Journal 文件名
    """
    # 微秒级时间戳 + 随机后缀
    timestamp = int(time.time() * 1000000)
    random_suffix = uuid.uuid4().hex[:6]
    
    return f"system/journal/{timestamp}_{skill_id}_{action}_{random_suffix}.json"

# 示例输出:
# system/journal/1709880900123456_csv-analyzer_update_a3f2e1.json
```

### 7.2 Journal Compaction 压缩机制

**问题**：随着时间推移，`system/journal/` 目录会累积成千上万个小文件，导致：
- 启动时 List 操作变慢
- 读取 Journal 的并发下载数量过多

**解决方案**：定期将 Journal 合并回 `index_snapshot.json`，并删除旧 Journal。

#### Compaction 流程

```mermaid
flowchart TD
    Start[触发条件] --> Check{Journal 数量 > 50?}
    Check -- No --> End[结束]
    Check -- Yes --> Download[下载 index_snapshot.json]
    Download --> ListJournal[列出所有 Journal 文件]
    ListJournal --> FetchJournal[并发下载所有 Journal]
    FetchJournal --> Merge[在内存中合并]
    Merge --> Validate[校验数据完整性]
    Validate --> Upload[上传新的 index_snapshot.json]
    Upload --> Atomic[原子替换旧文件]
    Atomic --> DeleteJournal[删除旧 Journal 文件]
    DeleteJournal --> End
```

#### 实现代码

```python
import asyncio
from typing import List

COMPACTION_THRESHOLD = 50

async def should_compact() -> bool:
    """
    检查是否需要压缩
    """
    response = await s3_client.list_objects_v2(
        Bucket=bucket,
        Prefix="system/journal/",
        MaxKeys=COMPACTION_THRESHOLD + 1
    )
    
    count = len(response.get('Contents', []))
    return count > COMPACTION_THRESHOLD

async def run_compaction():
    """
    后台压缩任务
    """
    logger.info("Starting journal compaction...")
    
    try:
        # === Step 1: Download Snapshot ===
        snapshot_obj = await s3_client.get_object(
            Bucket=bucket,
            Key="system/index_snapshot.json"
        )
        snapshot_data = json.loads(snapshot_obj['Body'].read().decode('utf-8'))
        
        # 构建索引字典
        index_dict = {
            item['id']: item
            for item in snapshot_data['skills']
        }
        
        # === Step 2: List & Download Journals ===
        journal_response = await s3_client.list_objects_v2(
            Bucket=bucket,
            Prefix="system/journal/"
        )
        
        journal_keys = [obj['Key'] for obj in journal_response.get('Contents', [])]
        
        async def fetch_journal(key: str):
            obj = await s3_client.get_object(Bucket=bucket, Key=key)
            return json.loads(obj['Body'].read().decode('utf-8'))
        
        journals = await asyncio.gather(*[fetch_journal(k) for k in journal_keys])
        
        # === Step 3: Merge ===
        for entry in journals:
            if entry.get('payload', {}).get('__deleted'):
                # 软删除：移除
                index_dict.pop(entry['skill_id'], None)
            else:
                # 更新或新增
                index_dict[entry['skill_id']] = entry['payload']
        
        # === Step 4: Generate New Snapshot ===
        new_snapshot = {
            "version": datetime.utcnow().strftime("%Y.%m.%d.%H%M"),
            "generated_at": datetime.utcnow().isoformat(),
            "total_skills": len(index_dict),
            "skills": list(index_dict.values())
        }
        
        # === Step 5: Upload New Snapshot ===
        await s3_client.put_object(
            Bucket=bucket,
            Key="system/index_snapshot.json",
            Body=json.dumps(new_snapshot, indent=2)
        )
        
        # === Step 6: Delete Old Journals ===
        delete_tasks = [
            s3_client.delete_object(Bucket=bucket, Key=key)
            for key in journal_keys
        ]
        await asyncio.gather(*delete_tasks)
        
        logger.info(f"Compaction complete: merged {len(journals)} journals")
        
    except Exception as e:
        logger.error(f"Compaction failed: {e}")
        raise
```

#### 触发策略

```python
# 策略 A: 发布时检查
async def publish_skill(...):
    # ... (发布逻辑) ...
    
    if await should_compact():
        # 非阻塞后台任务
        asyncio.create_task(run_compaction())

# 策略 B: 定时任务 (推荐)
from apscheduler.schedulers.asyncio import AsyncIOScheduler

scheduler = AsyncIOScheduler()
scheduler.add_job(
    run_compaction,
    'cron',
    hour='*/1',  # 每小时执行一次
    id='journal_compaction'
)
scheduler.start()
```

### 7.3 Race Condition 防护

#### 场景 1: 同一 Skill 的并发发布

**问题**：User A 和 User B 同时发布 `skill-a` 的 v1.0.1 和 v1.0.2。

**现象**：
- 两个版本文件都会成功写入 `versions/`
- `latest/` 目录会被覆盖为最后一个完成的版本
- `history/` 目录会有两条记录

**结果**：
- ✅ 两个版本都保留（不丢失数据）
- ⚠️ `latest/` 指向的版本不确定（谁最后完成谁生效）

**缓解措施**：
```python
# 前端防护：乐观锁
async def publish_skill(skill_id: str, version: str, expected_current_version: str):
    # 1. 检查当前版本
    current = await get_current_version(skill_id)
    if current != expected_current_version:
        raise HTTPException(409, f"Version conflict: expected {expected_current_version}, got {current}")
    
    # 2. 继续发布
    ...
```

#### 场景 2: Compaction 期间的并发写

**问题**：Compaction 正在合并 Journal 时，新的 Publish 操作写入了新 Journal。

**现象**：
- Compaction 可能漏掉新写入的 Journal
- 导致 index_snapshot.json 不完整

**解决方案**：
```python
async def run_compaction():
    # 1. 记录压缩开始时间
    compaction_start_time = datetime.utcnow()
    
    # 2. 列出 Journal 文件
    journal_keys = [...]
    
    # 3. 合并...
    
    # 4. 上传新快照前，再次检查
    new_journals = await list_journals_after(compaction_start_time)
    
    if new_journals:
        logger.warning(f"Found {len(new_journals)} new journals during compaction")
        # 策略 A: 放弃本次压缩，下次再试
        return
        
        # 策略 B: 将新 Journal 也合并进去
        for journal in new_journals:
            # ... merge logic ...
    
    # 5. 上传 & 删除
    ...
```

#### 场景 3: 历史碎片文件的并发写

**问题**：同一秒内发布同一 Skill 的两个版本。

**文件名冲突示例**：
```
history/1709880900_v1.0.1.json
history/1709880900_v1.0.2.json  # 时间戳相同！
```

**解决方案**：使用微秒级时间戳 + 随机后缀
```python
timestamp = int(time.time() * 1000000)  # 微秒
random_suffix = uuid.uuid4().hex[:6]
filename = f"{timestamp}_{version}_{random_suffix}.json"
# 1709880900123456_v1.0.1_a3f2e1.json
```


---

## 8. 生命周期管理

本章描述 Skill 的完整生命周期管理，包括软删除、数据校验和流量保护。

### 8.1 Soft Delete 软删除机制

**设计原则**：永不物理删除 OSS 文件，仅标记为已删除。

#### 删除流程

```python
async def delete_skill(skill_id: str, namespace: str = "default"):
    """
    软删除 Skill
    """
    timestamp = int(time.time() * 1000000)
    
    # 写入删除标记到 Journal
    delete_entry = {
        "action": "delete",
        "skill_id": skill_id,
        "namespace": namespace,
        "timestamp": datetime.utcnow().isoformat(),
        "payload": {
            "__deleted": True,
            "deleted_at": datetime.utcnow().isoformat()
        }
    }
    
    journal_key = f"system/journal/{timestamp}_{skill_id}_delete.json"
    await s3_client.put_object(
        Bucket=bucket,
        Key=journal_key,
        Body=json.dumps(delete_entry)
    )
    
    return {"skill_id": skill_id, "deleted_at": datetime.utcnow()}
```

#### Router 处理删除标记

```python
async def ingest_metadata(self, summaries: List[SkillSummary]):
    """
    构建索引时过滤已删除的 Skill
    """
    for summary in summaries:
        # 检查是否有删除标记
        if hasattr(summary, '__deleted') and summary.__deleted:
            logger.debug(f"Skipping deleted skill: {summary.id}")
            continue
        
        # 正常处理
        self.ids.append(summary.id)
        self.metadata_store[summary.id] = summary
```

### 8.2 Schema Validation 数据校验

**目标**：防止无效数据进入不可变的版本历史。

#### 发布前校验

```python
from pydantic import ValidationError

async def validate_draft(skill_id: str, namespace: str) -> SkillDefinition:
    """
    Pre-flight Check：校验草稿格式
    """
    draft_key = f"skills/{namespace}/{skill_id}/draft/SKILL.md"
    
    try:
        # 1. 下载草稿
        obj = await s3_client.get_object(Bucket=bucket, Key=draft_key)
        content = obj['Body'].read().decode('utf-8')
        
        # 2. 解析 YAML + Markdown
        skill_def = parse_skill_md(content)
        
        # 3. Pydantic 校验
        validated = SkillDefinition(**skill_def)
        
        # 4. 业务规则校验
        if not validated.instruction or len(validated.instruction) < 50:
            raise ValueError("Instruction must be at least 50 characters")
        
        if not validated.when_to_use:
            raise ValueError("when_to_use field is required")
        
        return validated
        
    except ValidationError as e:
        raise HTTPException(
            status_code=400,
            detail=f"Schema validation failed: {e.errors()}"
        )
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Draft parsing failed: {str(e)}"
        )
```

#### SKILL.md 解析器

```python
import yaml
from typing import Dict, Any

def parse_skill_md(content: str) -> Dict[str, Any]:
    """
    解析 SKILL.md 文件（YAML frontmatter + Markdown body）
    """
    # 分割 YAML 头和 Markdown 正文
    parts = content.split('---', 2)
    
    if len(parts) < 3:
        raise ValueError("Invalid SKILL.md format: missing YAML frontmatter")
    
    # 解析 YAML
    yaml_str = parts[1].strip()
    metadata = yaml.safe_load(yaml_str)
    
    # 提取 instruction (Markdown 正文)
    instruction = parts[2].strip()
    metadata['instruction'] = instruction
    
    return metadata
```

### 8.3 分页与流量保护

#### API 分页实现

```python
from typing import Generic, TypeVar, List
from pydantic import BaseModel

T = TypeVar('T')

class PaginatedResponse(BaseModel, Generic[T]):
    items: List[T]
    total: int
    page: int
    page_size: int
    total_pages: int

async def list_skills_paginated(
    page: int = 1,
    page_size: int = 20,
    category: Optional[str] = None
) -> PaginatedResponse[SkillSummary]:
    """
    分页列表（内存切片，极快）
    """
    # 限制 page_size
    page_size = min(page_size, 100)
    
    # 获取完整列表（来自缓存的合并结果）
    all_skills = await get_merged_index()
    
    # 过滤
    if category:
        all_skills = [s for s in all_skills if s.category == category]
    
    # 分页
    total = len(all_skills)
    offset = (page - 1) * page_size
    items = all_skills[offset:offset + page_size]
    
    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size
    )
```

#### 流量限制（Rate Limiting）

```python
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)

@api.post("/skills/query")
@limiter.limit("60/minute")  # 每分钟 60 次
async def query_skills(request: Request, payload: SkillQueryRequest):
    ...
```

---

## 9. 缓存策略

本章详细描述三层缓存架构，最大化性能。

### 9.1 内存缓存设计

#### LRU Cache (Skill 内容)

```python
from cachetools import TTLCache, LRUCache

# 全局缓存实例
skill_content_cache = TTLCache(maxsize=100, ttl=300)  # 5分钟
version_content_cache = LRUCache(maxsize=500)  # 永久缓存（版本不可变）

async def get_skill_cached(skill_id: str) -> SkillDefinition:
    """
    带缓存的 Skill 获取
    """
    cache_key = f"{namespace}:{skill_id}"
    
    # 查缓存
    if cache_key in skill_content_cache:
        return skill_content_cache[cache_key]
    
    # 从 S3 读取
    content = await fetch_from_s3(f"skills/{namespace}/{skill_id}/latest/SKILL.md")
    skill_def = parse_skill_md(content)
    
    # 写缓存
    skill_content_cache[cache_key] = skill_def
    return skill_def

async def get_skill_version_cached(skill_id: str, version: str) -> SkillDefinition:
    """
    带缓存的特定版本获取（永久缓存）
    """
    cache_key = f"{namespace}:{skill_id}:{version}"
    
    if cache_key in version_content_cache:
        return version_content_cache[cache_key]
    
    content = await fetch_from_s3(f"skills/{namespace}/{skill_id}/versions/{version}/SKILL.md")
    skill_def = parse_skill_md(content)
    
    # 永久缓存（版本不可变）
    version_content_cache[cache_key] = skill_def
    return skill_def
```

### 9.2 HTTP 强缓存（Immutable）

#### 不可变资源的缓存头

```python
from fastapi import Response

@api.get("/skills/{skill_id}/versions/{version}")
async def get_skill_version(skill_id: str, version: str, response: Response):
    """
    获取特定版本（设置强缓存）
    """
    skill_def = await get_skill_version_cached(skill_id, version)
    
    # 设置强缓存头
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    response.headers["ETag"] = f'"{version}"'
    
    return skill_def.dict()
```

### 9.3 ETag 与条件请求

#### ETag 生成策略

```python
import hashlib

def generate_etag(content: str) -> str:
    """
    基于内容生成 ETag
    """
    return hashlib.md5(content.encode()).hexdigest()

@api.get("/skills/{skill_id}")
async def get_skill_with_etag(
    skill_id: str,
    if_none_match: Optional[str] = Header(None),
    response: Response = None
):
    """
    支持 ETag 的条件请求
    """
    skill_def = await get_skill_cached(skill_id)
    content = skill_def.json()
    
    # 生成 ETag
    etag = generate_etag(content)
    
    # 检查条件请求
    if if_none_match and if_none_match.strip('"') == etag:
        response.status_code = 304  # Not Modified
        return None
    
    # 设置 ETag 头
    response.headers["ETag"] = f'"{etag}"'
    response.headers["Cache-Control"] = "public, max-age=60"
    
    return skill_def.dict()
```

---

## 10. 部署与运维

本章描述生产环境的部署流程和监控方案。

### 10.1 启动流程

#### 完整启动序列

```python
import logging
from fastapi import FastAPI

app = FastAPI(title="Skill Management API")

@app.on_event("startup")
async def startup_event():
    """
    应用启动流程
    """
    logger = logging.getLogger("startup")
    
    # === Phase 1: 初始化 S3 Client ===
    logger.info("Initializing S3 client...")
    global s3_client
    s3_client = boto3.client('s3', 
        region_name=config.AWS_REGION,
        aws_access_key_id=config.AWS_ACCESS_KEY,
        aws_secret_access_key=config.AWS_SECRET_KEY
    )
    
    # === Phase 2: 加载 Router (Split-Brain Loading) ===
    logger.info("Loading SkillRouter...")
    global router_instance
    router_instance = SkillRouter(encoder_model="all-MiniLM-L6-v2")
    
    # 下载 index.json
    index_obj = await s3_client.get_object(
        Bucket=config.BUCKET_NAME,
        Key="system/index_snapshot.json"
    )
    index_data = json.loads(index_obj['Body'].read().decode('utf-8'))
    
    # 构建向量索引
    summaries = [SkillSummary(**item) for item in index_data['skills']]
    await router_instance.ingest_metadata(summaries)
    
    logger.info(f"Router ready with {len(summaries)} skills")
    
    # === Phase 3: 启动后台任务 ===
    logger.info("Starting background tasks...")
    
    # Compaction 定时任务
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    scheduler = AsyncIOScheduler()
    scheduler.add_job(run_compaction, 'cron', hour='*/1')
    scheduler.start()
    
    logger.info("Application started successfully 🚀")

@app.on_event("shutdown")
async def shutdown_event():
    """
    优雅关闭
    """
    logger.info("Shutting down gracefully...")
    # 清理资源
    skill_content_cache.clear()
    version_content_cache.clear()
```

### 10.2 健康检查

#### 健康检查端点

```python
from datetime import datetime, timedelta

@app.get("/health")
async def health_check():
    """
    健康检查接口
    """
    checks = {}
    
    # 1. Router 就绪状态
    checks["router_ready"] = router_instance._is_ready if router_instance else False
    checks["router_skills_count"] = len(router_instance.ids) if router_instance else 0
    
    # 2. S3 连接测试
    try:
        await s3_client.head_bucket(Bucket=config.BUCKET_NAME)
        checks["s3_accessible"] = True
    except:
        checks["s3_accessible"] = False
    
    # 3. 缓存状态
    checks["cache_size"] = len(skill_content_cache)
    
    # 4. 系统指标
    checks["timestamp"] = datetime.utcnow().isoformat()
    
    # 判断健康状态
    is_healthy = all([
        checks["router_ready"],
        checks["s3_accessible"],
        checks["router_skills_count"] > 0
    ])
    
    status_code = 200 if is_healthy else 503
    
    return Response(
        content=json.dumps(checks, indent=2),
        status_code=status_code,
        media_type="application/json"
    )
```

### 10.3 性能指标

#### Prometheus 监控指标

```python
from prometheus_client import Counter, Histogram, Gauge

# 定义指标
query_duration = Histogram('skill_query_duration_seconds', 'Query latency')
query_total = Counter('skill_query_total', 'Total queries')
cache_hits = Counter('skill_cache_hits_total', 'Cache hits')
cache_misses = Counter('skill_cache_misses_total', 'Cache misses')
router_skills_gauge = Gauge('router_skills_count', 'Total skills in router')

@api.post("/skills/query")
@query_duration.time()
async def query_skills_monitored(payload: SkillQueryRequest):
    """
    带监控的查询接口
    """
    query_total.inc()
    
    # 执行查询
    matches = await router_instance.match(payload.query)
    
    return {"matches": matches}
```

#### 日志结构化

```python
import structlog

logger = structlog.get_logger()

async def publish_skill(...):
    logger.info("skill_published",
        skill_id=skill_id,
        version=version,
        namespace=namespace,
        duration_ms=elapsed * 1000
    )
```

#### 性能目标（SLA）

| 指标 | 目标值 | 监控告警阈值 |
|------|--------|-------------|
| 启动时间 | < 2s | > 5s |
| Query 延迟 (P95) | < 50ms | > 100ms |
| List 延迟 (P95) | < 100ms | > 200ms |
| Get Content (P95) | < 150ms | > 300ms |
| Publish 成功率 | > 99.9% | < 99% |
| S3 可用性 | > 99.99% | < 99.9% |
| 缓存命中率 | > 80% | < 70% |

---

## 结语

本文档详细描述了 Skill Manager Skill Platform 后端的完整架构设计与实现细节。该架构通过 **OSS-Only** 设计、**LSM-Tree** 思想和 **Split-Brain Loading** 策略，实现了：

✅ **高性能**：启动 < 2s，查询 < 50ms，完全内存操作  
✅ **高并发**：Append-Only 写入，零锁设计  
✅ **高可用**：无状态服务，水平扩展  
✅ **低成本**：无需独立数据库，仅依赖 OSS  

**下一步**：
1. 基于本文档实现后端 API
2. 编写单元测试和集成测试
3. 部署到生产环境并监控性能指标
4. 根据实际运行数据调优缓存和 Compaction 策略

