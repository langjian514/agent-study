"""
Intent routing module - decides search strategy based on intent recognition
"""

from typing import Dict, Any, List, Optional
from enum import Enum
import logging
import re

from sqlalchemy import text

from app.config import settings
from app.core.query_rewriter import QueryIntent, RewrittenQuery
from app.db.mysql import get_mysql_manager

logger = logging.getLogger(__name__)


class RetrievalRoute(str, Enum):
    SQL_ONLY = "sql_only"
    VECTOR_ONLY = "vector_only"
    HYBRID_FIRST = "hybrid_first"
    SQL_THEN_VECTOR = "sql_then_vector"
    VECTOR_THEN_SQL = "vector_then_sql"
    GREETING = "greeting"


class RoutingDecision:
    """Routing decision result"""

    def __init__(
        self,
        route: RetrievalRoute,
        rewritten_query: RewrittenQuery,
        sql_query: Optional[str] = None,
        sql_params: Optional[Dict[str, Any]] = None,
        vector_top_k: int = 10,
        explanation: str = "",
    ):
        self.route = route
        self.rewritten_query = rewritten_query
        self.sql_query = sql_query
        self.sql_params = sql_params or {}
        self.vector_top_k = vector_top_k
        self.explanation = explanation

    def to_dict(self) -> Dict[str, Any]:
        return {
            "route": self.route.value,
            "sql_query": self.sql_query,
            "sql_params": self.sql_params,
            "vector_top_k": self.vector_top_k,
            "explanation": self.explanation,
        }


class IntentRouter:
    """Intent routing engine"""

    def __init__(self):
        self.mysql_mgr = get_mysql_manager()

    def decide(
        self,
        rewritten: RewrittenQuery,
    ) -> RoutingDecision:
        """Decide search route based on intent"""
        intent = rewritten.intent
        query = rewritten.rewritten_query

        # Greeting -> no retrieval
        if intent == QueryIntent.GREETING:
            return RoutingDecision(
                route=RetrievalRoute.GREETING,
                rewritten_query=rewritten,
                explanation="Greeting intent, no retrieval needed",
            )

        # Structured query -> SQL
        if intent == QueryIntent.STRUCTURED_QUERY:
            sql_query, sql_params = self._build_sql_query(query, rewritten.sql_hint)
            return RoutingDecision(
                route=RetrievalRoute.SQL_ONLY,
                rewritten_query=rewritten,
                sql_query=sql_query,
                sql_params=sql_params,
                vector_top_k=0,
                explanation=f"Structured query, generated SQL: {sql_query}",
            )

        # Hybrid query -> hybrid search (vector + BM25)
        if intent == QueryIntent.HYBRID_QUERY:
            sql_query, sql_params = self._build_sql_query(query, rewritten.sql_hint)
            return RoutingDecision(
                route=RetrievalRoute.HYBRID_FIRST,
                rewritten_query=rewritten,
                sql_query=sql_query,
                sql_params=sql_params,
                vector_top_k=settings.RERANKER_TOP_K * 2,
                explanation="Hybrid query, using SQL filter + vector search",
            )

        # Default: hybrid search (vector + BM25)
        return RoutingDecision(
            route=RetrievalRoute.HYBRID_FIRST,
            rewritten_query=rewritten,
            vector_top_k=settings.RERANKER_TOP_K * 2,
            explanation="Semantic search, using vector + BM25 hybrid",
        )

    def _build_sql_query(
        self, query: str, sql_hint: Optional[str] = None
    ) -> tuple[Optional[str], Dict[str, Any]]:
        """Build SQL query statement"""
        count_keywords = ["how many", "count", "total", "sum"] + \
            ["\u591a\u5c11", "\u603b\u6570", "\u7edf\u8ba1", "\u6570\u91cf", "\u51e0\u4e2a"]
        is_count = any(kw in query.lower() for kw in count_keywords)

        base_query = """
        SELECT
            d.id, d.filename, d.file_type, d.file_size,
            d.title, d.author, d.category, d.status,
            d.chunk_count, d.created_at, d.updated_at
        FROM documents d
        """

        if is_count:
            count_query = "SELECT COUNT(*) as total FROM documents d"
            conditions = []
            if sql_hint:
                if "status" in sql_hint.lower():
                    for val in ["success", "failed", "processing"]:
                        if val in sql_hint.lower():
                            conditions.append(f"d.status = '{val}'")
                if "category" in sql_hint.lower():
                    cat_match = re.search(r"category\s*[=:]\s*['\"]([^'\"]+)['\"]", sql_hint)
                    if cat_match:
                        conditions.append(f"d.category = '{cat_match.group(1)}'")
            if conditions:
                count_query += " WHERE " + " AND ".join(conditions)
            return count_query, {}

        if sql_hint and sql_hint.strip():
            where_clause = sql_hint.strip()
            if where_clause.upper().startswith("WHERE"):
                full_query = f"{base_query} {where_clause} ORDER BY d.updated_at DESC LIMIT 20"
            else:
                full_query = f"{base_query} WHERE {where_clause} ORDER BY d.updated_at DESC LIMIT 20"
            return full_query, {}

        return None, {}

    def execute_sql_query(
        self, sql_query: str, params: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Execute SQL query"""
        try:
            session = self.mysql_mgr.SessionLocal()
            try:
                result = session.execute(text(sql_query), params or {})
                columns = result.keys()
                rows = result.fetchall()
                return [dict(zip(columns, row)) for row in rows]
            finally:
                session.close()
        except Exception as e:
            logger.error(f"SQL query failed: {e}, sql={sql_query}")
            return []


_intent_router: Optional[IntentRouter] = None


def get_intent_router() -> IntentRouter:
    global _intent_router
    if _intent_router is None:
        _intent_router = IntentRouter()
    return _intent_router
