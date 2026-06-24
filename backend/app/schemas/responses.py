"""
响应模型
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from datetime import datetime


class ChatResponse(BaseModel):
    """聊天响应"""
    query: str = Field(..., description="用户查询")
    answer: str = Field(..., description="系统回答")
    retrieved_docs: List[Dict[str, Any]] = Field(default_factory=list, description="检索到的文档")

    # 检索性能指标
    intent_recognition_time: int = Field(default=0, description="意图识别耗时(ms)")
    retrieval_time: int = Field(default=0, description="检索耗时(ms)")
    rerank_time: int = Field(default=0, description="重排序耗时(ms)")
    generation_time: int = Field(default=0, description="生成耗时(ms)")
    hallucination_check_time: int = Field(default=0, description="幻觉检测耗时(ms)")
    react_time: int = Field(default=0, description="ReAct耗时(ms)")
    total_time: int = Field(default=0, description="总耗时(ms)")

    session_id: Optional[str] = Field(None, description="会话ID")

    # 增强管道信息
    intent: Optional[str] = Field(None, description="识别到的意图")
    intent_confidence: Optional[float] = Field(None, description="意图置信度")
    route: Optional[str] = Field(None, description="检索路由")
    rewritten_query: Optional[str] = Field(None, description="改写后的查询")
    sql_query: Optional[str] = Field(None, description="执行的SQL语句")
    sql_results: List[Dict[str, Any]] = Field(default_factory=list, description="SQL查询结果")
    answer_type: str = Field(default="normal", description="答案类型: normal/corrected/react_corrected/greeting")
    sources: List[Dict[str, Any]] = Field(default_factory=list, description="来源引用")
    hallucination_check: Optional[Dict[str, Any]] = Field(None, description="幻觉检测结果")
    react_used: bool = Field(default=False, description="是否使用了ReAct")
    react_steps: List[Dict[str, Any]] = Field(default_factory=list, description="ReAct步骤")

    class Config:
        json_schema_extra = {
            "example": {
                "query": "如何使用Python实现RAG系统？",
                "answer": "RAG系统实现需要...",
                "retrieved_docs": [],
                "intent": "vector_retrieval",
                "route": "vector_only",
                "rewritten_query": "如何使用Python实现RAG检索增强生成系统",
                "intent_recognition_time": 200,
                "retrieval_time": 100,
                "rerank_time": 50,
                "generation_time": 200,
                "hallucination_check_time": 300,
                "react_time": 0,
                "total_time": 850,
                "session_id": "session_123",
                "sources": [{"index": 1, "document_id": 1, "score": 0.95}],
                "answer_type": "normal",
                "react_used": False,
            }
        }


class DocumentUploadResponse(BaseModel):
    """文档上传响应"""
    document_id: int = Field(..., description="文档ID")
    filename: str = Field(..., description="文件名")
    file_hash: str = Field(..., description="文件哈希")
    status: str = Field(..., description="处理状态")
    chunk_count: int = Field(default=0, description="分块数量")
    message: str = Field(default="文档上传成功", description="消息")


class DocumentInfoResponse(BaseModel):
    """文档信息响应"""
    id: int
    filename: str
    file_type: str
    file_size: int
    title: Optional[str]
    author: Optional[str]
    category: Optional[str]
    tags: Optional[List[str]]
    status: str
    process_step: Optional[str] = None
    process_percent: int = 0
    chunk_count: int
    fail_msg: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class DocumentListResponse(BaseModel):
    """文档列表响应"""
    total: int = Field(..., description="总数")
    documents: List[DocumentInfoResponse] = Field(default_factory=list, description="文档列表")


class SystemStatsResponse(BaseModel):
    """系统统计响应"""
    total_documents: int = Field(default=0, description="文档总数")
    total_chunks: int = Field(default=0, description="分块总数")
    total_queries: int = Field(default=0, description="查询总数")
    vector_count: int = Field(default=0, description="向量数量")
    cache_hit_rate: float = Field(default=0.0, description="缓存命中率")


class HealthResponse(BaseModel):
    """健康检查响应"""
    status: str = Field(default="healthy", description="状态")
    version: str = Field(..., description="版本")
    services: Dict[str, bool] = Field(default_factory=dict, description="服务状态")
    timestamp: datetime = Field(default_factory=datetime.now, description="时间戳")


class ErrorResponse(BaseModel):
    """错误响应"""
    error: str = Field(..., description="错误类型")
    message: str = Field(..., description="错误消息")
    detail: Optional[str] = Field(None, description="详细信息")
