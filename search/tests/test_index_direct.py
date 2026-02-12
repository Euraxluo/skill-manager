"""
直接测试 index_skills 方法，看看是否会卡住
"""
from search.vector_engine import VectorSkillSearchEngine
from loaders.models import SkillSummary

def test_index_skills_direct():
    print("[TEST] Starting test...")

    # 创建一个简单的测试技能
    test_skill = SkillSummary(
        id="test-skill",
        name="Test Skill",
        description="A test skill for debugging",
        namespace="test",
        version="v1.0.0",
        updated_at="2026-02-08T00:00:00Z",
        when_to_use="test",
        latest_version="v1.0.0",
        s3_key="test/test-skill/v1.0.0/SKILL.md"
    )

    print("[TEST] Creating VectorSkillSearchEngine...")
    engine = VectorSkillSearchEngine()

    print("[TEST] Calling index_skills with 1 skill...")
    engine.index_skills([test_skill])

    print("[TEST] index_skills completed successfully!")

if __name__ == "__main__":
    test_index_skills_direct()
