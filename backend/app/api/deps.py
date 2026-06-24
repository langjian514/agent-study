"""
依赖注入模块
"""

from typing import Generator, AsyncGenerator
from sqlalchemy.orm import Session
from app.db.mysql import get_mysql_manager
from app.core.cache import get_cache_manager
from app.core.vectorstore import get_vector_store_manager
from app.agents.rag_agent import get_rag_agent
from app.agents.enhanced_rag_agent import get_enhanced_rag_agent
import logging

logger = logging.getLogger(__name__)


def get_db() -> Generator[Session, None, None]:
    """获取数据库会话"""
    mysql_manager = get_mysql_manager()
    session = mysql_manager.SessionLocal()
    try:
        yield session
    except Exception as e:
        logger.error(f"数据库会话错误: {e}")
        session.rollback()
        raise
    finally:
        session.close()


async def get_async_db():
    """获取异步数据库会话"""
    mysql_manager = get_mysql_manager()
    async with mysql_manager.get_async_session() as session:
        yield session


def get_cache():
    """获取缓存管理器"""
    return get_cache_manager()


def get_vector_store():
    """获取向量存储管理器"""
    return get_vector_store_manager()


def get_agent():
    """获取RAG Agent"""
    return get_rag_agent()


def get_enhanced_agent():
    """获取增强版RAG Agent"""
    return get_enhanced_rag_agent()
