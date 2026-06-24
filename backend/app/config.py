"""
配置管理模块
使用pydantic-settings管理环境变量和配置
"""

from typing import Optional
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """应用配置"""

    # 应用配置
    APP_NAME: str = "Agentic RAG System"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"

    # 大模型配置 - Qwen
    LLM_API_KEY: str
    LLM_API_BASE: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    LLM_MODEL_NAME: str = "qwen-plus"
    LLM_TEMPERATURE: float = 0.7
    LLM_MAX_TOKENS: int = 2048
    LLM_TIMEOUT: int = 120

    # Embedding配置 - BGE-M3
    EMBEDDING_MODEL_NAME: str = "BAAI/bge-m3"
    EMBEDDING_DEVICE: str = "cpu"
    EMBEDDING_BATCH_SIZE: int = 32

    # 向量数据库 - Milvus
    MILVUS_HOST: str = "localhost"
    MILVUS_PORT: int = 19530
    MILVUS_COLLECTION_NAME: str = "rag_documents"
    MILVUS_EMBEDDING_DIM: int = 1024

    # MySQL配置
    MYSQL_HOST: str = "localhost"
    MYSQL_PORT: int = 3306
    MYSQL_USER: str = "root"
    MYSQL_PASSWORD: str
    MYSQL_DATABASE: str = "rag_system"

    # Redis配置
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_PASSWORD: Optional[str] = None
    REDIS_DB: int = 0
    CACHE_EXPIRE_SECONDS: int = 3600

    # 重排序配置 - BGE-Reranker-v2-m3
    RERANKER_MODEL_NAME: str = "BAAI/bge-reranker-v2-m3"
    RERANKER_DEVICE: str = "cpu"
    RERANKER_TOP_K: int = 5

    # 文档处理配置
    CHUNK_SIZE: int = 512
    CHUNK_OVERLAP: int = 50
    MAX_FILE_SIZE: int = 10 * 1024 * 1024
    ALLOWED_EXTENSIONS: set = {".pdf", ".docx", ".doc", ".txt", ".md"}

    # 文件上传路径
    UPLOAD_DIR: str = "./uploads"

    # 增强 RAG 管道配置
    ENABLE_INTENT_ROUTING: bool = True
    ENABLE_QUERY_REWRITE: bool = True
    ENABLE_HYBRID_SEARCH: bool = True
    BM25_TOP_K: int = 10
    HYBRID_FUSION_ALPHA: float = 0.5
    ENABLE_HALLUCINATION_CHECK: bool = True
    HALLUCINATION_CONFIDENCE_THRESHOLD: float = 0.6
    ENABLE_REACT_AGENT: bool = True
    REACT_AGENT_MAX_ITERATIONS: int = 5
    ENABLE_STRUCTURED_ANSWER: bool = True

    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """获取配置单例"""
    return Settings()


# 便捷访问
settings = get_settings()
