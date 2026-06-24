"""
幻觉检测与自纠正模块
检测LLM生成内容是否忠实于检索文档，并在检测到幻觉时进行自纠正
"""

from typing import List, Dict, Any, Optional
import json
import re
import logging

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from app.config import settings

logger = logging.getLogger(__name__)


class HallucinationCheckResult:
    """幻觉检测结果"""

    def __init__(
        self,
        is_hallucinated: bool,
        confidence: float,
        problematic_statements: Optional[List[str]] = None,
        unsupported_claims: Optional[List[str]] = None,
        corrected_answer: Optional[str] = None,
        score: int = 10,
        explanation: str = "",
    ):
        self.is_hallucinated = is_hallucinated
        self.confidence = confidence
        self.problematic_statements = problematic_statements or []
        self.unsupported_claims = unsupported_claims or []
        self.corrected_answer = corrected_answer
        self.score = score  # 0-10, 越高越好
        self.explanation = explanation

    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_hallucinated": self.is_hallucinated,
            "confidence": self.confidence,
            "problematic_statements": self.problematic_statements,
            "unsupported_claims": self.unsupported_claims,
            "corrected_answer": self.corrected_answer,
            "score": self.score,
        }


class HallucinationDetector:
    """幻觉检测器"""

    def __init__(self):
        self.llm = ChatOpenAI(
            api_key=settings.LLM_API_KEY,
            base_url=settings.LLM_API_BASE,
            model=settings.LLM_MODEL_NAME,
            temperature=0.0,
            max_tokens=1024,
        )
        self.threshold = settings.HALLUCINATION_CONFIDENCE_THRESHOLD

    def check_faithfulness(
        self,
        query: str,
        answer: str,
        context_docs: List[Dict[str, Any]],
    ) -> HallucinationCheckResult:
        """
        检测答案是否忠实于检索文档

        Args:
            query: 用户查询
            answer: 生成的答案
            context_docs: 检索到的文档列表

        Returns:
            检测结果
        """
        if not context_docs:
            return HallucinationCheckResult(
                is_hallucinated=True,
                confidence=0.9,
                score=0,
                explanation="没有任何检索文档可供验证，答案可能完全基于模型自身知识",
            )

        # 构建检测 prompt
        context_text = self._format_context(context_docs)

        system_prompt = """你是一个 RAG 答案忠实度审核员。你的任务是检查 AI 生成的答案是否严格基于提供的文档内容。

检查要点：
1. 答案中的每个事实性陈述是否都能在文档中找到明确依据
2. 是否存在文档中没有的信息（幻觉）
3. 是否存在对文档信息的曲解或过度推断
4. 引用的数据、数字、名称等是否与文档完全一致

请严格评审，JSON 格式输出：
{
    "is_hallucinated": true/false,
    "confidence": 0.0-1.0,
    "problematic_statements": ["有问题的陈述1", "有问题的陈述2"],
    "unsupported_claims": ["找不到依据的主张1"],
    "score": 0-10,
    "explanation": "评审说明"
}

评分标准：
- 9-10：完全忠实于文档，无任何幻觉
- 7-8：基本忠实，存在小瑕疵但不影响核心
- 5-6：部分忠实，存在一定程度的幻觉
- 0-4：严重的幻觉问题"""

        user_prompt = f"""用户问题：{query}

AI生成的答案：
{answer}

参考文档内容：
{context_text}

请评审答案是否忠实于文档内容。"""

        try:
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ]
            response = self.llm.invoke(messages)
            result = self._parse_response(response.content)

            if result is None:
                logger.warning("幻觉检测LLM响应解析失败，默认无幻觉")
                return HallucinationCheckResult(
                    is_hallucinated=False,
                    confidence=0.0,
                    score=8,
                    explanation="LLM响应解析失败，无法检测",
                )

            is_hallucinated = result.get("is_hallucinated", False)
            confidence = result.get("confidence", 0.0)
            score = result.get("score", 8)

            # 如果检测到幻觉且置信度高于阈值，尝试自纠正
            corrected_answer = None
            if is_hallucinated and confidence >= self.threshold:
                corrected_answer = self._self_correct(query, answer, context_docs, result)
                logger.info(f"检测到幻觉 (confidence={confidence:.2f})，执行自纠正")

            return HallucinationCheckResult(
                is_hallucinated=is_hallucinated,
                confidence=confidence,
                problematic_statements=result.get("problematic_statements", []),
                unsupported_claims=result.get("unsupported_claims", []),
                corrected_answer=corrected_answer,
                score=score,
                explanation=result.get("explanation", ""),
            )

        except Exception as e:
            logger.error(f"幻觉检测失败: {e}")
            return HallucinationCheckResult(
                is_hallucinated=False,
                confidence=0.0,
                score=8,
                explanation=f"检测异常: {e}",
            )

    def _self_correct(
        self,
        query: str,
        original_answer: str,
        context_docs: List[Dict[str, Any]],
        check_result: Dict[str, Any],
    ) -> str:
        """
        自纠正：基于文档重新生成准确的答案

        Args:
            query: 用户查询
            original_answer: 原始答案
            context_docs: 检索文档
            check_result: 检测结果

        Returns:
            纠正后的答案
        """
        context_text = self._format_context(context_docs)
        issues = check_result.get("problematic_statements", [])
        unsupported = check_result.get("unsupported_claims", [])

        system_prompt = """你是一个严谨的 RAG 答案修正助手。你需要基于提供的文档内容，重新生成一个完全忠实于文档的答案。

注意：
1. 只使用文档中明确包含的信息
2. 不要添加任何文档中没有的内容
3. 如果文档信息不足以回答问题，请明确说明
4. 修正原始答案中的所有错误
5. 保持回答简洁、准确"""

        issues_text = ""
        if issues:
            issues_text = "问题陈述：\n" + "\n".join(f"- {s}" for s in issues)
        if unsupported:
            issues_text += "\n\n无依据的主张：\n" + "\n".join(f"- {s}" for s in unsupported)

        user_prompt = f"""用户问题：{query}

原始答案中存在以下问题：
{issues_text}

参考文档内容：
{context_text}

请基于文档内容，给出修正后的准确答案。"""

        try:
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ]
            response = self.llm.invoke(messages)
            return response.content
        except Exception as e:
            logger.error(f"自纠正失败: {e}")
            return original_answer

    def _format_context(self, docs: List[Dict[str, Any]]) -> str:
        """格式化文档上下文"""
        parts = []
        for i, doc in enumerate(docs, 1):
            content = doc.get("content", "")
            source = doc.get("metadata", {}).get("source", f"来源{i}")
            parts.append(f"[文档{i}] ({source})\n{content[:500]}")
        return "\n\n".join(parts)

    def _parse_response(self, content: str) -> Optional[Dict[str, Any]]:
        """解析LLM响应"""
        try:
            json_match = re.search(r"\{.*\}", content, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
            return json.loads(content)
        except (json.JSONDecodeError, AttributeError) as e:
            logger.warning(f"解析LLM响应失败: {e}")
            return None


# 全局实例
_hallucination_detector: Optional[HallucinationDetector] = None


def get_hallucination_detector() -> HallucinationDetector:
    global _hallucination_detector
    if _hallucination_detector is None:
        _hallucination_detector = HallucinationDetector()
    return _hallucination_detector
