
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Set
from glob import glob

from loaders.models import SkillDefinition, AssetMetadata, SkillFile, VersionRecord
from loaders.adapter import SkillAdapterChain, SkillMarkdownAdapter

logger = logging.getLogger(__name__)



class FilesystemSkillLoader:

    def __init__(self, source_dir: str = None, use_symlink: bool = False, namespace: str = "default"):
        self.source_dir = Path(source_dir) if source_dir else None
        self.use_symlink = use_symlink
        self.namespace = str(namespace or "").strip() or "default"
        self.adapter_chain = SkillAdapterChain([
            SkillMarkdownAdapter(default_namespace=self.namespace),
        ])
        self._skills_cache = {}
        self._initialized = False
        
    async def initialize(self):
        """Initialize and load skills from source directory"""
        # Rebuild cache on every initialize call so removed/renamed skills are reflected.
        self._skills_cache = {}
        self._initialized = False

        if self.source_dir:
            if not self.source_dir.exists():
                logger.warning(f"Source directory does not exist: {self.source_dir}")
                return
            
            logger.info(f"Initializing FilesystemLoader from {self.source_dir}")
            skills = await self.load_from_directory(str(self.source_dir))
            for skill in skills:
                self._skills_cache[skill.id] = skill
            self._initialized = True
            
    def list_skills(self) -> List[SkillDefinition]:
        """Return list of loaded skills"""
        return list(self._skills_cache.values())
        
    async def load_skill(self, skill_id: str, namespace: str = "default") -> Optional[SkillDefinition]:
        """Get a specific skill by ID. Namespace is accepted for unified loader interface."""
        return self._skills_cache.get(skill_id)

    async def get_version_history(self, skill_id: str, namespace: str = "default") -> List[VersionRecord]:
        """
        Filesystem 无真实版本历史，返回一条「当前工作副本」记录，便于前端版本面板有内容可展示。
        """
        skill = self._skills_cache.get(skill_id)
        if not skill:
            return []
        version = getattr(skill, "version", "1.0.0") or "1.0.0"
        return [
            VersionRecord(
                version=version,
                published_at=datetime.now(timezone.utc),
                message="Working copy (local)",
                author=None,
                s3_path=f"local/{namespace}/{skill_id}/current",
            )
        ]

    async def sync_to_local(self, target_dir: Path) -> int:
        """
        Sync files from source_dir to target_dir.
        If use_symlink is True, creates symlinks instead of copying.
        Mirror semantics: remove files/dirs in target that no longer exist in source.
        """
        if not self.source_dir or not self.source_dir.exists():
            return 0
        
        count = 0
        import shutil
        desired_files: Set[Path] = set()
        desired_dirs: Set[Path] = set()
        
        for item in self.source_dir.glob("**/*"):
            rel_path = item.relative_to(self.source_dir)
            target_path = target_dir / rel_path
            
            if item.is_dir():
                desired_dirs.add(rel_path)
                target_path.mkdir(parents=True, exist_ok=True)
            elif item.is_file():
                desired_dirs.add(rel_path.parent)
                desired_files.add(rel_path)
                # Ensure parent dir exists
                target_path.parent.mkdir(parents=True, exist_ok=True)
                
                if self.use_symlink:
                    if target_path.exists():
                        if target_path.is_symlink() and target_path.readlink() == item.absolute():
                            continue # Already correctly linked
                        if target_path.is_symlink() or target_path.is_file():
                            target_path.unlink()
                    
                    try:
                        target_path.symlink_to(item.absolute())
                        # logger.debug(f"Linked {rel_path}")
                    except OSError as e:
                        logger.warning(f"Failed to symlink {rel_path}: {e}")
                else:
                    # Copy if modified
                    if not target_path.exists() or item.stat().st_mtime > target_path.stat().st_mtime:
                        shutil.copy2(item, target_path)
                        # logger.debug(f"Copied {rel_path}")
                
                if item.name == "SKILL.md":
                    count += 1

        # Prune stale files first (anything in target that is not in source desired set).
        if target_dir.exists():
            for target_item in target_dir.rglob("*"):
                if target_item.is_dir():
                    continue
                rel = target_item.relative_to(target_dir)
                if rel not in desired_files:
                    target_item.unlink()

            # Then prune stale directories from deepest to shallowest.
            for target_item in sorted(
                (p for p in target_dir.rglob("*") if p.is_dir()),
                key=lambda p: len(p.relative_to(target_dir).parts),
                reverse=True,
            ):
                rel = target_item.relative_to(target_dir)
                if rel not in desired_dirs:
                    shutil.rmtree(target_item, ignore_errors=True)

        return count
    
    async def load_from_directory(
        self, 
        directory: str,
        *,
        recursive: bool = True,
        patterns: List[str] = None
    ) -> List[SkillDefinition]:

        if not os.path.exists(directory):
            logger.warning(f"Directory does not exist: {directory}")
            return []
        
        if patterns is None:
            patterns = [
                "**/SKILL.md",
            ]
        
        loaded_skills = []
        base_path = Path(directory)
        
        for pattern in patterns:
            if recursive:
                search_pattern = str(base_path / pattern)
            else:
                search_pattern = str(base_path / pattern.lstrip("**/"))
            
            # 使用 glob 扫描文件
            for file_path_str in glob(search_pattern, recursive=recursive):
                file_path = Path(file_path_str)

                try:
                    skill = await self.adapter_chain.load(file_path)
                    if skill:
                        # Runtime namespace is defined by loader binding, not markdown frontmatter.
                        skill.namespace = self.namespace
                        # Scan for assets in the same directory
                        assets = self._scan_assets(file_path.parent)
                        skill.assets = assets
                        # 补充同目录下所有文件到 skill.files，供前端文件树展示
                        existing_paths = {f.path for f in skill.files}
                        extra_files = self._scan_skill_files(file_path.parent, existing_paths)
                        skill.files = list(skill.files) + extra_files

                        # Avoid circular import if possible, but Registry needs this
                        # Actually we should return skills and let caller register
                        loaded_skills.append(skill)
                        logger.debug(f"Loaded skill '{skill.id}' from {file_path}")
                except Exception as e:
                    logger.error(f"Failed to load skill from {file_path}: {e}")
        
        logger.info(f"Loaded {len(loaded_skills)} skill(s) from {directory}")
        self._ensure_unique_skill_ids(loaded_skills, source=f"directory:{directory}")
        return loaded_skills
    
    async def load_from_multiple_directories(
        self,
        directories: List[str],
        **kwargs
    ) -> List[SkillDefinition]:

        all_skills = []
        for directory in directories:
            skills = await self.load_from_directory(directory, **kwargs)
            all_skills.extend(skills)
        source = "directories:" + ",".join(str(d) for d in directories)
        self._ensure_unique_skill_ids(all_skills, source=source)
        return all_skills

    @staticmethod
    def _ensure_unique_skill_ids(skills: List[SkillDefinition], source: str) -> None:
        """Fail fast with aggregated conflict details for duplicated skill IDs."""
        seen: Dict[str, str] = {}
        conflicts: Dict[str, List[str]] = {}
        for skill in skills:
            skill_loc = str(getattr(skill, "location", None) or "<unknown>")
            prev = seen.get(skill.id)
            if prev is not None:
                conflict_locs = conflicts.setdefault(skill.id, [prev])
                if skill_loc not in conflict_locs:
                    conflict_locs.append(skill_loc)
                continue
            seen[skill.id] = skill_loc

        if not conflicts:
            return

        detail_lines = []
        for skill_id in sorted(conflicts):
            paths = " | ".join(conflicts[skill_id])
            detail_lines.append(f"- {skill_id}: {paths}")
        details = "\n".join(detail_lines)
        raise ValueError(
            f"Duplicate skill IDs detected in {source}. "
            f"Each namespace requires unique skill_id.\n{details}"
        )
    
    def _scan_assets(self, directory: Path) -> dict:
        """Scan directory for asset files."""
        assets = {}
        try:
            for item in directory.glob("*"):
                if item.name == "SKILL.md":
                    continue
                
                if item.is_file():
                    assets[item.name] = AssetMetadata(
                        path=str(item),
                        size=item.stat().st_size
                    )
        except Exception as e:
            logger.warning(f"Error scanning assets in {directory}: {e}")
            
        return assets

    def _scan_skill_files(self, skill_dir: Path, existing_paths: set) -> List[SkillFile]:
        """Scan skill directory for all files and return as SkillFile list (excluding existing_paths).
        Note: only SKILL.md is parsed/read by adapter; all other files are metadata-only.
        """
        result = []
        try:
            for item in skill_dir.rglob("*"):
                if item.is_dir():
                    continue
                rel = item.relative_to(skill_dir)
                rel_str = str(rel).replace("\\", "/")
                if rel_str in existing_paths:
                    continue
                try:
                    result.append(SkillFile(
                        path=rel_str,
                        content=None,
                    ))
                except Exception as e:
                    logger.debug(f"Skip file {rel_str}: {e}")
        except Exception as e:
            logger.warning(f"Error scanning skill files in {skill_dir}: {e}")
        return result


# 全局加载器实例 (Legacy)
_loader = FilesystemSkillLoader()


async def load_skills_from_directory(directory: str, **kwargs) -> List[SkillDefinition]:
    return await _loader.load_from_directory(directory, **kwargs)


async def load_skills_from_multiple_directories(directories: List[str], **kwargs) -> List[SkillDefinition]:
    return await _loader.load_from_multiple_directories(directories, **kwargs)
