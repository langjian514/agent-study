"""
MySQL数据库管理
"""

from typing import Optional
from contextlib import asynccontextmanager
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import sessionmaker, Session
from app.config import settings
from app.db.models import Base
import logging

logger = logging.getLogger(__name__)


class MySQLManager:
    """MySQL数据库管理器"""
    
    def __init__(self):
        # 构建数据库连接URL
        self.database_url = (
            f"mysql+pymysql://{settings.MYSQL_USER}:{settings.MYSQL_PASSWORD}"
            f"@{settings.MYSQL_HOST}:{settings.MYSQL_PORT}/{settings.MYSQL_DATABASE}"
            f"?charset=utf8mb4"
        )
        
        self.async_database_url = (
            f"mysql+aiomysql://{settings.MYSQL_USER}:{settings.MYSQL_PASSWORD}"
            f"@{settings.MYSQL_HOST}:{settings.MYSQL_PORT}/{settings.MYSQL_DATABASE}"
            f"?charset=utf8mb4"
        )
        
        # 同步引擎
        self.engine = create_engine(
            self.database_url,
            pool_pre_ping=True,
            pool_size=10,
            max_overflow=20,
            echo=settings.DEBUG
        )
        
        # 异步引擎
        self.async_engine = create_async_engine(
            self.async_database_url,
            pool_pre_ping=True,
            pool_size=10,
            max_overflow=20,
            echo=settings.DEBUG
        )
        
        # 会话工厂
        self.SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine
        )
        
        self.AsyncSessionLocal = async_sessionmaker(
            bind=self.async_engine,
            class_=AsyncSession,
            expire_on_commit=False
        )
    
    def create_tables(self):
        """创建所有表"""
        Base.metadata.create_all(bind=self.engine)
        logger.info("数据库表创建成功")
    
    def drop_tables(self):
        """删除所有表"""
        Base.metadata.drop_all(bind=self.engine)
        logger.info("数据库表删除成功")
    
    def get_session(self) -> Session:
        """获取同步会话"""
        session = self.SessionLocal()
        try:
            return session
        finally:
            session.close()
    
    @asynccontextmanager
    async def get_async_session(self):
        """获取异步会话"""
        session = self.AsyncSessionLocal()
        try:
            yield session
            await session.commit()
        except Exception as e:
            await session.rollback()
            logger.error(f"数据库会话错误: {e}")
            raise
        finally:
            await session.close()
    
    async def close(self):
        """关闭数据库连接"""
        await self.async_engine.dispose()
        self.engine.dispose()
        logger.info("数据库连接已关闭")


# 全局实例
mysql_manager: Optional[MySQLManager] = None


def get_mysql_manager() -> MySQLManager:
    """获取MySQL管理器实例"""
    global mysql_manager
    if mysql_manager is None:
        mysql_manager = MySQLManager()
    return mysql_manager