"""
请求和响应模型
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from datetime import datetime


# ============ 请求模型 ============

class ChatRequest(BaseModel):
    """聊天请求"""
    query: str = Field(..., description="用户查询", min_length=1, max_length=1000)
    session_id: Optional[str] = Field(None, description="会话ID")
    stream: bool = Field(default=False, description="是否流式输出")
    top_k: int = Field(default=5, description="返回文档数量")
    
    class Config:
        json_schema_extra = {
            "example": {
                "query": "如何使用Python实现RAG系统？",
                "session_id": "session_123",
                "stream": False,
                "top_k": 5
            }
        }


class DocumentUploadRequest(BaseModel):
    """文档上传请求（元数据）"""
    filename: str = Field(..., description="文件名")
    title: Optional[str] = Field(None, description="文档标题")
    author: Optional[str] = Field(None, description="作者")
    category: Optional[str] = Field(None, description="分类")
    tags: Optional[List[str]] = Field(None, description="标签列表")


class DocumentQueryRequest(BaseModel):
    """文档查询请求"""
    document_id: Optional[int] = Field(None, description="文档ID")
    filename: Optional[str] = Field(None, description="文件名")
    status: Optional[str] = Field(None, description="状态")
    limit: int = Field(default=20, description="返回数量")
    offset: int = Field(default=0, description="偏移量")


class FeedbackRequest(BaseModel):
    """反馈请求"""
    query_log_id: int = Field(..., description="查询日志ID")
    feedback: int = Field(..., description="反馈: 1-满意, 0-不满意", ge=0, le=1)


