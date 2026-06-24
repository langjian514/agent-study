"""
RAG Agent模块
使用LangGraph实现智能问答Agent
"""

from typing import List, Dict, Any, Optional, TypedDict, Annotated, Sequence
import operator
import time
import logging

from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
# from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, END
# from langgraph.prebuilt import ToolNode

from app.config import settings
from app.agents.tools import get_rag_tools, DocumentRetrieverTool, RerankerTool
from app.core.cache import get_cache_manager
from app.db.models import QueryLog
from app.db.mysql import get_mysql_manager

logger = logging.getLogger(__name__)


# 定义状态
class AgentState(TypedDict):
    """Agent状态"""
    messages: Annotated[Sequence[BaseMessage], operator.add]
    query: str
    retrieved_docs: List[Dict[str, Any]]
    reranked_docs: List[Dict[str, Any]]
    answer: str
    retrieval_time: int
    rerank_time: int
    generation_time: int


class RAGAgent:
    """RAG智能问答Agent"""

    def __init__(self):
        self.llm = self._init_llm()
        self.tools = get_rag_tools()
        self.cache = get_cache_manager()
        self._graph = None  # 缓存工作流图，避免每次重建

    def _init_llm(self) -> ChatOpenAI:
        """初始化大模型"""
        return ChatOpenAI(
            api_key=settings.LLM_API_KEY,
            base_url=settings.LLM_API_BASE,
            model=settings.LLM_MODEL_NAME,
            temperature=settings.LLM_TEMPERATURE,
            max_tokens=settings.LLM_MAX_TOKENS,
            streaming=True
        )

    def build_graph(self) -> StateGraph:
        """构建Agent工作流图（缓存实例，避免重复编译）"""
        if self._graph is not None:
            return self._graph

        workflow = StateGraph(AgentState)

        # 添加节点
        workflow.add_node("retrieve", self._retrieve_node)
        workflow.add_node("rerank", self._rerank_node)
        workflow.add_node("generate", self._generate_node)

        # 设置入口
        workflow.set_entry_point("retrieve")

        # 添加边
        workflow.add_edge("retrieve", "rerank")
        workflow.add_edge("rerank", "generate")
        workflow.add_edge("generate", END)

        self._graph = workflow.compile()
        return self._graph

    def _retrieve_node(self, state: AgentState) -> Dict[str, Any]:
        """检索节点"""
        start_time = time.time()
        query = state["query"]

        logger.info(f"执行检索: {query}")

        # 检查缓存
        cached_result = self.cache.get_cached_query(query, prefix="retrieval")
        if cached_result:
            logger.info("使用缓存的检索结果")
            return {
                "retrieved_docs": cached_result,
                "retrieval_time": int((time.time() - start_time) * 1000)
            }

        # 执行检索
        retriever = DocumentRetrieverTool()
        # top_k=10：减少检索量，重排后只取5条，多检索的开销大于收益
        docs = retriever._run(query, top_k=10)

        # 缓存结果
        self.cache.cache_query_result(query, docs, prefix="retrieval")

        retrieval_time = int((time.time() - start_time) * 1000)

        return {
            "retrieved_docs": docs,
            "retrieval_time": retrieval_time
        }

    def _rerank_node(self, state: AgentState) -> Dict[str, Any]:
        """重排序节点"""
        start_time = time.time()
        query = state["query"]
        docs = state["retrieved_docs"]

        logger.info(f"执行重排序，文档数: {len(docs)}")

        if not docs:
            return {
                "reranked_docs": [],
                "rerank_time": 0
            }

        # 执行重排序
        reranker = RerankerTool()
        reranked_docs = reranker._run(query, docs, top_k=5)

        rerank_time = int((time.time() - start_time) * 1000)

        return {
            "reranked_docs": reranked_docs,
            "rerank_time": rerank_time
        }

    def _generate_node(self, state: AgentState) -> Dict[str, Any]:
        """生成回答节点"""
        start_time = time.time()
        query = state["query"]
        docs = state["reranked_docs"]

        logger.info(f"生成回答，文档数: {len(docs)}")

        # 构建上下文
        context = self._build_context(docs)

        # 构建提示
        prompt = self._build_prompt(query, context)

        # 生成回答
        messages = [
            SystemMessage(content=self._get_system_prompt()),
            HumanMessage(content=prompt)
        ]

        response = self.llm.invoke(messages)
        answer = response.content

        generation_time = int((time.time() - start_time) * 1000)

        return {
            "answer": answer,
            "generation_time": generation_time,
            "messages": [AIMessage(content=answer)]
        }

    def _get_system_prompt(self) -> str:
        """获取系统提示"""
        return """你是一个专业的软件工程文档问答助手。你的任务是基于提供的文档内容，准确、专业地回答用户的问题。

请遵循以下原则：
1. 只基于提供的文档内容回答问题，不要编造信息
2. 如果文档中没有相关信息，请明确告知用户
3. 回答要准确、简洁、有条理
4. 如果涉及代码或技术细节，请使用代码块格式
5. 适当引用文档来源，增强可信度"""

    def _build_context(self, docs: List[Dict[str, Any]]) -> str:
        """构建上下文"""
        if not docs:
            return "没有找到相关文档。"

        context_parts = []
        for i, doc in enumerate(docs, 1):
            content = doc.get("content", "")
            score = doc.get("rerank_score", doc.get("score", 0))
            source = doc.get("metadata", {}).get("source", "未知来源")

            context_parts.append(
                f"【文档{i}】(相关度: {score:.4f}, 来源: {source})\n{content}"
            )

        return "\n\n".join(context_parts)

    def _build_prompt(self, query: str, context: str) -> str:
        """构建提示"""
        return f"""请基于以下文档内容回答用户问题。

文档内容：
{context}

用户问题：{query}

请提供准确、专业的回答："""

    def _load_memory(self, session_id: str = None) -> str:
        """加载短期记忆（最近5轮对话）"""
        if not session_id:
            return ""
        try:
            mysql = get_mysql_manager()
            session = mysql.SessionLocal()
            logs = session.query(QueryLog).filter(
                QueryLog.session_id == session_id
            ).order_by(QueryLog.created_at.desc()).limit(5).all()
            logs.reverse()
            history = []
            for log in logs:
                if log.query:
                    history.append(f"用户: {log.query}")
                if log.answer:
                    history.append(f"助手: {log.answer}")
            session.close()
            return "\n".join(history)
        except Exception as e:
            logger.warning(f"加载记忆失败: {e}")
            return ""

    def query(self, query: str, session_id: str = None, top_k: int = 5) -> Dict[str, Any]:
        """
        执行查询

        Args:
            query: 用户查询

        Returns:
            查询结果
        """
        start_time = time.time()

        # 加载短期记忆（最近5轮）
        history_context = self._load_memory(session_id)
        enhanced_query = query
        if history_context:
            enhanced_query = f"""对话历史:
{history_context}
用户的新问题:
{query}"""

        # 初始化状态
        initial_state: AgentState = {
            "messages": [HumanMessage(content=enhanced_query)],
            "query": enhanced_query,
            "retrieved_docs": [],
            "reranked_docs": [],
            "answer": "",
            "retrieval_time": 0,
            "rerank_time": 0,
            "generation_time": 0
        }

        # 执行工作流
        graph = self.build_graph()
        result = graph.invoke(initial_state)

        total_time = int((time.time() - start_time) * 1000)

        return {
            "query": query,
            "answer": result["answer"],
            "retrieved_docs": result["reranked_docs"],
            "retrieval_time": result["retrieval_time"],
            "rerank_time": result["rerank_time"],
            "generation_time": result["generation_time"],
            "total_time": total_time
        }

    async def query_stream(self, query: str, session_id: str = None, top_k: int = 5):
        """
        流式查询

        Args:
            query: 用户查询

        Yields:
            流式响应
        """
        import json

        # 执行检索和重排序（先同步跑完，再流式生成）
        result = self.query(query, session_id=session_id, top_k=top_k)

        # 返回检索结果
        yield f"data: {json.dumps({'type': 'docs', 'data': result['reranked_docs']}, ensure_ascii=False)}\n\n"

        # 流式生成回答（不再调用 LLM.generate，直接 stream）
        context = self._build_context(result["reranked_docs"])
        prompt = self._build_prompt(query, context)

        messages = [
            SystemMessage(content=self._get_system_prompt()),
            HumanMessage(content=prompt)
        ]

        for chunk in self.llm.stream(messages):
            if chunk.content:
                yield f"data: {json.dumps({'type': 'answer', 'data': chunk.content}, ensure_ascii=False)}\n\n"

        yield f"data: {json.dumps({'type': 'done'}, ensure_ascii=False)}\n\n"

rag_agent = None

def get_rag_agent() -> RAGAgent:
    """获取RAG Agent实例"""
    global rag_agent
    if rag_agent is None:
        rag_agent = RAGAgent()
    return rag_agent
