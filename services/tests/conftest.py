import asyncio
import inspect

import pytest


def pytest_configure(config):
    config.addinivalue_line("markers", "asyncio: run test as asyncio coroutine")


def pytest_pyfunc_call(pyfuncitem):
    test_func = pyfuncitem.obj
    if inspect.iscoroutinefunction(test_func):
        kwargs = {name: pyfuncitem.funcargs[name] for name in pyfuncitem._fixtureinfo.argnames}
        asyncio.run(test_func(**kwargs))
        return True
    return None


@pytest.fixture
def isolated_skill_service(tmp_path, monkeypatch):
    from services.skill import SkillService
    from services.storage_backend import (
        LocalSkillStorageBackend,
        NamespaceBackendRouter,
    )

    service = SkillService(mcp_skills_root=tmp_path / ".skills")
    local_root = tmp_path / "_local_oss_db"

    default_backend = LocalSkillStorageBackend(root_dir=local_root / "default")
    local_backend = LocalSkillStorageBackend(root_dir=local_root / "local")
    test_backend = LocalSkillStorageBackend(root_dir=local_root / "test")

    service._backends = NamespaceBackendRouter(
        default_backend=default_backend,
        namespace_backends={
            "default": default_backend,
            "local": local_backend,
            "test": test_backend,
        },
    )
    monkeypatch.setattr("services.router.get_skill_service", lambda: service)
    return service


@pytest.fixture
def api_test_app(isolated_skill_service):
    from fastapi import FastAPI
    from services.router import router as skill_router

    app = FastAPI()
    app.include_router(skill_router)
    return app
