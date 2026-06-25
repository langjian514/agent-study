"""
文档管理路由 - 含4步处理流程
"""

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from typing import List, Optional, Dict
import os
import hashlib
import logging
import asyncio
from datetime import datetime, timedelta

from app.schemas.responses import (
    DocumentUploadResponse, DocumentInfoResponse, DocumentListResponse
)
from app.schemas.requests import DocumentQueryRequest
from app.api.deps import get_db, get_vector_store
from app.db.models import (
    Document, DocumentChunk,
    DOCUMENT_STATUS_PENDING, DOCUMENT_STATUS_PROCESSING,
    DOCUMENT_STATUS_SUCCESS, DOCUMENT_STATUS_FAILED
)
from app.processors.document_processor import (
    get_document_processor, DocumentProcessor,
    PROCESS_TIMEOUT, STEP_LABELS, STEP_PERCENT,
)
from app.core.vectorstore import VectorStoreManager
from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter()

# 存储正在处理的任务，用于超时检测
_running_tasks: Dict[int, asyncio.Task] = {}


async def _process_with_timeout(
    doc_id: int, file_path: str, metadata: dict,
    vector_store: VectorStoreManager,
):
    """带超时的文档处理（使用独立db会话，避免请求级会话关闭）"""
    from app.db.mysql import get_mysql_manager
    mgr = get_mysql_manager()
    db = mgr.SessionLocal()
    try:
        document = db.query(Document).filter(Document.id == doc_id).first()
        if not document:
            return

        processor = get_document_processor()

        def status_cb(did: int, step: str, percent: int, msg: str):
            """进度回调：用当前db会话更新状态"""
            nonlocal document
            document.process_step = step
            document.process_percent = percent
            document.fail_msg = msg
            try:
                db.commit()
            except Exception:
                db.rollback()

        # 在子线程中运行同步处理
        loop = asyncio.get_event_loop()

        chunks = await asyncio.wait_for(
            loop.run_in_executor(
                None,
                lambda: processor.process_document(
                    file_path, doc_id, metadata, status_cb
                ),
            ),
            timeout=PROCESS_TIMEOUT,
        )

        # 处理成功——向量生成+Milvus入库+DB入库也在线程池跑
        if chunks:
            def _finalize(did: int, chks: list, doc: Any, vs: VectorStoreManager, session: Any):
                """在子线程中执行嵌入+入库（含Milvus回滚补偿）"""
                vector_ids: list = []
                try:
                    # 步骤A：生成向量并写入Milvus
                    vector_ids = vs.add_documents(did, chks)

                    # 步骤B：写入MySQL分块记录
                    doc.status = DOCUMENT_STATUS_SUCCESS
                    doc.chunk_count = len(chks)
                    doc.process_step = "chunking"
                    doc.process_percent = 100
                    doc.fail_msg = None
                    for i, chunk in enumerate(chks):
                        doc_chunk = DocumentChunk(
                            document_id=did, chunk_index=i,
                            content=chunk["content"],
                            content_hash=hashlib.md5(chunk["content"].encode("utf-8")).hexdigest(),
                            vector_id=vector_ids[i],
                            chunk_metadata=chunk.get("metadata"),
                        )
                        session.add(doc_chunk)
                    session.commit()
                    logger.info(f"[DOC:{did}] 处理成功: {len(chks)} 块, {len(vector_ids)} 向量")

                except Exception:
                    # 补偿：步骤A成功但步骤B失败时，回滚Milvus已写入的向量
                    if vector_ids:
                        try:
                            vs.delete_document(did)
                            logger.warning(
                                f"[DOC:{did}] Milvus回滚成功: {len(vector_ids)} 向量已删除"
                            )
                        except Exception as cleanup_err:
                            logger.error(
                                f"[DOC:{did}] Milvus回滚失败，产生数据孤岛: {cleanup_err}"
                            )
                    raise
            await asyncio.wait_for(
                loop.run_in_executor(
                    None, _finalize, doc_id, chunks, document, vector_store, db
                ),
                timeout=PROCESS_TIMEOUT,
            )
        else:
            document.status = DOCUMENT_STATUS_FAILED
            document.fail_msg = "文档内容为空"
            db.commit()

    except asyncio.TimeoutError:
        document.status = DOCUMENT_STATUS_FAILED
        document.fail_msg = "处理超时（300s）"
        document.process_step = "timeout"
        db.commit()
        logger.error(f"[DOC:{doc_id}] 处理超时")
        get_document_processor().cancel_process(doc_id)

    except Exception as e:
        error_msg = str(e)
        if "OOM" in error_msg or "memory" in error_msg.lower() or "CUDA out of memory" in error_msg:
            error_msg = "系统资源不足，请稍后重试"
        document.status = DOCUMENT_STATUS_FAILED
        document.fail_msg = error_msg
        document.process_step = "failed"
        db.commit()
        logger.error(f"[DOC:{doc_id}] 处理失败: {error_msg}")

    finally:
        db.close()
        _running_tasks.pop(doc_id, None)


# ---------- 定时清理任务 ----------

async def cleanup_zombie_docs():
    """定时清理 10min 以上 processing 状态的僵尸文档"""
    while True:
        await asyncio.sleep(300)  # 5分钟
        try:
            from app.db.mysql import get_mysql_manager
            mgr = get_mysql_manager()
            session = mgr.SessionLocal()
            try:
                cutoff = datetime.now() - timedelta(minutes=10)
                zombies = session.query(Document).filter(
                    Document.status == DOCUMENT_STATUS_PROCESSING,
                    Document.updated_at < cutoff,
                ).all()
                for doc in zombies:
                    doc.status = DOCUMENT_STATUS_FAILED
                    doc.fail_msg = "处理超时（僵尸文档）"
                    doc.process_step = "timeout"
                    logger.warning(f"[DOC:{doc.id}] 僵尸文档标记失败")
                session.commit()
                if zombies:
                    logger.info(f"清理 {len(zombies)} 个僵尸文档")
            finally:
                session.close()
        except Exception as e:
            logger.error(f"清理僵尸文档失败: {e}")


# ---------- 路由 ----------

@router.post("/upload", response_model=DocumentUploadResponse, summary="上传文档")
async def upload_document(
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    author: Optional[str] = Form(None),
    category: Optional[str] = Form(None),
    tags: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
):
    """上传文档（异步4步处理）"""
    try:
        processor = get_document_processor()
        is_valid, error_msg = processor.validate_file(file.filename, file.size)
        if not is_valid:
            raise HTTPException(status_code=400, detail=error_msg)

        file_content = await file.read()
        file_path, file_hash = processor.save_upload_file(file_content, file.filename)

        # 检查重复
        existing = db.query(Document).filter(Document.file_hash == file_hash).first()
        if existing:
            processor.cleanup_file(file_path)
            raise HTTPException(status_code=400, detail=f"文档已存在: {existing.filename}")

        # 创建文档记录
        document = Document(
            filename=file.filename, file_path=file_path,
            file_type=processor.get_file_type(file.filename),
            file_size=file.size, file_hash=file_hash,
            title=title, author=author, category=category,
            tags=tags.split(",") if tags else None,
            status=DOCUMENT_STATUS_PENDING, process_step="pending",
            process_percent=0,
        )
        db.add(document)
        db.commit()
        db.refresh(document)

        # 启动异步处理（不传db——任务自己管理会话）
        metadata = {"title": title, "author": author, "category": category}
        task = asyncio.create_task(_process_with_timeout(
            document.id, file_path, metadata, vector_store
        ))
        _running_tasks[document.id] = task

        return DocumentUploadResponse(
            document_id=document.id, filename=file.filename,
            file_hash=file_hash, status=DOCUMENT_STATUS_PROCESSING,
            chunk_count=0, message="文档上传成功，正在处理",
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[UPLOAD] 文档上传失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{doc_id}/reprocess", summary="重新解析文档")
async def reprocess_document(
    doc_id: int,
    db: Session = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
):
    """重新解析文档（仅对 failed / timeout 状态可用）"""
    document = db.query(Document).filter(Document.id == doc_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="文档不存在")

    if document.status not in (DOCUMENT_STATUS_FAILED,):
        raise HTTPException(status_code=400, detail="仅失败状态的文档可重新解析")

    if not document.file_path or not os.path.exists(document.file_path):
        raise HTTPException(status_code=400, detail="文件不存在，无法重新解析")

    # 清理旧数据
    vector_store.delete_document(doc_id)
    db.query(DocumentChunk).filter(DocumentChunk.document_id == doc_id).delete()

    # 重置状态
    document.status = DOCUMENT_STATUS_PROCESSING
    document.process_step = "pending"
    document.process_percent = 0
    document.chunk_count = 0
    document.fail_msg = None
    document.error_message = None
    db.commit()

    # 启动异步处理
    metadata = {"title": document.title, "author": document.author, "category": document.category}
    task = asyncio.create_task(_process_with_timeout(
        doc_id, document.file_path, metadata, vector_store
    ))
    _running_tasks[doc_id] = task

    return {"message": "重新解析已启动", "document_id": doc_id, "status": DOCUMENT_STATUS_PROCESSING}


@router.get("/list", response_model=DocumentListResponse, summary="文档列表")
async def list_documents(
    request: DocumentQueryRequest = Depends(),
    db: Session = Depends(get_db),
):
    """获取文档列表"""
    try:
        query = db.query(Document)
        if request.document_id:
            query = query.filter(Document.id == request.document_id)
        if request.filename:
            query = query.filter(Document.filename.contains(request.filename))
        if request.status:
            query = query.filter(Document.status == request.status)

        total = query.count()
        documents = query.order_by(Document.created_at.desc()).offset(
            request.offset
        ).limit(request.limit).all()

        return DocumentListResponse(
            total=total,
            documents=[DocumentInfoResponse.model_validate(doc) for doc in documents],
        )
    except Exception as e:
        logger.error(f"获取文档列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{document_id}", response_model=DocumentInfoResponse, summary="文档详情")
async def get_document(document_id: int, db: Session = Depends(get_db)):
    """获取文档详情"""
    try:
        document = db.query(Document).filter(Document.id == document_id).first()
        if not document:
            raise HTTPException(status_code=404, detail="文档不存在")
        return DocumentInfoResponse.model_validate(document)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取文档详情失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{document_id}", summary="删除文档")
async def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
    vector_store: VectorStoreManager = Depends(get_vector_store),
):
    """删除文档"""
    try:
        document = db.query(Document).filter(Document.id == document_id).first()
        if not document:
            raise HTTPException(status_code=404, detail="文档不存在")

        vector_store.delete_document(document_id)
        processor = get_document_processor()
        processor.cleanup_file(document.file_path)
        db.delete(document)
        db.commit()
        return {"message": "文档删除成功", "document_id": document_id}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除文档失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{document_id}/chunks", summary="文档分块")
async def get_document_chunks(document_id: int, db: Session = Depends(get_db)):
    """获取文档的分块列表"""
    try:
        document = db.query(Document).filter(Document.id == document_id).first()
        if not document:
            raise HTTPException(status_code=404, detail="文档不存在")
        chunks = db.query(DocumentChunk).filter(
            DocumentChunk.document_id == document_id
        ).order_by(DocumentChunk.chunk_index).all()
        return {
            "document_id": document_id,
            "total_chunks": len(chunks),
            "chunks": [
                {
                    "chunk_id": c.id, "chunk_index": c.chunk_index,
                    "content": c.content, "vector_id": c.vector_id,
                    "metadata": c.chunk_metadata,
                }
                for c in chunks
            ],
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取文档分块失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
