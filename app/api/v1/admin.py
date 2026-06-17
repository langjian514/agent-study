"""管理后台 API"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.database import init_db
from app.core.deps import require_admin
from app.models.user import User

router = APIRouter(prefix="/api/v1/admin", tags=["管理后台"])


@router.post("/init-db")
async def initialize_database(
    _: User = Depends(require_admin),
):
    """初始化数据库表"""
    init_db()
    return {"message": "数据库初始化完成"}


@router.get("/health")
async def health_check():
    """健康检查"""
    return {
        "status": "ok",
        "message": "企业智能问答知识库系统运行正常",
    }
