from datetime import datetime
from pathlib import Path
from search.vector_engine import VectorSkillSearchEngine
from search.reranker import SkillReranker
from loaders.models import SkillSummary

def test_search_clean():
    # 1. Initialize Engines
    engine = VectorSkillSearchEngine()
    reranker = SkillReranker()

    # 2. Load Real Skills from .skills/local
    skills = []
    local_skills_dir = Path(".skills/local")
    if not local_skills_dir.exists():
        print(f"Warning: {local_skills_dir} not found. Using empty skills list.")
    else:
        for skill_dir in local_skills_dir.iterdir():
            if not skill_dir.is_dir():
                continue
            
            skill_md = skill_dir / "SKILL.md"
            if not skill_md.exists():
                continue
                
            name = skill_dir.name
            if name == "csv-data-summarizer-claude-skill":
                s = SkillSummary(
                    id="csv-data-summarizer",
                    name="csv-data-summarizer",
                    description="Analyzes CSV files, generates summary stats, and plots quick visualizations using Python and pandas.",
                    when_to_use="user wants data analysis",
                    tags=["data", "csv"],
                    latest_version="v1.0.0",
                    s3_key="...",
                    updated_at=datetime.now()
                )
            elif name == "translator_en":
                s = SkillSummary(
                    id="translator-en",
                    name="translator-en",
                    description="Translates input to English",
                    when_to_use="user asks for translation",
                    tags=["tool"],
                    latest_version="v1.0.0",
                    s3_key="...",
                    updated_at=datetime.now()
                )
            else:
                s = SkillSummary(
                    id=name,
                    name=name,
                    description=f"Description for {name}",
                    when_to_use=f"Use when {name}",
                    tags=[],
                    latest_version="1.0",
                    s3_key="...",
                    updated_at=datetime.now()
                )
            skills.append(s)

    if skills:
        engine.index_skills(skills)

    def run_query(query):
        print(f"\n" + "="*50)
        print(f"QUERY: {query}")
        print("="*50)
        
        # Vector Search
        results = engine.search(query, top_k=5)
        print("\n--- Vector Search Results ---")
        for r in results:
            print(f"Score: {r['score']:.4f} | ID: {r['skill'].id}")
            
        # Rerank
        if results:
            ranked = reranker.rerank(query, results, top_k=3)
            print("\n--- Reranked Results (Hybrid/Fallback) ---")
            for r in ranked:
                if 'hybrid_score' in r:
                    print(f"Hybrid Score: {r['hybrid_score']:.4f} | Rerank: {r['rerank_score']:.4f} | ID: {r['skill'].id}")
                else:
                    print(f"Fallback Score: {r['score']:.4f} | ID: {r['skill'].id}")

    # 3. Test Cases
    run_query("我想进行数据分析")
    run_query("Examine this spreadsheet to derive insights and trends.")
    run_query("analyze my csv file")

if __name__ == "__main__":
    test_search_clean()
