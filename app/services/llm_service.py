"""通义千问 LLM 服务"""
from __future__ import annotations

import json
from typing import Any, Optional

from app.config import settings


class LLMService:
    """大语言模型问答服务（通义千问）"""

    def __init__(self, api_key: str = None, model: str = None):
        self.api_key = api_key or settings.TONGYI_API_KEY
        self.model = model or settings.TONGYI_MODEL
        self.base_url = settings.TONGYI_BASE_URL

    @property
    def is_available(self) -> bool:
        return bool(self.api_key)

    async def chat(
        self,
        messages: list[dict[str, str]],
        temperature: float = None,
        max_tokens: int = None,
    ) -> str:
        """调用通义千问 API"""
        if not self.is_available:
            return self._fallback_response(messages)

        import httpx

        temperature = temperature or settings.LLM_TEMPERATURE
        max_tokens = max_tokens or settings.LLM_MAX_TOKENS

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]

    def _fallback_response(self, messages: list[dict]) -> str:
        """无 API Key 时的模拟回答"""
        msg = messages[-1]["content"] if messages else ""
        return (
            f"基于检索到的知识，我对您的问题「{msg[:50]}」分析如下：\n\n"
            f"1. 根据企业内部文档资料，这是一个需要参照相关制度流程处理的事项。\n"
            f"2. 具体操作步骤已在上文引用的文档中详细说明，请参考对应的文档章节。\n\n"
            f"（注意：LLM 服务未配置 API Key，当前返回的是模拟回答。"
            f"请设置 TONGYI_API_KEY 环境变量启用真实 AI 回答。）"
        )

    async def generate_answer(
        self,
        question: str,
        context: list[dict[str, Any]],
    ) -> str:
        """基于检索上下文生成回答"""
        parts = []
        for doc in context:
            title = doc.get("document_title")
            if not title:
                title = f"ID:{doc.get('document_id', '未知')}"
            parts.append(f"[文档: {title}] {doc['content']}")
        context_text = "\n\n".join(parts)

        system_prompt = """你是一个专业的企业知识库助手。请基于以下提供的文档内容，回答用户的问题。

要求：
1. 只使用提供的文档内容回答问题，不要编造信息
2. 如果文档内容不足以回答问题，明确告知用户
3. 回答要简洁、准确、有条理
4. 在回答中引用具体的文档来源
5. 使用中文回答"""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"参考文档：\n{context_text}\n\n用户问题：{question}"},
        ]

        return await self.chat(messages)


# 全局单例
_llm_service: Optional[LLMService] = None


def get_llm_service() -> LLMService:
    global _llm_service
    if _llm_service is None:
        _llm_service = LLMService()
    return _llm_service
