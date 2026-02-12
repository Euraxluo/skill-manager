from sentence_transformers import SentenceTransformer, CrossEncoder
import os
from pathlib import Path
import shutil

def download_and_replace():
    base_path = Path("/Users/echo/project/new/ztocc/ztocc-optchill-smartdata/backend/skill-manager/search")
    
    # 1. Vector Model (Chinese optimized, < 100MB)
    vector_model_name = "BAAI/bge-small-zh-v1.5"
    vector_target = base_path / "model"
    print(f"Downloading vector model: {vector_model_name}...")
    v_model = SentenceTransformer(vector_model_name)
    
    if vector_target.exists():
        print(f"Removing old vector model at {vector_target}")
        shutil.rmtree(vector_target)
    
    print(f"Saving to {vector_target}")
    v_model.save(str(vector_target))
    
    # 2. Reranker Model (Optional, Multilingual rerankers are usually large)
    # rerank_model_name = "cross-encoder/mmarco-MiniLM-L6-v2"
    # rerank_target = base_path / "rerank_model"
    # print(f"\nDownloading reranker model: {rerank_model_name}...")
    # r_model = CrossEncoder(rerank_model_name)
    # 
    # if rerank_target.exists():
    #     print(f"Removing old reranker model at {rerank_target}")
    #     shutil.rmtree(rerank_target)
    #     
    # print(f"Saving to {rerank_target}")
    # r_model.save(str(rerank_target))
    
    print("\n✅ Migration complete!")

if __name__ == "__main__":
    download_and_replace()
