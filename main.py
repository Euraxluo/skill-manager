
import os
import logging
from pathlib import Path

from contextlib import asynccontextmanager, AsyncExitStack
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastmcp import FastMCP, Context
from fastmcp.server.dependencies import get_http_request

# 加载环境变量
from dotenv import load_dotenv
env_path = Path(__file__).parent / '.env.local'
if env_path.exists():
    load_dotenv(env_path)

# Absolute imports for running as script
from services.router import router as skill_router
from services.manager import SkillManager, SkillRouter
from services.skill import get_skill_service
from loaders.registry import LoaderRegistry
from loaders.config import LoaderConfig
from loaders.adapter import SkillMarkdownAdapter
from providers.namespaced_skills import NamespacedSkillsDirectoryProvider

logger = logging.getLogger("skill.server")
logging.basicConfig(level=logging.INFO)

# Configuration Paths
CONFIG_FILE = Path(__file__).parent / "loaders.yaml"
SKILLS_DIR = Path(__file__).parent / ".skills"


def _require_namespace(namespace: str) -> str:
    ns = (namespace or "").strip()
    if not ns:
        raise ValueError("namespace is required")
    if ns in {".", ".."} or "/" in ns or "\\" in ns:
        raise ValueError("namespace must be a single path segment")
    return ns


def _require_skill_id(skill_id: str) -> str:
    sid = (skill_id or "").strip()
    if not sid:
        raise ValueError("skill_id is required")
    if sid in {".", ".."} or "/" in sid or "\\" in sid:
        raise ValueError("skill_id must be a single path segment")
    return sid


def _mcp_ok(data):
    return {"ok": True, "data": data, "error": None}


def _mcp_error(message: str, code: str = "invalid_request"):
    return {"ok": False, "data": None, "error": {"code": code, "message": message}}


def _resolve_namespace(ctx: Context | None, llm_namespace: str) -> str:
    """
    服务端强制 Namespace 围栏（Layer 1 Guardrail）

    优先级:
      1. HTTP Header `X-Namespace` — 由 Agent 配置时硬编码，用户/LLM 无法干预
      2. LLM 传入的 namespace 参数 — 仅在无 Header 时使用（开放模式）

    防攻击说明:
      当 Header 存在时，LLM 即使被 prompt injection 攻击，
      传入任意 namespace 值，服务端也会静默丢弃并强制使用 Header 值。

    实现说明:
      使用 FastMCP 官方推荐的 get_http_request() 读取 HTTP 请求，
      比 ctx.request_context.request 更可靠，在所有传输层均可工作。
      在 stdio/测试上下文中会抛出 LookupError，自动降级到 LLM 参数。
    """
    try:
        request = get_http_request()
        header_ns = request.headers.get("x-namespace", "").strip()
        if header_ns:
            logger.debug("[guardrail] namespace enforced by X-Namespace header: %s", header_ns)
            return _require_namespace(header_ns)  # 仍然校验格式，防止 Header 注入
    except LookupError:
        pass  # 非 HTTP 上下文（stdio/测试），降级到 LLM 参数
    except Exception:
        pass
    return _require_namespace(llm_namespace)

# Initialize FastMCP (Tools will be registered below)
mcp = FastMCP("Skill Manager")

# 1. Create MCP ASGI App
# We create it here to access its lifespan
mcp_asgi = mcp.http_app(path="/")

# Register MCP Provider at top level for better testability and discovery
watch_enabled = os.getenv("SKILL_PROVIDER_WATCH", "1") == "1"
try:
    watch_rescan_interval = float(
        os.getenv("SKILL_PROVIDER_RESCAN_INTERVAL_SECONDS", "10")
    )
except ValueError:
    watch_rescan_interval = 10.0

mcp.add_provider(
    NamespacedSkillsDirectoryProvider(
        root=SKILLS_DIR,
        watch_enabled=watch_enabled,
        watch_rescan_interval_seconds=watch_rescan_interval,
    )
)
logger.info(
    "MCP Namespaced Provider registered (watch=%s, rescan_interval=%.1fs)",
    watch_enabled,
    watch_rescan_interval,
)

# ==========================================
# Lifecycle Management
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Use AsyncExitStack to manage multiple contexts (FastMCP + Our Logic)
    async with AsyncExitStack() as stack:
        # 1. Activate FastMCP Lifespan (Crucial for StreamableHTTPSessionManager)
        # mcp_asgi is a Starlette/FastAPI app, so it has .router.lifespan_context
        await stack.enter_async_context(mcp_asgi.router.lifespan_context(app))
        
        # 2. Our Startup Logic
        logger.info("Starting Skill Backend Service (Unified)...")
        
        try:
            skill_service = get_skill_service()
            # Startup contract: wipe runtime .skills first, then run sync/bootstrap.
            skill_service.reset_runtime_skill_root()

            # A. Initialize Loaders from Config
            logger.info(f"Loading loaders from {CONFIG_FILE}")
            if CONFIG_FILE.exists():
                sync_results = await LoaderConfig.load_from_file(str(CONFIG_FILE))
                logger.info(f"Loader sync results: {sync_results}")
            else:
                logger.warning(f"Config file not found at {CONFIG_FILE}, loaders might not be initialized!")

            # B. Setup SkillManager
            SkillManager.set_loader(LoaderRegistry)
            skill_service.configure_backends_from_registry(LoaderRegistry)
            bootstrap_results = await skill_service.bootstrap_filesystem_backends(LoaderRegistry)
            if bootstrap_results:
                logger.info(f"Filesystem backend bootstrap results: {bootstrap_results}")
            replayed_delete_journals = await skill_service.replay_pending_delete_journals()
            if replayed_delete_journals:
                logger.info("Replayed %d pending delete journals", replayed_delete_journals)
            
            # C. Publisher is backend-driven now (resolved from LoaderRegistry at call-time)
            # Keep manager publisher empty to avoid dual code paths.
            SkillManager.set_publisher(None)

            # D. Initialize Search Engines
            logger.info("Initializing Search Engines...")
            try:
                SkillRouter._ensure_engines()
            except Exception as e:
                logger.error(f"Search engine init failed: {e}")

            # E. Start Background Tasks
            for name, (loader_inst, ns) in LoaderRegistry._loaders.items():
                if hasattr(loader_inst, 'download_queue') and loader_inst.download_queue:
                    logger.info(f"Starting background download queue for {name}")
                    await loader_inst.download_queue.start_background_download()


        except Exception as e:
            logger.error(f"Startup failed: {e}", exc_info=True)
            raise
            
        yield
        
        # 3. Our Shutdown Logic
        logger.info("Shutting down...")
        for name, (loader_inst, ns) in LoaderRegistry._loaders.items():
            if hasattr(loader_inst, 'download_queue') and loader_inst.download_queue:
                await loader_inst.download_queue.stop()


# ==========================================
# MCP Tools Definition
# ==========================================

@mcp.tool()
async def search_skills(query: str, namespace: str, limit: int = 5, ctx: Context = None) -> dict:  # noqa: ctx injected by FastMCP
    """
    Search for relevant skills in a specific namespace using semantic search.

    Args:
        query: Search query
        namespace: Namespace to search in. If the server enforces a namespace via
                   X-Namespace HTTP header, this parameter is ignored (guardrail).
        limit: Maximum number of results
    """
    try:
        ns = _resolve_namespace(ctx, namespace)  # ctx may be None in non-HTTP context
        service = get_skill_service()
        results = await service.search_skills(query=query, limit=limit, namespace=ns)
        payload = [
            {
                "skill_id": item.skill_id,
                "name": item.name,
                "description": item.description,
                "score": round(item.score, 3),
                "namespace": item.namespace,
            }
            for item in results
        ]
        return _mcp_ok(payload)
    except ValueError as e:
        return _mcp_error(str(e), code="invalid_namespace")
    except Exception as e:
        logger.error(f"Search failed: {e}", exc_info=True)
        return _mcp_error("search failed", code="internal_error")

@mcp.tool()
async def get_skill(skill_id: str, namespace: str, ctx: Context = None) -> dict:  # noqa
    """
    Retrieve specific skill content from a namespace.

    Args:
        skill_id: Skill ID
        namespace: Namespace. If the server enforces a namespace via
                   X-Namespace HTTP header, this parameter is ignored (guardrail).

    Returns:
        JSON object envelope containing skill details and resources list.
    """
    try:
        ns = _resolve_namespace(ctx, namespace)
    except ValueError as e:
        return _mcp_error(str(e), code="invalid_namespace")
    try:
        sid = _require_skill_id(skill_id)
    except ValueError as e:
        return _mcp_error(str(e), code="invalid_skill_id")

    service = get_skill_service()
    try:
        skill = await service.get_skill(sid, ns)
    except Exception as e:
        logger.error(f"Get skill failed for '{sid}' in namespace '{ns}': {e}", exc_info=True)
        return _mcp_error("get skill failed", code="internal_error")

    # skill_id现在就是目录名（如csv-data-summarizer-claude-skill）
    skill_dir = SKILLS_DIR / ns / sid
    skill_md_path = skill_dir / "SKILL.md"

    try:
        # Accept either backend detail or on-disk mirrored SKILL.md.
        # A bare directory without SKILL.md is not a valid skill.
        if not skill and not skill_md_path.exists():
            return _mcp_error(f"Skill '{sid}' not found in namespace '{ns}'", code="not_found")

        skill_content = ""
        if skill:
            for item in skill.files:
                if item.path == "SKILL.md" and isinstance(item.content, str):
                    skill_content = item.content
                    break
        if not skill_content and skill_md_path.exists():
            skill_content = skill_md_path.read_text(encoding="utf-8")

        result = {
            "id": skill.id if skill else sid,
            "name": skill.name if skill else sid,
            "namespace": ns,
            "content": skill_content,
            "resources": [],
        }

        if skill_dir.exists() and skill_dir.is_dir():
            for file_path in sorted(skill_dir.rglob("*")):
                if not file_path.is_file():
                    continue
                rel_path = file_path.relative_to(skill_dir)
                uri = f"skill://{ns}/{sid}/{rel_path}"
                file_size = file_path.stat().st_size

                if file_size < 1024:
                    size_human = f"{file_size}B"
                elif file_size < 1024 * 1024:
                    size_human = f"{file_size/1024:.1f}KB"
                else:
                    size_human = f"{file_size/(1024*1024):.1f}MB"

                result["resources"].append(
                    {
                        "name": str(rel_path),
                        "uri": uri,
                        "size_bytes": file_size,
                        "size_human": size_human,
                    }
                )

        return _mcp_ok(result)
    except Exception as e:
        logger.error(
            f"Get skill file traversal failed for '{sid}' in namespace '{ns}': {e}",
            exc_info=True,
        )
        return _mcp_error("get skill failed", code="internal_error")

@mcp.tool()
async def list_namespaces() -> dict:
    """List all available namespaces."""
    try:
        namespaces = set(LoaderRegistry.list_namespaces())
        if SKILLS_DIR.exists():
            for ns_dir in sorted(SKILLS_DIR.iterdir()):
                if not ns_dir.is_dir():
                    continue
                ns = ns_dir.name.strip()
                # Internal runtime directory; not a user namespace.
                if not ns or ns.startswith("_"):
                    continue
                if any((p / "SKILL.md").exists() for p in ns_dir.iterdir() if p.is_dir()):
                    namespaces.add(ns)
        return _mcp_ok(sorted(namespaces))
    except Exception as e:
        logger.error(f"List namespaces failed: {e}", exc_info=True)
        return _mcp_error("list namespaces failed", code="internal_error")

@mcp.tool()
async def list_skills_in_namespace(namespace: str, limit: int = 20, ctx: Context = None) -> dict:  # noqa
    """List skills in a specific namespace."""
    try:
        ns = _resolve_namespace(ctx, namespace)
    except ValueError as e:
        return _mcp_error(str(e), code="invalid_namespace")
    if limit <= 0:
        return _mcp_ok([])

    service = get_skill_service()
    try:
        skills = await service.list_skills(namespace=ns, limit=limit)
    except ValueError as e:
        return _mcp_error(str(e), code="invalid_namespace")
    except Exception as e:
        logger.error(f"List skills failed for namespace '{ns}': {e}", exc_info=True)
        return _mcp_error("list skills failed", code="internal_error")

    if skills:
        return _mcp_ok([
            {
                "id": s.id,
                "name": getattr(s, "name", s.id),
                "description": getattr(s, "description", "") or "",
            }
            for s in skills[:limit]
        ])

    # Fallback to runtime mirror directory (aligned with MCP provider's data source).
    ns_dir = SKILLS_DIR / ns
    if not ns_dir.exists() or not ns_dir.is_dir():
        return _mcp_ok([])

    out = []
    try:
        for skill_dir in sorted(ns_dir.iterdir()):
            if not skill_dir.is_dir():
                continue
            skill_md = skill_dir / "SKILL.md"
            if not skill_md.exists():
                continue

            name = skill_dir.name
            description = ""
            try:
                parsed = SkillMarkdownAdapter.parse(
                    skill_md.read_text(encoding="utf-8"),
                    location=str(skill_md),
                    skill_id_fallback=skill_dir.name,
                    namespace=ns,
                )
                if parsed:
                    name = parsed.name or name
                    description = parsed.description or ""
            except Exception:
                pass

            out.append(
                {
                    "id": skill_dir.name,
                    "name": name,
                    "description": description,
                }
            )
            if len(out) >= limit:
                break
    except Exception as e:
        logger.error(f"List skills mirror fallback failed for namespace '{ns}': {e}", exc_info=True)
        return _mcp_error("list skills failed", code="internal_error")
    return _mcp_ok(out)


# ==========================================
# 2. Combined Application
# ==========================================

# 2. Setup FastAPI App with Lifespan
app = FastAPI(
    title="Skill Manager Backend (Unified)",
    version="1.0.0",
    lifespan=lifespan
)

# 3. Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 4. Mount/Include Routes
# A. API Routes
app.include_router(skill_router)

# B. MCP Routes
# FIX: FastMCP defaults its route to /mcp. We want to mount it at /mcp, so URL becomes /mcp/mcp.
# To allow users to access /mcp (cleaner), we change the internal route of mcp_asgi to /.
# This way app.mount("/mcp", mcp_asgi) results in /mcp/ (root of mcp app) -> handled.
app.mount("/mcp", mcp_asgi)

@app.get("/health")
def health_check():
    loaders_count = len(LoaderRegistry._loaders)
    return {
        "status": "active",
        "loaders_active": loaders_count,
        "namespaces": LoaderRegistry.list_namespaces(),
        "mcp_enabled": True
    }

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    # Using "main:app" requires this file to be named main.py and in path
    uvicorn.run("main:app", host="127.0.0.1", port=port, reload=False)
