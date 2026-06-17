"""知识问答 API"""
from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.core.deps import get_current_user_optional
from app.models.document import Document
from app.models.knowledge import QAHistory
from app.models.user import User
from app.schemas.knowledge import (
    FeedbackRequest,
    PreSearchRequest,
    QAHistoryResponse,
    QueryRequest,
    QueryResponse,
    SourceItem,
)
from app.services.cache_service import get_cache_service
from app.services.llm_service import get_llm_service
from app.services.retrieval_service import get_retrieval_service

router = APIRouter(prefix="/api/v1/knowledge", tags=["知识问答"])


@router.post("/query", response_model=QueryResponse)
async def query_knowledge(
    request: QueryRequest,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_async_session),
):
    """智能问答"""
    department = request.department
    if current_user and current_user.role not in ("admin", "doc_admin"):
        department = current_user.department

    cache = get_cache_service()
    cache_key = cache.make_key("qa", request.question, str(department or "all"))

    cached = await cache.get(cache_key)
    if cached:
        return QueryResponse(**cached)

    # 1. 混合检索
    retrieval = get_retrieval_service()
    search_results = retrieval.hybrid_search(
        query=request.question,
        top_k=request.top_k,
        department=department,
    )

    # 2. 获取文档信息
    doc_ids = list(set(r["document_id"] for r in search_results))
    docs = {}
    if doc_ids:
        result = await db.execute(
            select(Document).where(Document.id.in_(doc_ids))
        )
        docs = {d.id: d for d in result.scalars().all()}

    # 3. 构建来源
    sources = []
    for r in search_results:
        doc_info = docs.get(r["document_id"])
        sources.append(SourceItem(
            document_id=r["document_id"],
            document_title=doc_info.title if doc_info else f"文档ID:{r['document_id']}",
            chunk_index=r.get("chunk_id", 0),
            content=r["content"][:500],
            score=r["score"],
        ))

    # 4. LLM 生成回答
    llm = get_llm_service()
    context = [
        {
            "document_id": r["document_id"],
            "document_title": docs.get(r["document_id"], Document()).title or f"文档ID:{r['document_id']}",
            "content": r["content"],
        }
        for r in search_results
    ]
    answer = await llm.generate_answer(request.question, context)

    # 5. 保存历史
    qa = QAHistory(
        user_id=current_user.id if current_user else None,
        question=request.question,
        answer=answer,
        sources=json.dumps([s.model_dump() for s in sources], ensure_ascii=False),
    )
    db.add(qa)
    await db.flush()

    response = QueryResponse(
        question=request.question,
        answer=answer,
        sources=sources,
    )

    await cache.set(cache_key, response.model_dump())

    return response


@router.post("/pre-search", response_model=list[SourceItem])
async def pre_search(
    request: PreSearchRequest,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_async_session),
):
    """预检索（不生成回答，仅返回匹配的文档片段）"""
    department = request.department
    if current_user and current_user.role not in ("admin", "doc_admin"):
        department = current_user.department

    retrieval = get_retrieval_service()
    search_results = retrieval.pre_search(
        query=request.question,
        top_k=request.top_k,
        department=department,
    )

    doc_ids = list(set(r["document_id"] for r in search_results))
    docs = {}
    if doc_ids:
        result = await db.execute(
            select(Document).where(Document.id.in_(doc_ids))
        )
        docs = {d.id: d for d in result.scalars().all()}

    sources = []
    for r in search_results:
        doc_info = docs.get(r["document_id"])
        sources.append(SourceItem(
            document_id=r["document_id"],
            document_title=doc_info.title if doc_info else f"文档ID:{r['document_id']}",
            chunk_index=r.get("chunk_id", 0),
            content=r["content"][:500],
            score=r["score"],
        ))
    return sources


@router.get("/history", response_model=list[QAHistoryResponse])
async def get_history(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_async_session),
):
    """获取问答历史"""
    query = select(QAHistory).order_by(desc(QAHistory.created_at)).limit(limit)
    if current_user:
        query = query.where(QAHistory.user_id == current_user.id)
    result = await db.execute(query)
    return result.scalars().all()


@router.post("/history/{history_id}/feedback")
async def add_feedback(
    history_id: int,
    request: FeedbackRequest,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_async_session),
):
    """问答反馈"""
    result = await db.execute(
        select(QAHistory).where(QAHistory.id == history_id)
    )
    qa = result.scalar_one_or_none()
    if not qa:
        raise HTTPException(status_code=404, detail="问答记录不存在")

    if current_user and qa.user_id and qa.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="无权操作")

    qa.feedback = request.feedback
    db.add(qa)
    return {"message": "反馈已提交"}


@router.get("/stats")
async def get_stats(db: AsyncSession = Depends(get_async_session)):
    """知识库统计"""
    doc_count = (await db.execute(select(func.count(Document.id)))).scalar() or 0
    qa_count = (await db.execute(select(func.count(QAHistory.id)))).scalar() or 0
    ready_docs = (await db.execute(
        select(func.count(Document.id)).where(Document.status == "ready")
    )).scalar() or 0
    return {
        "total_documents": doc_count,
        "ready_documents": ready_docs,
        "total_queries": qa_count,
    }
