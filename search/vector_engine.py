
import os
import logging
import threading
from typing import List, Dict, Any, Optional, Union
from pathlib import Path

import numpy as np
try:
    from sentence_transformers import SentenceTransformer
    SENTENCE_TRANSFORMERS_AVAILABLE = True
except ImportError:
    SENTENCE_TRANSFORMERS_AVAILABLE = False

from loaders.models import SkillDefinition, SkillSummary

import re

logger = logging.getLogger("skill.search.vector_engine")

def is_chinese_query(query: str) -> bool:
    """Detection for Chinese characters in query."""
    return bool(re.search(r'[\u4e00-\u9fff]', query))

class VectorSkillSearchEngine:
    """
    基于向量的技能搜索引擎
    
    Features:
    - 语义搜索 (基于 sentence-transformers)
    - 内存索引 (numpy)
    - 支持 SkillSummary 和预计算向量 (Pre-computed Vectors)
    - 延迟加载模型
    """
    
    def __init__(self, model_name: str = "BAAI/bge-small-zh-v1.5", model_path: Optional[str] = None):
        # 使用递归锁（RLock）而不是普通锁（Lock），因为 index_skills 会在持有锁的情况下调用 _ensure_model_loaded
        # 如果使用普通锁，同一线程尝试两次获取会导致死锁
        self._lock = threading.RLock()  # CRITICAL FIX: Use RLock instead of Lock to prevent deadlock
        self.skills: List[Union[SkillDefinition, SkillSummary]] = [] 
        self.embeddings: Optional[np.ndarray] = None
        self.metadata_store: Dict[str, Any] = {}
        
        if not SENTENCE_TRANSFORMERS_AVAILABLE:
            logger.warning("sentence-transformers not installed. Vector search will be disabled.")
            return

        if not model_path:
            # Check for bundled model
            bundled_path = Path(__file__).parent / "model"
            if bundled_path.exists():
                model_path = str(bundled_path)

        self.model_name = model_name
        self.model_path = model_path or os.environ.get("SKILL_MODEL_PATH")
        
        self.model: Optional[SentenceTransformer] = None
        
        # 延迟加载模型，避免启动时阻塞或联网
        self._model_loaded = False

    def _ensure_model_loaded(self):
        """Ensure the embedding model is loaded (lazy initialization)."""
        logger.info("[DEBUG] _ensure_model_loaded called")
        
        if self._model_loaded:
            logger.info("[DEBUG] Model already loaded, returning")
            return

        if not SENTENCE_TRANSFORMERS_AVAILABLE:
            raise ImportError("sentence-transformers is required for vector search")

        logger.info("[DEBUG] Acquiring lock for model loading...")
        
        with self._lock:
            logger.info("[DEBUG] Lock acquired")
            
            if self._model_loaded:
                logger.info("[DEBUG] Model loaded by another thread, returning")
                return

            try:
                # 1. 尝试从指定的本地路径加载
                if self.model_path and os.path.exists(self.model_path):
                    logger.info(f"[DEBUG] Loading embedding model from local path: {self.model_path}")
                    self.model = SentenceTransformer(self.model_path)
                    logger.info(f"[DEBUG] SentenceTransformer initialized from local path")
                
                # 2. 尝试从默认缓存加载 (huggingface cache)
                else:
                    logger.info(f"[DEBUG] Loading embedding model: {self.model_name}")
                    # 注意: 如果本地没有缓存且无外网，这里会报错
                    self.model = SentenceTransformer(self.model_name)
                    logger.info(f"[DEBUG] SentenceTransformer initialized from cache")

                self._model_loaded = True
                logger.info(f"Embedding model loaded successfully: {self.model_name}")

            except Exception as e:
                logger.error(f"Failed to load embedding model: {e}")
                logger.exception("[DEBUG] Full traceback:")
                # 可以在这里做个标记，避免反复尝试失败
                raise
            finally:
                logger.info("[DEBUG] Releasing lock")

    def index_skills(self, skills: List[Union[SkillDefinition, SkillSummary]]) -> None:
        """
        索引技能列表 (支持 SkillDefinition 或 SkillSummary)
        """
        logger.info(f"[DEBUG] index_skills called with {len(skills) if skills else 0} skills")
        if not SENTENCE_TRANSFORMERS_AVAILABLE:
            logger.warning("[DEBUG] sentence-transformers not available, skipping indexing")
            return

        logger.info("[DEBUG] Acquiring lock for indexing...")
        with self._lock:
            logger.info("[DEBUG] Lock acquired for indexing")
            if not skills:
                logger.warning("No skills to index")
                self.skills = []
                self.embeddings = None
                return

            try:
                self.skills = skills
                self.metadata_store = {s.id: s for s in skills}
                
                # Check if we have pre-computed vectors (Optimization)
                # Assume if the first one has it, most have it. 
                # Ideally we handle mixed cases, but designed for all-or-nothing ideally.
                first_skill = skills[0]
                has_precomputed = isinstance(first_skill, SkillSummary) and first_skill.embedding_vector is not None
                
                if has_precomputed:
                    logger.info(f"Using pre-computed vectors for {len(skills)} skills")
                    # Stack vectors directly
                    # Handle None vectors if any (should fallback to compute?)
                    # For simplicty, assume valid if present
                    vectors = []
                    valid_skills = []
                    
                    for s in skills:
                        if isinstance(s, SkillSummary) and s.embedding_vector:
                            vectors.append(s.embedding_vector)
                            valid_skills.append(s)
                    
                    if vectors:
                        self.embeddings = np.array(vectors)
                        # Re-align skills to valid ones only if we skipped some?
                        # Or just compute missing ones? 
                        # For now, let's keep it simple: assume all have vectors if loading from snapshot
                        self.skills = valid_skills
                        # Also need model for query encoding!
                        # We still lazy load model on search even if we have vectors, 
                        # because we need to encode the query.
                    else:
                        has_precomputed = False

                if not has_precomputed:
                    logger.info(f"[DEBUG] No precomputed vectors, will load model and compute")
                    self._ensure_model_loaded()
                    logger.info(f"Computing embeddings for {len(skills)} skills...")
                    
                    descriptions = []
                    for skill in skills:
                        if isinstance(skill, SkillSummary):
                            # Weighted text representation
                            text = (
                                f"{skill.name} {skill.name}. "
                                f"{skill.description}. "
                                f"Use when: {skill.when_to_use}. "
                                f"Tags: {', '.join(skill.tags)}"
                            )
                        else:
                            # Fallback for old SkillDefinition
                            text = f"{skill.name}\n{skill.description}\n{skill.instruction[:500]}"
                            
                        descriptions.append(text)

                    self.embeddings = self.model.encode(descriptions, convert_to_numpy=True)
                
                # Normalize for Cosine Similarity
                if self.embeddings is not None:
                     norms = np.linalg.norm(self.embeddings, axis=1, keepdims=True)
                     # Avoid division by zero
                     norms[norms == 0] = 1
                     self.embeddings = self.embeddings / norms
                
                logger.info(f"Successfully indexed {len(self.skills)} skills")
            
            except Exception as e:
                logger.error(f"Failed to index skills: {e}")
                logger.exception("[DEBUG] Full traceback:")
                # Don't fail the whole startup, maybe just empty skills
                self.skills = []
                self.embeddings = None
                logger.error(f"Error indexing skills: {e}")

    def search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """
        搜索相关技能
        """
        if not SENTENCE_TRANSFORMERS_AVAILABLE:
            return []
            
        # Ensure model needed for query encoding
        if not self._model_loaded:
             try:
                 self._ensure_model_loaded()
             except Exception as e:
                 logger.warning(f"Failed to load model before search: {e}")
                 return []

        with self._lock:
            if not self.skills or self.embeddings is None:
                return []

            top_k = min(top_k, len(self.skills))
            
            # Generate query embedding
            query_embedding = self.model.encode([query], convert_to_numpy=True)[0]

            # Normalize query vector
            q_norm = np.linalg.norm(query_embedding)
            if q_norm > 0:
                query_vec = query_embedding / q_norm
            else:
                query_vec = query_embedding

            # Compute dots (cosine similarity since normalized)
            similarities = np.dot(self.embeddings, query_vec)

            # Get top-k indices
            top_indices = np.argsort(similarities)[::-1][:top_k]

            results = []
            
            # 预计算 Keyword Boost (简单的字符包含/关键词匹配)
            query_lower = query.lower()
            
            for idx in top_indices:
                skill = self.skills[idx]
                score = float(similarities[idx])
                
                # Keyword Boost Logic
                # 如果查询中包含了 skill 的 ID, 名称, 或 when_to_use
                boost = 0.0
                skill_id = skill.id.lower()
                skill_name = skill.name.lower()
                skill_when = getattr(skill, 'when_to_use', '').lower()
                skill_tags = [t.lower() for t in getattr(skill, 'tags', [])]
                
                # 匹配 ID 或名称 (奖励最高)
                if skill_id in query_lower or skill_name in query_lower:
                    boost += 0.25
                
                # 匹配 when_to_use (奖励中等)
                elif skill_when and any(word in query_lower for word in skill_when.split() if len(word) > 2):
                    boost += 0.15
                
                # 匹配 Tags
                elif any(tag in query_lower for tag in skill_tags):
                    boost += 0.1
                
                final_score = min(score + boost, 1.0)
                
                results.append({
                    "skill": skill,
                    "score": final_score,
                    "vector_score": score,
                    "boost": boost
                })

            # 重新根据 final_score 排序
            results.sort(key=lambda x: x['score'], reverse=True)
            return results

    @property
    def is_indexed(self) -> bool:
        """Check if any skills have been indexed."""
        with self._lock:
            return self.skills is not None and len(self.skills) > 0

    def reset(self):
        """Reset internal state (for testing)"""
        with self._lock:
            self.skills = []
            self.embeddings = None
            self.metadata_store = {}
