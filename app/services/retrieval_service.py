"""混合检索服务（向量检索 + BM25 + 重排）"""
from __future__ import annotations

from typing import Any, Optional

from app.config import settings
from app.services.bm25_service import get_bm25_service
from app.services.embedding_service import get_embedding_service
from app.services.reranker_service import get_reranker_service
from app.services.vector_store import get_vector_store


class RetrievalService:
    """混合检索服务"""

    def __init__(self):
        self.vector_store = get_vector_store()
        self.embedding_service = get_embedding_service()
        self.bm25_service = get_bm25_service()
        self.reranker_service = get_reranker_service()

    def hybrid_search(
        self,
        query: str,
        top_k: int = None,
        department: Optional[str] = None,
        enable_rerank: bool = True,
    ) -> list[dict[str, Any]]:
        """混合检索：向量检索 + BM25 + 重排"""
        top_k = top_k or settings.RERANKER_TOP_K
        vector_top_k = settings.VECTOR_SEARCH_TOP_K
        bm25_top_k = settings.BM25_TOP_K

        # 1. 向量检索（如果向量存储和嵌入模型都可用）
        vector_results = []
        if self.vector_store is not None:
            try:
                query_embedding = self.embedding_service.embed_query(query)
                vector_results = self.vector_store.search(
                    query_embedding, vector_top_k, department
                )
            except Exception as e:
                print(f"[WARN] 向量检索失败: {e}")

        # 2. BM25 检索
        bm25_results = self.bm25_service.search(query, bm25_top_k, department)

        # 3. 融合结果
        merged = self._merge_results(vector_results, bm25_results)

        # 4. 重排
        if enable_rerank and merged:
            try:
                merged = self.reranker_service.rerank(query, merged, top_k)
            except Exception as e:
                print(f"[WARN] 重排失败: {e}")

        return merged[:top_k]

    def _merge_results(
        self,
        vector_results: list[dict],
        bm25_results: list[dict],
    ) -> list[dict]:
        """融合向量检索和 BM25 结果"""
        w_vector = settings.HYBRID_WEIGHT_VECTOR
        w_bm25 = settings.HYBRID_WEIGHT_BM25

        score_map: dict[int, dict] = {}

        for r in vector_results:
            chunk_id = r["chunk_id"]
            r["score"] = r["score"] * w_vector
            score_map[chunk_id] = r

        for r in bm25_results:
            chunk_id = r["chunk_id"]
            if chunk_id in score_map:
                score_map[chunk_id]["score"] += r["score"] * w_bm25
            else:
                r["score"] = r["score"] * w_bm25
                score_map[chunk_id] = r

        results = list(score_map.values())
        results.sort(key=lambda x: x["score"], reverse=True)
        return results

    def pre_search(
        self,
        query: str,
        top_k: int = None,
        department: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """仅检索不生成答案（预览用）"""
        return self.hybrid_search(query, top_k, department, enable_rerank=True)


# 全局单例
_retrieval_service: Optional[RetrievalService] = None


def get_retrieval_service() -> RetrievalService:
    global _retrieval_service
    if _retrieval_service is None:
        _retrieval_service = RetrievalService()
    return _retrieval_service
