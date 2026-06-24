"""
查询改写模块
意图识别 + 多轮上下文理解下的Query改写
"""

from typing import Optional, Dict, Any, List
from enum import Enum
import json
import logging
import re

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from app.config import settings

logger = logging.getLogger(__name__)


class QueryIntent(str, Enum):
    """查询意图枚举"""
    STRUCTURED_QUERY = "structured_query"   # 结构化查询（元数据/统计等 -> SQL）
    VECTOR_RETRIEVAL = "vector_retrieval"   # 非结构化检索（语义搜索 -> 向量）
    HYBRID_QUERY = "hybrid_query"           # 混合查询（两者结合）
    GREETING = "greeting"                   # 问候/闲聊
    CLARIFICATION = "clarification"         # 追问/澄清
    UNKNOWN = "unknown"                     # 无法识别


class RewrittenQuery:
    """改写后的查询结果"""

    def __init__(
        self,
        original_query: str,
        rewritten_query: str,
        intent: QueryIntent,
        intent_confidence: float,
        entities: Optional[List[str]] = None,
        sql_hint: Optional[str] = None,
        is_multi_turn: bool = False,
        explanation: str = ""
    ):
        self.original_query = original_query
        self.rewritten_query = rewritten_query
        self.intent = intent
        self.intent_confidence = intent_confidence
        self.entities = entities or []
        self.sql_hint = sql_hint
        self.is_multi_turn = is_multi_turn
        self.explanation = explanation

    def to_dict(self) -> Dict[str, Any]:
        return {
            "original_query": self.original_query,
            "rewritten_query": self.rewritten_query,
            "intent": self.intent.value,
            "intent_confidence": self.intent_confidence,
            "entities": self.entities,
            "sql_hint": self.sql_hint,
            "is_multi_turn": self.is_multi_turn,
            "explanation": self.explanation,
        }


class QueryRewriter:
    """查询改写器：意图识别 + 多轮Query改写"""

    def __init__(self):
        self.llm = ChatOpenAI(
            api_key=settings.LLM_API_KEY,
            base_url=settings.LLM_API_BASE,
            model=settings.LLM_MODEL_NAME,
            temperature=0.1,
            max_tokens=128,
        )

    def classify_and_rewrite(
        self,
        query: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> RewrittenQuery:
        """
        识别意图并改写查询

        Args:
            query: 用户原始查询
            conversation_history: 多轮对话历史 [{"role": "user"/"assistant", "content": "..."}]

        Returns:
            改写后的查询结果
        """
        # 1. 快速模式匹配 - 问候/闲聊直接返回
        quick_intent = self._quick_intent_check(query)
        if quick_intent:
            logger.info(f"快速意图匹配: {quick_intent.value} | query={query}")
            return RewrittenQuery(
                original_query=query,
                rewritten_query=query,
                intent=quick_intent,
                intent_confidence=0.95,
                explanation=f"快速匹配到意图: {quick_intent.value}",
            )

        # 2. 构建意图识别+改写 Prompt
        history_text = self._format_history(conversation_history)
        is_multi_turn = bool(conversation_history and len(conversation_history) >= 2)

        system_prompt = """你是一个智能 RAG 系统的Query分析引擎。
判断意图：structured_query / vector_retrieval / hybrid_query / greeting / unknown。
如需改写（代词指代/省略）则补全，否则保持原样。
输出JSON格式：{"intent":"意图","intent_confidence":0.0,"rewritten_query":"改写后的查询","explanation":"原因"}"""

        if history_text:
            user_prompt = f"""对话历史：
{history_text}

当前用户查询：{query}

请分析意图并决定是否需要改写。"""
        else:
            user_prompt = f"当前用户查询：{query}\n\n请分析意图。"

        try:
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ]
            response = self.llm.invoke(messages)
            result = self._parse_response(response.content)

            # 如果解析失败，使用默认值
            if result is None:
                logger.warning(f"LLM响应解析失败，使用默认意图: vector_retrieval")
                return RewrittenQuery(
                    original_query=query,
                    rewritten_query=query,
                    intent=QueryIntent.VECTOR_RETRIEVAL,
                    intent_confidence=0.5,
                    explanation="LLM响应解析失败，使用默认值",
                )

            # 确保 rewritten_query 不为空
            if not result.get("rewritten_query") or result["rewritten_query"].strip() == "":
                result["rewritten_query"] = query

            # 意图字符串转枚举
            intent = self._parse_intent(result.get("intent", ""))

            return RewrittenQuery(
                original_query=query,
                rewritten_query=result["rewritten_query"],
                intent=intent,
                intent_confidence=result.get("intent_confidence", 0.5),
                entities=result.get("entities", []),
                sql_hint=result.get("sql_hint"),
                is_multi_turn=is_multi_turn,
                explanation=result.get("explanation", ""),
            )

        except Exception as e:
            logger.error(f"查询改写失败: {e}")
            return RewrittenQuery(
                original_query=query,
                rewritten_query=query,
                intent=QueryIntent.VECTOR_RETRIEVAL,
                intent_confidence=0.5,
                explanation=f"异常，使用默认值: {e}",
            )

    def _quick_intent_check(self, query: str) -> Optional[QueryIntent]:
        """快速模式匹配意图"""
        q = query.strip().lower()

        # 问候
        greeting_patterns = [
            r"^(你好|hi|hello|嗨|hey|您好|你好啊|早上好|下午好|晚上好)",
            r"^(谢谢|感谢|多谢|thanks|thank)",
            r"^(再见|拜拜|bye|goodbye|下次见)",
        ]
        for pattern in greeting_patterns:
            if re.match(pattern, q):
                return QueryIntent.GREETING

        return None

    def _parse_intent(self, intent_str: str) -> QueryIntent:
        """解析意图字符串为枚举"""
        intent_map = {
            "structured_query": QueryIntent.STRUCTURED_QUERY,
            "vector_retrieval": QueryIntent.VECTOR_RETRIEVAL,
            "hybrid_query": QueryIntent.HYBRID_QUERY,
            "greeting": QueryIntent.GREETING,
            "clarification": QueryIntent.CLARIFICATION,
            "unknown": QueryIntent.UNKNOWN,
        }
        clean = intent_str.strip().lower().replace(" ", "_")
        return intent_map.get(clean, QueryIntent.VECTOR_RETRIEVAL)

    def _parse_response(self, content: str) -> Optional[Dict[str, Any]]:
        """解析LLM的JSON响应"""
        try:
            # 尝试提取 JSON 块
            json_match = re.search(r"\{.*\}", content, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
            # 尝试直接解析
            return json.loads(content)
        except (json.JSONDecodeError, AttributeError) as e:
            logger.warning(f"解析LLM响应失败: {e}, content={content[:200]}")
            return None

    def _format_history(self, history: Optional[List[Dict[str, str]]]) -> str:
        """格式化对话历史"""
        if not history:
            return ""
        parts = []
        for msg in history[-4:]:  # 最近2轮
            role = "用户" if msg.get("role") == "user" else "助手"
            parts.append(f"{role}: {msg.get('content', '')}")
        return "\n".join(parts)


# 全局实例
_query_rewriter: Optional[QueryRewriter] = None


def get_query_rewriter() -> QueryRewriter:
    global _query_rewriter
    if _query_rewriter is None:
        _query_rewriter = QueryRewriter()
    return _query_rewriter
