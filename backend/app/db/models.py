"""
MySQL数据库模型
使用SQLAlchemy ORM
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, ForeignKey, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship

Base = declarative_base()


# 统一状态枚举
DOCUMENT_STATUS_PENDING = "pending"
DOCUMENT_STATUS_PROCESSING = "processing"
DOCUMENT_STATUS_SUCCESS = "success"
DOCUMENT_STATUS_FAILED = "failed"


class Document(Base):
    """文档表"""
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    filename = Column(String(255), nullable=False, comment="文件名")
    file_path = Column(String(512), nullable=False, comment="文件存储路径")
    file_type = Column(String(50), nullable=False, comment="文件类型")
    file_size = Column(Integer, nullable=False, comment="文件大小(字节)")
    file_hash = Column(String(64), unique=True, nullable=False, comment="文件MD5哈希")

    # 文档元数据
    title = Column(String(255), comment="文档标题")
    author = Column(String(100), comment="作者")
    category = Column(String(100), comment="分类")
    tags = Column(JSON, comment="标签列表")

    # 处理状态
    status = Column(String(20), default=DOCUMENT_STATUS_PENDING, comment="处理状态")
    process_step = Column(String(50), comment="当前处理步骤: validate/extract_meta/extract_text/chunking")
    process_percent = Column(Integer, default=0, comment="处理进度 0-100")
    chunk_count = Column(Integer, default=0, comment="分块数量")
    fail_msg = Column(Text, comment="失败原因(详细)")
    error_message = Column(Text, comment="错误信息(兼容旧版)")

    # 时间戳
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间")

    # 关系
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Document(id={self.id}, filename='{self.filename}', status='{self.status}')>"


class DocumentChunk(Base):
    """文档分块表"""
    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, comment="文档ID")
    chunk_index = Column(Integer, nullable=False, comment="分块索引")
    content = Column(Text, nullable=False, comment="分块内容")
    content_hash = Column(String(64), nullable=False, comment="内容哈希")

    # 向量信息
    vector_id = Column(String(100), comment="Milvus中的向量ID")

    # 元数据
    chunk_metadata = Column(JSON, comment="分块元数据(页码、位置等)")

    # 时间戳
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")

    # 关系
    document = relationship("Document", back_populates="chunks")

    def __repr__(self):
        return f"<DocumentChunk(id={self.id}, document_id={self.document_id}, chunk_index={self.chunk_index})>"


class QueryLog(Base):
    """查询日志表"""
    __tablename__ = "query_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(100), nullable=False, comment="会话ID")
    query = Column(Text, nullable=False, comment="用户查询")
    answer = Column(Text, comment="系统回答")

    # 检索信息
    retrieved_docs = Column(JSON, comment="检索到的文档ID列表")
    reranked_docs = Column(JSON, comment="重排序后的文档ID列表")

    # 性能指标
    retrieval_time = Column(Integer, comment="检索耗时(毫秒)")
    rerank_time = Column(Integer, comment="重排序耗时(毫秒)")
    generation_time = Column(Integer, comment="生成耗时(毫秒)")
    total_time = Column(Integer, comment="总耗时(毫秒)")

    # 反馈
    feedback = Column(Integer, comment="用户反馈: 1-满意, 0-不满意")

    # 时间戳
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")

    def __repr__(self):
        return f"<QueryLog(id={self.id}, session_id='{self.session_id}')>"


class SystemConfig(Base):
    """系统配置表"""
    __tablename__ = "system_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    config_key = Column(String(100), unique=True, nullable=False, comment="配置键")
    config_value = Column(Text, comment="配置值")
    description = Column(String(255), comment="配置说明")
    is_active = Column(Boolean, default=True, comment="是否启用")
    created_at = Column(DateTime, default=datetime.now, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间")

    def __repr__(self):
        return f"<SystemConfig(key='{self.config_key}', value='{self.config_value}')>"
