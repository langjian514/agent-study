"""数据库初始化与管理"""
from __future__ import annotations

from pathlib import Path
from typing import AsyncGenerator

from sqlalchemy import create_engine, event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    pass


# SQLite 同步引擎（用于初始化）
_sync_db_url = settings.DATABASE_URL.replace("sqlite+aiosqlite:///", "sqlite:///")
sync_engine = create_engine(
    _sync_db_url,
    connect_args={"check_same_thread": False, "timeout": 30},
)

# 启用 WAL 模式提升并发性能
@event.listens_for(sync_engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=30000")
    cursor.close()


# SQLite 异步引擎
async_engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    connect_args={"check_same_thread": False, "timeout": 30},
)

AsyncSessionLocal = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

SyncSessionLocal = sessionmaker(
    sync_engine,
    expire_on_commit=False,
)


async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


def init_db():
    """初始化数据库表"""
    from app.models.user import User  # noqa: F401
    from app.models.document import Document, DocumentChunk  # noqa: F401
    from app.models.knowledge import QAHistory  # noqa: F401

    Base.metadata.create_all(bind=sync_engine)


def drop_db():
    """删除所有表（危险操作）"""
    from app.models.user import User  # noqa: F401
    from app.models.document import Document, DocumentChunk  # noqa: F401
    from app.models.knowledge import QAHistory  # noqa: F401

    Base.metadata.drop_all(bind=sync_engine)
