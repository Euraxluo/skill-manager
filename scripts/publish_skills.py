#!/usr/bin/env python3
"""
发布所有草稿技能
"""

import subprocess
import json
from pathlib import Path

API_BASE_URL = "http://localhost:8000"
LIBRARY_PATH = Path(__file__).parent / "library"


def publish_skills():
    print("="*60)
    print("开始发布技能")
    print("="*60)
    
    # 获取所有技能文件夹
    skill_dirs = [d for d in LIBRARY_PATH.iterdir() if d.is_dir() and (d / "SKILL.md").exists()]
    print(f"\n📚 找到 {len(skill_dirs)} 个技能\n")
    
    success_count = 0
    failed_count = 0
    
    for skill_dir in skill_dirs:
        folder_name = skill_dir.name
        skill_file = skill_dir / "SKILL.md"
        
        print(f"发布: {folder_name}")
        
        try:
            # 读取SKILL.md解析ID
            content = skill_file.read_text(encoding='utf-8')
            
            skill_id = folder_name
            namespace = "default"
            description = ""
            
            # 解析frontmatter
            if content.startswith('---'):
                lines = content.split('\n')
                for line in lines[1:50]:
                    if line.strip() == '---':
                        break
                    if line.startswith('name:'):
                        name_value = line.split(':', 1)[1].strip().strip('"\'')
                        skill_id = name_value.lower().replace(' ', '-').replace('_', '-')
                    elif line.startswith('id:'):
                        skill_id = line.split(':', 1)[1].strip().strip('"\'')
                    elif line.startswith('namespace:'):
                        namespace = line.split(':', 1)[1].strip().strip('"\'')
                    elif line.startswith('description:'):
                        description = line.split(':', 1)[1].strip().strip('"\'')
            
            print(f"  → ID: {skill_id}, Namespace: {namespace}")
            
            # 发布
            payload = {
                "id": skill_id,
                "namespace": namespace,
                "version": "v1.0.0",
                "message": f"Initial import from library: {folder_name}",
                "author": "system",
                "description": description
            }
            
            result = subprocess.run(
                [
                    'curl', '-s', '-X', 'POST',
                    f'{API_BASE_URL}/v1/skills/publish',  # 去掉尾斜杠
                    '-H', 'Content-Type: application/json',
                    '-d', json.dumps(payload)
                ],
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode == 0:
                try:
                    response = json.loads(result.stdout)
                    if 'skill_id' in response or 'version' in response:
                        print(f"  ✅ 已发布版本 v1.0.0")
                        success_count += 1
                    else:
                        print(f"  ❌ 发布失败: {result.stdout[:200]}")
                        failed_count += 1
                except:
                    print(f"  ❌ 响应解析失败: {result.stdout[:200]}")
                    failed_count += 1
            else:
                print(f"  ❌ curl失败: {result.stderr[:100]}")
                failed_count += 1
                
        except Exception as e:
            print(f"  ❌ 处理失败: {e}")
            failed_count += 1
        
        print()
    
    print("="*60)
    print(f"发布完成！")
    print(f"  成功: {success_count}")
    print(f"  失败: {failed_count}")
    print(f"  总计: {len(skill_dirs)}")
    print("="*60)
    
    # 验证
    print("\n验证：获取技能列表...\n")
    result = subprocess.run(
        ['curl', '-s', f'{API_BASE_URL}/v1/skills/?limit=5'],
        capture_output=True,
        text=True
    )
    if result.returncode == 0:
        try:
            data = json.loads(result.stdout)
            print(f"✅ API返回 {data.get('total', 0)} 个技能")
            for skill in data.get('items', [])[:5]:
                print(f"  - {skill.get('id', 'N/A')} ({skill.get('name', 'N/A')})")
        except Exception as e:
            print(f"❌ 解析响应失败: {e}")
            print(f"   原始响应: {result.stdout[:300]}")


if __name__ == "__main__":
    publish_skills()
