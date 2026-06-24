"""
FastAPI entry point - Agentic RAG System
"""

import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import logging
import sys

from app.config import settings
from app.api.routes import health, chat, documents
from app.db.mysql import get_mysql_manager
from app.db.milvus_db import get_milvus_manager
from app.core.cache import get_cache_manager
from app.core.vectorstore import get_vector_store_manager
from app.api.routes.documents import cleanup_zombie_docs

# Logging config
logging.basicConfig(
    level=logging.INFO if not settings.DEBUG else logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)

# Filter out health check access logs to reduce log storage pressure
class HealthCheckFilter(logging.Filter):
    def filter(self, record):
        msg = record.getMessage()
        if '"GET /api/v1/health' in msg or '"GET /api/v1/stats' in msg:
            return False
        return True

logging.getLogger("uvicorn.access").addFilter(HealthCheckFilter())

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle management"""
    logger.info("Initializing system...")

    try:
        mysql_manager = get_mysql_manager()
        mysql_manager.create_tables()
        logger.info("MySQL initialized")

        milvus_manager = get_milvus_manager()
        milvus_manager.connect()
        milvus_manager.create_collection()
        milvus_manager.load_collection()
        logger.info("Milvus initialized")

        cache_manager = get_cache_manager()
        cache_manager.connect()
        logger.info("Redis initialized")

        vector_store_manager = get_vector_store_manager()
        vector_store_manager.initialize()
        logger.info("Vector store initialized")

        # Preload embedding model
        from app.core.embedding import get_embedding_manager
        get_embedding_manager().load_model()
        logger.info("Embedding model loaded")

        # Preload reranker model
        from app.core.reranker import get_reranker_manager
        get_reranker_manager().load_model()
        logger.info("Reranker model loaded")

        # Build BM25 index from DB at startup (single build, incremental updates later)
        from app.core.hybrid_search import get_hybrid_search_manager
        get_hybrid_search_manager().initialize()
        logger.info("BM25 index initialized")

        logger.info("System initialization complete, service started")

    except Exception as e:
        logger.error(f"System initialization failed: {e}")
        raise

    yield

    logger.info("Shutting down system...")
    try:
        await mysql_manager.close()
        logger.info("MySQL connection closed")
        milvus_manager.disconnect()
        logger.info("Milvus connection closed")
        cache_manager.disconnect()
        logger.info("Redis connection closed")
        logger.info("System shut down")
    except Exception as e:
        logger.error(f"System shutdown failed: {e}")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Enterprise RAG System for Software Engineering Documents",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix=settings.API_PREFIX, tags=["System"])
app.include_router(chat.router, prefix=settings.API_PREFIX, tags=["Chat"])
app.include_router(documents.router, prefix=f"{settings.API_PREFIX}/documents", tags=["Documents"])


@app.get("/", summary="Root")
async def root():
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "description": "Enterprise RAG System",
        "docs": "/docs",
        "api": settings.API_PREFIX
    }


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    logger.error(f"Global exception: {exc}")
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal Server Error",
            "message": str(exc),
            "detail": None
        }
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level="info",
    )
