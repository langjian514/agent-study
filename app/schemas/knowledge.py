"""问答知识 Pydantic Schema"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4096)
    top_k: int = Field(default=5, ge=1, le=20)
    department: Optional[str] = None  # 权限过滤


class SourceItem(BaseModel):
    document_id: int
    document_title: str
    chunk_index: int
    content: str
    score: float


class QueryResponse(BaseModel):
    question: str
    answer: str
    sources: list[SourceItem]


class QAHistoryResponse(BaseModel):
    id: int
    question: str
    answer: str
    sources: Optional[str] = None
    feedback: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class FeedbackRequest(BaseModel):
    feedback: str = Field(..., pattern="^(like|dislike)$")


class PreSearchRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4096)
    top_k: int = Field(default=5, ge=1, le=20)
    department: Optional[str] = None
