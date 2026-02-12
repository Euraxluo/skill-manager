import logging
from fastapi import APIRouter, HTTPException, BackgroundTasks, Query
from typing import List, Optional

from .skill import get_skill_service # Changed from .services import get_skill_service as it is now in same package
from .errors import NamespaceNotRegisteredError
from loaders.models import (
    SkillDefinition, 
    SkillSummary, 
    PublishRequest, 
    PublishResult,
    DraftRequest,
    DraftResult,
    SkillQueryRequest,
    SkillMatch,
    SkillListResponse,
    SkillFileContentResponse,
    CompactionResult,
    VersionRecord,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/skills", tags=["Skill Management"])
NAMESPACE_PATTERN = r"^[^/\\\\]+$"

# --- Endpoints ---

@router.post("/query", response_model=List[SkillMatch])
async def query_skills(request: SkillQueryRequest):
    """
    语义搜索技能
    """
    service = get_skill_service()
    try:
        return await service.search_skills(
            request.query,
            limit=request.limit or request.top_k or 5,
            namespace=request.namespace,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

@router.get("/", response_model=SkillListResponse)
async def list_skills(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, gt=0),
    namespace: str = Query(..., min_length=1, pattern=NAMESPACE_PATTERN),
):
    """
    列出所有技能 (支持分页)
    """
    service = get_skill_service()
    # Get all matching namespace
    # Service list_skills supports namespace filtering
    # But currently service.list_skills returns filtered list.
    # Pagination: fetch slightly more? Or fetch all then slice?
    # Logic in service returns slice. But here we have skip/limit.
    # We should let service return ALL matching, then slice here.
    # Service list_skills: return [s for s in skills if namespace==namespace][:limit]
    # Wait, service logic was `return skills[:limit]`.
    # Let's override skip/limit logic here by fetching ALL from service (limit=large)
    # Ideally service should support pagination.
    
    try:
        all_skills = await service.list_skills(namespace=namespace, limit=None)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    
    total = len(all_skills)
    items = all_skills[skip : skip + limit]
    
    # Conversion to summary is done if needed, but loader returns summaries mostly.
    # But service.list_skills returns whatever loader.list_skills returns.
    
    # Same conversion logic for safety (items may be SkillSummary or SkillDefinition from loaders)
    from datetime import datetime, timezone
    summary_items = []
    for s in items:
        if isinstance(s, SkillSummary):
            summary_items.append(s)
        else:
            summary_items.append(SkillSummary(
                id=s.id,
                namespace=getattr(s, 'namespace', 'default'),
                name=s.name or s.id,
                description=s.description or "",
                tags=getattr(s, 'tags', []),
                s3_key=getattr(s, 's3_key', ''),
                latest_version=getattr(s, 'latest_version', getattr(s, 'version', 'latest')),
                updated_at=getattr(s, 'updated_at', datetime.now(timezone.utc)),
                when_to_use=getattr(s, 'when_to_use', "")
            ))
            
    return SkillListResponse(items=summary_items, total=total)

@router.get("/{skill_id}", response_model=SkillDefinition)
async def get_skill(skill_id: str, namespace: str = Query(..., min_length=1, pattern=NAMESPACE_PATTERN)):
    """
    获取技能详情 (Lazy Load)，namespace 必填。
    """
    service = get_skill_service()
    try:
        skill = await service.get_skill(skill_id, namespace)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    
    if not skill:
        # Fallback to registry check if service fails/returns None
        # But service wraps loader.
        # Maybe check Registry separately?
        # Service logic could handle Registry check if desired.
        # For now, keep it simple.
        raise HTTPException(status_code=404, detail=f"Skill '{skill_id}' not found")
        
    return skill


@router.get("/{skill_id}/files/content", response_model=SkillFileContentResponse)
async def get_skill_file_content(
    skill_id: str,
    path: str = Query(..., description="Relative file path, e.g. resources/sample.csv"),
    namespace: str = Query(..., min_length=1, pattern=NAMESPACE_PATTERN),
    version: Optional[str] = None,
):
    """
    Read one file content by path (latest by default; optional specific version).
    """
    service = get_skill_service()
    try:
        content = await service.get_skill_file_content(skill_id, path, namespace, version)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if content is None:
        raise HTTPException(status_code=404, detail=f"File not found: {path}")
    return SkillFileContentResponse(path=path, content=content)

@router.post("/", response_model=DraftResult)
async def save_draft(request: DraftRequest):
    """
    保存草稿 (Save Draft)
    """
    service = get_skill_service()
    try:
        return await service.save_draft(request)
    except NamespaceNotRegisteredError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to save draft: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to save draft: {str(e)}")

@router.post("/publish", response_model=PublishResult)
async def publish_skill(request: PublishRequest):
    """
    发布技能
    """
    service = get_skill_service()
    try:
        result = await service.publish_skill(request)
        if not result.success:
            raise HTTPException(status_code=500, detail=result.message)
        return result
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Publish failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/{skill_id}")
async def delete_skill(skill_id: str, namespace: str = Query(..., min_length=1, pattern=NAMESPACE_PATTERN)):
    """
    Soft delete a skill
    """
    service = get_skill_service()
    try:
        success = await service.delete_skill(skill_id, namespace)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    
    if not success:
        raise HTTPException(500, "Failed to delete skill (or skill not found)")
        
    return {"message": "Skill deleted", "id": skill_id}

@router.get("/{skill_id}/versions", response_model=List[VersionRecord])
async def get_skill_versions(skill_id: str, namespace: str = Query(..., min_length=1, pattern=NAMESPACE_PATTERN)):
    """
    Get version history
    """
    service = get_skill_service()
    try:
        return await service.get_history(skill_id, namespace)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

@router.get("/{skill_id}/versions/{version}", response_model=SkillDefinition)
async def get_skill_version(
    skill_id: str,
    version: str,
    namespace: str = Query(..., min_length=1, pattern=NAMESPACE_PATTERN),
):
    """
    Get a specific version of a skill
    """
    service = get_skill_service()
    try:
        skill = await service.get_skill_version(skill_id, version, namespace)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    
    if not skill:
        raise HTTPException(404, f"Version {version} of skill {skill_id} not found")
        
    return skill

@router.post("/{skill_id}/versions/{version}/switch", response_model=PublishResult)
async def switch_skill_version(
    skill_id: str,
    version: str,
    namespace: str = Query(..., min_length=1, pattern=NAMESPACE_PATTERN),
):
    """
    Switch latest pointer to a specified version.
    """
    service = get_skill_service()
    try:
        result = await service.switch_skill_version(skill_id, version, namespace)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if not result.success:
        raise HTTPException(status_code=404, detail=result.message)
    return result

@router.post("/admin/compact", response_model=CompactionResult)
async def trigger_compaction(background_tasks: BackgroundTasks):
    """
    Trigger journal compaction manually
    """
    service = get_skill_service()
    try:
        # Run compaction via service
        # If we really want background task, we can wrap service call in background task
        # But service method is async and returns result.
        # If we want immediate result, await it.
        return await service.compact_journals()
    except Exception as e:
        logger.error(f"Compaction failed: {e}")
        raise HTTPException(500, f"Compaction failed: {str(e)}")
