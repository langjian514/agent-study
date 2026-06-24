"""
Hybrid search module: vector search + BM25 keyword search with RRF fusion
"""

from typing import List, Dict, Any, Optional
import logging
import re
import hashlib
import json

from app.config import settings
from app.core.vectorstore import get_vector_store_manager
from app.core.embedding import get_embedding_manager
from app.core.cache import get_cache_manager

logger = logging.getLogger(__name__)


class BM25Index:
    """
    BM25 keyword search index
    Built once at startup, incrementally updated on document upload/delete
    """

    def __init__(self):
        self.documents: List[Dict[str, Any]] = []
        self.doc_texts: List[str] = []
        self.avg_doc_len: float = 0.0
        self.N: int = 0
        self.k1: float = 1.5
        self.b: float = 0.75
        self._term_doc_freq: Dict[str, int] = {}
        self._doc_term_freqs: List[Dict[str, int]] = []
        self._built: bool = False

    def _tokenize(self, text: str) -> List[str]:
        """Tokenize: Chinese chars + English words + bigrams"""
        tokens = []
        eng_words = re.findall(r'[a-zA-Z0-9_]+', text.lower())
        tokens.extend(eng_words)
        chinese_chars = re.findall(r'[\u4e00-\u9fff]', text)
        tokens.extend(chinese_chars)
        for i in range(len(chinese_chars) - 1):
            tokens.append(chinese_chars[i] + chinese_chars[i + 1])
        return tokens

    def build_index(self, documents: List[Dict[str, Any]]):
        """Build BM25 index from a list of documents (full rebuild)"""
        self.documents = documents
        self.doc_texts = [doc.get("content", "") for doc in documents]
        self.N = len(documents)

        total_len = 0
        self._doc_term_freqs = []
        self._term_doc_freq = {}

        for i, text in enumerate(self.doc_texts):
            tokens = self._tokenize(text)
            total_len += len(tokens)

            term_freq: Dict[str, int] = {}
            for token in tokens:
                term_freq[token] = term_freq.get(token, 0) + 1
            self._doc_term_freqs.append(term_freq)

            for token in set(tokens):
                self._term_doc_freq[token] = self._term_doc_freq.get(token, 0) + 1

        self.avg_doc_len = total_len / max(self.N, 1)
        self._built = True
        logger.info(f"BM25 index built: {self.N} docs, avg len {self.avg_doc_len:.1f}")

    def add_documents(self, documents: List[Dict[str, Any]]):
        """Incrementally add new documents to the index"""
        if not documents:
            return
        self.documents.extend(documents)
        for doc in documents:
            text = doc.get("content", "")
            self.doc_texts.append(text)
            tokens = self._tokenize(text)

            term_freq: Dict[str, int] = {}
            for token in tokens:
                term_freq[token] = term_freq.get(token, 0) + 1
            self._doc_term_freqs.append(term_freq)

            for token in set(tokens):
                self._term_doc_freq[token] = self._term_doc_freq.get(token, 0) + 1

        old_N = self.N
        self.N = len(self.documents)
        total_len = sum(len(t) for t in self._doc_term_freqs)
        self.avg_doc_len = total_len / max(self.N, 1)
        logger.info(f"BM25 index updated: +{len(documents)} docs ({old_N} -> {self.N})")

    def remove_documents(self, doc_ids: set):
        """Remove documents by ID from the index"""
        if not doc_ids:
            return
        old_N = self.N
        remaining = []
        for doc in self.documents:
            if doc.get("id") not in doc_ids:
                remaining.append(doc)
        self.build_index(remaining)
        logger.info(f"BM25 index updated: -{old_N - self.N} docs ({old_N} -> {self.N})")

    def _idf(self, term: str) -> float:
        df = self._term_doc_freq.get(term, 0)
        if df == 0:
            return 0.0
        return max(0.0, (self.N - df + 0.5) / (df + 0.5))

    def search(self, query: str, top_k: int = 10) -> List[Dict[str, Any]]:
        """BM25 search"""
        if not self._built or self.N == 0:
            return []

        query_tokens = self._tokenize(query)
        scores = []
        for i in range(self.N):
            score = 0.0
            doc_len = sum(self._doc_term_freqs[i].values())
            for token in query_tokens:
                tf = self._doc_term_freqs[i].get(token, 0)
                if tf == 0:
                    continue
                idf = self._idf(token)
                numerator = tf * (self.k1 + 1)
                denominator = tf + self.k1 * (1 - self.b + self.b * doc_len / max(self.avg_doc_len, 1))
                score += idf * numerator / max(denominator, 0.001)
            if score > 0:
                scores.append((i, score))

        scores.sort(key=lambda x: x[1], reverse=True)
        scores = scores[:top_k]

        results = []
        for idx, score in scores:
            doc = dict(self.documents[idx])
            doc["bm25_score"] = round(score, 6)
            doc["retrieval_method"] = "bm25"
            results.append(doc)

        return results


class HybridSearchManager:
    """Hybrid search manager: vector + BM25 with RRF fusion and Redis cache"""

    def __init__(self):
        self.vector_store = get_vector_store_manager()
        self.embedding = get_embedding_manager()
        self.bm25 = BM25Index()
        self.cache = get_cache_manager()
        self._initialized: bool = False

    def initialize(self):
        """Build BM25 index from database at startup"""
        if self._initialized:
            return
        try:
            from app.db.mysql import get_mysql_manager
            from app.db.models import DocumentChunk

            mysql = get_mysql_manager()
            session = mysql.SessionLocal()
            try:
                rows = session.query(DocumentChunk).all()
                if rows:
                    docs = []
                    for row in rows:
                        docs.append({
                            "id": str(row.id),
                            "document_id": str(row.document_id),
                            "content": row.content,
                            "metadata": row.chunk_metadata or {},
                        })
                    self.bm25.build_index(docs)
                    logger.info(f"BM25 index initialized from DB: {len(docs)} chunks")
                else:
                    logger.info("No chunks found in DB, BM25 index starts empty")
                    self.bm25._built = True
                    self.bm25.N = 0
            finally:
                session.close()
        except Exception as e:
            logger.warning(f"Failed to initialize BM25 from DB: {e}")
            self.bm25._built = True
            self.bm25.N = 0
        self._initialized = True

    def add_documents(self, documents: List[Dict[str, Any]]):
        """Incrementally add documents to BM25 index"""
        self.bm25.add_documents(documents)
        try:
            self.cache.clear_pattern("hybrid:*")
        except Exception:
            pass

    def remove_documents(self, doc_ids: set):
        """Remove documents from BM25 index by IDs"""
        self.bm25.remove_documents(doc_ids)
        try:
            self.cache.clear_pattern("hybrid:*")
        except Exception:
            pass

    def _get_cache_key(self, query: str, top_k: int) -> str:
        """Generate cache key for hybrid search results"""
        raw = f"{query}:{top_k}:{settings.HYBRID_FUSION_ALPHA}"
        h = hashlib.md5(raw.encode()).hexdigest()
        return f"hybrid:top:{h}"

    def _reciprocal_rank_fusion(
        self,
        vector_results: List[Dict[str, Any]],
        bm25_results: List[Dict[str, Any]],
        k: int = 60,
        alpha: float = 0.5,
    ) -> List[Dict[str, Any]]:
        """RRF fusion with weighted scoring"""
        doc_map: Dict[str, Dict[str, Any]] = {}

        for rank, doc in enumerate(vector_results):
            doc_id = doc.get("id", "")
            doc_map[doc_id] = dict(doc)
            doc_map[doc_id]["vector_rank"] = rank + 1
            doc_map[doc_id]["bm25_rank"] = len(vector_results) + 1

        for rank, doc in enumerate(bm25_results):
            doc_id = doc.get("id", "")
            if doc_id in doc_map:
                doc_map[doc_id]["bm25_rank"] = rank + 1
            else:
                doc_map[doc_id] = dict(doc)
                doc_map[doc_id]["vector_rank"] = len(bm25_results) + 1
                doc_map[doc_id]["bm25_rank"] = rank + 1

        for doc_id, doc in doc_map.items():
            v_rank = doc.get("vector_rank", len(doc_map) + 1)
            b_rank = doc.get("bm25_rank", len(doc_map) + 1)
            rrf_score = (
                alpha * (1.0 / (k + v_rank))
                + (1 - alpha) * (1.0 / (k + b_rank))
            )
            doc["rrf_score"] = round(rrf_score, 6)
            doc["retrieval_method"] = "hybrid"
            doc["score"] = doc.get("score", 0)
            doc["bm25_score"] = doc.get("bm25_score", 0)

        sorted_docs = sorted(
            doc_map.values(),
            key=lambda x: x["rrf_score"],
            reverse=True,
        )
        return sorted_docs

    def search(
        self,
        query: str,
        top_k: int = 10,
        filter_expr: Optional[str] = None,
        alpha: Optional[float] = None,
        use_cache: bool = True,
    ) -> List[Dict[str, Any]]:
        """
        Hybrid search: vector + BM25 + RRF fusion with Redis cache

        Args:
            query: query text
            top_k: number of results to return
            filter_expr: Milvus filter expression
            alpha: vector search weight (default from config)
            use_cache: whether to check/write Redis cache
        """
        if alpha is None:
            alpha = settings.HYBRID_FUSION_ALPHA

        # Ensure BM25 is initialized
        if not self._initialized:
            self.initialize()

        # Check Redis cache first
        if use_cache:
            cache_key = self._get_cache_key(query, top_k)
            cached = self.cache.get(cache_key)
            if cached is not None:
                logger.debug(f"Hybrid search cache hit: {cache_key}")
                return cached[:top_k]

        # 1. Vector search (fetch more for fusion)
        vector_top_k = max(top_k * 3, 20)
        vector_results = self.vector_store.search(query, top_k=vector_top_k, filter_expr=filter_expr)

        if not vector_results:
            logger.warning("Vector search returned no results")
            return []

        # 2. BM25 keyword search (always from prebuilt index)
        bm25_top_k = settings.BM25_TOP_K
        bm25_results = self.bm25.search(query, top_k=max(bm25_top_k, top_k * 2))

        if not bm25_results:
            logger.info("BM25 returned no results, returning vector results only")
            for doc in vector_results:
                doc["retrieval_method"] = "vector_only"
            result = vector_results[:top_k]
        else:
            # 3. RRF fusion
            fused_results = self._reciprocal_rank_fusion(
                vector_results, bm25_results, alpha=alpha
            )
            logger.info(
                f"Hybrid search: vector={len(vector_results)} BM25={len(bm25_results)} fused={len(fused_results)}"
            )
            result = fused_results[:top_k]

        # Cache results
        if use_cache:
            try:
                cache_key = self._get_cache_key(query, top_k)
                self.cache.set(cache_key, result, expire=300)  # 5 min TTL
            except Exception as e:
                logger.debug(f"Failed to cache search results: {e}")

        return result


# Global instance
_hybrid_search_manager: Optional[HybridSearchManager] = None


def get_hybrid_search_manager() -> HybridSearchManager:
    global _hybrid_search_manager
    if _hybrid_search_manager is None:
        _hybrid_search_manager = HybridSearchManager()
    return _hybrid_search_manager
