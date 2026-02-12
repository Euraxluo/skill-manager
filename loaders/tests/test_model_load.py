
import os
import sys
import pytest
import logging
from pathlib import Path

logging.basicConfig(level=logging.INFO)

def test_model_loading():
    """Test loading sentence transformer model if available"""
    # Skip if sentence_transformers is not installed
    sentence_transformers = pytest.importorskip("sentence_transformers")
    SentenceTransformer = sentence_transformers.SentenceTransformer

    # Path relative to where we run this script
    # Assuming running from project root or similar, adjust as needed or use a known location
    # For now, let's look for it relative to backend/src/opencode/skill/search/model if possible
    # Or just skip if model not found
    
    # Try multiple possible locations
    possible_paths = [
        "search/model",
        "backend/src/opencode/skill/search/model",
        "../search/model"
    ]
    
    model_path = None
    for p in possible_paths:
        if os.path.exists(p):
            model_path = os.path.abspath(p)
            break
            
    if not model_path:
        pytest.skip("Model directory not found")
        
    print(f"Attempting to load model from: {model_path}")

    model = SentenceTransformer(model_path)
    print("Model loaded successfully!")
    
    emb = model.encode(["This is a test sentence"])
    print(f"Encoded shape: {emb.shape}")
    
    assert emb is not None
    assert len(emb) > 0
