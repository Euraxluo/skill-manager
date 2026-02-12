import os
import logging
import threading
from typing import List, Dict, Any, Optional, Union
import re
from pathlib import Path
import numpy as np

try:
    from sentence_transformers import CrossEncoder
    SENTENCE_TRANSFORMERS_AVAILABLE = True
except ImportError:
    SENTENCE_TRANSFORMERS_AVAILABLE = False

from loaders.models import SkillDefinition, SkillSummary

logger = logging.getLogger("skill.search.reranker")

class SkillReranker:
    """
    基于 Cross-Encoder 的技能重排序器
    
    用于在 Vector Search 初筛之后，对 Top-K 结果进行精细排序。
    支持 SkillDefinition 和 SkillSummary。
    """
    
    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L6-v2", model_path: Optional[str] = None):
        if not SENTENCE_TRANSFORMERS_AVAILABLE:
            logger.warning("sentence-transformers not installed. Reranking will be disabled.")
            return

        self.model_name = model_name
        self.model = None
        self._lock = threading.Lock()
        self._model_loaded = False
        
        # 自动探测本地模型
        if not model_path:
            bundled_path = Path(__file__).parent / "rerank_model"
            if bundled_path.exists():
                model_path = str(bundled_path)
        
        self.model_path = model_path or os.environ.get("SKILL_RERANK_MODEL_PATH")

    def _ensure_model_loaded(self):
        if self._model_loaded:
            return

        with self._lock:
            if self._model_loaded:
                return

            try:
                if self.model_path and os.path.exists(self.model_path):
                    logger.info(f"Loading reranker model from local path: {self.model_path}")
                    self.model = CrossEncoder(self.model_path)
                else:
                    logger.info(f"Loading reranker model: {self.model_name}")
                    self.model = CrossEncoder(self.model_name)

                self._model_loaded = True
                logger.info(f"Reranker model loaded successfully")

            except Exception as e:
                logger.error(f"Failed to load reranker model: {e}")
                raise

    def rerank(self, query: str, candidates: List[Dict[str, Any]], top_k: int = 3) -> List[Dict[str, Any]]:
        """
        对搜索结果进行重排序
        
        Args:
            query: 用户查询/意图
            candidates: 初筛结果列表 (from VectorSkillSearchEngine)
                        必须包含 'skill' (SkillDefinition 或 SkillSummary)
            top_k: 返回结果数量
            
        Returns:
            排序后的结果列表, 增加 'rerank_score'
        """
        if not SENTENCE_TRANSFORMERS_AVAILABLE or not candidates:
            return candidates[:top_k]

        # 针对中文查询跳过英文 Cross-Encoder，避免负分干扰
        if bool(re.search(r'[\u4e00-\u9fff]', query)):
            logger.info(f"Skipping reranking for Chinese query to avoid English model bias")
            return candidates[:top_k]

        try:
            self._ensure_model_loaded()
            if not self.model:
                return candidates[:top_k]
            
            # 准备 Cross-Encoder 输入 pair (query, document)
            pairs = []
            for item in candidates:
                skill: Union[SkillDefinition, SkillSummary] = item['skill']
            
                # 统一只使用 name, description, when_to_use
                # 用户反馈不再使用 instruction，因为它可能包含噪音
                name = getattr(skill, 'name', skill.id)
                description = getattr(skill, 'description', '')
                when_to_use = getattr(skill, 'when_to_use', '')
                
                doc_text = f"{name}: {description}"
                if when_to_use and when_to_use.strip() != description.strip():
                    doc_text += f". Use when: {when_to_use}"

                pairs.append([query, doc_text])
            
            # 预测分数
            scores = self.model.predict(pairs)
            
            # 更新分数并排序
            ranked_results = []
            for i, score in enumerate(scores):
                item = candidates[i].copy()
                rerank_score = float(score)
                vector_score = float(item.get('score', 0.0))
                
                # Hybrid Score Strategy
                # Rerank scores (logits) are typically -10 to +10.
                # Vector scores (cosine) are 0 to 1.
                # A weight of 10.0 brings vector score to a comparable scale.
                # This helps when reranker is uncertain (low scores) but vector match is good.
                hybrid_score = rerank_score + (10.0 * vector_score)
                
                item['rerank_score'] = rerank_score
                item['hybrid_score'] = hybrid_score
                
                # For compatibility, we can update 'score' to be the final score
                # or keep it as vector score. Let's keep 'score' as original vector score
                # but sort by hybrid_score.
                
                ranked_results.append(item)
            
            # 按 hybrid_score 降序
            ranked_results.sort(key=lambda x: x['hybrid_score'], reverse=True)
            
            return ranked_results[:top_k]

        except Exception as e:
            logger.error(f"Reranking failed: {e}")
            # Fallback to original order
            return candidates[:top_k]
