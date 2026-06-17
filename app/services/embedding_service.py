"""BGE 嵌入模型服务"""
from __future__ import annotations

from functools import lru_cache
from typing import Optional

import numpy as np

from app.config import settings


class EmbeddingService:
    """BGE 嵌入模型封装"""

    def __init__(self, model_name: str = None, device: str = None):
        self.model_name = model_name or settings.EMBEDDING_MODEL
        self.device = device or settings.EMBEDDING_DEVICE
        self._model = None

    def _load_model(self):
        """延迟加载模型"""
        if self._model is not None:
            return
        from sentence_transformers import SentenceTransformer
        self._model = SentenceTransformer(
            self.model_name,
            device=self.device,
        )

    def embed_query(self, text: str) -> list[float]:
        """对查询文本编码"""
        self._load_model()
        emb = self._model.encode(text, normalize_embeddings=True)
        return emb.tolist()

    def embed_documents(self, texts: list[str], batch_size: int = None) -> list[list[float]]:
        """批量编码文档"""
        self._load_model()
        batch_size = batch_size or settings.EMBEDDING_BATCH_SIZE
        embs = self._model.encode(
            texts,
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [e.tolist() for e in embs]

    @property
    def dimension(self) -> int:
        """获取向量维度"""
        self._load_model()
        return self._model.get_sentence_embedding_dimension()


# 全局单例
@lru_cache()
def get_embedding_service(model_name: Optional[str] = None) -> EmbeddingService:
    return EmbeddingService(model_name=model_name)
