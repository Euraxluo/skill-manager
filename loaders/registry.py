"""
LoaderRegistry - 统一管理所有skill loaders

支持从配置文件动态加载loaders,每个loader绑定到特定的namespace
"""

import logging
from typing import Dict, List, Optional, Protocol
from pathlib import Path

from .models import SkillDefinition, SkillSummary, VersionRecord, normalize_namespace

logger = logging.getLogger(__name__)


class RegistryLoader(Protocol):
    async def sync_to_local(self, target_dir: Path) -> int: ...
    def list_skills(self) -> List[SkillSummary]: ...
    async def load_skill(self, skill_id: str, namespace: str) -> Optional[SkillDefinition]: ...
    async def get_version_history(self, skill_id: str, namespace: str) -> List[VersionRecord]: ...


class LoaderRegistry:
    """
    全局Loader注册表
    
    每个loader在注册时绑定一个namespace,所有该loader加载的skills
    都归属于该namespace
    """
    
    # name -> (loader, namespace)
    _loaders: Dict[str, tuple[RegistryLoader, str]] = {}
    
    @staticmethod
    def _require_namespace(namespace: str) -> str:
        return normalize_namespace(namespace)

    @classmethod
    def register(cls, name: str, loader: RegistryLoader, namespace: str):
        """
        注册一个loader
        
        Args:
            name: loader名称
            loader: loader实例
            namespace: 该loader负责的namespace
        """
        ns_required = cls._require_namespace(namespace)
        for existing_name, (_, existing_namespace) in cls._loaders.items():
            existing_ns = str(existing_namespace or "").strip()
            if existing_ns == ns_required and existing_name != name:
                raise ValueError(
                    f"Namespace '{ns_required}' already registered by loader '{existing_name}'. "
                    "Only one loader is allowed per namespace."
                )

        if name in cls._loaders:
            existing_namespace = str(cls._loaders[name][1] or "").strip()
            if existing_namespace != ns_required:
                raise ValueError(
                    f"Loader '{name}' is already registered for namespace '{existing_namespace}', "
                    f"cannot rebind to '{ns_required}'."
                )

        cls._loaders[name] = (loader, ns_required)
        logger.info(f"✅ Registered loader '{name}' for namespace '{ns_required}'")
    
    @classmethod
    def get_loader(cls, name: str) -> Optional[tuple[RegistryLoader, str]]:
        """获取指定名称的loader"""
        return cls._loaders.get(name)
    
    @classmethod
    def list_loaders(cls) -> Dict[str, str]:
        """列出所有loaders及其namespace"""
        return {name: ns for name, (_, ns) in cls._loaders.items()}
    
    @classmethod
    def list_namespaces(cls) -> List[str]:
        """列出所有namespace"""
        namespaces = set(str(ns).strip() for _, ns in cls._loaders.values() if str(ns).strip())
        return sorted(namespaces)
    
    @classmethod
    async def sync_all(cls, target_dir: Path) -> Dict[str, int]:
        """
        同步所有loaders的数据到目标目录
        
        目录结构:
        target_dir/
            {namespace}/
                {skill_id}/SKILL.md
        
        Returns:
            {namespace: skill_count, ...}
        """
        results = {}
        
        for name, (loader, namespace) in cls._loaders.items():
            try:
                # 每个loader同步到各自的namespace目录
                ns_dir = target_dir / namespace
                ns_dir.mkdir(parents=True, exist_ok=True)
                
                if hasattr(loader, 'sync_to_local'):
                    count = await loader.sync_to_local(ns_dir)
                    results[namespace] = results.get(namespace, 0) + count
                    logger.info(f"📦 Loader '{name}' synced {count} skills to namespace '{namespace}'")
                else:
                    logger.warning(f"Loader '{name}' does not support sync_to_local")
            except Exception as e:
                logger.error(f"Failed to sync loader '{name}': {e}", exc_info=True)
                results[namespace] = results.get(namespace, 0)
        
        return results
    
    @classmethod
    def get_skills_by_namespace(cls) -> Dict[str, List[SkillSummary]]:
        """
        按namespace组织返回所有skills
        
        Returns:
            {
                'default': [skill1, skill2],
                'local': [skill3, skill4]
            }
        """
        namespace_skills: Dict[str, List[SkillSummary]] = {}
        dedup: Dict[tuple[str, str], SkillSummary] = {}
        
        for name, (loader, namespace) in cls._loaders.items():
            if not hasattr(loader, 'list_skills'):
                continue
            
            try:
                skills = loader.list_skills()
                for skill in skills:
                    skill_ns = str(getattr(skill, "namespace", "") or "").strip() or namespace
                    if skill_ns != namespace:
                        logger.warning(
                            "Loader '%s' registered for namespace '%s' returned skill '%s' tagged as '%s'; "
                            "grouping by skill.namespace.",
                            name,
                            namespace,
                            getattr(skill, "id", "<unknown>"),
                            skill_ns,
                        )
                    dedup[(skill_ns, skill.id)] = skill
            except Exception as e:
                logger.error(f"Failed to list skills from loader '{name}': {e}")

        for (skill_ns, _), skill in dedup.items():
            namespace_skills.setdefault(skill_ns, []).append(skill)
        return namespace_skills
    
    @classmethod
    async def get_skill(cls, skill_id: str, namespace: str) -> Optional[SkillDefinition]:
        """
        获取指定namespace下的skill
        
        Args:
            skill_id: skill ID
            namespace: 必须指定namespace
        """
        ns_required = cls._require_namespace(namespace)
        for name, (loader, ns) in cls._loaders.items():
            if ns != ns_required:
                continue
            
            if not hasattr(loader, 'load_skill'):
                continue
            
            try:
                skill = await loader.load_skill(skill_id, namespace=ns_required)
                if skill:
                    return skill
            except Exception as e:
                logger.warning(f"Loader '{name}' failed to load '{skill_id}': {e}")
        
        return None

    @classmethod
    async def get_version_history(cls, skill_id: str, namespace: str) -> List[VersionRecord]:
        """
        获取指定 namespace 下某技能的版本历史。
        若该 namespace 的 loader 不支持 get_version_history，返回空列表。
        """
        ns_required = cls._require_namespace(namespace)
        matched_loaders = [(name, loader) for name, (loader, ns) in cls._loaders.items() if ns == ns_required]
        if len(matched_loaders) > 1:
            names = ", ".join(name for name, _ in matched_loaders)
            logger.error(
                f"Namespace '{ns_required}' has multiple loaders registered ({names}). "
                "This is invalid and must be fixed."
            )
            return []

        for name, (loader, ns) in cls._loaders.items():
            if ns != ns_required:
                continue
            if hasattr(loader, "get_version_history"):
                try:
                    return await loader.get_version_history(skill_id, ns_required)
                except Exception as e:
                    logger.warning(f"Loader '{name}' get_version_history failed for {skill_id}: {e}")
                    return []
            return []
        return []

    @classmethod
    def get_all_skills(cls) -> List[SkillSummary]:
        """获取所有skills (向后兼容)"""
        all_skills = []
        for skills in cls.get_skills_by_namespace().values():
            all_skills.extend(skills)
        return all_skills
    
    # 兼容SkillManager的接口
    list_skills = get_all_skills

    @classmethod
    async def load_skill(cls, skill_id: str, namespace: str) -> Optional[SkillDefinition]:
        return await cls.get_skill(skill_id, namespace)
