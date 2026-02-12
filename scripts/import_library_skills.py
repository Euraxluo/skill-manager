#!/usr/bin/env python3
"""
导入Library中的技能到后端
通过API接口批量导入，测试API功能
"""

import asyncio
import httpx
from pathlib import Path
import sys

API_BASE_URL = "http://127.0.0.1:8000"
# Script is now in scripts/, so library is in ../library
LIBRARY_PATH = Path(__file__).parent.parent / "library"


async def import_skills():
    """遍历library目录，通过API导入所有技能"""
    
    print("="*60)
    print("开始导入 Library 技能")
    print("="*60)
    
    if not LIBRARY_PATH.exists():
        print(f"❌ Library目录不存在: {LIBRARY_PATH}")
        return
    
    # 查找所有SKILL.md文件
    skill_files = list(LIBRARY_PATH.rglob("SKILL.md"))
    print(f"\n📚 找到 {len(skill_files)} 个技能文件\n")
    
    success_count = 0
    failed_count = 0
    
    async with httpx.AsyncClient(timeout=30.0, follow_redirects=True, trust_env=False) as client:
        for skill_file in skill_files:
            skill_id = skill_file.parent.name
            print(f"处理: {skill_id}")
            
            try:
                # 读取SKILL.md内容
                content = skill_file.read_text(encoding='utf-8')
                
                # 提取frontmatter中的基本信息
                lines = content.split('\n')
                name = skill_id
                namespace = "default"
                
                # 简单解析YAML frontmatter
                if lines[0].strip() == '---':
                    for line in lines[1:20]:  # 只看前20行
                        if line.strip() == '---':
                            break
                        if line.startswith('name:'):
                            name = line.split(':', 1)[1].strip().strip('"\'')
                
                # Scan for other files
                extra_files = []
                skill_dir = skill_file.parent
                for path in skill_dir.rglob("*"):
                    if path.is_file() and path.name != "SKILL.md" and not path.name.startswith("."):
                        try:
                            rel_path = path.relative_to(skill_dir).as_posix()
                            # Simply read as text
                            f_content = path.read_text(encoding='utf-8')
                            extra_files.append({"path": rel_path, "content": f_content})
                        except Exception:
                            print(f"    Warning: skipping non-text file {path.name}")
                            
                if extra_files:
                    print(f"  📎 包含 {len(extra_files)} 个附件文件")

                # 1. 先保存草稿
                draft_payload = {
                    "id": skill_id,
                    "namespace": namespace,
                    "content": content,
                    "files": extra_files
                }
                
                response = await client.post(
                    f"{API_BASE_URL}/v1/skills/",  # 添加尾斜杠
                    json=draft_payload
                )
                
                if response.status_code != 200:
                    print(f"  ❌ 保存草稿失败: {response.status_code}")
                    print(f"     URL: {response.url}")
                    print(f"     Error: {response.text[:200]}")
                    failed_count += 1
                    continue
                
                print(f"  ✅ 草稿已保存")
                
                # 2. 发布技能
                publish_payload = {
                    "id": skill_id,
                    "namespace": namespace,
                    "version": "v1.0.0",
                    "message": f"Initial import from library: {name}",
                    "author": "system"
                    # Removed code/files to force publish from draft (which copies files)
                }
                
                response = await client.post(
                    f"{API_BASE_URL}/v1/skills/publish/",  # 添加尾斜杠
                    json=publish_payload
                )
                
                if response.status_code != 200:
                    print(f"  ⚠️  发布失败: {response.status_code}")
                    print(f"     {response.text}")
                    # 草稿已保存，不算完全失败
                else:
                    print(f"  ✅ 已发布版本 v1.0.0")
                
                success_count += 1
                print()
                
            except Exception as e:
                print(f"  ❌ 处理失败: {e}")
                failed_count += 1
                print()
    
    print("="*60)
    print(f"导入完成！")
    print(f"  成功: {success_count}")
    print(f"  失败: {failed_count}")
    print(f"  总计: {len(skill_files)}")
    print("="*60)
    
    # 验证：获取技能列表
    print("\n验证：获取技能列表...\n")
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(f"{API_BASE_URL}/v1/skills?limit=100")
            if response.status_code == 200:
                data = response.json()
                print(f"✅ API返回 {data['total']} 个技能")
                for skill in data['items'][:5]:
                    print(f"  - {skill['id']} ({skill.get('name', 'N/A')})")
                if len(data['items']) > 5:
                    print(f"  ... 还有 {len(data['items']) - 5} 个")
            else:
                print(f"❌ 获取列表失败: {response.status_code}")
        except Exception as e:
            print(f"❌ 验证失败: {e}")


if __name__ == "__main__":
    print("\n⏳ 等待后端服务启动...")
    print("   请确保后端已运行: uv run python main.py\n")
    
    asyncio.run(import_skills())
