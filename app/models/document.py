"""文档与文档切片模型"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, func

from app.core.database import Base


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    title = Column(String(256), nullable=False)
    filename = Column(String(256), nullable=False)
    file_path = Column(String(512), nullable=False)
    file_type = Column(String(32), nullable=False)  # pdf, docx, txt, md
    file_size = Column(Integer, default=0)
    description = Column(Text, default="")
    status = Column(String(32), default="pending")  # pending, processing, ready, failed
    uploader_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    department = Column(String(128), default="")  # 所属部门（用于权限隔离）
    tags = Column(String(512), default="")  # 逗号分隔的标签
    chunk_count = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    chunk_index = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    embedding_id = Column(String(128), nullable=True)  # Milvus 中的向量 ID
