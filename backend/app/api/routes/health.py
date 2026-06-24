"""
Health check routes
"""

from fastapi import APIRouter
from datetime import datetime
from app.schemas.responses import HealthResponse
from app.config import settings
from app.db.mysql import get_mysql_manager
from app.db.milvus_db import get_milvus_manager
from app.core.cache import get_cache_manager
import logging
import asyncio

logger = logging.getLogger(__name__)

router = APIRouter()


async def _check_mysql() -> bool:
    """Check MySQL connection"""
    try:
        mysql_manager = get_mysql_manager()
        loop = asyncio.get_running_loop()
        await asyncio.wait_for(
            loop.run_in_executor(None, lambda: mysql_manager.engine.connect().close()),
            timeout=3.0
        )
        return True
    except asyncio.TimeoutError:
        logger.warning("MySQL health check timed out")
        return False
    except Exception as e:
        logger.warning(f"MySQL health check failed: {e}")
        return False


async def _check_milvus() -> bool:
    """Check Milvus connection"""
    try:
        milvus_manager = get_milvus_manager()
        loop = asyncio.get_running_loop()
        await asyncio.wait_for(
            loop.run_in_executor(None, lambda: milvus_manager.get_collection_stats()),
            timeout=3.0
        )
        return True
    except asyncio.TimeoutError:
        logger.warning("Milvus health check timed out")
        return False
    except Exception as e:
        logger.warning(f"Milvus health check failed: {e}")
        return False


async def _check_redis() -> bool:
    """Check Redis connection"""
    try:
        cache_manager = get_cache_manager()
        loop = asyncio.get_running_loop()
        await asyncio.wait_for(
            loop.run_in_executor(None, lambda: cache_manager.client.ping()),
            timeout=3.0
        )
        return True
    except asyncio.TimeoutError:
        logger.warning("Redis health check timed out")
        return False
    except Exception as e:
        logger.warning(f"Redis health check failed: {e}")
        return False


@router.get("/health", response_model=HealthResponse, summary="Health check")
async def health_check():
    """
    Check system health status
    Returns connection status of each service
    """
    # Concurrently check all services
    mysql_ok, milvus_ok, redis_ok = await asyncio.gather(
        _check_mysql(),
        _check_milvus(),
        _check_redis(),
    )

    services = {
        "mysql": mysql_ok,
        "milvus": milvus_ok,
        "redis": redis_ok,
    }

    all_healthy = all(services.values())
    status = "healthy" if all_healthy else "degraded"

    return HealthResponse(
        status=status,
        version=settings.APP_VERSION,
        services=services,
        timestamp=datetime.now()
    )


@router.get("/stats", summary="System statistics")
async def get_stats():
    """
    Get system statistics
    Returns document count, query count, and performance metrics
    """
    from sqlalchemy import func
    from app.db.models import Document, QueryLog
    from app.db.mysql import get_mysql_manager

    mysql_manager = get_mysql_manager()
    loop = asyncio.get_running_loop()

    def _do_stats():
        session = mysql_manager.SessionLocal()
        try:
            total_docs = session.query(func.count(Document.id)).scalar() or 0
            total_chunks = session.query(func.sum(Document.chunk_count)).scalar() or 0
            total_queries = session.query(func.count(QueryLog.id)).scalar() or 0

            # Calculate average performance metrics
            avg_retrieval = session.query(func.avg(QueryLog.retrieval_time)).scalar() or 0
            avg_generation = session.query(func.avg(QueryLog.generation_time)).scalar() or 0
            avg_total = session.query(func.avg(QueryLog.total_time)).scalar() or 0

            return {
                "total_documents": total_docs,
                "total_chunks": total_chunks,
                "total_queries": total_queries,
                "avg_retrieval_time": round(float(avg_retrieval), 2),
                "avg_generation_time": round(float(avg_generation), 2),
                "avg_total_time": round(float(avg_total), 2),
            }
        finally:
            session.close()

    try:
        db_stats = await asyncio.wait_for(
            loop.run_in_executor(None, _do_stats),
            timeout=5.0
        )
    except Exception as e:
        logger.warning(f"Failed to get database stats: {e}")
        db_stats = {
            "total_documents": 0,
            "total_chunks": 0,
            "total_queries": 0,
            "avg_retrieval_time": 0,
            "avg_generation_time": 0,
            "avg_total_time": 0,
        }

    # Get vector count
    vector_count = 0
    try:
        milvus_manager = get_milvus_manager()
        stats = await asyncio.wait_for(
            loop.run_in_executor(None, milvus_manager.get_collection_stats),
            timeout=3.0
        )
        vector_count = stats.get("num_entities", 0)
    except Exception:
        pass

    # Get recent queries for frontend display
    recent_queries = []
    try:
        from app.db.models import QueryLog
        session = mysql_manager.SessionLocal()
        try:
            logs = session.query(QueryLog).order_by(QueryLog.created_at.desc()).limit(10).all()
            for log in logs:
                recent_queries.append({
                    "id": log.id,
                    "query": log.query[:100] if log.query else "",
                    "total_time": log.total_time or 0,
                    "feedback": log.feedback,
                    "created_at": log.created_at.isoformat() if log.created_at else None,
                })
        finally:
            session.close()
    except Exception as e:
        logger.warning(f"Failed to get recent queries: {e}")

    return {
        **db_stats,
        "vector_count": vector_count,
        "recent_queries": recent_queries,
    }
