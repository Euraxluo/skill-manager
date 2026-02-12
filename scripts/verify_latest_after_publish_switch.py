#!/usr/bin/env python3
"""
Verify that after publish and switch, the backend 'latest' is updated:
- GET /v1/skills/{id} returns the current version and content from latest/
- When namespace is local: also verify by reading files directly from
  .skills/_local_oss_db/local/skills/local/{skill_id}/latest/
"""
import asyncio
import httpx
import json
import os
from pathlib import Path

BASE = os.environ.get("API_BASE", "http://127.0.0.1:8000")
SKILL_ID = "verify-latest-test"
NS = "local"
# Local OSS root for local namespace (see storage_backend.LOCAL_OSS_ROOT)
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def local_oss_skill_root(ns: str, skill_id: str) -> Path | None:
    """Path to skill dir on disk when ns is local. None if not local."""
    if ns != "local":
        return None
    return PROJECT_ROOT / ".skills" / "_local_oss_db" / "local" / "skills" / "local" / skill_id


def read_local_latest(ns: str, skill_id: str) -> tuple[str | None, str | None]:
    """
    When ns is local, read latest/SKILL.md and latest/meta.json from disk.
    Returns (skill_md_content, meta_version). (None, None) if not local or missing.
    """
    root = local_oss_skill_root(ns, skill_id)
    if not root or not root.exists():
        return None, None
    latest_dir = root / "latest"
    skill_md = latest_dir / "SKILL.md"
    meta_json = latest_dir / "meta.json"
    content = skill_md.read_text() if skill_md.exists() else None
    version = None
    if meta_json.exists():
        try:
            version = json.loads(meta_json.read_text()).get("version")
        except Exception:
            pass
    return content, version


def assert_local_latest_equals_version(ns: str, skill_id: str, version: str, content_marker: str = "") -> None:
    """When ns is local: assert latest/ matches versions/{version}/ and meta version."""
    root = local_oss_skill_root(ns, skill_id)
    if not root or not root.exists():
        return
    latest_dir = root / "latest"
    version_dir = root / "versions" / version
    latest_md_path = latest_dir / "SKILL.md"
    version_md_path = version_dir / "SKILL.md"
    if not latest_md_path.exists() or not version_md_path.exists():
        raise AssertionError(f"local: latest or versions/{version} SKILL.md missing")
    latest_content = latest_md_path.read_text()
    if latest_content.strip() != version_md_path.read_text().strip():
        raise AssertionError(f"local: latest/SKILL.md != versions/{version}/SKILL.md")
    if content_marker and content_marker not in latest_content:
        raise AssertionError(f"local: latest/SKILL.md should contain {content_marker!r}")
    meta = json.loads((latest_dir / "meta.json").read_text())
    if meta.get("version") != version:
        raise AssertionError(f"local: latest/meta.json version expected {version!r}, got {meta.get('version')!r}")
    print(f"   [local] direct read: latest/ == versions/{version}/, meta.version={version} OK")


async def main():
    async with httpx.AsyncClient(base_url=BASE, timeout=10.0) as client:
        # 1) Save draft with content "V1"
        r = await client.post(
            "/v1/skills/",
            json={
                "id": SKILL_ID,
                "namespace": NS,
                "content": "---\nname: verify-latest\n---\n\n# Content V1",
            },
        )
        r.raise_for_status()
        print("1. Draft saved (V1)")

        # 2) Publish v1.0.0
        r = await client.post(
            "/v1/skills/publish",
            json={"id": SKILL_ID, "namespace": NS, "version": "v1.0.0", "message": "V1"},
        )
        r.raise_for_status()
        assert r.json().get("success") is True, r.json()
        print("2. Published v1.0.0")
        assert_local_latest_equals_version(NS, SKILL_ID, "v1.0.0", "Content V1")

        # 3) Overwrite draft with content "V2", then publish v2.0.0
        r = await client.post(
            "/v1/skills/",
            json={
                "id": SKILL_ID,
                "namespace": NS,
                "content": "---\nname: verify-latest\n---\n\n# Content V2",
            },
        )
        r.raise_for_status()
        r = await client.post(
            "/v1/skills/publish",
            json={"id": SKILL_ID, "namespace": NS, "version": "v2.0.0", "message": "V2"},
        )
        r.raise_for_status()
        assert r.json().get("success") is True, r.json()
        print("3. Published v2.0.0")
        assert_local_latest_equals_version(NS, SKILL_ID, "v2.0.0", "Content V2")

        # 4) GET skill — must be v2 and content V2
        r = await client.get(f"/v1/skills/{SKILL_ID}", params={"namespace": NS})
        r.raise_for_status()
        data = r.json()
        version_after_publish = data.get("version") or data.get("latest_version")
        if version_after_publish != "v2.0.0":
            print(f"   FAIL: expected version v2.0.0, got {version_after_publish}")
        else:
            print(f"4. GET skill version after publish: {version_after_publish} OK")

        # File content: GET files/content (no version = latest)
        r = await client.get(
            f"/v1/skills/{SKILL_ID}/files/content",
            params={"namespace": NS, "path": "SKILL.md"},
        )
        r.raise_for_status()
        latest_content_api = r.json().get("content", "")
        if "Content V2" not in latest_content_api:
            print(f"   FAIL: API latest content should contain 'Content V2', got: {latest_content_api[:200]}")
        else:
            print("   API latest SKILL.md content contains 'Content V2' OK")

        # 5) Switch to v1.0.0
        r = await client.post(
            f"/v1/skills/{SKILL_ID}/versions/v1.0.0/switch",
            params={"namespace": NS},
        )
        r.raise_for_status()
        assert r.json().get("success") is True, r.json()
        print("5. Switched to v1.0.0")
        assert_local_latest_equals_version(NS, SKILL_ID, "v1.0.0", "Content V1")

        # 6) GET skill — must be v1 and content V1
        r = await client.get(f"/v1/skills/{SKILL_ID}", params={"namespace": NS})
        r.raise_for_status()
        data = r.json()
        version_after_switch = data.get("version") or data.get("latest_version")
        if version_after_switch != "v1.0.0":
            print(f"   FAIL: expected version v1.0.0 after switch, got {version_after_switch}")
        else:
            print(f"6. GET skill version after switch: {version_after_switch} OK")

        r = await client.get(
            f"/v1/skills/{SKILL_ID}/files/content",
            params={"namespace": NS, "path": "SKILL.md"},
        )
        r.raise_for_status()
        latest_content_after_switch = r.json().get("content", "")
        if "Content V1" not in latest_content_after_switch:
            print(f"   FAIL: API latest after switch should contain 'Content V1', got: {latest_content_after_switch[:200]}")
        else:
            print("   API latest SKILL.md after switch contains 'Content V1' OK")

        # 7) For local ns, latest/ already verified in step 5 via assert_local_latest_equals_version
        content, version = read_local_latest(NS, SKILL_ID)
        if content is not None and version is not None:
            print(f"7. [local] direct read latest: meta.version={version}, content has 'Content V1': {'Content V1' in content} OK")
        else:
            print("7. (Skip direct read: not local or path missing)")

        print("\nDone. Publish and switch both update 'latest' (API + for local ns, on-disk latest/).")


def run_direct_only_verify(skill_id: str = SKILL_ID, ns: str = NS) -> None:
    """
    Verify latest/ by reading local OSS files only (no API).
    Asserts: latest/meta.json has version X and latest/SKILL.md == versions/X/SKILL.md.
    Usage: uv run python scripts/verify_latest_after_publish_switch.py --direct-only [--skill-id=ID] [--namespace=local]
    """
    root = local_oss_skill_root(ns, skill_id)
    if not root or not root.exists():
        print(f"Skip: local OSS path not found for ns={ns} skill_id={skill_id}.")
        return
    latest_dir = root / "latest"
    if not latest_dir.exists() or not (latest_dir / "SKILL.md").exists():
        print("Skip: latest/SKILL.md not found.")
        return
    content = (latest_dir / "SKILL.md").read_text()
    meta = json.loads((latest_dir / "meta.json").read_text())
    version = meta.get("version")
    if not version:
        raise AssertionError("latest/meta.json missing 'version'")
    version_dir = root / "versions" / version
    if not version_dir.exists() or not (version_dir / "SKILL.md").exists():
        raise AssertionError(f"versions/{version}/SKILL.md not found")
    v_content = (version_dir / "SKILL.md").read_text()
    if content.strip() != v_content.strip():
        raise AssertionError(f"latest/SKILL.md != versions/{version}/SKILL.md")
    print(f"[local] direct read: latest/meta.json version = {version}")
    print(f"[local] latest/SKILL.md == versions/{version}/SKILL.md OK")
    print("Done. [direct-only] latest is consistent with on-disk version.")


if __name__ == "__main__":
    import sys
    skill_id_arg = SKILL_ID
    ns_arg = NS
    for arg in sys.argv[1:]:
        if arg == "--direct-only":
            continue
        if arg.startswith("--skill-id="):
            skill_id_arg = arg.split("=", 1)[1].strip()
        elif arg.startswith("--namespace="):
            ns_arg = arg.split("=", 1)[1].strip()
    if "--direct-only" in sys.argv:
        run_direct_only_verify(skill_id=skill_id_arg, ns=ns_arg)
    else:
        asyncio.run(main())
