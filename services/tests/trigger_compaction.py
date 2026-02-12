#!/usr/bin/env python3
"""
手动触发 Journal Compaction
"""
import asyncio
import sys
import os

from loaders.s3.s3_loader import SplitBrainS3Loader
from services.compactor import JournalCompactor

async def main():
    print("="*80)
    print("手动触发 Journal Compaction")
    print("="*80)
    
    # 初始化 Loader
    print("\n[1] 初始化 S3 Loader...")
    loader = SplitBrainS3Loader(
        bucket_name=os.getenv("S3_BUCKET_NAME", "example-repository"),
        prefix=os.getenv("S3_PREFIX", "main-branch/skills/"),
        endpoint_url=os.getenv("S3_ENDPOINT_URL"),
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
        region_name=os.getenv("AWS_REGION"),
    )
    await loader.initialize()
    print(f"    当前加载了 {len(loader.index)} 个 skills")
    
    # 创建 Compactor
    print("\n[2] 创建 Compactor...")
    compactor = JournalCompactor(loader)
    
    # 执行 Compaction
    print("\n[3] 执行 Compaction...")
    try:
        count = await compactor.compact()
        print(f"\n✅ Compaction 成功!")
        print(f"   - 处理了 {count} 个 journal 文件")
        print(f"   - 生成了 index_snapshot.json")
        print(f"   - 归档了旧的 journal 文件到 archive/")
    except Exception as e:
        print(f"\n❌ Compaction 失败: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    print("\n" + "="*80)
    return 0

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
