"""
测试优先级下载队列
"""
import asyncio
import os
import socket
import time
import pytest
from urllib.parse import urlparse
from loaders import S3SkillLoader

if os.getenv("RUN_S3_INTEGRATION_TESTS") != "1":
    pytest.skip(
        "Skipping S3 integration tests. Set RUN_S3_INTEGRATION_TESTS=1 to enable.",
        allow_module_level=True,
    )

# Integration tests target local MinIO/S3 and should bypass corporate proxies.
for _proxy_key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
    os.environ.pop(_proxy_key, None)
os.environ["NO_PROXY"] = "127.0.0.1,localhost"
os.environ["no_proxy"] = "127.0.0.1,localhost"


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


async def test_priority_queue():
    """测试优先级下载队列"""
    print("=== 测试优先级下载队列 ===\n")
    
    # Local MinIO Configuration
    bucket_name = os.getenv('S3_BUCKET_NAME', 'skills')
    prefix = os.getenv('S3_PREFIX', 'data/')
    endpoint_url = os.getenv('S3_ENDPOINT_URL', 'http://127.0.0.1:9000')
    aws_access_key_id = os.getenv('AWS_ACCESS_KEY_ID', 'minioadmin')
    aws_secret_access_key = os.getenv('AWS_SECRET_ACCESS_KEY', 'minioadmin')
    
    # 创建加载器
    loader = S3SkillLoader(
        bucket_name=bucket_name,
        prefix=prefix,
        cache_dir="/tmp/skill_manager_skills_priority_test",
        max_concurrent_downloads=3,
        endpoint_url=endpoint_url,
        aws_access_key_id=aws_access_key_id,
        aws_secret_access_key=aws_secret_access_key,
        region_name="us-east-1"
    )
    
    # 清空缓存
    loader.clear_cache()
    
    # 初始化
    print("📋 步骤 1: 初始化...")
    await loader.initialize()
    skill_ids = loader.list_skill_ids()
    print(f"✅ 发现 {len(skill_ids)} 个 skills\n")
    
    if not skill_ids:
        pytest.fail("没有找到 skills, 无法继续下载测试")
    
    # 启动后台下载
    print("📋 步骤 2: 启动后台下载...")
    await loader.start_background_download()
    print("✅ 后台下载已启动\n")
    
    # 等待一小段时间,让后台开始下载
    await asyncio.sleep(0.5)
    
    # 查看进度
    progress = loader.get_download_progress()
    print(f"📊 当前进度: {progress}")
    print()
    
    # 紧急请求一个 skill (插队)
    if len(skill_ids) >= 3:
        urgent_id = skill_ids[2]  # 选择一个还没下载的
        print(f"📋 步骤 3: 紧急请求 skill '{urgent_id}' (插队)...")
        start = time.time()
        skill = await loader.get_skill_urgent(urgent_id)
        urgent_time = time.time() - start
        
        assert skill is not None, f"紧急请求 '{urgent_id}' 返回 None"
        print(f"✅ 紧急请求完成,耗时 {urgent_time*1000:.0f}ms")
        print(f"   名称: {skill.name}\n")
    
    # 再次查看进度
    progress = loader.get_download_progress()
    print(f"📊 当前进度: {progress}")
    print()
    
    # 等待一段时间,观察后台下载
    print("📋 步骤 4: 等待后台下载...")
    for i in range(5):
        await asyncio.sleep(1)
        progress = loader.get_download_progress()
        percent = progress['progress'] * 100
        print(f"   进度: {percent:.0f}% ({progress['completed']}/{progress['total']})")
    
    print()
    
    # 停止后台下载
    print("📋 步骤 5: 停止后台下载...")
    await loader.stop_background_download()
    
    # 最终进度
    progress = loader.get_download_progress()
    print(f"✅ 最终进度: {progress}")
    print()
    
    # 性能指标
    metrics = loader.get_metrics()
    print(f"📊 性能指标: {metrics}")
    print()
    
    print("✅ 测试完成!")


async def test_urgent_vs_background():
    """对比紧急请求和后台下载的速度"""
    print("\n=== 对比紧急请求 vs 后台下载 ===\n")
    
    # Local MinIO Configuration
    bucket_name = os.getenv('S3_BUCKET_NAME', 'skills')
    prefix = os.getenv('S3_PREFIX', 'data/')
    endpoint_url = os.getenv('S3_ENDPOINT_URL', 'http://127.0.0.1:9000')
    aws_access_key_id = os.getenv('AWS_ACCESS_KEY_ID', 'minioadmin')
    aws_secret_access_key = os.getenv('AWS_SECRET_ACCESS_KEY', 'minioadmin')
    
    loader = S3SkillLoader(
        bucket_name=bucket_name,
        prefix=prefix,
        cache_dir="/tmp/skill_manager_skills_urgent_test",
        endpoint_url=endpoint_url,
        aws_access_key_id=aws_access_key_id,
        aws_secret_access_key=aws_secret_access_key,
        region_name="us-east-1"
    )
    
    loader.clear_cache()
    await loader.initialize()
    
    skill_ids = loader.list_skill_ids()
    if len(skill_ids) < 2:
        pytest.fail("需要至少 2 个 skills 才能进行对比测试")
    
    # 测试 1: 不启动后台下载,直接请求
    test_id_1 = skill_ids[0]
    print(f"测试 1: 直接请求 '{test_id_1}'...")
    start = time.time()
    s1 = await loader.load_skill(test_id_1)
    assert s1 is not None, f"直接请求 '{test_id_1}' 返回 None"
    direct_time = time.time() - start
    print(f"直接请求: {direct_time*1000:.0f}ms\n")
    
    # 清空缓存
    loader.clear_cache()
    
    # 测试 2: 启动后台下载,然后紧急请求
    test_id_2 = skill_ids[1]
    print(f"测试 2: 启动后台下载,然后紧急请求 '{test_id_2}'...")
    await loader.start_background_download()
    await asyncio.sleep(0.1)  # 让后台开始
    
    start = time.time()
    s2 = await loader.get_skill_urgent(test_id_2)
    assert s2 is not None, f"紧急请求 '{test_id_2}' 返回 None"
    urgent_time = time.time() - start
    print(f"紧急请求: {urgent_time*1000:.0f}ms\n")
    
    # 等待后台完成
    print("等待后台下载完成...")
    while True:
        progress = loader.get_download_progress()
        if progress['completed'] == progress['total']:
            break
        await asyncio.sleep(0.5)
    
    print(f"✅ 后台下载完成: {progress['completed']} 个 skills")
    
    await loader.stop_background_download()


if __name__ == "__main__":
    print("优先级下载队列测试\n")
    print("环境变量配置:")
    print(f"  S3_BUCKET_NAME: {os.getenv('S3_BUCKET_NAME', '未设置')}")
    print(f"  S3_PREFIX: {os.getenv('S3_PREFIX', '未设置')}")
    print(f"  S3_ENDPOINT_URL: {os.getenv('S3_ENDPOINT_URL', '未设置')}")
    print()
    
    asyncio.run(test_priority_queue())
    asyncio.run(test_urgent_vs_background())
