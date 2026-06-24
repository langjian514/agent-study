"""
Enhanced RAG Agent
Integrates intent recognition, routing, hybrid search, hallucination check, ReAct agent
"""

from typing import List, Dict, Any, Optional, TypedDict
import time
import json
import logging
import asyncio

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

from app.config import settings
from app.core.query_rewriter import get_query_rewriter, QueryIntent, RewrittenQuery
from app.core.intent_router import get_intent_router, RetrievalRoute, RoutingDecision
from app.core.hybrid_search import get_hybrid_search_manager
from app.core.reranker import get_reranker_manager
from app.core.hallucination_detector import get_hallucination_detector, HallucinationCheckResult
from app.agents.react_agent import get_react_agent
from app.core.cache import get_cache_manager
from app.db.models import QueryLog
from app.db.mysql import get_mysql_manager

logger = logging.getLogger(__name__)


class EnhancedAgentState(TypedDict):
    """Enhanced agent state"""
    query: str
    session_id: Optional[str]
    conversation_history: Optional[List[Dict[str, str]]]
    rewritten_query: Optional[RewrittenQuery]
    routing_decision: Optional[RoutingDecision]
    intent_recognition_time: int
    sql_results: List[Dict[str, Any]]
    vector_results: List[Dict[str, Any]]
    hybrid_results: List[Dict[str, Any]]
    reranked_results: List[Dict[str, Any]]
    retrieval_time: int
    rerank_time: int
    initial_answer: str
    hallucination_check: Optional[HallucinationCheckResult]
    final_answer: str
    generation_time: int
    hallucination_check_time: int
    react_result: Optional[Dict[str, Any]]
    react_time: int
    answer_type: str
    sources: List[Dict[str, Any]]


class EnhancedRAGAgent:
    """Enhanced RAG Agent - Full pipeline: intent -> route -> hybrid search -> rerank -> generate -> hallucination check -> ReAct -> output"""

    def __init__(self):
        self.llm = ChatOpenAI(
            api_key=settings.LLM_API_KEY,
            base_url=settings.LLM_API_BASE,
            model=settings.LLM_MODEL_NAME,
            temperature=settings.LLM_TEMPERATURE,
            max_tokens=settings.LLM_MAX_TOKENS,
            streaming=True,
            timeout=settings.LLM_TIMEOUT,
        )
        self.query_rewriter = get_query_rewriter()
        self.llm_timeout = settings.LLM_TIMEOUT
        self.intent_router = get_intent_router()
        self.hybrid_search = get_hybrid_search_manager()
        self.reranker = get_reranker_manager()
        self.hallucination_detector = get_hallucination_detector()
        self.react_agent = get_react_agent()
        self.cache = get_cache_manager()

    def _build_system_prompt(self) -> str:
        return """You are a professional RAG Q&A assistant. Your task is to answer user questions accurately based on provided document content.

Rules:
1. Only answer based on provided documents, do not fabricate information
2. If documents lack relevant information, clearly state that
3. Answer accurately, concisely, and logically
4. Use code blocks for code or technical details
5. Reference document sources using [SourceX] format
6. Use bullet points or sections for complex questions"""

    def _build_prompt_parts(self, query: str, context: str,
                            sql_context: Optional[str] = None) -> str:
        """Build prompt with context"""
        parts = ["Please answer the user's question based on the following document content."]
        if sql_context:
            parts.append(f"Structured data:\n{sql_context}")
        parts.append(f"Document content:\n{context}")
        if settings.ENABLE_STRUCTURED_ANSWER:
            parts.append("""Please answer in the following structured format:
**Answer**: [your answer]

**Source References**:
- [Source1]: [document name/path]
- [Source2]: [document name/path]

**Detailed Explanation**: (if needed)""")
        parts.append(f"User question: {query}")
        return "\n\n".join(parts)

    def query(
        self,
        query: str,
        session_id: Optional[str] = None,
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        """Execute enhanced RAG query"""
        total_start = time.time()

        # Phase 1: Intent recognition and query rewrite
        intent_start = time.time()
        if settings.ENABLE_INTENT_ROUTING or settings.ENABLE_QUERY_REWRITE:
            rewritten = self.query_rewriter.classify_and_rewrite(
                query, conversation_history
            )
        else:
            rewritten = RewrittenQuery(
                original_query=query,
                rewritten_query=query,
                intent=QueryIntent.VECTOR_RETRIEVAL,
                intent_confidence=1.0,
            )
        intent_time = int((time.time() - intent_start) * 1000)

        # Greeting fast path
        if rewritten.intent == QueryIntent.GREETING:
            total_time = int((time.time() - total_start) * 1000)
            greeting_answer = self._handle_greeting(query)
            return {
                "query": query,
                "answer": greeting_answer,
                "retrieved_docs": [],
                "intent": rewritten.intent.value,
                "rewritten_query": rewritten.rewritten_query,
                "intent_confidence": rewritten.intent_confidence,
                "answer_type": "greeting",
                "intent_recognition_time": intent_time,
                "retrieval_time": 0,
                "rerank_time": 0,
                "generation_time": 0,
                "hallucination_check_time": 0,
                "react_time": 0,
                "total_time": total_time,
                "session_id": session_id,
                "sources": [],
                "hallucination_check": None,
            }

        # Phase 2: Routing decision
        if settings.ENABLE_INTENT_ROUTING:
            routing_decision = self.intent_router.decide(rewritten)
        else:
            routing_decision = RoutingDecision(
                route=RetrievalRoute.HYBRID_FIRST,
                rewritten_query=rewritten,
            )

        # Phase 3: Retrieval
        retrieval_start = time.time()
        sql_results = []
        vector_results = []
        hybrid_results = []

        # SQL query
        if routing_decision.route in (
            RetrievalRoute.SQL_ONLY,
            RetrievalRoute.HYBRID_FIRST,
        ) and routing_decision.sql_query:
            sql_results = self.intent_router.execute_sql_query(
                routing_decision.sql_query,
                routing_decision.sql_params,
            )

        # Vector/hybrid search
        if routing_decision.route in (
            RetrievalRoute.VECTOR_ONLY,
            RetrievalRoute.HYBRID_FIRST,
            RetrievalRoute.VECTOR_THEN_SQL,
        ) and routing_decision.vector_top_k > 0:
            search_query = rewritten.rewritten_query
            if settings.ENABLE_HYBRID_SEARCH:
                hybrid_results = self.hybrid_search.search(
                    search_query,
                    top_k=routing_decision.vector_top_k,
                )
                vector_results = hybrid_results

        retrieval_time = int((time.time() - retrieval_start) * 1000)

        # Phase 4: Rerank
        rerank_start = time.time()
        reranked_results = []
        docs_to_rerank = hybrid_results if hybrid_results else vector_results
        if docs_to_rerank:
            reranked_results = self.reranker.rerank(
                rewritten.rewritten_query, docs_to_rerank, top_k=settings.RERANKER_TOP_K
            )
        rerank_time = int((time.time() - rerank_start) * 1000)

        # Phase 5: Generate answer
        generation_start = time.time()
        context = self._build_context(reranked_results)
        sql_context = self._format_sql_results(sql_results) if sql_results else None
        prompt = self._build_prompt_parts(query, context, sql_context)

        messages = [
            SystemMessage(content=self._build_system_prompt()),
            HumanMessage(content=prompt),
        ]

        initial_answer = ""
        try:
            response = self.llm.invoke(messages)
            initial_answer = response.content
        except Exception as e:
            logger.error(f"Answer generation failed: {e}")
            initial_answer = "Sorry, an error occurred while generating the answer. Please try again."

        generation_time = int((time.time() - generation_start) * 1000)

        # Phase 6: Hallucination check
        hallu_start = time.time()
        hallucination_check = None
        final_answer = initial_answer
        react_result = None
        answer_type = "normal"

        if settings.ENABLE_HALLUCINATION_CHECK and reranked_results:
            hallucination_check = self.hallucination_detector.check_faithfulness(
                query, initial_answer, reranked_results
            )
            if hallucination_check and not hallucination_check.is_hallucinated:
                answer_type = "normal"
            elif hallucination_check and hallucination_check.corrected_answer:
                final_answer = hallucination_check.corrected_answer
                answer_type = "corrected"

        hallucination_check_time = int((time.time() - hallu_start) * 1000)

        # Phase 7: ReAct agent auto-completion
        react_start = time.time()
        react_time = 0
        should_react = (
            settings.ENABLE_REACT_AGENT
            and (
                (hallucination_check and hallucination_check.score < 5)
                or len(reranked_results) == 0
            )
        )

        if should_react:
            logger.info("Insufficient retrieval / severe hallucination, triggering ReAct Agent")
            react_result = self.react_agent.run(query, reranked_results)
            react_time = int((time.time() - react_start) * 1000)
            if react_result and react_result.get("final_answer"):
                final_answer = react_result["final_answer"]
                answer_type = "react_corrected"

        total_time = int((time.time() - total_start) * 1000)

        sources = self._build_sources(reranked_results, sql_results, routing_decision)

        self._log_query(
            query=query, answer=final_answer, session_id=session_id,
            rewritten=rewritten, routing_decision=routing_decision,
            retrieval_time=retrieval_time, rerank_time=rerank_time,
            generation_time=generation_time, hallucination_check_time=hallucination_check_time,
            react_time=react_time, total_time=total_time,
            answer_type=answer_type, sources=sources,
            hallucination_score=hallucination_check.score if hallucination_check else None,
        )

        return {
            "query": query, "answer": final_answer,
            "rewritten_query": rewritten.rewritten_query,
            "retrieved_docs": reranked_results,
            "intent": rewritten.intent.value,
            "intent_confidence": rewritten.intent_confidence,
            "route": routing_decision.route.value,
            "sql_query": routing_decision.sql_query,
            "sql_results": sql_results[:5] if sql_results else [],
            "answer_type": answer_type,
            "intent_recognition_time": intent_time,
            "retrieval_time": retrieval_time,
            "rerank_time": rerank_time,
            "generation_time": generation_time,
            "hallucination_check_time": hallucination_check_time,
            "react_time": react_time,
            "total_time": total_time,
            "session_id": session_id,
            "sources": sources,
            "hallucination_check": hallucination_check.to_dict() if hallucination_check else None,
            "react_used": react_result is not None,
            "react_steps": react_result.get("steps", []) if react_result else [],
        }

    def _handle_greeting(self, query: str) -> str:
        greetings = {
            "hello": "Hello! I'm your document Q&A assistant. How can I help you?",
            "hi": "Hi there! I'm your document Q&A assistant. How can I help you?",
        }
        for key, response in greetings.items():
            if key in query.lower():
                return response
        return "Hello! How can I help you?"

    def _build_context(self, docs: List[Dict[str, Any]]) -> str:
        if not docs:
            return "No relevant documents found."
        parts = []
        for i, doc in enumerate(docs, 1):
            content = doc.get("content", "")
            score = doc.get("rerank_score", doc.get("rrf_score", doc.get("score", 0)))
            source = doc.get("metadata", {}).get("source", f"Unknown source {i}")
            parts.append(f"[Source {i}] (relevance: {score:.4f}, source: {source})\n{content}")
        return "\n\n".join(parts)

    def _format_sql_results(self, results: List[Dict[str, Any]]) -> str:
        if not results:
            return ""
        return json.dumps(results[:10], ensure_ascii=False, indent=2)

    def _build_sources(self, reranked, sql_results, routing):
        sources = []
        for i, doc in enumerate(reranked[:5]):
            sources.append({
                "index": i + 1,
                "id": doc.get("id", ""),
                "document_id": doc.get("document_id", ""),
                "content_preview": doc.get("content", "")[:200],
                "score": doc.get("rerank_score", doc.get("score", 0)),
                "source": doc.get("metadata", {}).get("source", ""),
                "retrieval_method": doc.get("retrieval_method", "vector"),
            })
        if sql_results and routing and routing.sql_query:
            sources.append({
                "index": len(sources) + 1,
                "type": "structured_query",
                "sql": routing.sql_query,
                "result_count": len(sql_results),
            })
        return sources

    def _log_query(self, **kwargs):
        try:
            mysql = get_mysql_manager()
            session = mysql.SessionLocal()
            log_entry = QueryLog(
                session_id=kwargs.get("session_id") or "anonymous",
                query=kwargs.get("query", ""),
                answer=kwargs.get("answer", ""),
                retrieved_docs=kwargs.get("sources", []),
                retrieval_time=kwargs.get("retrieval_time", 0),
                rerank_time=kwargs.get("rerank_time", 0),
                generation_time=kwargs.get("generation_time", 0),
                total_time=kwargs.get("total_time", 0),
            )
            session.add(log_entry)
            session.commit()
            session.close()
        except Exception as e:
            logger.warning(f"Failed to log query: {e}")

    async def query_stream(self, query, session_id=None, conversation_history=None):
        """Stream query via SSE"""
        # Run synchronous query in thread executor to avoid blocking event loop
        loop = asyncio.get_running_loop()
        result = await loop.run_in_executor(
            None, lambda: self.query(query, session_id, conversation_history)
        )

        def _safe_yield(data):
            """Yield SSE data, silently handling disconnection errors"""
            return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

        try:
            info = {
                "type": "info",
                "data": {
                    "intent": result.get("intent"),
                    "intent_confidence": result.get("intent_confidence"),
                    "route": result.get("route"),
                    "rewritten_query": result.get("rewritten_query"),
                    "answer_type": result.get("answer_type"),
                    "sources": result.get("sources"),
                    "hallucination_check": result.get("hallucination_check"),
                    "react_used": result.get("react_used"),
                },
            }
            yield _safe_yield(info)

            if result.get("answer_type") in ("normal", "corrected", "react_corrected"):
                context = self._build_context(result.get("retrieved_docs", []))
                prompt = self._build_prompt_parts(query, context)
                messages = [
                    SystemMessage(content=self._build_system_prompt()),
                    HumanMessage(content=prompt),
                ]
                for chunk in self.llm.stream(messages):
                    if chunk.content:
                        yield _safe_yield({"type": "answer", "data": chunk.content})
                        await asyncio.sleep(0)
            else:
                yield _safe_yield({"type": "answer", "data": result.get("answer", "")})

            metrics = {
                "type": "metrics",
                "data": {
                    "intent_recognition_time": result.get("intent_recognition_time", 0),
                    "retrieval_time": result.get("retrieval_time", 0),
                    "rerank_time": result.get("rerank_time", 0),
                    "generation_time": result.get("generation_time", 0),
                    "hallucination_check_time": result.get("hallucination_check_time", 0),
                    "react_time": result.get("react_time", 0),
                    "total_time": result.get("total_time", 0),
                },
            }
            yield _safe_yield(metrics)
            yield _safe_yield({"type": "done"})
        except (BrokenPipeError, ConnectionResetError, RuntimeError) as e:
            # Client disconnected (page navigation, tab close, etc.) - graceful exit
            logger.info(f"Stream client disconnected: {e}")
        except GeneratorExit:
            # Client disconnected the generator - graceful exit
            logger.info("Stream generator closed by client")


_enhanced_agent: Optional[EnhancedRAGAgent] = None


def get_enhanced_rag_agent() -> EnhancedRAGAgent:
    global _enhanced_agent
    if _enhanced_agent is None:
        _enhanced_agent = EnhancedRAGAgent()
    return _enhanced_agent
