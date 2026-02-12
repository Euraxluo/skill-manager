import pytest
import time
import torch
import torch.nn.functional as F
from pathlib import Path
from transformers import AutoTokenizer, AutoModel

# Path to the bundled Bi-Encoder model
# Assuming running from root, path is search/model
MODEL_PATH = Path("search/model")

def mean_pooling(model_output, attention_mask):
    """Mean Pooling - Take attention mask into account for correct averaging"""
    token_embeddings = model_output[0] 
    input_mask_expanded = attention_mask.unsqueeze(-1).expand(token_embeddings.size()).float()
    return torch.sum(token_embeddings * input_mask_expanded, 1) / torch.clamp(input_mask_expanded.sum(1), min=1e-9)

def test_bi_encoder_loading_and_inference():
    print(f"\nTesting Bi-Encoder at: {MODEL_PATH}")
    
    if not MODEL_PATH.exists():
        pytest.fail(f"Model path not found: {MODEL_PATH}")

    # 1. Test Loading Speed
    start_load = time.time()
    tokenizer = AutoTokenizer.from_pretrained(str(MODEL_PATH))
    model = AutoModel.from_pretrained(str(MODEL_PATH))
    load_time = time.time() - start_load
    print(f"✅ Bi-Encoder loaded in {load_time:.4f}s")
    
    # 2. Test Inference Correctness & Speed
    sentences = ['This is an example sentence', 'Each sentence is converted']
    
    start_infer = time.time()
    encoded_input = tokenizer(sentences, padding=True, truncation=True, return_tensors='pt')
    
    with torch.no_grad():
        model_output = model(**encoded_input)
    
    sentence_embeddings = mean_pooling(model_output, encoded_input['attention_mask'])
    sentence_embeddings = F.normalize(sentence_embeddings, p=2, dim=1)
    infer_time = time.time() - start_infer
    
    print(f"✅ Inference on {len(sentences)} sentences took {infer_time:.4f}s")
    print(f"Embedding shape: {sentence_embeddings.shape}")
    
    hidden_size = getattr(model.config, "hidden_size", sentence_embeddings.shape[1])
    assert sentence_embeddings.shape == (2, hidden_size)
    # Check normalization (norm should be close to 1)
    norm = torch.norm(sentence_embeddings[0]).item()
    assert abs(norm - 1.0) < 1e-4

if __name__ == "__main__":
    test_bi_encoder_loading_and_inference()
