"""文档管理 API"""
from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, UploadFile, File, Form, status
from sqlalchemy import select, func, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.database import get_async_session
from app.core.deps import get_current_user, require_doc_admin
from app.models.document import Document, DocumentChunk
from app.models.user import User
from app.schemas.document import DocumentList, DocumentResponse, DocumentUpdate
from app.services.bm25_service import get_bm25_service
from app.services.document_parser import DocumentParser, TextSplitter
from app.services.embedding_service import get_embedding_service
from app.services.vector_store import get_vector_store

router = APIRouter(prefix="/api/v1/documents", tags=["文档管理"])


@router.post("/upload", response_model=DocumentResponse, status_code=201)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str = Form(""),
    description: str = Form(""),
    tags: str = Form(""),
    department: str = Form(""),
    current_user: User = Depends(require_doc_admin),
    db: AsyncSession = Depends(get_async_session),
):
    """上传并解析文档"""
    # 验证文件类型
    doc_type = DocumentParser.get_type(file.filename or "")
    if not doc_type:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件格式，支持: {', '.join(DocumentParser.SUPPORTED_TYPES.keys())}",
        )

    # 保存文件
    file_id = uuid.uuid4().hex[:12]
    save_dir = settings.DOCUMENTS_DIR
    save_dir.mkdir(parents=True, exist_ok=True)
    save_path = save_dir / f"{file_id}_{file.filename}"

    content = await file.read()
    if len(content) > settings.MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="文件大小超过限制（50MB）")

    save_path.write_bytes(content)

    # 创建文档记录
    doc = Document(
        title=title or file.filename or "未命名文档",
        filename=file.filename or "unknown",
        file_path=str(save_path),
        file_type=doc_type,
        file_size=len(content),
        description=description,
        tags=tags,
        department=department,
        status="pending",
        uploader_id=current_user.id,
    )
    db.add(doc)
    await db.flush()
    await db.refresh(doc)

    # 异步解析：发起后台任务，不阻塞响应
    async def process_background(doc_id: int):
        from app.core.database import AsyncSessionLocal
        async with AsyncSessionLocal() as bg_db:
            try:
                from sqlalchemy import select
                from app.models.document import Document
                result = await bg_db.execute(select(Document).where(Document.id == doc_id))
                bg_doc = result.scalar_one_or_none()
                if bg_doc:
                    await _process_document(bg_doc, bg_db)
                    await bg_db.commit()
            except Exception as e:
                if bg_doc:
                    bg_doc.status = "failed"
                    bg_doc.error_message = str(e)[:500]
                    bg_db.add(bg_doc)
                    await bg_db.commit()

    background_tasks.add_task(process_background, doc.id)

    return doc


async def _process_document(doc: Document, db: AsyncSession):
    """处理文档：解析 -> 分块 -> 向量化 -> 存储"""
    doc.status = "processing"
    db.add(doc)
    await db.flush()

    # 1. 解析
    text = await DocumentParser.parse(doc.file_path)
    if not text.strip():
        raise ValueError("文档内容为空")

    # 2. 分块
    splitter = TextSplitter()
    chunks = splitter.split(text)
    if not chunks:
        raise ValueError("文档分块结果为空")

    import asyncio

    # 3. 尝试向量化（带超时和异常保护）
    embeddings = None
    try:
        embed_service = get_embedding_service()
        embeddings = await asyncio.wait_for(
            asyncio.get_event_loop().run_in_executor(None, embed_service.embed_documents, chunks),
            timeout=120,
        )
    except asyncio.TimeoutError:
        print("[WARN] 向量化超时（超过120秒），跳过向量存储")
    except Exception as e:
        print(f"[WARN] 向量化失败: {e}，跳过向量存储")

    # 4. 存储到 SQLite
    chunk_records = []
    for i, chunk_text in enumerate(chunks):
        cr = DocumentChunk(
            document_id=doc.id,
            chunk_index=i,
            content=chunk_text,
        )
        db.add(cr)
        await db.flush()
        await db.refresh(cr)
        chunk_records.append(cr)

    # 5. 存储到 Milvus（仅当向量化成功时）
    if embeddings is not None:
        try:
            vector_store = get_vector_store()
            vector_store.create_collection()
            chunk_ids = [cr.id for cr in chunk_records]
            doc_ids = [doc.id] * len(chunk_records)
            departments = [doc.department] * len(chunk_records)
            vector_store.insert(chunk_ids, doc_ids, embeddings, chunks, departments)
        except Exception as e:
            print(f"[WARN] Milvus 存储失败: {e}")

    # 6. 尝试更新 BM25 索引
    try:
        bm25 = get_bm25_service()
        all_chunks = await db.execute(
            select(DocumentChunk).join(Document).where(Document.status == "ready")
        )
        existing = all_chunks.scalars().all()
        all_records = list(existing) + chunk_records
        contents = [c.content for c in all_records]
        chunk_ids_list = [c.id for c in all_records]
        doc_ids_list = [c.document_id for c in all_records]
        # 获取文档部门信息
        doc_ids_all = list(set(c.document_id for c in all_records))
        docs_result = await db.execute(
            select(Document).where(Document.id.in_(doc_ids_all))
        )
        docs_dict = {d.id: d.department for d in docs_result.scalars().all()}
        departments_list = [docs_dict.get(c.document_id, "") for c in all_records]

        bm25.build_index(contents, chunk_ids_list, doc_ids_list, departments_list)
    except Exception as e:
        print(f"[WARN] BM25 索引更新失败: {e}")

    # 7. 更新状态
    doc.status = "ready"
    doc.chunk_count = len(chunks)
    db.add(doc)


@router.get("", response_model=DocumentList)
async def list_documents(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    department: Optional[str] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session),
):
    """获取文档列表"""
    query = select(Document)

    # 权限过滤：非管理员只能看自己部门的文档
    if current_user.role not in ("admin", "doc_admin"):
        query = query.where(Document.department == current_user.department)
    if department:
        query = query.where(Document.department == department)
    if status:
        query = query.where(Document.status == status)
    if search:
        query = query.where(Document.title.contains(search))

    # 总数
    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    # 分页
    query = query.order_by(Document.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    items = result.scalars().all()

    return DocumentList(items=items, total=total, page=page, page_size=page_size)


@router.get("/{doc_id}", response_model=DocumentResponse)
async def get_document(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_session),
):
    """获取文档详情"""
    result = await db.execute(select(Document).where(Document.id == doc_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    return doc


@router.delete("/{doc_id}")
async def delete_document(
    doc_id: int,
    current_user: User = Depends(require_doc_admin),
    db: AsyncSession = Depends(get_async_session),
):
    """删除文档"""
    result = await db.execute(select(Document).where(Document.id == doc_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    # 删除物理文件
    try:
        if os.path.exists(doc.file_path):
            os.remove(doc.file_path)
    except OSError:
        pass

    # 删除向量
    try:
        vector_store = get_vector_store()
        vector_store.delete_by_document(doc_id)
    except Exception:
        pass

    # 删除数据库记录
    await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc_id))
    await db.delete(doc)

    return {"message": "文档已删除"}


@router.put("/{doc_id}", response_model=DocumentResponse)
async def update_document(
    doc_id: int,
    data: DocumentUpdate,
    current_user: User = Depends(require_doc_admin),
    db: AsyncSession = Depends(get_async_session),
):
    """更新文档信息"""
    result = await db.execute(select(Document).where(Document.id == doc_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    update_data = data.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(doc, field, value)
    db.add(doc)
    await db.flush()
    await db.refresh(doc)
    return doc


@router.post("/{doc_id}/reprocess")
async def reprocess_document(
    doc_id: int,
    current_user: User = Depends(require_doc_admin),
    db: AsyncSession = Depends(get_async_session),
):
    """重新处理文档"""
    result = await db.execute(select(Document).where(Document.id == doc_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    # 清理旧数据
    await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc_id))
    try:
        vector_store = get_vector_store()
        vector_store.delete_by_document(doc_id)
    except Exception:
        pass

    doc.status = "pending"
    doc.error_message = None
    db.add(doc)
    await db.flush()

    try:
        await _process_document(doc, db)
    except Exception as e:
        doc.status = "failed"
        doc.error_message = str(e)
        db.add(doc)

    return {"message": "文档重新处理完成", "status": doc.status}
