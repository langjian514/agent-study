"""BM25 检索服务"""
from __future__ import annotations

from typing import Optional

from rank_bm25 import BM25Okapi

from app.config import settings


class BM25Service:
    """BM25 词频检索（作为语义检索的补充）"""

    def __init__(self):
        self._corpus: list[str] = []
        self._chunk_ids: list[int] = []
        self._document_ids: list[int] = []
        self._departments: list[str] = []
        self._bm25: Optional[BM25Okapi] = None

    def build_index(self, contents: list[str], chunk_ids: list[int],
                    document_ids: list[int], departments: list[str]):
        """构建 BM25 索引"""
        self._corpus = contents
        self._chunk_ids = chunk_ids
        self._document_ids = document_ids
        self._departments = departments
        tokenized = [self._tokenize(text) for text in contents]
        self._bm25 = BM25Okapi(tokenized)

    def _tokenize(self, text: str) -> list[str]:
        """简单的中文分词（按字和英文词拆分）"""
        import re
        # 保留中文字符、英文字母、数字
        tokens = re.findall(r'[\w]+', text.lower())
        result = []
        for token in tokens:
            # 如果包含中文，按字拆分
            if re.search(r'[\u4e00-\u9fff]', token):
                result.extend(list(token))
            else:
                result.append(token)
        return result

    def search(self, query: str, top_k: int = None,
               department: Optional[str] = None) -> list[dict]:
        """BM25 检索"""
        if self._bm25 is None:
            return []

        top_k = top_k or settings.BM25_TOP_K
        tokenized_query = self._tokenize(query)
        scores = self._bm25.get_scores(tokenized_query)

        # 获取 top-k 索引
        scored_indices = [
            (i, scores[i]) for i in range(len(scores))
            if scores[i] > 0
        ]
        if department:
            scored_indices = [
                (i, s) for i, s in scored_indices
                if self._departments[i] == department
            ]
        scored_indices.sort(key=lambda x: x[1], reverse=True)
        top_indices = scored_indices[:top_k]

        results = []
        for idx, score in top_indices:
            results.append({
                "chunk_id": self._chunk_ids[idx],
                "document_id": self._document_ids[idx],
                "content": self._corpus[idx],
                "department": self._departments[idx],
                "score": float(score),
            })
        return results


# 全局单例
_bm25_service: Optional[BM25Service] = None


def get_bm25_service() -> BM25Service:
    global _bm25_service
    if _bm25_service is None:
        _bm25_service = BM25Service()
    return _bm25_service
