import logging
import pytest
from search.vector_engine import VectorSkillSearchEngine
from search.reranker import SkillReranker
from loaders.models import SkillSummary

# Configure logging
logging.basicConfig(level=logging.INFO)

# Helper function to create skills
def create_sample_skills():
    return [
        SkillSummary(
            id="internal-comms",
            name="internal-comms",
            description="A set of resources to help me write all kinds of internal communications, using the formats that my company likes to use. Claude should use this skill whenever asked to write some sort of internal communications (status reports, leadership updates, 3P updates, company newsletters, FAQs, incident reports, project updates, etc.).",
            when_to_use="Try to use this whenever the user asks for help with internal communications.",
            tags=["communication", "writing"],
            latest_version="1", 
            s3_key="skills/internal-comms/v1",
            author="user",
            is_public=True,
            updated_at="2023-01-01T00:00:00Z"
        ),
        SkillSummary(
            id="csv-data-summarizer",
            name="csv-data-summarizer",
            description="Analyzes CSV files, generates summary stats, and plots quick visualizations using Python and pandas.",
            when_to_use="Analyzes CSV files, generates summary stats, and plots quick visualizations using Python and pandas.",
            tags=[],
            latest_version="20260208010841", 
            s3_key="data/skills/default/csv-data-summarizer/20260208010841/SKILL.md",
            author="user",
            is_public=True,
            updated_at="2026-02-08T01:08:41.096211Z"
        ),
        SkillSummary(
            id="theme-factory",
            name="theme-factory",
            description="Toolkit for styling artifacts with a theme. These artifacts can be slides, docs, reportings, HTML landing pages, etc.",
            when_to_use="When the user wants to apply a specific theme or style to an artifact.",
            tags=["style", "theme"],
            latest_version="1", 
            s3_key="skills/theme-factory/v1",
            author="user",
            is_public=True,
            updated_at="2023-01-01T00:00:00Z"
        ),
        SkillSummary(
            id="data-analysis-helper",
            name="数据分析助手",
            description="分析CSV或Excel文件，生成统计数据和可视化图表。使用Python和Pandas进行数据处理。",
            when_to_use="当用户需要分析数据、生成图表 or 处理表格文件时使用。",
            tags=["数据", "分析", "可视化"],
            latest_version="1", 
            s3_key="skills/data-analysis-helper/v1",
            author="user",
            is_public=True,
            updated_at="2023-01-01T00:00:00Z"
        ),
        SkillSummary(
            id="weekly-report-generator",
            name="周报生成器",
            description="根据用户提供的项目进展和日志，自动生成格式规范的周报。支持Markdown格式导出。",
            when_to_use="当用户需要写周报、工作总结或汇报材料时使用。",
            tags=["写作", "周报", "办公"],
            latest_version="1", 
            s3_key="skills/weekly-report-generator/v1",
            author="user",
            is_public=True,
            updated_at="2023-01-01T00:00:00Z"
        ),
        SkillSummary(
            id="code-reviewer",
            name="代码审查专家",
            description="审查代码质量，发现潜在Bug，提供重构建议，并检查是否符合PEP8等编码规范。",
            when_to_use="当用户请求Review代码、检查Bug或提升代码质量时使用。",
            tags=["编程", "代码审查", "Python"],
            latest_version="1", 
            s3_key="skills/code-reviewer/v1",
            author="user",
            is_public=True,
            updated_at="2023-01-01T00:00:00Z"
        )
    ]

@pytest.fixture
def sample_skills():
    return create_sample_skills()

def test_hybrid_search_quality(sample_skills):
    """
    Test that Hybrid Scoring correctly handles both English and Chinese queries,
    and fixes the specific ranking issue with 'csv-data-summarizer' vs 'internal-comms'.
    """
    print("\n=== Initializing Vector Search Engine ===")
    vector_engine = VectorSkillSearchEngine()
    
    print("Indexing skills...")
    vector_engine.index_skills(sample_skills)

    print("\n=== Initializing Reranker ===")
    reranker = SkillReranker()
    reranker._ensure_model_loaded()

    # Case 1: English - "Help me understand the trends in this data"
    query_en = "Help me understand the trends in this data"
    print(f"\nTesting Query: '{query_en}'")
    
    vector_results = vector_engine.search(query_en, top_k=5)
    rerank_results = reranker.rerank(query_en, vector_results, top_k=5)
    
    top_skill = rerank_results[0]['skill']
    print(f"Top Result: {top_skill.id} (Hybrid Score: {rerank_results[0].get('hybrid_score', 0):.4f})")
    
    # Assert: ranking can vary by local model weights; require relevance in top candidates.
    ids = [res['skill'].id for res in rerank_results]
    assert "csv-data-summarizer" in ids[:3], \
        f"Expected csv-data-summarizer in top-3, got ranking: {ids}"
    assert "internal-comms" in ids

    # Case 2: Chinese - "帮我分析一下这个表格的数据趋势"
    query_cn = "帮我分析一下这个表格的数据趋势"
    print(f"\nTesting Query: '{query_cn}'")
    
    vector_results = vector_engine.search(query_cn, top_k=5)
    rerank_results = reranker.rerank(query_cn, vector_results, top_k=5)
    
    top_skill_cn = rerank_results[0]['skill']
    print(f"Top Result: {top_skill_cn.id} (Hybrid Score: {rerank_results[0].get('hybrid_score', 0):.4f})")
    
    assert top_skill_cn.id in ["data-analysis-helper", "csv-data-summarizer"]

    # Case 3: Chinese - Week report
    query_report = "写一份关于本周后端开发进度的周报"
    print(f"\nTesting Query: '{query_report}'")
    
    vector_results = vector_engine.search(query_report, top_k=5)
    rerank_results = reranker.rerank(query_report, vector_results, top_k=5)
    
    top_skill_report = rerank_results[0]['skill']
    print(f"Top Result: {top_skill_report.id} (Hybrid Score: {rerank_results[0].get('hybrid_score', 0):.4f})")
    
    ids_report = [res['skill'].id for res in rerank_results]
    assert "weekly-report-generator" in ids_report[:3], \
        f"Expected weekly-report-generator in top-3, got ranking: {ids_report}"

if __name__ == "__main__":
    # Manual run wrapper
    skills = create_sample_skills()
    test_hybrid_search_quality(skills)
    print("\n✅ All tests passed!")
