"""
Skill 核心管理模块

包含:
- SkillRegistry: Skill 注册表
- MCPRegistry: MCP 实例注册表
- SkillManager: Skill 生命周期管理
- SkillRouter: Skill 路由匹配
"""
import logging
import asyncio
import inspect
from typing import Dict, Optional, List, Union
from loaders.models import SkillDefinition, SkillSummary, normalize_namespace
from .types import S3StoreProviderLike, SkillLoaderLike
from fastmcp import FastMCP
from sentence_transformers import SentenceTransformer  # noqa: F401

logger = logging.getLogger(__name__)




# Dummy Plugin System (No-op)
class PluginSystem:
    @staticmethod
    async def trigger(point, input_data, initial_output=None):
        logger.debug(f"Plugin trigger: {point} (No-op)")
        return initial_output if initial_output is not None else input_data

class HookPoint:
    SKILL_BEFORE_ACTIVATE = "SKILL_BEFORE_ACTIVATE"
    SKILL_AFTER_ACTIVATE = "SKILL_AFTER_ACTIVATE"
    SKILL_TTL_CHECK = "SKILL_TTL_CHECK"
    SKILL_BEFORE_DEACTIVATE = "SKILL_BEFORE_DEACTIVATE"

class EmptyOutput:
    pass

class BoolOutput:
    def __init__(self, value):
        self.value = value

class SkillActivateInput:
    def __init__(self, session_id, skill_id):
        self.session_id = session_id
        self.skill_id = skill_id

class SkillAfterActivateInput:
    def __init__(self, session_id, skill_id, ttl):
        self.session_id = session_id
        self.skill_id = skill_id
        self.ttl = ttl

class SkillTTLCheckInput:
    def __init__(self, session_id, skill_id, current_ttl):
        self.session_id = session_id
        self.skill_id = skill_id
        self.current_ttl = current_ttl

class SkillDeactivateInput:
    def __init__(self, session_id, skill_id, reason):
        self.session_id = session_id
        self.skill_id = skill_id
        self.reason = reason


# ============ 注册表 ============

class SkillRegistry:
    
    _skills: Dict[tuple[str, str], SkillDefinition] = {}

    @staticmethod
    def _normalize_namespace(namespace: Optional[str]) -> str:
        return (namespace or "default").strip() or "default"
    
    @classmethod
    def register(cls, skill: SkillDefinition, namespace: Optional[str] = None) -> None:
        ns = cls._normalize_namespace(namespace or getattr(skill, "namespace", None))
        key = (ns, skill.id)
        # Migrate legacy key format: _skills["skill_id"] = skill
        if ns == "default" and skill.id in cls._skills:
            cls._skills.pop(skill.id, None)
        if key in cls._skills:
            logger.warning(
                f"Skill '{skill.id}' in namespace '{ns}' already registered, overwriting",
                extra={"old_location": cls._skills[key].location, "new_location": skill.location}
            )
        skill.namespace = ns
        cls._skills[key] = skill
        logger.info(f"Registered skill: {ns}/{skill.id}")
    
    @classmethod
    def get(cls, skill_id: str, namespace: Optional[str] = None) -> Optional[SkillDefinition]:
        if namespace is not None:
            return cls._skills.get((cls._normalize_namespace(namespace), skill_id))

        # Backward-compatible lookup: prefer default namespace when ambiguous.
        default_match = cls._skills.get(("default", skill_id))
        if default_match is not None:
            return default_match

        # Compatibility: tolerate legacy string keys during migration.
        matches: List[SkillDefinition] = []
        for key, skill in cls._skills.items():
            if isinstance(key, tuple) and len(key) == 2:
                _, sid = key
            else:
                sid = str(key)
            if sid == skill_id:
                matches.append(skill)
        if len(matches) > 1:
            logger.warning(
                "Ambiguous skill id lookup without namespace for '%s'; returning first non-default match.",
                skill_id,
            )
        return matches[0] if matches else None
    
    @classmethod
    def list_skills(cls, namespace: Optional[str] = None) -> List[SkillDefinition]:
        if namespace is None:
            return list(cls._skills.values())
        ns = cls._normalize_namespace(namespace)
        out: List[SkillDefinition] = []
        for key, skill in cls._skills.items():
            if isinstance(key, tuple) and len(key) == 2:
                key_ns, _ = key
            else:
                key_ns = "default"
            if key_ns == ns:
                out.append(skill)
        return out
    
    @classmethod
    def clear(cls) -> None:
        cls._skills.clear()
        logger.info("Cleared skill registry")


class MCPRegistry:
    
    _mcps: Dict[str, 'FastMCP'] = {}
    
    @classmethod
    def register(cls, name: str, mcp: 'FastMCP') -> None:
        if name in cls._mcps:
            logger.warning(f"MCP '{name}' already registered, skipping")
            return
        
        cls._mcps[name] = mcp
        logger.info(f"Registered MCP: {name}")
    
    @classmethod
    def get(cls, name: str) -> Optional['FastMCP']:
        return cls._mcps.get(name)
    
    @classmethod
    def get_all(cls) -> Dict[str, 'FastMCP']:
        return cls._mcps.copy()
    
    @classmethod
    def clear(cls) -> None:
        """清空注册表（仅用于测试）"""
        cls._mcps.clear()


# ============ 生命周期管理 ============

class SkillManager:
    
    # session_id -> (skill, remaining_ttl)
    _active_skills: Dict[str, tuple[SkillDefinition, int]] = {}

    # Global Loader Instance
    _loader: Optional[SkillLoaderLike] = None
    _publisher: Optional[S3StoreProviderLike] = None
    
    @classmethod
    def set_loader(cls, loader: SkillLoaderLike):
        cls._loader = loader
        
    @classmethod
    def get_loader(cls) -> Optional[SkillLoaderLike]:
        return cls._loader

    @classmethod
    def set_publisher(cls, publisher: Optional[S3StoreProviderLike]):
        cls._publisher = publisher
        
    @classmethod
    def get_publisher(cls) -> Optional[S3StoreProviderLike]:
        return cls._publisher

    @classmethod
    async def _load_skill_from_loader(cls, skill_id: str, namespace: str = "default") -> Optional[SkillDefinition]:
        """
        Unified loader contract:
        load_skill(skill_id, namespace="default")
        """
        if not cls._loader:
            return None

        load_fn = getattr(cls._loader, "load_skill", None)
        if callable(load_fn):
            result = load_fn(skill_id, namespace=namespace)
            if inspect.isawaitable(result):
                return await result
            return result

        get_fn = getattr(cls._loader, "get_skill", None)
        if callable(get_fn):
            result = get_fn(skill_id, namespace)
            if inspect.isawaitable(result):
                return await result
            return result

        return None

    @classmethod
    async def activate(cls, session_id: str, skill_id: str, namespace: str) -> None:
        ns = normalize_namespace(namespace)
        # 1. Try Registry first
        skill = SkillRegistry.get(skill_id, ns)
        
        # 2. Lazy Load from S3 if not in Registry
        if not skill and cls._loader:
            logger.info(f"Skill '{skill_id}' not in registry, attempting lazy load (ns={ns})...")
            skill = await cls._load_skill_from_loader(skill_id, ns)
            if skill:
                 if getattr(skill, "namespace", None) != ns:
                     skill.namespace = ns
                 SkillRegistry.register(skill, namespace=ns)
        
        if not skill:
            raise ValueError(f"Skill '{skill_id}' not found")
        
        # Plugin Hook: before activate
        # skill = await PluginSystem.trigger(
        #     HookPoint.SKILL_BEFORE_ACTIVATE,
        #     SkillActivateInput(session_id=session_id, skill_id=skill_id),
        #     skill
        # )
        
        cls._active_skills[session_id] = (skill, skill.ttl)
        
        # Plugin Hook: after activate
        # await PluginSystem.trigger(
        #     HookPoint.SKILL_AFTER_ACTIVATE,
        #     SkillAfterActivateInput(session_id=session_id, skill_id=skill_id, ttl=skill.ttl),
        #     EmptyOutput()
        # )
    
    @classmethod
    def get_active(cls, session_id: str) -> Optional[SkillDefinition]:
        if session_id in cls._active_skills:
            return cls._active_skills[session_id][0]
        return None
    
    @classmethod
    async def decrement_ttl(cls, session_id: str) -> bool:
        if session_id not in cls._active_skills:
            return False
        
        skill, ttl = cls._active_skills[session_id]
        
        # -1 表示无限
        if ttl == -1:
            return False
        
        new_ttl = ttl - 1
        
        # Plugin Hook: TTL 检查 (可以动态调整是否继续)
        # result = await PluginSystem.trigger(
        #     HookPoint.SKILL_TTL_CHECK,
        #     SkillTTLCheckInput(
        #         session_id=session_id,
        #         skill_id=skill.name,
        #         current_ttl=new_ttl
        #     ),
        #     BoolOutput(value=new_ttl > 0)
        # )
        
        should_continue = new_ttl > 0 # result.value
        
        if not should_continue or new_ttl <= 0:
            await cls.deactivate(session_id, reason="ttl_expired")
            return True
        else:
            cls._active_skills[session_id] = (skill, new_ttl)
            return False
    
    @classmethod
    async def deactivate(cls, session_id: str, reason: str = "manual") -> None:
        if session_id in cls._active_skills:
            skill, _ = cls._active_skills[session_id]
            
            # Plugin Hook: before deactivate
            # await PluginSystem.trigger(
            #     HookPoint.SKILL_BEFORE_DEACTIVATE,
            #     SkillDeactivateInput(
            #         session_id=session_id,
            #         skill_id=skill.name,
            #         reason=reason
            #     ),
            #     EmptyOutput()
            # )
            
            del cls._active_skills[session_id]
    
    @classmethod
    def clear_all(cls) -> None:
        cls._active_skills.clear()

    @classmethod
    def reset(cls) -> None:
        """Reset global state (for tests)"""
        cls._active_skills.clear()
        cls._loader = None
        cls._publisher = None
        SkillRouter.reset()


# ============ 路由匹配 ============

class SkillRouter:
    
    _vector_engine = None
    _reranker = None
    

    @classmethod
    def _ensure_engines(cls):
        # 1. Namespaced Vector Engine
        if cls._vector_engine is None:
            try:
                from search.namespaced_engine import NamespacedVectorEngine
                from loaders.registry import LoaderRegistry
                
                cls._vector_engine = NamespacedVectorEngine()
                
                # Index skills by namespace
                namespace_skills = LoaderRegistry.get_skills_by_namespace()
                
                total_indexed = 0
                for namespace, skills in namespace_skills.items():
                    if skills:
                        cls._vector_engine.index_namespace(namespace, skills)
                        total_indexed += len(skills)
                        logger.info(f"Indexed {len(skills)} skills for namespace '{namespace}'")
                
                if total_indexed == 0:
                     logger.warning("No skills found to index in any namespace")
                     
            except ImportError as e:
                logger.warning(f"Vector search engine could not be imported: {e}")
                cls._vector_engine = False
        
        # 2. Reranker
        if cls._reranker is None:
            try:
                from search.reranker import SkillReranker
                cls._reranker = SkillReranker()
            except ImportError:
                logger.warning("Reranker could not be imported")
                cls._reranker = False

        return cls._vector_engine, cls._reranker

    @staticmethod
    async def match_skill(user_message: str, namespace: str) -> Optional[str]:
        ns = normalize_namespace(namespace)
        # 0. Prepare engines
        vector_engine, reranker = SkillRouter._ensure_engines()
        
        matches = []
        
        # 1. Vector Search
        if vector_engine and vector_engine is not False:
            # NamespacedVectorEngine requires namespace
            try:
                candidates = vector_engine.search(user_message, namespace=ns, top_k=10)
                
                if candidates:
                    # 2. Cross-Encoder Rerank
                    if reranker and reranker is not False:
                        ranked_results = reranker.rerank(user_message, candidates, top_k=1)
                        if ranked_results:
                            top_result = ranked_results[0]
                            skill_obj = top_result['skill']
                            logger.info(f"Reranker matched: {skill_obj.id} (score={top_result['rerank_score']:.4f})")
                            return skill_obj.id
                    else:
                        # Fallback: Vector only
                        top_result = candidates[0]
                        skill_obj = top_result['skill']
                        if top_result['score'] > 0.3:
                            logger.info(f"Vector search matched: {skill_obj.id} (score={top_result['score']:.2f})")
                            return skill_obj.id
            except Exception as e:
                logger.warning(f"Match skill failed in vector search: {e}")
        
        # 3. Keyword Match Fallback (Legacy)
        from loaders.registry import LoaderRegistry
        namespace_skills = LoaderRegistry.get_skills_by_namespace()
        candidates_list = namespace_skills.get(ns, [])
            
        user_msg_lower = user_message.lower()
        
        for skill in candidates_list:
            when_to_use = getattr(skill, 'when_to_use', '') or ''
            keywords = when_to_use.lower().split()
            if any(keyword in user_msg_lower for keyword in keywords if len(keyword) > 3):
                return skill.id

        # 4. Backend/service fallback for backend-only skills that are not yet in LoaderRegistry index.
        try:
            from .skill import get_skill_service

            service = get_skill_service()
            matches = await service.search_skills(query=user_message, namespace=ns, limit=1)
            if matches:
                return matches[0].skill_id
        except Exception as e:
            logger.warning(f"Match skill backend fallback failed: {e}")
        
        return None
    
    @staticmethod
    async def match_skill_fuzzy(user_message: str, namespace: str, threshold: float = 0.6) -> Optional[str]:
        return await SkillRouter.match_skill(user_message, namespace=namespace)

    @classmethod
    def reset(cls) -> None:
        """Reset router state (for tests)"""
        if cls._vector_engine and cls._vector_engine is not False:
            try:
                cls._vector_engine.reset()
            except AttributeError:
                pass
        cls._vector_engine = None
        cls._reranker = None

    @classmethod
    def is_healthy(cls) -> bool:
        if cls._vector_engine is None:
            return False
        if cls._vector_engine is False:
            return True 
        return cls._vector_engine.is_indexed
