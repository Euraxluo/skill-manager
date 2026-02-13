from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator
from typing import Optional, List, Dict, Any, Union, Literal
from datetime import datetime
from enum import Enum


def normalize_namespace(value: Any) -> str:
    ns = str(value or "").strip()
    if not ns:
        raise ValueError("namespace is required")
    if ns in {".", ".."} or "/" in ns or "\\" in ns:
        raise ValueError("namespace must be a single path segment")
    return ns


class SkillInfo(BaseModel):
    name: str
    description: str
    location: str
    type: str


class AssetMetadata(BaseModel):
    path: str
    size: int
    url: Optional[str] = None
    description: Optional[str] = None


class SkillFile(BaseModel):
    path: str
    content: Optional[str] = None


class SkillRuntimeConfig(BaseModel):
    """
    Shared skill runtime fields used by both SkillDefinition and frontmatter schema.
    """
    model_config = ConfigDict(populate_by_name=True)

    namespace: str = Field(..., description="Namespace")
    context: str = Field(default="production")
    agent: str = Field(default="default")
    when_to_use: str = Field(default="", description="Condition for activation", alias="when-to-use")
    allowed_tools: List[Any] = Field(
        default_factory=list,
        description="List of allowed tools for this skill",
        alias="allowed-tools"
    )
    data_access: Optional[Dict[str, Any]] = Field(default=None, alias="data-access")
    params_override: Dict[str, Any] = Field(
        default_factory=dict,
        description="Force override tool params",
        alias="params-override"
    )
    ttl: int = Field(default=-1, description="Skill lifespan in turns, -1 = infinite")


class SkillFrontmatter(SkillRuntimeConfig):
    """
    Declarative schema for SKILL.md YAML frontmatter.
    `version` is intentionally not part of this schema.
    Unknown keys are ignored.
    """
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    # Namespace in markdown frontmatter is optional and ignored by parser runtime routing.
    namespace: Optional[str] = Field(default=None, description="Namespace")
    id: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None


class SkillDefinition(SkillRuntimeConfig):
    model_config = ConfigDict(populate_by_name=True, extra='allow')
    
    id: str = Field(..., description="Unique identifier for the skill")
    name: str = Field(..., description="Human-readable name")
    version: str = "1.0"
    description: str
    instruction: str = Field(..., description="The full system prompt")
    location: Optional[str] = None
    assets: Dict[str, 'AssetMetadata'] = Field(default_factory=dict, description="Assets associated with the skill")
    files: List[SkillFile] = Field(default_factory=list, description="Associated files including SKILL.md")


class SkillStartCondition(BaseModel):
    when_to_use: str


# ============ OSS-Native Serverless Database Models ============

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
    
    model_config = ConfigDict(
        json_schema_extra={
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
    )


class VersionRecord(BaseModel):
    """
    单个版本的历史记录，对应 history/{timestamp}_{version}.json 文件。
    """
    version: str = Field(..., description="语义化版本号，如 'v1.0.1'")
    published_at: datetime = Field(..., description="发布时间 (UTC)")
    message: str = Field(..., description="发布说明 / Changelog")
    author: Optional[str] = Field(None, description="发布者 ID")
    s3_path: str = Field(..., description="versions/v1.0.1/SKILL.md 的完整 S3 Key")
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "version": "v1.0.1",
                "published_at": "2025-02-03T17:00:00Z",
                "message": "修复 CSV 编码问题",
                "author": "user_123",
                "s3_path": "skills/default/csv-analyzer/versions/v1.0.1/SKILL.md"
            }
        }
    )


class JournalAction(str, Enum):
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"


class JournalUpdatePayload(BaseModel):
    """
    Payload for CREATE/UPDATE journal entries.
    Fields are optional to support partial update journals (e.g. version switch).
    """
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = None
    description: Optional[str] = None
    latest_version: Optional[str] = None
    s3_key: Optional[str] = None
    when_to_use: Optional[str] = None
    tags: Optional[List[str]] = None
    updated_at: Optional[datetime] = None
    switch: Optional[bool] = None
    version: Optional[str] = None
    path: Optional[str] = None


class JournalDeletePayload(BaseModel):
    """Payload for DELETE journal entries."""
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    deleted: Literal[True] = Field(alias="__deleted")


class JournalEntry(BaseModel):
    """
    Journal 日志条目，对应 system/journal/{timestamp}_{skill_id}_{action}.json
    """
    action: JournalAction
    skill_id: str
    namespace: str = "default"
    timestamp: datetime
    
    # Payload: action-aware typed payload (no Any).
    payload: Union[JournalUpdatePayload, JournalDeletePayload] = Field(..., description="具体的变更数据")

    @model_validator(mode="after")
    def validate_payload(self) -> "JournalEntry":
        if self.action == JournalAction.DELETE:
            if not isinstance(self.payload, JournalDeletePayload):
                raise ValueError("Delete journal payload must be {'__deleted': true}")
            return self

        if not isinstance(self.payload, JournalUpdatePayload):
            raise ValueError(f"{self.action.value} journal payload must be an update payload object")
        return self

    def payload_dict(self) -> Dict[str, Any]:
        return self.payload.model_dump(mode="json", by_alias=True)
    
    model_config = ConfigDict(
        json_schema_extra={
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
    )


class IndexSnapshot(BaseModel):
    """
    全局索引快照，对应 system/index_snapshot.json
    """
    version: str = Field(..., description="索引文件版本号")
    generated_at: datetime = Field(..., description="生成时间 (UTC)")
    total_skills: int = Field(..., description="技能总数")
    skills: List[SkillSummary] = Field(..., description="所有技能的摘要信息")


# ============ API Request/Response Models ============

class SkillQueryRequest(BaseModel):
    """语义搜索请求"""
    namespace: str = Field(..., min_length=1, description="Namespace to search in")
    query: str = Field(..., min_length=1, max_length=500)
    top_k: int = Field(5, ge=1, le=20)
    limit: Optional[int] = Field(None, ge=1, le=20, description="Alias for top_k")
    threshold: float = Field(0.5, ge=0.0, le=1.0)
    filters: Optional[Dict[str, Any]] = None

    @field_validator("namespace", mode="before")
    @classmethod
    def validate_namespace(cls, value: Any) -> str:
        return normalize_namespace(value)


class SkillMatch(BaseModel):
    """搜索匹配结果"""
    skill_id: str
    name: str
    description: str
    score: float
    when_to_use: str
    required_tools: List[str] = Field(default_factory=list)
    namespace: str = Field(default="default", description="命名空间，供前端 get_skill 使用")


class SkillQueryResponse(BaseModel):
    """语义搜索响应"""
    matches: List[SkillMatch]
    total_candidates: int
    inference_time_ms: float


class PaginatedResponse(BaseModel):
    """分页响应"""
    skills: List[SkillSummary]
    total: int
    page: int
    page_size: int
    total_pages: int


class SkillListResponse(BaseModel):
    """技能列表响应（Router /v1/skills/）"""
    items: List[SkillSummary]
    total: int


class SkillFileContentResponse(BaseModel):
    """单文件读取响应"""
    path: str
    content: str


class PublishRequest(BaseModel):
    """发布请求"""
    id: str = Field(..., description="Skill ID")
    namespace: str = Field(..., min_length=1, description="Namespace")
    # Legacy fields (optional if publishing from draft)
    name: Optional[str] = None
    description: Optional[str] = None
    version: str = Field(..., description="版本号，如 'v1.0.1'")
    message: str = Field(..., description="发布说明")
    author: Optional[str] = Field(None, description="发布者 ID")
    # Content can be omitted if publishing from draft (default behavior now)
    code: Optional[str] = Field(None, description="SKILL.md content (optional)")
    files: List[Dict[str, Any]] = Field(default_factory=list, description="Additional files, supports text content or base64 payload")
    tags: List[str] = Field(default_factory=list)
    when_to_use: Optional[str] = None

    @field_validator("namespace", mode="before")
    @classmethod
    def validate_namespace(cls, value: Any) -> str:
        return normalize_namespace(value)

class PublishResult(BaseModel):
    """发布结果"""
    success: bool
    skill_id: Optional[str] = None
    version: Optional[str] = None
    message: str
    published_at: Optional[datetime] = None
    journal_file: Optional[str] = None

class DraftRequest(BaseModel):
    """保存草稿请求"""
    id: str
    namespace: str = Field(..., min_length=1, description="Namespace")
    content: str = Field(..., description="SKILL.md content")
    files: List[Dict[str, Any]] = Field(default_factory=list, description="Additional files, supports text content or base64 payload")

    @field_validator("namespace", mode="before")
    @classmethod
    def validate_namespace(cls, value: Any) -> str:
        return normalize_namespace(value)

class DraftResult(BaseModel):
    """保存草稿结果"""
    skill_id: str
    draft_path: str
    message: str

class CompactionResult(BaseModel):
    """Compaction result"""
    processed_count: int
    message: str
