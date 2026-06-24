"""
聊天问答路由 - 增强版
支持意图识别、混合检索、幻觉检测、ReAct Agent
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import List, Optional
import uuid
import json

from app.schemas.requests import ChatRequest, FeedbackRequest
from app.schemas.responses import ChatResponse
from app.api.deps import get_db, get_agent, get_enhanced_agent
from app.agents.enhanced_rag_agent import EnhancedRAGAgent
from app.db.models import QueryLog
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/chat", response_model=ChatResponse, summary="智能问答接口(增强版)")
async def chat(
    request: ChatRequest,
    db: Session = Depends(get_db),
    agent: EnhancedRAGAgent = Depends(get_enhanced_agent),
):
    """
    智能问答接口 - 增强版

    完整管线：
    1. 意图识别 + 查询改写（多轮上下文理解）
    2. 路由决策（SQL / 向量 / 混合）
    3. 混合检索（向量 + BM25）+ RRF融合
    4. 重排序
    5. 答案生成
    6. 幻觉检测与自纠正
    7. ReAct Agent自动补全（检索不足时）
    8. 结构化答案 + 来源引用
    """
    try:
        session_id = request.session_id or str(uuid.uuid4())

        # 加载最近对话历史（用于多轮上下文理解）
        conversation_history = _load_recent_history(db, session_id)

        # 执行增强查询
        result = agent.query(
            request.query,
            session_id=session_id,
            conversation_history=conversation_history,
        )

        return ChatResponse(
            query=request.query,
            answer=result["answer"],
            retrieved_docs=result.get("retrieved_docs", []),
            intent_recognition_time=result.get("intent_recognition_time", 0),
            retrieval_time=result.get("retrieval_time", 0),
            rerank_time=result.get("rerank_time", 0),
            generation_time=result.get("generation_time", 0),
            hallucination_check_time=result.get("hallucination_check_time", 0),
            react_time=result.get("react_time", 0),
            total_time=result.get("total_time", 0),
            session_id=session_id,
            intent=result.get("intent"),
            intent_confidence=result.get("intent_confidence"),
            route=result.get("route"),
            rewritten_query=result.get("rewritten_query"),
            sql_query=result.get("sql_query"),
            sql_results=result.get("sql_results", []),
            answer_type=result.get("answer_type", "normal"),
            sources=result.get("sources", []),
            hallucination_check=result.get("hallucination_check"),
            react_used=result.get("react_used", False),
            react_steps=result.get("react_steps", []),
        )

    except Exception as e:
        logger.error(f"问答失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/chat/stream", summary="流式问答接口(增强版)")
async def chat_stream(
    request: ChatRequest,
    agent: EnhancedRAGAgent = Depends(get_enhanced_agent),
):
    """
    流式问答接口 - 增强版

    使用SSE实现流式输出，包含：
    - 管道信息事件 (info)
    - 检索文档事件 (docs)
    - 答案流事件 (answer)
    - 性能指标事件 (metrics)
    """
    try:
        return StreamingResponse(
            agent.query_stream(
                request.query,
                session_id=request.session_id,
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )
    except Exception as e:
        logger.error(f"流式问答失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/feedback", summary="反馈接口")
async def submit_feedback(
    request: FeedbackRequest,
    db: Session = Depends(get_db),
):
    """
    提交用户反馈

    用于改进系统性能和回答质量
    """
    try:
        query_log = db.query(QueryLog).filter(
            QueryLog.id == request.query_log_id
        ).first()

        if not query_log:
            raise HTTPException(status_code=404, detail="查询日志不存在")

        query_log.feedback = request.feedback
        db.commit()

        return {"message": "反馈提交成功", "query_log_id": request.query_log_id}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"反馈提交失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/history/{session_id}", summary="查询历史")
async def get_history(
    session_id: str,
    limit: int = 20,
    db: Session = Depends(get_db),
):
    """
    获取会话的查询历史

    返回指定会话的所有查询记录
    """
    try:
        logs = db.query(QueryLog).filter(
            QueryLog.session_id == session_id
        ).order_by(QueryLog.created_at.desc()).limit(limit).all()

        return {
            "session_id": session_id,
            "history": [
                {
                    "id": log.id,
                    "query": log.query,
                    "answer": log.answer,
                    "total_time": log.total_time,
                    "feedback": log.feedback,
                    "created_at": log.created_at.isoformat(),
                }
                for log in logs
            ],
        }

    except Exception as e:
        logger.error(f"获取历史失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ========== 辅助函数 ==========

def _load_recent_history(
    db: Session, session_id: str, limit: int = 5
) -> Optional[List[dict]]:
    """加载最近的对话历史（用于多轮上下文理解）"""
    try:
        logs = (
            db.query(QueryLog)
            .filter(QueryLog.session_id == session_id)
            .order_by(QueryLog.created_at.desc())
            .limit(limit)
            .all()
        )
        if not logs:
            return None

        history = []
        for log in reversed(logs):
            if log.query:
                history.append({"role": "user", "content": log.query})
            if log.answer:
                history.append({"role": "assistant", "content": log.answer})
        return history

    except Exception as e:
        logger.warning(f"加载对话历史失败: {e}")
        return None
