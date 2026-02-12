#!/usr/bin/env python3
"""
正确流程验证：每步后验证 draft/ 与 latest/（仅 local namespace 时直读文件）。

流程（建议用前端操作，每步后调用本脚本验证）：
  1. 前端保存 draft → 运行: --skill-id=XXX --step=draft
  2. 前端发布 v1   → 运行: --skill-id=XXX --step=after-v1
  3. 前端发布 v2   → 运行: --skill-id=XXX --step=after-v2
  4. 前端切换到 v1 → 运行: --skill-id=XXX --step=after-switch-v1

重要：必须在同一轮会话中完成（先启动后端与前端，再在页面「新建 skill」→ 保存 → 发布 → 切换），
  中途不要重启后端，否则 reset/bootstrap 会清空 _local_oss_db，新建的 skill 会丢失。

用法：
  # 仅验证（配合前端每步操作后执行）
  uv run python scripts/verify_draft_and_latest_flow.py --skill-id=draft-xxx --step=draft
  uv run python scripts/verify_draft_and_latest_flow.py --skill-id=draft-xxx --step=after-v1
  uv run python scripts/verify_draft_and_latest_flow.py --skill-id=draft-xxx --step=after-v2
  uv run python scripts/verify_draft_and_latest_flow.py --skill-id=draft-xxx --step=after-switch-v1

  # 全自动（API 操作 + 验证，不经过前端）
  uv run python scripts/verify_draft_and_latest_flow.py
"""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
NS = "local"
SKILL_ID = "verify-flow-test"  # 全自动 run_with_api 时使用


def skill_root(skill_id: str) -> Path:
    return PROJECT_ROOT / ".skills" / "_local_oss_db" / "local" / "skills" / "local" / skill_id


def verify_draft_dir(skill_id: str) -> None:
    """验证 draft/ 目录存在且含 SKILL.md."""
    root = skill_root(skill_id)
    draft_md = root / "draft" / "SKILL.md"
    if not draft_md.exists():
        raise AssertionError(f"[local] draft/SKILL.md 不存在: {draft_md}")
    content = draft_md.read_text()
    if not content.strip():
        raise AssertionError("[local] draft/SKILL.md 为空")
    print("   [local] draft/ 存在且 draft/SKILL.md 有内容 OK")


def verify_no_draft(skill_id: str) -> None:
    """验证发布后 draft/ 已被后端清除（不存在或为空）。"""
    root = skill_root(skill_id)
    draft_md = root / "draft" / "SKILL.md"
    if draft_md.exists():
        raise AssertionError(f"[local] 发布后 draft/SKILL.md 应不存在（后端应已清除 draft）: {draft_md}")
    print("   [local] draft/ 已清除 OK")


def verify_latest_equals_version(skill_id: str, version: str, content_marker: str = "") -> None:
    """验证 latest/ 与 versions/{version}/ 一致，且 meta.json 中 version 正确."""
    root = skill_root(skill_id)
    latest_dir = root / "latest"
    version_dir = root / "versions" / version
    if not latest_dir.exists():
        raise AssertionError(f"[local] latest/ 不存在")
    latest_md = latest_dir / "SKILL.md"
    meta_json = latest_dir / "meta.json"
    if not latest_md.exists():
        raise AssertionError("[local] latest/SKILL.md 不存在")
    if not meta_json.exists():
        raise AssertionError("[local] latest/meta.json 不存在")
    meta = json.loads(meta_json.read_text())
    if meta.get("version") != version:
        raise AssertionError(f"[local] latest/meta.json version 应为 {version!r}, 实际 {meta.get('version')!r}")
    if not version_dir.exists() or not (version_dir / "SKILL.md").exists():
        raise AssertionError(f"[local] versions/{version}/SKILL.md 不存在")
    latest_content = latest_md.read_text().strip()
    version_content = (version_dir / "SKILL.md").read_text().strip()
    if latest_content != version_content:
        raise AssertionError(f"[local] latest/SKILL.md 与 versions/{version}/SKILL.md 内容不一致")
    if content_marker and content_marker not in latest_content:
        raise AssertionError(f"[local] latest/SKILL.md 应包含 {content_marker!r}")
    print(f"   [local] latest/ == versions/{version}/, meta.version={version} OK")


def api_post(path: str, body: dict) -> dict:
    import subprocess
    import urllib.parse
    base = "http://127.0.0.1:8000"
    url = base + path
    data = json.dumps(body).encode("utf-8")
    r = subprocess.run(
        ["curl", "-s", "-w", "%{http_code}", "-X", "POST", "-H", "Content-Type: application/json", "--data-binary", "@-", url],
        input=data,
        capture_output=True,
        timeout=15,
    )
    out = (r.stdout or b"").decode("utf-8")
    code = out[-3:] if len(out) >= 3 else ""
    body_out = out[:-3] if len(out) >= 3 else out
    if code != "200":
        raise RuntimeError(f"API {path} returned {code}: {body_out[:200]}")
    return json.loads(body_out) if body_out.strip() else {}


def run_with_api():
    # 1) 保存 draft（内容 V1）
    print("1. 保存 draft (内容含 Content V1) ...")
    api_post("/v1/skills/", {
        "id": SKILL_ID,
        "namespace": NS,
        "content": "---\nname: flow-test\n---\n\n# Content V1",
    })
    print("   API 保存 draft 成功")
    verify_draft_dir(SKILL_ID)
    print("")

    # 2) 发布 v1.0.0
    print("2. 发布 v1.0.0 ...")
    r = api_post("/v1/skills/publish", {"id": SKILL_ID, "namespace": NS, "version": "v1.0.0", "message": "V1"})
    if not r.get("success"):
        raise AssertionError(f"publish v1 failed: {r}")
    print("   API 发布 v1.0.0 成功")
    verify_latest_equals_version(SKILL_ID, "v1.0.0", "Content V1")
    verify_no_draft(SKILL_ID)
    print("")

    # 3) 覆盖 draft 为 V2，发布 v2.0.0
    print("3. 覆盖 draft 为 Content V2，发布 v2.0.0 ...")
    api_post("/v1/skills/", {
        "id": SKILL_ID,
        "namespace": NS,
        "content": "---\nname: flow-test\n---\n\n# Content V2",
    })
    r = api_post("/v1/skills/publish", {"id": SKILL_ID, "namespace": NS, "version": "v2.0.0", "message": "V2"})
    if not r.get("success"):
        raise AssertionError(f"publish v2 failed: {r}")
    print("   API 发布 v2.0.0 成功")
    verify_latest_equals_version(SKILL_ID, "v2.0.0", "Content V2")
    verify_no_draft(SKILL_ID)
    print("")

    # 4) 切换到 v1.0.0
    print("4. 切换到 v1.0.0 ...")
    import subprocess
    r = subprocess.run(
        ["curl", "-s", "-w", "%{http_code}", "-X", "POST",
         f"http://127.0.0.1:8000/v1/skills/{SKILL_ID}/versions/v1.0.0/switch?namespace={NS}"],
        capture_output=True,
        timeout=10,
    )
    out = (r.stdout or b"").decode("utf-8")
    code = out[-3:] if len(out) >= 3 else ""
    body_out = out[:-3] if len(out) >= 3 else out
    if code != "200":
        raise RuntimeError(f"switch API returned {code}: {body_out[:200]}")
    data = json.loads(body_out) if body_out.strip() else {}
    if not data.get("success"):
        raise AssertionError(f"switch failed: {data}")
    print("   API switch 成功")
    verify_latest_equals_version(SKILL_ID, "v1.0.0", "Content V1")
    verify_no_draft(SKILL_ID)
    print("")

    print("Done. 每步 draft/ 与 latest/ 验证均通过.")


def run_verify_only(skill_id: str, step: str) -> None:
    """仅做本地文件验证，不调 API。配合前端每步操作后执行。"""
    if step == "draft":
        print("验证 step=draft (仅 draft/) ...")
        verify_draft_dir(skill_id)
    elif step == "after-v1":
        print("验证 step=after-v1 (latest==v1.0.0, 无 draft) ...")
        verify_latest_equals_version(skill_id, "v1.0.0")
        verify_no_draft(skill_id)
    elif step == "after-v2":
        print("验证 step=after-v2 (latest==v2.0.0, 无 draft) ...")
        verify_latest_equals_version(skill_id, "v2.0.0")
        verify_no_draft(skill_id)
    elif step == "after-switch-v1":
        print("验证 step=after-switch-v1 (latest==v1.0.0) ...")
        verify_latest_equals_version(skill_id, "v1.0.0")
        verify_no_draft(skill_id)
    else:
        raise SystemExit(f"未知 step: {step!r}，可选: draft, after-v1, after-v2, after-switch-v1")
    print("验证通过.")


if __name__ == "__main__":
    skill_id_arg = "verify-flow-test"
    step_arg = None
    for a in sys.argv[1:]:
        if a.startswith("--skill-id="):
            skill_id_arg = a.split("=", 1)[1].strip()
        elif a.startswith("--step="):
            step_arg = a.split("=", 1)[1].strip()
    if step_arg:
        run_verify_only(skill_id_arg, step_arg)
    else:
        run_with_api()
