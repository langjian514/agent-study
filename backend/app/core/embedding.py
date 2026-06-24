"""
Embedding模块
使用BGE-M3模型进行文本向量化
"""

from typing import List, Optional
from sentence_transformers import SentenceTransformer
import torch
from app.config import settings
import logging

logger = logging.getLogger(__name__)


class EmbeddingManager:
    """Embedding管理器"""
    
    def __init__(self):
        self.model_name = settings.EMBEDDING_MODEL_NAME
        self.device = settings.EMBEDDING_DEVICE
        self.batch_size = settings.EMBEDDING_BATCH_SIZE
        self.model: Optional[SentenceTransformer] = None
    
    def load_model(self):
        """加载模型"""
        try:
            logger.info(f"正在加载Embedding模型: {self.model_name}")
            self.model = SentenceTransformer(
                self.model_name,
                device=self.device,
                trust_remote_code=True
            )
            logger.info(f"Embedding模型加载成功，设备: {self.device}")
        except Exception as e:
            logger.error(f"加载Embedding模型失败: {e}")
            raise
    
    def encode(
        self,
        texts: List[str],
        batch_size: Optional[int] = None,
        show_progress_bar: bool = False,
        normalize_embeddings: bool = True
    ) -> List[List[float]]:
        """
        编码文本为向量
        
        Args:
            texts: 文本列表
            batch_size: 批次大小
            show_progress_bar: 是否显示进度条
            normalize_embeddings: 是否归一化向量
        
        Returns:
            向量列表
        """
        if self.model is None:
            self.load_model()
        
        if batch_size is None:
            batch_size = self.batch_size
        
        try:
            embeddings = self.model.encode(
                texts,
                batch_size=batch_size,
                show_progress_bar=show_progress_bar,
                normalize_embeddings=normalize_embeddings,
                convert_to_numpy=True
            )
            
            return embeddings.tolist()
        except Exception as e:
            logger.error(f"文本编码失败: {e}")
            raise
    
    def encode_single(self, text: str) -> List[float]:
        """
        编码单个文本
        
        Args:
            text: 文本
        
        Returns:
            向量
        """
        embeddings = self.encode([text])
        return embeddings[0]
    
    def get_embedding_dimension(self) -> int:
        """获取向量维度"""
        if self.model is None:
            self.load_model()
        return self.model.get_sentence_embedding_dimension()
    
    def similarity(self, embedding1: List[float], embedding2: List[float]) -> float:
        """
        计算两个向量的余弦相似度
        
        Args:
            embedding1: 向量1
            embedding2: 向量2
        
        Returns:
            相似度分数
        """
        import numpy as np
        
        vec1 = np.array(embedding1)
        vec2 = np.array(embedding2)
        
        similarity = np.dot(vec1, vec2) / (np.linalg.norm(vec1) * np.linalg.norm(vec2))
        return float(similarity)


# 全局实例
embedding_manager: Optional[EmbeddingManager] = None


def get_embedding_manager() -> EmbeddingManager:
    """获取Embedding管理器实例"""
    global embedding_manager
    if embedding_manager is None:
        embedding_manager = EmbeddingManager()
    return embedding_manager