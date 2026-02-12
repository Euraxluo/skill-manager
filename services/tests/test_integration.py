#!/usr/bin/env python3
"""
测试脚本：验证前后端对接是否正常
"""

import asyncio
import os
import socket
from urllib.parse import urlparse

import pytest

if os.getenv("RUN_S3_INTEGRATION_TESTS", "0") != "1":
    pytest.skip(
        "Skipping S3 integration tests. Set RUN_S3_INTEGRATION_TESTS=1 to enable.",
        allow_module_level=True,
    )

# Integration tests target local MinIO/S3 and should bypass corporate proxies.
for _proxy_key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
    os.environ.pop(_proxy_key, None)
os.environ["NO_PROXY"] = "127.0.0.1,localhost"
os.environ["no_proxy"] = "127.0.0.1,localhost"

from loaders.s3.s3_loader import SplitBrainS3Loader
from services.publisher import S3SkillPublisher
from loaders.models import DraftRequest, PublishRequest


def _is_endpoint_reachable(endpoint_url: str) -> bool:
    parsed = urlparse(endpoint_url)
    host = parsed.hostname
    if not host:
        return False
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        with socket.create_connection((host, port), timeout=1.0):
            return True
    except OSError:
        return False


_s3_endpoint = os.getenv("S3_ENDPOINT_URL", "http://127.0.0.1:9000")
if not _is_endpoint_reachable(_s3_endpoint):
    pytest.skip(
        f"Skipping S3 integration tests: endpoint not reachable at {_s3_endpoint}.",
        allow_module_level=True,
    )


async def test_integration():
    """测试S3加载器和发布器"""
    
    print("="*60)
    print("前后端对接集成测试")
    print("="*60)
    
    # 1. 初始化S3加载器
    print("\n[1] 初始化 S3 加载器...")
    loader = SplitBrainS3Loader(
        bucket_name="skills",
        prefix="data/",
        endpoint_url=_s3_endpoint,
        aws_access_key_id="minioadmin",
        aws_secret_access_key="minioadmin",
        region_name="us-east-1"
    )
    
    count = await loader.initialize()
    print(f"✅ 加载器初始化成功，当前技能数：{count}")
    
    # 2. 先保存 draft，再发布（当前发布语义要求 draft -> publish）
    print("\n[2] 保存测试技能 draft...")
    publisher = S3SkillPublisher(loader)
    
    test_skill_content = """---
name: test-skill
version: 1.0.0
description: "这是一个测试技能"
when_to_use: "当用户需要测试前后端对接时使用"
allowed_tools: ["read_file", "write_file"]
tags: ["test", "demo"]
author: test-user
---

# 测试技能

这是一个用于验证前后端对接的测试技能。

## 功能

- 测试S3存储
- 测试API接口
- 验证数据格式
"""
    
    draft_request = DraftRequest(
        id="test-integration-skill",
        namespace="default",
        content=test_skill_content,
        files=[],
    )
    draft_result = await publisher.save_draft(draft_request)
    assert draft_result.skill_id == "test-integration-skill"
    print("✅ Draft 保存成功")

    print("\n[3] 发布测试技能...")
    request = PublishRequest(
        id="test-integration-skill",
        namespace="default",
        version="v1.0.0",
        message="Initial test release",
        author="test-user",
        code=test_skill_content,
        tags=["test", "demo"],
        when_to_use="当用户需要测试前后端对接时使用"
    )
    
    result = await publisher.publish_skill(request)
    assert result.success, f"技能发布失败: {result.message}"
    print(f"✅ 技能发布成功: {result.skill_id} @ {result.version}")
    # Refresh loader index so newly published journal entry is visible.
    await loader.initialize()

    # 4. 验证可以加载
    print("\n[4] 验证技能加载...")
    skill = await loader.load_skill("test-integration-skill")
    assert skill is not None, "技能加载失败：返回None"
    
    print(f"✅ 技能加载成功: {skill.name} v{skill.version}")
    print(f"   描述: {skill.description}")
    print(f"   工具: {skill.allowed_tools}")

    
    # 5. 列出所有技能
    print("\n[5] 列出所有技能...")
    all_skills = loader.list_skills()
    print(f"✅ 找到 {len(all_skills)} 个技能:")
    for s in all_skills[:5]:  # 只显示前5个
        print(f"   - {s.id} ({s.name}) v{s.latest_version}")
    
    # 6. 获取版本历史
    print("\n[6] 获取版本历史...")
    history = await loader.get_version_history("test-integration-skill")
    print(f"✅ 找到 {len(history)} 个版本:")
    for h in history:
        print(f"   - {h.version} @ {h.published_at} by {h.author}")
    
    print("\n" + "="*60)
    print("✅ 集成测试完成!")
    print("="*60)


if __name__ == "__main__":
    asyncio.run(test_integration())
