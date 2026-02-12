#!/usr/bin/env python3
"""
简化版导入脚本 - 使用subprocess + curl
"""

import subprocess
import json
from pathlib import Path

API_BASE_URL = "http://localhost:8000"
LIBRARY_PATH = Path(__file__).parent / "library"


def import_skills():
    print("="*60)
    print("开始导入 Library 技能")
    print("="*60)
    
    skill_files = list(LIBRARY_PATH.rglob("SKILL.md"))
    print(f"\n📚 找到 {len(skill_files)} 个技能文件\n")
    
    success_count = 0
    failed_count = 0
    
    for skill_file in skill_files:
        folder_name = skill_file.parent.name
        print(f"处理: {folder_name}")
        
        try:
            # 读取技能内容
            content = skill_file.read_text(encoding='utf-8')
            
            # 从YAML frontmatter解析skill_id和namespace
            skill_id = folder_name  # 默认使用文件夹名
            namespace = "default"   # 默认namespace
            
            # 简单解析YAML frontmatter
            if content.startswith('---'):
                lines = content.split('\n')
                for i, line in enumerate(lines[1:50], 1):
                    if line.strip() == '---':
                        break
                    if line.startswith('name:'):
                        # 使用name作为skill_id（去掉空格和特殊字符）
                        name_value = line.split(':', 1)[1].strip().strip('"\'')
                        # 将name转换为合法的id（替换空格为连字符，小写）
                        skill_id = name_value.lower().replace(' ', '-').replace('_', '-')
                    elif line.startswith('id:'):
                        # 如果有明确的id字段，优先使用
                        skill_id = line.split(':', 1)[1].strip().strip('"\'')
                    elif line.startswith('namespace:'):
                        namespace = line.split(':', 1)[1].strip().strip('"\'')
            
            print(f"  → ID: {skill_id}, Namespace: {namespace}")
            
            # 构造请求payload
            payload = {
                "id": skill_id,
                "namespace": namespace,
                "content": content
            }
            
            #使用curl发送请求
            result = subprocess.run(
                [
                    'curl', '-s', '-X', 'POST',
                    f'{API_BASE_URL}/v1/skills/',
                    '-H', 'Content-Type: application/json',
                    '-d', json.dumps(payload)
                ],
                capture_output=True,
                text=True,
                timeout=30
            )
            
            if result.returncode == 0:
                response = json.loads(result.stdout)
                if 'skill_id' in response:
                    print(f"  ✅ 草稿已保存: {response.get('draft_path', '')}")
                    success_count += 1
                else:
                    print(f"  ❌ 保存失败: {result.stdout[:100]}")
                    failed_count += 1
            else:
                print(f"  ❌ curl失败: {result.stderr[:100]}")
                failed_count += 1
                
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
    
    # 验证
    print("\n验证：获取技能列表...\n")
    result = subprocess.run(
        ['curl', '-s', f'{API_BASE_URL}/v1/skills?limit=100'],
        capture_output=True,
        text=True
    )
    if result.returncode == 0:
        try:
            data = json.loads(result.stdout)
            print(f"✅ API返回 {data.get('total', 0)} 个技能")
            for skill in data.get('items', [])[:5]:
                print(f"  - {skill.get('id', 'N/A')} ({skill.get('name', 'N/A')})")
        except:
            print(f"❌ 解析响应失败")


if __name__ == "__main__":
    import_skills()
