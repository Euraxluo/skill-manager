"""
FilesystemSkillLoader 完整测试

测试覆盖:
1. 递归扫描
2. 非递归扫描
3. 多目录加载
4. 自定义文件模式
5. 不过滤目录名（包括 __pycache__）
6. 错误处理
"""
import pytest
import tempfile
from pathlib import Path
from loaders import FilesystemSkillLoader
from services.manager import SkillRegistry


class TestFilesystemSkillLoader:
    """FilesystemSkillLoader 完整测试"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """每个测试前清空注册表"""
        SkillRegistry.clear()
        yield
        SkillRegistry.clear()
    
    @pytest.mark.asyncio
    async def test_recursive_scan(self):
        """测试递归扫描多层目录"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            
            # 创建多层目录结构
            (base / "level1" / "level2").mkdir(parents=True)
            (base / "level1" / "another").mkdir(parents=True)
            
            # 在不同层级创建 SKILL.md
            (base / "level1" / "SKILL.md").write_text("""---
id: skill1
name: Skill 1
description: Level 1 skill
when_to_use: test
---
Skill 1 instruction
""")
            
            (base / "level1" / "level2" / "SKILL.md").write_text("""---
id: skill2
name: Skill 2
description: Level 2 skill
when_to_use: test
---
Skill 2 instruction
""")
            
            (base / "level1" / "another" / "SKILL.md").write_text("""---
id: skill3
name: Skill 3
description: Another skill
when_to_use: test
---
Skill 3 instruction
""")
            
            # 递归加载
            loader = FilesystemSkillLoader()
            skills = await loader.load_from_directory(str(base), recursive=True)
            
            # 验证
            assert len(skills) == 3
            skill_ids = {s.id for s in skills}
            assert skill_ids == {"level1", "level2", "another"}
    
    @pytest.mark.asyncio
    async def test_non_recursive_scan(self):
        """测试非递归扫描,只扫描当前目录"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            
            # 创建目录结构
            (base / "subdir").mkdir()
            
            # 根目录的 SKILL.md
            (base / "SKILL.md").write_text("""---
id: root_skill
name: Root Skill
description: Root skill
when_to_use: test
---
Root instruction
""")
            
            # 子目录的 SKILL.md (不应该被加载)
            (base / "subdir" / "SKILL.md").write_text("""---
id: sub_skill
name: Sub Skill
description: Sub skill
when_to_use: test
---
Sub instruction
""")
            
            # 非递归加载
            loader = FilesystemSkillLoader()
            skills = await loader.load_from_directory(str(base), recursive=False)
            
            # 验证只加载了根目录的 skill
            assert len(skills) == 1
            assert skills[0].id == base.name
    
    @pytest.mark.asyncio
    async def test_multiple_directories(self):
        """测试从多个目录加载"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            
            # 创建两个目录
            dir1 = base / "dir1"
            dir2 = base / "dir2"
            dir1.mkdir()
            dir2.mkdir()
            
            # 每个目录创建一个 skill
            (dir1 / "SKILL.md").write_text("""---
id: skill_from_dir1
name: Skill from Dir1
description: Skill 1
when_to_use: test
---
Dir1 instruction
""")
            
            (dir2 / "SKILL.md").write_text("""---
id: skill_from_dir2
name: Skill from Dir2
description: Skill 2
when_to_use: test
---
Dir2 instruction
""")
            
            # 从多个目录加载
            loader = FilesystemSkillLoader()
            skills = await loader.load_from_multiple_directories(
                [str(dir1), str(dir2)],
                recursive=False
            )
            
            # 验证
            assert len(skills) == 2
            skill_ids = {s.id for s in skills}
            assert skill_ids == {"dir1", "dir2"}
    
    @pytest.mark.asyncio
    async def test_custom_patterns(self):
        """测试自定义文件模式"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            
            # 创建不同类型的文件
            (base / "SKILL.md").write_text("""---
id: md_skill
name: MD Skill
description: Markdown skill
when_to_use: test
---
MD instruction
""")
            
            (base / "custom_skill.py").write_text("""
from dsl import skill

@skill(name="Custom Skill", when_to_use="test")
class CustomSkill:
    '''Custom skill'''
    pass
""")
            
            # 只加载 .md 文件
            loader = FilesystemSkillLoader()
            skills = await loader.load_from_directory(
                str(base),
                recursive=False,
                patterns=["**/SKILL.md"]  # 使用 SKILL.md 而不是 *.md
            )
            
            # 验证只加载了 markdown skill
            assert len(skills) == 1
            assert skills[0].id == base.name
    
    @pytest.mark.asyncio
    async def test_include_pycache_skill_when_present(self):
        """测试不过滤 __pycache__ 目录中的 SKILL.md"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            
            # 创建 __pycache__ 目录
            pycache = base / "__pycache__"
            pycache.mkdir()
            
            # 在 __pycache__ 中创建文件（应该被加载）
            (pycache / "SKILL.md").write_text("""---
id: cache_skill
name: Cache Skill
description: Should be included
when_to_use: test
---
Cache instruction
""")
            
            # 在正常目录创建文件
            (base / "SKILL.md").write_text("""---
id: normal_skill
name: Normal Skill
description: Normal skill
when_to_use: test
---
Normal instruction
""")
            
            # 加载
            loader = FilesystemSkillLoader()
            skills = await loader.load_from_directory(str(base), recursive=True)
            
            # 验证两个 skill 都被加载（ID 由目录名决定）
            assert len(skills) == 2
            skill_ids = {s.id for s in skills}
            assert skill_ids == {base.name, "__pycache__"}
    
    @pytest.mark.asyncio
    async def test_nonexistent_directory(self):
        """测试不存在的目录"""
        loader = FilesystemSkillLoader()
        skills = await loader.load_from_directory("/nonexistent/path")
        
        # 应该返回空列表,不抛出异常
        assert skills == []
    
    @pytest.mark.asyncio
    async def test_invalid_yaml(self):
        """测试无效的 YAML frontmatter"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            
            # 创建无效的 SKILL.md
            (base / "SKILL.md").write_text("""---
invalid: yaml: syntax: error
---
Instruction
""")
            
            # 加载
            loader = FilesystemSkillLoader()
            skills = await loader.load_from_directory(str(base))
            
            # 应该跳过无效文件,返回空列表
            assert skills == []

    @pytest.mark.asyncio
    async def test_non_skill_files_are_metadata_only(self):
        """测试除 SKILL.md 外其余文件仅保留元数据，不做内容读取或类型细分"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)

            (base / "SKILL.md").write_text("""---
id: test_skill
name: Test Skill
description: Test
when_to_use: test
---
Instruction
""")
            (base / "manual.pdf").write_bytes(b"%PDF-1.4")
            (base / "notes.txt").write_text("hello", encoding="utf-8")

            loader = FilesystemSkillLoader()
            skills = await loader.load_from_directory(str(base), recursive=False)

            assert len(skills) == 1
            skill = skills[0]
            assert "manual.pdf" in skill.assets
            assert "notes.txt" in skill.assets
            assert getattr(skill.assets["manual.pdf"], "type", None) is None
            assert getattr(skill.assets["notes.txt"], "type", None) is None

            pdf_file = next(f for f in skill.files if f.path == "manual.pdf")
            txt_file = next(f for f in skill.files if f.path == "notes.txt")
            assert pdf_file.content is None
            assert txt_file.content is None
            assert getattr(pdf_file, "type", None) is None
            assert getattr(txt_file, "type", None) is None
    
    @pytest.mark.asyncio
    async def test_robust_loading_minimal_fields(self):
        """测试加载最简 skill (Adapter 具有容错性)"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            
            # 创建缺少 unnecessary 字段的 SKILL.md
            (base / "SKILL.md").write_text("""---
name: Minimal Skill
---
Instruction
""")
            
            # 加载
            loader = FilesystemSkillLoader()
            skills = await loader.load_from_directory(str(base))
            
            # 应该成功加载 (ID fallback to name/dir)
            assert len(skills) == 1
            assert skills[0].name == "Minimal Skill"
    
    @pytest.mark.asyncio
    async def test_auto_register_to_registry(self):
        """当前 loader 不做自动注册，注册由调用方控制"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            
            (base / "SKILL.md").write_text("""---
id: auto_register_skill
name: Auto Register
description: Test auto registration
when_to_use: test
---
Instruction
""")
            
            # 加载前注册表应该是空的
            assert len(SkillRegistry.list_skills()) == 0
            
            # 加载
            loader = FilesystemSkillLoader()
            await loader.load_from_directory(str(base))
            
            # 加载后注册表仍为空（调用方负责注册）
            assert len(SkillRegistry.list_skills()) == 0
            assert SkillRegistry.get("auto_register_skill") is None

    @pytest.mark.asyncio
    async def test_sync_to_local_mirror_removes_stale_files(self):
        """镜像同步：源目录删除后，目标目录应删除陈旧文件/目录。"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            source = base / "source"
            target = base / "target"
            skill_dir = source / "skill-a"
            skill_dir.mkdir(parents=True, exist_ok=True)
            (skill_dir / "SKILL.md").write_text(
                """---
name: Skill A
---
A
""",
                encoding="utf-8",
            )
            (skill_dir / "notes.txt").write_text("hello", encoding="utf-8")

            loader = FilesystemSkillLoader(source_dir=str(source), use_symlink=False)
            await loader.sync_to_local(target)

            assert (target / "skill-a" / "SKILL.md").exists()
            assert (target / "skill-a" / "notes.txt").exists()

            # 删除源目录中的 skill，再次同步应删除目标侧对应目录
            import shutil

            shutil.rmtree(skill_dir)
            await loader.sync_to_local(target)

            assert not (target / "skill-a").exists()

    @pytest.mark.asyncio
    async def test_initialize_rebuilds_cache_and_removes_deleted_skills(self):
        """initialize 重跑后应重建缓存，不保留已删除的旧 skill。"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            skill_dir = base / "skill-a"
            skill_dir.mkdir(parents=True, exist_ok=True)
            (skill_dir / "SKILL.md").write_text(
                """---
name: Skill A
description: A
when_to_use: test
---
body
""",
                encoding="utf-8",
            )

            loader = FilesystemSkillLoader(source_dir=str(base))
            await loader.initialize()
            assert [s.id for s in loader.list_skills()] == ["skill-a"]

            import shutil
            shutil.rmtree(skill_dir)
            await loader.initialize()
            assert loader.list_skills() == []

    @pytest.mark.asyncio
    async def test_initialize_fails_on_duplicate_skill_ids(self):
        """initialize 遇到重复 skill id 应 fail fast，而非静默覆盖。"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            first = base / "a" / "same"
            second = base / "b" / "same"
            first.mkdir(parents=True, exist_ok=True)
            second.mkdir(parents=True, exist_ok=True)
            (first / "SKILL.md").write_text(
                """---
name: First Same
description: First
when_to_use: test
---
first
""",
                encoding="utf-8",
            )
            (second / "SKILL.md").write_text(
                """---
name: Second Same
description: Second
when_to_use: test
---
second
""",
                encoding="utf-8",
            )

            loader = FilesystemSkillLoader(source_dir=str(base))
            with pytest.raises(ValueError, match="Duplicate skill IDs detected"):
                await loader.initialize()

    @pytest.mark.asyncio
    async def test_load_from_multiple_directories_fails_on_duplicate_skill_ids(self):
        """多目录聚合时若 skill id 冲突，也应 fail fast。"""
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            dir1 = base / "dir1"
            dir2 = base / "dir2"
            (dir1 / "same").mkdir(parents=True, exist_ok=True)
            (dir2 / "same").mkdir(parents=True, exist_ok=True)
            (dir1 / "same" / "SKILL.md").write_text(
                """---
name: Dir1 Same
description: first source
when_to_use: test
---
one
""",
                encoding="utf-8",
            )
            (dir2 / "same" / "SKILL.md").write_text(
                """---
name: Dir2 Same
description: second source
when_to_use: test
---
two
""",
                encoding="utf-8",
            )

            loader = FilesystemSkillLoader()
            with pytest.raises(ValueError, match="Duplicate skill IDs detected"):
                await loader.load_from_multiple_directories([str(dir1), str(dir2)])
    



if __name__ == "__main__":
    pytest.main([__file__, "-v"])
