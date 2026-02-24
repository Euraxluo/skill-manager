import logging
import base64
import shutil
import inspect
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
from loaders.adapter import SkillMarkdownAdapter
from loaders.models import (
    CompactionResult,
    DraftRequest,
    DraftResult,
    PublishRequest,
    PublishResult,
    SkillDefinition,
    SkillMatch,
    VersionRecord,
    normalize_namespace,
)
from .manager import SkillManager, SkillRouter
from .storage_backend import (
    BackendSkill,
    LocalSkillStorageBackend,
    NamespaceBackendRouter,
    S3SkillStorageBackend,
    build_namespace_backend_router_from_registry,
)
from .object_store import LocalObjectStore
from .types import LoaderRegistryLike

logger = logging.getLogger(__name__)
MCP_SKILLS_ROOT = Path(__file__).resolve().parent.parent / ".skills"

class SkillService:
    """
    Skill Management Service Layer
    Encapsulates business logic for skill lifecycle (CRUD, Publishing, Versioning).
    Decouples API layer from direct Loader/Publisher interactions.
    """
    
    def __init__(self, mcp_skills_root: Path = MCP_SKILLS_ROOT):
        self._backends = NamespaceBackendRouter(
            default_backend=S3SkillStorageBackend(),
            namespace_backends={"local": LocalSkillStorageBackend()},
        )
        self._mcp_skills_root = mcp_skills_root

    def configure_backends_from_registry(self, loader_registry: LoaderRegistryLike) -> None:
        """
        Initialize all namespace backends from LoaderRegistry at startup.
        """
        self._backends = build_namespace_backend_router_from_registry(loader_registry)
        backend_names = sorted(self._backends.namespace_backends.keys())
        logger.info(f"Configured namespace backends: {backend_names}")

    async def replay_pending_delete_journals(self, limit_per_backend: int = 200) -> int:
        """
        Replay queued delete-journal entries created when delete succeeded
        but journal persistence temporarily failed.
        """
        total_replayed = 0
        seen_backends: set[int] = set()
        for backend in self._backends.list_backends().values():
            backend_id = id(backend)
            if backend_id in seen_backends:
                continue
            seen_backends.add(backend_id)
            replay_fn = getattr(backend, "replay_pending_delete_journals", None)
            if not callable(replay_fn):
                continue
            try:
                result = replay_fn(limit=limit_per_backend)
                count = await result if inspect.isawaitable(result) else result
                if isinstance(count, int) and count > 0:
                    total_replayed += count
            except Exception as e:
                logger.warning(
                    "Failed to replay pending delete journals for backend %s: %s",
                    type(backend).__name__,
                    e,
                )
        return total_replayed

    @classmethod
    def _build_publish_files(cls, skill_dir: Path) -> List[Dict[str, Any]]:
        files: List[Dict[str, Any]] = []
        for item in skill_dir.rglob("*"):
            if not item.is_file():
                continue
            rel = item.relative_to(skill_dir).as_posix()
            if rel == "SKILL.md":
                continue
            raw = item.read_bytes()
            try:
                files.append({"path": rel, "content": raw.decode("utf-8")})
            except UnicodeDecodeError:
                files.append(
                    {
                        "path": rel,
                        "content_base64": base64.b64encode(raw).decode("ascii"),
                        "encoding": "base64",
                    }
                )
        return files

    async def bootstrap_filesystem_backends(self, loader_registry: LoaderRegistryLike) -> Dict[str, int]:
        """
        Seed local OSS-like backends from filesystem directories.
        This keeps service backend storage aligned with MCP-facing .skills/{namespace}.
        """
        filesystem_sources = self._collect_filesystem_sources(loader_registry)
        if not filesystem_sources:
            return {}

        filesystem_namespaces = {ns for _, ns in filesystem_sources}
        self._reset_mcp_skill_namespaces(filesystem_namespaces)
        self._reset_local_oss_backends(filesystem_namespaces)
        seeded: Dict[str, int] = {}
        for source_dir, ns in filesystem_sources:
            backend = self._backends.backend_for(ns)
            if not isinstance(backend, LocalSkillStorageBackend):
                continue

            for skill_md_path in source_dir.rglob("SKILL.md"):
                skill_dir = skill_md_path.parent
                try:
                    skill_md = skill_md_path.read_text(encoding="utf-8")
                except Exception:
                    continue

                parsed = SkillMarkdownAdapter.parse(
                    skill_md,
                    location=str(skill_md_path),
                    skill_id_fallback=skill_dir.name,
                    namespace=ns,
                )
                if not parsed:
                    continue

                publish_files = self._build_publish_files(skill_dir)
                version = "v1.0.0"

                publish_req = PublishRequest(
                    id=parsed.id,
                    namespace=ns,
                    name=parsed.name,
                    description=parsed.description,
                    version=version,
                    message="Bootstrap from filesystem directory",
                    author="system",
                    when_to_use=parsed.when_to_use,
                    tags=getattr(parsed, "tags", []),
                )
                await backend.save_draft(
                    DraftRequest(
                        id=parsed.id,
                        namespace=ns,
                        content=skill_md,
                        files=publish_files,
                    )
                )
                result = await backend.publish_skill(publish_req)
                if result.success:
                    seeded[ns] = seeded.get(ns, 0) + 1
                    await self._sync_latest_to_mcp_directory(parsed.id, ns)

        return seeded

    def _collect_filesystem_sources(self, loader_registry: LoaderRegistryLike) -> List[tuple[Path, str]]:
        """
        Collect filesystem loader sources as (source_dir, namespace).
        """
        out: List[tuple[Path, str]] = []
        loaders_raw = getattr(loader_registry, "_loaders", {}) or {}
        for loader_info in loaders_raw.values():
            if not isinstance(loader_info, tuple) or len(loader_info) != 2:
                continue
            loader_inst, namespace = loader_info
            if not hasattr(loader_inst, "source_dir"):
                continue
            source_dir = Path(str(loader_inst.source_dir))
            if not source_dir.exists() or not source_dir.is_dir():
                continue
            ns = str(namespace or "default").strip() or "default"
            out.append((source_dir, ns))
        return out

    def reset_runtime_skill_root(self) -> None:
        """
        Reset full runtime .skills root on startup.
        WHY: startup should begin from a clean runtime mirror/backend workspace.
        Successfully handles cases where the root itself is a mount point (Docker volume).
        """
        if not self._mcp_skills_root.exists():
            self._mcp_skills_root.mkdir(parents=True, exist_ok=True)
            return

        # Instead of deleting the root (which might be a mount point), delete its contents
        for item in self._mcp_skills_root.iterdir():
            try:
                if item.is_dir():
                    shutil.rmtree(item)
                else:
                    item.unlink()
            except Exception as e:
                logger.warning(f"Failed to clear {item} during startup reset: {e}")

        # Ensure the root exists (it should, but just in case)
        self._mcp_skills_root.mkdir(parents=True, exist_ok=True)

    def _reset_mcp_skill_namespaces(self, namespaces: set[str]) -> None:
        """
        Reset MCP mirror directories for filesystem-managed namespaces during bootstrap.
        """
        self._mcp_skills_root.mkdir(parents=True, exist_ok=True)
        for namespace in sorted(namespaces):
            ns_dir = self._mcp_skills_root / namespace
            if ns_dir.exists():
                shutil.rmtree(ns_dir)
            ns_dir.mkdir(parents=True, exist_ok=True)

    def _reset_local_oss_backends(self, namespaces: set[str]) -> None:
        """
        Reset local OSS-like backend roots for filesystem namespaces before bootstrap.
        WHY: startup bootstrap is treated as full rebuild from filesystem source-of-truth,
        so stale local backend data in owned namespaces must be removed first.
        """
        seen_roots: set[str] = set()
        for namespace in sorted(namespaces):
            backend = self._backends.backend_for(namespace)
            if not isinstance(backend, LocalSkillStorageBackend):
                continue
            if not isinstance(backend.store, LocalObjectStore):
                continue

            root_dir = backend.store.root_dir.resolve()
            root_key = str(root_dir)
            if root_key in seen_roots:
                continue
            seen_roots.add(root_key)

            if root_dir.exists():
                shutil.rmtree(root_dir)
            root_dir.mkdir(parents=True, exist_ok=True)
        
    @property
    def loader(self):
        return SkillManager.get_loader()
        
    @property
    def publisher(self):
        return SkillManager.get_publisher()

    @staticmethod
    def _require_namespace(namespace: str) -> str:
        return normalize_namespace(namespace)

    @staticmethod
    def _strip_file_contents(skill: SkillDefinition) -> SkillDefinition:
        stripped = skill.model_copy(deep=True)
        # WHY: keep API contract stable at service boundary.
        # Even if a backend accidentally returns non-SKILL.md file bodies in the future,
        # service still guarantees only SKILL.md carries content in detail responses.
        stripped.files = [
            file if file.path == "SKILL.md" else file.model_copy(update={"content": None})
            for file in stripped.files
        ]
        return stripped

    async def _sync_latest_to_mcp_directory(self, skill_id: str, namespace: str) -> None:
        backend = self._backends.backend_for(namespace)
        skill_dir = self._mcp_skills_root / namespace / skill_id

        if skill_dir.exists():
            shutil.rmtree(skill_dir)
        exported = await backend.export_latest_to_directory(skill_id, namespace, skill_dir)
        if not exported and skill_dir.exists():
            shutil.rmtree(skill_dir)

    async def _refresh_search_indexes(self) -> None:
        """
        Refresh loader metadata and reset cached search engines after write operations.
        """
        try:
            from loaders.registry import LoaderRegistry

            loaders_raw = getattr(LoaderRegistry, "_loaders", {}) or {}
            for loader_info in loaders_raw.values():
                if not isinstance(loader_info, tuple) or len(loader_info) != 2:
                    continue
                loader_inst, _ = loader_info
                initialize = getattr(loader_inst, "initialize", None)
                if not callable(initialize):
                    continue
                maybe_awaitable = initialize()
                if inspect.isawaitable(maybe_awaitable):
                    await maybe_awaitable
        except Exception as e:
            logger.warning(f"Failed to refresh loader indexes after write operation: {e}")

        SkillRouter.reset()

    async def get_skill(self, skill_id: str, namespace: str) -> Optional[SkillDefinition]:
        """
        Get a specific skill definition.
        """
        ns = self._require_namespace(namespace)
        backend = self._backends.backend_for(ns)
        skill = await backend.get_skill(skill_id, ns)
        if not skill:
            return None
        return self._strip_file_contents(skill)

    async def get_skill_version(self, skill_id: str, version: str, namespace: str) -> Optional[SkillDefinition]:
        """
        Get a specific version of a skill.
        """
        ns = self._require_namespace(namespace)
        backend = self._backends.backend_for(ns)
        skill = await backend.get_skill_version(skill_id, version, ns)
        if not skill:
            return None
        return self._strip_file_contents(skill)

    async def get_skill_file_content(
        self,
        skill_id: str,
        file_path: str,
        namespace: str,
        version: Optional[str] = None,
    ) -> Optional[str]:
        ns = self._require_namespace(namespace)
        backend = self._backends.backend_for(ns)
        return await backend.read_skill_file(skill_id, ns, file_path, version)

    async def list_skills(self, namespace: str, limit: Optional[int] = 100) -> List[BackendSkill]:
        """
        List skills in a namespace (summary).
        Namespace is required to avoid accidental cross-namespace aggregation.
        """
        ns = self._require_namespace(namespace)
        skills = await self._backends.backend_for(ns).list_skills(ns)

        if limit is None:
            return skills
        return skills[:limit]

    async def publish_skill(self, request: PublishRequest) -> PublishResult:
        """
        Publish a skill (new version).
        """
        ns = self._require_namespace(request.namespace)
        payload = request if ns == request.namespace else request.model_copy(update={"namespace": ns})
        backend = self._backends.backend_for(ns)
        result = await backend.publish_skill(payload)
        if result.success:
            await self._sync_latest_to_mcp_directory(payload.id, ns)
            await self._refresh_search_indexes()
        return result

    async def switch_skill_version(self, skill_id: str, version: str, namespace: str) -> PublishResult:
        """
        Switch latest pointer to a specified version.
        """
        ns = self._require_namespace(namespace)
        backend = self._backends.backend_for(ns)
        result = await backend.switch_skill_version(skill_id, version, ns)
        if result.success:
            await self._sync_latest_to_mcp_directory(skill_id, ns)
            await self._refresh_search_indexes()
        return result

    async def search_skills(
        self,
        query: str,
        namespace: str,
        limit: int = 5,
    ) -> List[SkillMatch]:
        """
        Search skills in one namespace using semantic search (vector engine),
        with backend metadata fallback for backend-only skills.
        """
        vector_engine, reranker = SkillRouter._ensure_engines()

        query_text = (query or "").strip()
        ns = self._require_namespace(namespace)
        if not query_text or limit <= 0:
            return []

        # (namespace, skill_id) -> best candidate
        candidate_map: Dict[tuple[str, str], Dict[str, Any]] = {}

        all_vector_candidates: List[Dict[str, Any]] = []
        # 1) Vector candidates from indexed loaders (if available), scoped to requested namespace.
        if vector_engine and vector_engine is not False:
            try:
                ns_candidates = vector_engine.search(query_text, namespace=ns, top_k=max(limit, 1))
                all_vector_candidates.extend(ns_candidates)
            except Exception:
                pass

        if reranker and reranker is not False and all_vector_candidates:
            all_vector_candidates = reranker.rerank(
                query_text,
                all_vector_candidates,
                top_k=len(all_vector_candidates),
            )

        for item in all_vector_candidates:
            skill = item.get("skill")
            if not skill:
                continue
            namespace = self._candidate_namespace(item, skill)
            if namespace != ns:
                continue
            key = (namespace, skill.id)
            score = self._candidate_score(item)
            prev = candidate_map.get(key)
            if not prev or score > self._candidate_score(prev):
                enriched = dict(item)
                enriched["namespace"] = namespace
                candidate_map[key] = enriched

        # 2) Backend metadata fallback. Covers backend-only published skills
        # that are not yet visible in LoaderRegistry vector indices.
        backend_skills = await self.list_skills(namespace=ns, limit=None)
        for skill in backend_skills:
            namespace = getattr(skill, "namespace", "default") or "default"
            if namespace != ns:
                continue
            key = (namespace, skill.id)
            keyword_score = self._keyword_score(query_text, skill)
            if keyword_score <= 0:
                continue
            prev = candidate_map.get(key)
            if not prev or keyword_score > self._candidate_score(prev):
                candidate_map[key] = {
                    "skill": skill,
                    "namespace": namespace,
                    "score": keyword_score,
                }

        ranked = sorted(
            candidate_map.values(),
            key=self._candidate_score,
            reverse=True,
        )[:limit]

        results: List[SkillMatch] = []
        for item in ranked:
            skill = item["skill"]
            namespace = self._candidate_namespace(item, skill)
            required_tools = getattr(skill, "required_tools", [])
            if not isinstance(required_tools, list):
                required_tools = []
            results.append(
                SkillMatch(
                    skill_id=skill.id,
                    name=getattr(skill, "name", skill.id),
                    description=getattr(skill, "description", "") or "",
                    score=self._candidate_score(item),
                    when_to_use=getattr(skill, "when_to_use", "") or "",
                    required_tools=required_tools,
                    namespace=namespace,
                )
            )

        return results

    @staticmethod
    def _candidate_score(item: Dict[str, Any]) -> float:
        return float(item.get("hybrid_score", item.get("rerank_score", item.get("score", 0.0))))

    @staticmethod
    def _candidate_namespace(item: Dict[str, Any], skill: Any) -> str:
        return (item.get("namespace") or getattr(skill, "namespace", "default") or "default").strip() or "default"

    @staticmethod
    def _keyword_score(query: str, skill: Any) -> float:
        query_lower = query.lower().strip()
        if not query_lower:
            return 0.0

        skill_id = str(getattr(skill, "id", "") or "")
        name = str(getattr(skill, "name", "") or "")
        description = str(getattr(skill, "description", "") or "")
        when_to_use = str(getattr(skill, "when_to_use", "") or "")
        tags = getattr(skill, "tags", []) or []
        if not isinstance(tags, list):
            tags = []
        tags_text = " ".join(str(tag) for tag in tags)

        title = f"{skill_id} {name}".lower().strip()
        corpus = f"{skill_id} {name} {description} {when_to_use} {tags_text}".lower()

        if query_lower == title:
            return 1.0
        if query_lower in title:
            return 0.96
        if query_lower in when_to_use.lower():
            return 0.90
        if query_lower in corpus:
            return 0.82

        tokens = [tok for tok in re.split(r"[\s_\-./]+", query_lower) if tok]
        if not tokens:
            return 0.0
        hit_count = sum(1 for tok in tokens if tok in corpus)
        if hit_count == 0:
            return 0.0

        ratio = hit_count / len(tokens)
        if any(tok in title for tok in tokens):
            return 0.72 + 0.2 * ratio
        return 0.55 + 0.2 * ratio

    async def save_draft(self, request: DraftRequest) -> DraftResult:
        """
        Save a skill draft via unified storage backend.
        """
        ns = self._require_namespace(request.namespace)
        payload = request if ns == request.namespace else request.model_copy(update={"namespace": ns})
        backend = self._backends.backend_for(ns)
        return await backend.save_draft(payload)

    async def delete_skill(self, skill_id: str, namespace: str) -> bool:
        """
        Delete a skill (hard delete, idempotent).
        """
        ns = self._require_namespace(namespace)
        backend = self._backends.backend_for(ns)
        success = await backend.delete_skill(skill_id, ns)
        if success:
            await self._sync_latest_to_mcp_directory(skill_id, ns)
            await self._refresh_search_indexes()
        return success

    async def get_history(self, skill_id: str, namespace: str) -> List[VersionRecord]:
        """
        Get version history of a skill.
        """
        ns = self._require_namespace(namespace)
        backend = self._backends.backend_for(ns)
        return await backend.get_history(skill_id, ns)

    async def compact_journals(self) -> CompactionResult:
        """
        Trigger journal compaction.
        """
        if not self.loader:
             raise RuntimeError("Loader not ready")
             
        from .compactor import JournalCompactor
        
        compactor = JournalCompactor(self.loader)
        
        try:
            count = await compactor.compact()
            return CompactionResult(
                processed_count=count,
                message="Compaction successful"
            )
        except Exception as e:
            logger.error(f"Compaction failed: {e}")
            raise RuntimeError(f"Compaction failed: {str(e)}")

# Singleton Instance
_service_instance = None

def get_skill_service() -> SkillService:
    global _service_instance
    if _service_instance is None:
        _service_instance = SkillService()
    return _service_instance
