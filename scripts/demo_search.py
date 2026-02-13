
import logging
from search.vector_engine import VectorSkillSearchEngine
from loaders.models import SkillDefinition

# Setup logging
logging.basicConfig(level=logging.INFO)

# 1. 定义一些模拟技能 (模拟从S3加载的数据)
skills = []

# Skill 1: CSV Summarizer (此技能没有显式的关键词匹配查询)
skills.append(SkillDefinition(
    id="csv-data-summarizer",
    namespace="default",
    name="CSV Data Summarizer",
    instruction="Analyzes CSV files and provides comprehensive summaries.",
    description="Analyzes CSV files, generates summary stats, and plots quick visualizations using Python and pandas.",
    when_to_use="Analyzes CSV files, generates summary stats, and plots quick visualizations using Python and pandas."
))

# Skill 2: Document Co-authoring
skills.append(SkillDefinition(
    id="doc-coauthoring",
    namespace="default",
    name="Document Co-authoring",
    instruction="Helps users write and edit documents.",
    description="Collaboratively edit documents with the user.",
    when_to_use="When user wants to write a document."
))

# Skill 3: Image Generator
skills.append(SkillDefinition(
    id="image-gen",
    namespace="default",
    name="Image Generator",
    instruction="Generates images from text descriptions.",
    description="Create images based on prompts.",
    when_to_use="When user wants to create art."
))

print(f"\n{'='*50}")
print(f"初始化搜索引擎 (Loading Model...)")
print(f"{'='*50}\n")

# 2. 初始化引擎 (会自动加载本地模型)
engine = VectorSkillSearchEngine()
engine.index_skills(skills)

# 3. 执行语义查询
# 注意：Query中没有 "csv", "summarizer" 等关键词，而是语义 "trends", "data"
query = "Help me understand the trends in this data"

print(f"Query: '{query}'")
print(f"Running vector search...\n")

results = engine.search(query, top_k=3)

print(f"{'='*50}")
print(f"搜索结果 (Top {len(results)})")
print(f"{'='*50}\n")

for i, res in enumerate(results):
    skill = res['skill']
    score = res['score']
    print(f"{i+1}. [Score: {score:.4f}] {skill.id}")
    print(f"   Description: {skill.description}")
    print("-" * 30)
