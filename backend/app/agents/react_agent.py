"""
ReAct Agent 自动补全模块
当检索不足时，使用 ReAct 模式自动补全：搜索、推理、工具调用
"""

from typing import List, Dict, Any, Optional, TypedDict
import json
import re
import logging
import time

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from langgraph.graph import StateGraph, END

from app.config import settings
from app.core.vectorstore import get_vector_store_manager
from app.core.hybrid_search import get_hybrid_search_manager

logger = logging.getLogger(__name__)


# ReAct Agent 状态
class ReactState(TypedDict):
    """ReAct Agent 状态"""
    query: str
    steps: List[Dict[str, Any]]
    retrieved_docs: List[Dict[str, Any]]
    final_answer: str
    max_iterations: int
    current_iteration: int
    is_complete: bool


class ReActAgent:
    """
    ReAct Agent - 检索不足时的自动补全
    支持：查询分解、多步推理、工具调用
    """

    def __init__(self):
        self.llm = ChatOpenAI(
            api_key=settings.LLM_API_KEY,
            base_url=settings.LLM_API_BASE,
            model=settings.LLM_MODEL_NAME,
            temperature=0.3,
            max_tokens=2048,
        )
        self.max_iterations = settings.REACT_AGENT_MAX_ITERATIONS
        self.vector_store = get_vector_store_manager()
        self.hybrid_search = get_hybrid_search_manager()
        self._graph = None

    def build_graph(self):
        """构建 ReAct 工作流图"""
        if self._graph is not None:
            return self._graph

        workflow = StateGraph(ReactState)

        workflow.add_node("analyze", self._analyze_node)
        workflow.add_node("retrieve_more", self._retrieve_more_node)
        workflow.add_node("synthesize", self._synthesize_node)

        workflow.set_entry_point("analyze")
        workflow.add_conditional_edges(
            "analyze",
            self._route_after_analyze,
            {"retrieve_more": "retrieve_more", "synthesize": "synthesize", END: END},
        )
        workflow.add_conditional_edges(
            "retrieve_more",
            self._route_after_retrieve,
            {"analyze": "analyze", "synthesize": "synthesize", END: END},
        )
        workflow.add_edge("synthesize", END)

        self._graph = workflow.compile()
        return self._graph

    def run(
        self,
        query: str,
        existing_docs: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        运行 ReAct Agent

        Args:
            query: 用户原始查询
            existing_docs: 已有的检索结果（可能不足）

        Returns:
            Agent运行结果
        """
        start_time = time.time()

        if not settings.ENABLE_REACT_AGENT:
            return {
                "query": query,
                "final_answer": "",
                "steps": [],
                "retrieved_docs": existing_docs or [],
                "execution_time": 0,
                "react_used": False,
            }

        initial_state: ReactState = {
            "query": query,
            "steps": [],
            "retrieved_docs": existing_docs or [],
            "final_answer": "",
            "max_iterations": self.max_iterations,
            "current_iteration": 0,
            "is_complete": False,
        }

        try:
            graph = self.build_graph()
            result = graph.invoke(initial_state)

            execution_time = int((time.time() - start_time) * 1000)

            return {
                "query": query,
                "final_answer": result.get("final_answer", ""),
                "steps": result.get("steps", []),
                "retrieved_docs": result.get("retrieved_docs", existing_docs or []),
                "execution_time": execution_time,
                "react_used": len(result.get("steps", [])) > 0,
            }

        except Exception as e:
            logger.error(f"ReAct Agent 执行失败: {e}")
            return {
                "query": query,
                "final_answer": "",
                "steps": [],
                "retrieved_docs": existing_docs or [],
                "execution_time": 0,
                "react_used": False,
                "error": str(e),
            }

    def _analyze_node(self, state: ReactState) -> Dict[str, Any]:
        """分析节点：评估检索结果是否足够，决定下一步"""
        iteration = state["current_iteration"] + 1
        query = state["query"]
        existing_docs = state["retrieved_docs"]
        steps = list(state["steps"])

        # 检查是否达到最大迭代次数
        if iteration > state["max_iterations"]:
            return {
                "current_iteration": iteration,
                "is_complete": True,
                "steps": steps + [{
                    "step": iteration,
                    "type": "analyze",
                    "action": "max_iterations_reached",
                    "reasoning": "已达到最大迭代次数",
                }],
            }

        # 分析检索结果是否充分
        doc_count = len(existing_docs)
        has_content = any(
            len(doc.get("content", "")) > 50 for doc in existing_docs
        ) if existing_docs else False

        system_prompt = """你是一个 ReAct Agent 的分析器。你的任务是分析当前检索结果是否足够回答用户问题。

分析要点：
1. 当前检索到的文档数量是否充足
2. 文档内容与问题的相关性如何
3. 是否需要更多信息
4. 如果需要更多信息，应该用什么策略：
   a) query_decompose: 将复杂问题分解为子问题
   b) query_expand: 用同义词或相关术语扩展查询
   c) query_refine: 调整查询角度
   d) sufficient: 当前结果已经足够

请以 JSON 格式输出：
{
    "is_sufficient": true/false,
    "reasoning": "分析推理过程",
    "suggested_action": "query_decompose/query_expand/query_refine/sufficient",
    "suggested_queries": ["建议的查询1", "建议的查询2"],
    "confidence": 0.0-1.0
}"""

        context_summary = "\n".join(
            f"[{i+1}] {doc.get('content', '')[:200]}..."
            for i, doc in enumerate(existing_docs[:5])
        ) if existing_docs else "无检索结果"

        user_prompt = f"""用户问题：{query}
当前检索结果数：{doc_count}
检索结果摘要：
{context_summary}

请分析这些结果是否足够回答问题。"""

        try:
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ]
            response = self.llm.invoke(messages)
            analysis = self._parse_json(response.content)

            if analysis is None:
                analysis = {
                    "is_sufficient": True,
                    "reasoning": "LLM响应解析失败，假设结果足够",
                    "suggested_action": "sufficient",
                    "suggested_queries": [],
                    "confidence": 0.5,
                }

            steps.append({
                "step": iteration,
                "type": "analyze",
                "action": analysis.get("suggested_action", "sufficient"),
                "reasoning": analysis.get("reasoning", ""),
                "confidence": analysis.get("confidence", 0),
            })

            return {
                "steps": steps,
                "current_iteration": iteration,
                "is_complete": analysis.get("is_sufficient", False),
            }

        except Exception as e:
            logger.warning(f"ReAct 分析节点失败: {e}")
            return {
                "current_iteration": iteration,
                "is_complete": True,
                "steps": steps + [{
                    "step": iteration,
                    "type": "analyze",
                    "action": "error",
                    "reasoning": f"分析异常: {e}",
                }],
            }

    def _retrieve_more_node(self, state: ReactState) -> Dict[str, Any]:
        """补充检索节点：执行额外的检索"""
        query = state["query"]
        existing_docs = list(state["retrieved_docs"])
        steps = list(state["steps"])

        # 获取上一步的分析结果
        last_step = steps[-1] if steps else {}
        suggested_action = last_step.get("action", "query_expand")
        suggested_queries = last_step.get("suggested_queries", [])

        # 生成搜索查询
        search_queries = []

        if suggested_action == "query_decompose" and suggested_queries:
            search_queries = suggested_queries
        elif suggested_action == "query_expand":
            # 使用 LLM 生成扩展查询
            search_queries = self._generate_expanded_queries(query)
        else:
            search_queries = [query]

        # 去重：排除已经检索过的
        existing_ids = {doc.get("id", "") for doc in existing_docs if doc.get("id")}

        new_docs = []
        for sq in search_queries[:3]:  # 最多3个补充查询
            try:
                results = self.hybrid_search.search(sq, top_k=5)
                for doc in results:
                    if doc.get("id", "") not in existing_ids:
                        new_docs.append(doc)
                        existing_ids.add(doc.get("id", ""))
            except Exception as e:
                logger.warning(f"补充检索失败: query={sq}, error={e}")

        # 合并结果
        all_docs = existing_docs + new_docs

        # 记录步骤
        steps.append({
            "step": state["current_iteration"],
            "type": "retrieve_more",
            "action": suggested_action,
            "queries_used": search_queries,
            "new_docs_found": len(new_docs),
        })

        logger.info(
            f"ReAct 补充检索: action={suggested_action}, "
            f"已有={len(existing_docs)}, 新增={len(new_docs)}, 共={len(all_docs)}"
        )

        return {"retrieved_docs": all_docs, "steps": steps}

    def _synthesize_node(self, state: ReactState) -> Dict[str, Any]:
        """综合节点：基于所有检索结果生成最终答案"""
        query = state["query"]
        all_docs = state["retrieved_docs"]
        steps = list(state["steps"])

        context_text = self._format_context(all_docs)

        system_prompt = """你是一个 ReAct Agent 的综合器。你的任务是基于所有检索到的文档内容，为用户提供全面、准确的回答。

请遵循：
1. 综合所有有用的信息
2. 指出信息中的不同角度或互补关系
3. 如果信息仍然不足，诚实告知用户
4. 保持回答结构清晰、易于理解"""

        user_prompt = f"""用户问题：{query}

检索到的所有文档内容：
{context_text}

请基于以上信息给出综合回答。"""

        try:
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ]
            response = self.llm.invoke(messages)
            answer = response.content

            steps.append({
                "step": state["current_iteration"],
                "type": "synthesize",
                "answer_length": len(answer),
            })

            return {
                "final_answer": answer,
                "steps": steps,
                "is_complete": True,
            }

        except Exception as e:
            logger.error(f"ReAct 综合节点失败: {e}")
            return {
                "final_answer": "",
                "steps": steps + [{
                    "step": state["current_iteration"],
                    "type": "synthesize",
                    "error": str(e),
                }],
                "is_complete": True,
            }

    def _route_after_analyze(self, state: ReactState) -> str:
        """分析后的路由"""
        if state.get("is_complete", False):
            return END
        last_step = state["steps"][-1] if state["steps"] else {}
        action = last_step.get("action", "")
        if action in ("query_decompose", "query_expand", "query_refine"):
            return "retrieve_more"
        return END

    def _route_after_retrieve(self, state: ReactState) -> str:
        """补充检索后的路由"""
        if state["current_iteration"] >= state["max_iterations"]:
            return END
        return "synthesize"

    def _generate_expanded_queries(self, query: str) -> List[str]:
        """生成扩展查询"""
        prompt = f"""基于原始查询生成 2-3 个角度不同的扩展查询，用于补充检索。
每个扩展查询应该从不同的角度覆盖主题。

原始查询：{query}

请以 JSON 数组格式返回：
["扩展查询1", "扩展查询2", "扩展查询3"]"""

        try:
            messages = [
                SystemMessage(content="你是一个查询扩展助手。输出JSON数组。"),
                HumanMessage(content=prompt),
            ]
            response = self.llm.invoke(messages)
            result = self._parse_json(response.content)
            if isinstance(result, list):
                return result[:3]
            return [query]
        except Exception:
            return [query]

    def _format_context(self, docs: List[Dict[str, Any]]) -> str:
        """格式化文档上下文"""
        if not docs:
            return "无检索结果"
        parts = []
        for i, doc in enumerate(docs[:10], 1):
            content = doc.get("content", "")
            score = doc.get("rrf_score", doc.get("score", 0))
            source = doc.get("metadata", {}).get("source", f"来源{i}")
            parts.append(f"[文档{i}] (分数: {score:.4f}, 来源: {source})\n{content[:1000]}")
        return "\n\n".join(parts)

    def _parse_json(self, content: str):
        """解析JSON"""
        try:
            json_match = re.search(r"\{.*\}", content, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
            array_match = re.search(r"\[.*\]", content, re.DOTALL)
            if array_match:
                return json.loads(array_match.group())
            return json.loads(content)
        except (json.JSONDecodeError, AttributeError):
            return None


# 全局实例
_react_agent: Optional[ReActAgent] = None


def get_react_agent() -> ReActAgent:
    global _react_agent
    if _react_agent is None:
        _react_agent = ReActAgent()
    return _react_agent
