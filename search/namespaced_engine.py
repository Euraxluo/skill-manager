"""
支持Namespace隔离的向量搜索引擎
"""

import logging
import threading
from typing import Dict, List, Any, Optional

from .vector_engine import VectorSkillSearchEngine
from loaders.models import SkillSummary

logger = logging.getLogger(__name__)


class NamespacedVectorEngine:
    """
    为每个namespace维护独立的向量索引
    
    强制要求搜索时指定namespace
    """
    
    def __init__(self, model_name: str = "BAAI/bge-small-zh-v1.5", model_path: Optional[str] = None):
        self.model_name = model_name
        self.model_path = model_path
        self._lock = threading.RLock()
        
        # namespace -> VectorSkillSearchEngine
        self.namespace_engines: Dict[str, VectorSkillSearchEngine] = {}
    
    def index_namespace(self, namespace: str, skills: List[SkillSummary]) -> None:
        """
        为指定namespace建立向量索引
        
        Args:
            namespace: namespace名称
            skills: 该namespace下的skills
        """
        with self._lock:
            if namespace not in self.namespace_engines:
                self.namespace_engines[namespace] = VectorSkillSearchEngine(
                    model_name=self.model_name,
                    model_path=self.model_path
                )
            
            self.namespace_engines[namespace].index_skills(skills)
            logger.info(f"✅ Indexed {len(skills)} skills for namespace '{namespace}'")
    
    def search(
        self, 
        query: str,
        namespace: str,  # ← 必选参数
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        在指定namespace中搜索skills
        
        Args:
            query: 搜索查询
            namespace: 必须指定namespace
            top_k: 返回结果数量
        
        Returns:
            搜索结果列表,每项包含 {skill, score}
        """
        with self._lock:
            if namespace not in self.namespace_engines:
                logger.warning(f"Namespace '{namespace}' not found in vector index")
                return []
            
            results = self.namespace_engines[namespace].search(query, top_k)
            
            # 为每个结果标记namespace
            for r in results:
                r['namespace'] = namespace
            
            return results
    
    @property
    def is_indexed(self) -> bool:
        """检查是否有任何namespace被索引"""
        return len(self.namespace_engines) > 0
    
    def list_namespaces(self) -> List[str]:
        """列出所有已索引的namespace"""
        return list(self.namespace_engines.keys())
    
    def reset(self):
        """重置所有索引(用于测试)"""
        with self._lock:
            for engine in self.namespace_engines.values():
                engine.reset()
            self.namespace_engines.clear()
