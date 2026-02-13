
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional, List, Dict, Any
import yaml

import logging
from .models import SkillDefinition, SkillFrontmatter

logger = logging.getLogger(__name__)


class SkillAdapter(ABC):
    
    @abstractmethod
    async def load(self, path: Path) -> Optional[SkillDefinition]:
        pass
    
    @abstractmethod
    def can_handle(self, path: Path) -> bool:
        pass


class SkillMarkdownAdapter(SkillAdapter):
    def __init__(self, default_namespace: str = "default"):
        self.default_namespace = str(default_namespace or "").strip() or "default"
    
    def can_handle(self, path: Path) -> bool:
        return path.name == "SKILL.md"
    
    async def load(self, path: Path) -> Optional[SkillDefinition]:
        try:
            content = path.read_text(encoding='utf-8')
            return self.parse(
                content,
                location=str(path),
                skill_id_fallback=path.parent.name,
                namespace=self.default_namespace,
            )
        except Exception as e:
            logger.error(f"Failed to load markdown skill from {path}: {e}")
            return None

    @classmethod
    def parse(
        cls,
        content: str,
        location: Optional[str] = None,
        skill_id_fallback: Optional[str] = None,
        assets: Optional[Dict[str, Any]] = None,
        namespace: Optional[str] = None,
    ) -> Optional[SkillDefinition]:
        """
        解析 SKILL.md 内容 (Shared logic for Filesystem and S3)
        """
        try:
            # 分割 frontmatter 和 markdown body
            if not content.startswith("---"):
                logger.warning(f"Invalid SKILL.md format (missing frontmatter): {location}")
                return None
            
            parts = content.split("---", 2)
            if len(parts) < 3:
                logger.warning(f"Invalid SKILL.md format (incomplete split): {location}")
                return None
            
            frontmatter_raw = parts[1]
            markdown_body = parts[2].strip()
            
            # 解析 YAML frontmatter
            try:
                meta = yaml.safe_load(frontmatter_raw)
            except yaml.YAMLError as e:
                logger.warning(f"Invalid YAML in {location}: {e}")
                return None

            if not meta or not isinstance(meta, dict):
                logger.warning(f"Empty or invalid frontmatter in: {location}")
                return None
            
            # ID强制使用目录名（skill_id_fallback传入的是path.parent.name）
            # 这样保证ID和目录名一致
            skill_id = skill_id_fallback
            if not skill_id:
                logger.warning(f"Could not determine skill ID for: {location}")
                return None

            frontmatter = SkillFrontmatter.model_validate(meta)
            # Schema-driven parse; undefined frontmatter keys are ignored.
            skill_data = frontmatter.model_dump(exclude_none=True)
            # Namespace source-of-truth is storage path / loader config, not markdown frontmatter.
            skill_data.pop("namespace", None)

            ns = str(namespace or "").strip()
            if not ns:
                logger.warning(f"Missing runtime namespace for: {location}")
                return None
            
            # 构造 files 列表包含自身
            skill_files = []
            skill_files.append({
                "path": "SKILL.md",
                "content": content,
            })
            
            # 注入非 Frontmatter 字段
            skill_data.update({
                "id": skill_id,
                "name": skill_data.get('name', skill_id.replace('-', ' ').replace('_', ' ').title()),
                "instruction": markdown_body,
                "description": skill_data.get('description') or markdown_body[:100].replace('\n', ' '),
                "namespace": ns,
                "location": location,
                "assets": assets or {},
                "files": skill_files
            })
            
            # 使用 Pydantic 进行声明式验证和转换
            # extra='allow' 在 SkillDefinition 中配置，支持额外字段
            return SkillDefinition(**skill_data)
            
        except Exception as e:
            logger.error(f"Error parsing skill content from {location}: {e}")
            return None


class SkillAdapterChain:
    
    def __init__(self, adapters: List[SkillAdapter]):
        self.adapters = adapters
    
    async def load(self, path: Path) -> Optional[SkillDefinition]:
        for adapter in self.adapters:
            if adapter.can_handle(path):
                result = await adapter.load(path)
                if result:
                    return result
        return None
