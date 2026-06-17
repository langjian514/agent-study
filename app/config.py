"""应用配置模块"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # 应用基础配置
    APP_NAME: str = "企业智能问答知识库系统"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True

    # 路径配置
    BASE_DIR: Path = Path(__file__).resolve().parent.parent
    DATA_DIR: Path = BASE_DIR / "data"
    DOCUMENTS_DIR: Path = DATA_DIR / "documents"

    # 数据库 - SQLite 用于元数据
    DATABASE_URL: str = f"sqlite+aiosqlite:///{BASE_DIR.as_posix()}/data/knowledge.db"

    # 向量数据库 - Milvus
    MILVUS_HOST: str = os.getenv("MILVUS_HOST", "localhost")
    MILVUS_PORT: int = int(os.getenv("MILVUS_PORT", "19530"))
    MILVUS_COLLECTION: str = "knowledge_docs"
    MILVUS_DIMENSION: int = 768  # BGE-base-zh 向量维度

    # Redis 缓存
    REDIS_HOST: str = os.getenv("REDIS_HOST", "localhost")
    REDIS_PORT: int = int(os.getenv("REDIS_PORT", "6379"))
    REDIS_DB: int = 0
    REDIS_PASSWORD: Optional[str] = os.getenv("REDIS_PASSWORD", None)
    CACHE_TTL: int = 3600  # 缓存过期时间（秒）

    # 嵌入模型 - BGE
    EMBEDDING_MODEL: str = "BAAI/bge-base-zh-v1.5"
    EMBEDDING_BATCH_SIZE: int = 32
    EMBEDDING_DEVICE: str = "cpu"

    # 重排模型 - BGE-Reranker
    RERANKER_MODEL: str = "BAAI/bge-reranker-v2-m3"
    RERANKER_TOP_K: int = 5

    # BM25 检索
    BM25_TOP_K: int = 10

    # 向量检索
    VECTOR_SEARCH_TOP_K: int = 10
    VECTOR_SEARCH_SIMILARITY: str = "COSINE"

    # 混合检索权重
    HYBRID_WEIGHT_VECTOR: float = 0.6
    HYBRID_WEIGHT_BM25: float = 0.4

    # LLM - 通义千问
    TONGYI_API_KEY: Optional[str] = os.getenv("TONGYI_API_KEY", None)
    TONGYI_MODEL: str = "qwen-turbo"
    TONGYI_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    LLM_TEMPERATURE: float = 0.1
    LLM_MAX_TOKENS: int = 2048

    # JWT 认证
    SECRET_KEY: str = os.getenv("SECRET_KEY", "your-secret-key-change-in-production")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480  # 8小时

    # 文档解析
    MAX_FILE_SIZE: int = 50 * 1024 * 1024  # 50MB
    CHUNK_SIZE: int = 512
    CHUNK_OVERLAP: int = 64

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
