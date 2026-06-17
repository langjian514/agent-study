"""BGE-Reranker 重排服务"""
from __future__ import annotations

from functools import lru_cache
from typing import Optional

from app.config import settings


class RerankerService:
    """BGE-Reranker 重排模型封装"""

    def __init__(self, model_name: str = None):
        self.model_name = model_name or settings.RERANKER_MODEL
        self._model = None

    def _load_model(self):
        if self._model is not None:
            return
        from sentence_transformers import CrossEncoder
        self._model = CrossEncoder(self.model_name)

    def rerank(
        self,
        query: str,
        documents: list[dict],
        top_k: int = None,
    ) -> list[dict]:
        """对检索结果进行重排"""
        if not documents:
            return []

        self._load_model()
        top_k = top_k or settings.RERANKER_TOP_K

        pairs = [(query, doc["content"]) for doc in documents]
        scores = self._model.predict(pairs)

        scored = list(zip(documents, scores))
        scored.sort(key=lambda x: x[1], reverse=True)

        results = []
        for doc, score in scored[:top_k]:
            doc["score"] = float(score)
            results.append(doc)
        return results


@lru_cache()
def get_reranker_service(model_name: Optional[str] = None) -> RerankerService:
    return RerankerService(model_name=model_name)
