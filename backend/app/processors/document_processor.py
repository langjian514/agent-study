"""
文档处理模块 - 4步流程
支持多种文档格式的解析和处理，含进度追踪
"""

from typing import List, Dict, Any, Optional, Callable
import os
import hashlib
import logging
import threading
from pathlib import Path
from datetime import datetime

from langchain_community.document_loaders import (
    PyPDFLoader,
    Docx2txtLoader,
    TextLoader,
    UnstructuredMarkdownLoader
)

from app.config import settings
from app.processors.text_splitter import ChineseTextSplitter

logger = logging.getLogger(__name__)

# 步骤定义
STEP_VALIDATE = "validate"       # 文件校验
STEP_EXTRACT_META = "extract_meta"  # 提取元数据
STEP_EXTRACT_TEXT = "extract_text"  # 文本抽取
STEP_CHUNKING = "chunking"       # 分块入库

STEP_LABELS = {
    STEP_VALIDATE: "文件校验",
    STEP_EXTRACT_META: "提取元数据",
    STEP_EXTRACT_TEXT: "文本抽取",
    STEP_CHUNKING: "分块入库",
}

STEP_PERCENT = {
    STEP_VALIDATE: 10,
    STEP_EXTRACT_META: 25,
    STEP_EXTRACT_TEXT: 60,
    STEP_CHUNKING: 100,
}

PROCESS_TIMEOUT = 300  # 全局超时 300s


class ProcessCanceled(Exception):
    """处理被取消"""
    pass


class DocumentProcessor:
    """文档处理器（4步流程）"""

    def __init__(self):
        self.text_splitter = ChineseTextSplitter()
        self.upload_dir = Path(settings.UPLOAD_DIR)
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self._cancel_flags: Dict[int, threading.Event] = {}

    # ---------- 进度回调 ----------

    def _update_progress(self, doc_id: int, step: str, percent: int,
                         status_cb: Optional[Callable] = None,
                         msg: str = ""):
        """更新进度并写结构化日志"""
        step_label = STEP_LABELS.get(step, step)
        log_data = {
            "event": "doc_process_step",
            "doc_id": doc_id,
            "step": step,
            "step_label": step_label,
            "percent": percent,
        }
        logger.info(f"[DOC:{doc_id}] {step_label} ({percent}%) {msg}", extra=log_data)
        if status_cb:
            status_cb(doc_id, step, percent, msg or step_label)

    def _check_cancel(self, doc_id: int):
        """检查是否被取消"""
        ev = self._cancel_flags.get(doc_id)
        if ev and ev.is_set():
            logger.warning(f"[DOC:{doc_id}] 处理被取消")
            raise ProcessCanceled(f"文档 {doc_id} 处理被取消")

    def cancel_process(self, doc_id: int):
        """取消正在处理的文档"""
        if doc_id not in self._cancel_flags:
            self._cancel_flags[doc_id] = threading.Event()
        self._cancel_flags[doc_id].set()

    # ---------- 各步骤 ----------

    def step_validate(self, file_path: str, doc_id: int,
                      status_cb: Optional[Callable] = None) -> bool:
        """步骤1: 文件校验"""
        self._update_progress(doc_id, STEP_VALIDATE, STEP_PERCENT[STEP_VALIDATE],
                              status_cb, "正在校验文件...")
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"文件不存在: {file_path}")
        file_size = os.path.getsize(file_path)
        if file_size == 0:
            raise ValueError("文件为空")
        return True

    def step_extract_meta(self, file_path: str, doc_id: int,
                          status_cb: Optional[Callable] = None) -> Dict[str, Any]:
        """步骤2: 提取元数据（PDF回填标题/作者）"""
        self._update_progress(doc_id, STEP_EXTRACT_META, STEP_PERCENT[STEP_EXTRACT_META],
                              status_cb, "正在提取元数据...")
        meta = {"title": None, "author": None}
        file_type = self.get_file_type(file_path)
        try:
            if file_type == "pdf":
                # 尝试从PDF元数据读取标题/作者
                try:
                    from pypdf import PdfReader
                    reader = PdfReader(file_path)
                    pdf_meta = reader.metadata
                    if pdf_meta:
                        meta["title"] = pdf_meta.get("/Title") or None
                        meta["author"] = pdf_meta.get("/Author") or None
                        logger.info(f"[DOC:{doc_id}] PDF元数据: title={meta['title']}, author={meta['author']}")
                except Exception as e:
                    logger.warning(f"[DOC:{doc_id}] PDF元数据提取失败: {e}")
        except Exception as e:
            logger.warning(f"[DOC:{doc_id}] 元数据提取异常: {e}")
        return meta

    def step_extract_text(self, file_path: str, doc_id: int,
                          status_cb: Optional[Callable] = None) -> List[Dict[str, Any]]:
        """步骤3: 文本抽取"""
        self._update_progress(doc_id, STEP_EXTRACT_TEXT, STEP_PERCENT[STEP_EXTRACT_TEXT],
                              status_cb, "正在抽取文本...")
        pages = self.load_document(file_path)
        if not pages:
            raise ValueError("文件加密或损坏，无法提取文本")
        logger.info(f"[DOC:{doc_id}] 文本抽取完成: {len(pages)} 页")
        return pages

    def step_chunking(self, pages: List[Dict[str, Any]], doc_id: int,
                      metadata: Optional[Dict] = None,
                      status_cb: Optional[Callable] = None) -> List[Dict[str, Any]]:
        """步骤4: 分块入库"""
        self._update_progress(doc_id, STEP_CHUNKING, 70,
                              status_cb, "正在分块...")
        full_content = "\n\n".join([p["content"] for p in pages])

        chunks_with_metadata = self.text_splitter.split_text_with_metadata(
            full_content, metadata=metadata
        )
        for i, chunk in enumerate(chunks_with_metadata):
            chunk["chunk_id"] = i
            chunk["metadata"]["chunk_id"] = i

        self._update_progress(doc_id, STEP_CHUNKING, STEP_PERCENT[STEP_CHUNKING],
                              status_cb, f"分块完成: {len(chunks_with_metadata)} 块")
        logger.info(f"[DOC:{doc_id}] 分块入库完成: {len(chunks_with_metadata)} 块")
        return chunks_with_metadata

    # ---------- 完整处理流程 ----------

    def process_document(
        self,
        file_path: str,
        document_id: int,
        metadata: Optional[Dict[str, Any]] = None,
        status_cb: Optional[Callable] = None,
    ) -> List[Dict[str, Any]]:
        """
        完整4步处理流程

        Args:
            file_path: 文件路径
            document_id: 文档ID
            metadata: 额外元数据
            status_cb: 进度回调 fn(doc_id, step, percent, msg)

        Returns:
            分块列表
        """
        self._cancel_flags[document_id] = threading.Event()
        _metadata = metadata or {}

        try:
            # 步骤1: 校验
            self._check_cancel(document_id)
            self.step_validate(file_path, document_id, status_cb)

            # 步骤2: 提取元数据
            self._check_cancel(document_id)
            pdf_meta = self.step_extract_meta(file_path, document_id, status_cb)
            # 如果传入的元数据为空，自动填入PDF提取的
            if not _metadata.get("title") and pdf_meta.get("title"):
                _metadata["title"] = pdf_meta["title"]
            if not _metadata.get("author") and pdf_meta.get("author"):
                _metadata["author"] = pdf_meta["author"]

            # 步骤3: 抽取文本
            self._check_cancel(document_id)
            pages = self.step_extract_text(file_path, document_id, status_cb)

            # 合并元数据
            doc_metadata = {
                "document_id": document_id,
                "source": file_path,
                "file_type": self.get_file_type(file_path),
                "total_pages": len(pages),
                **_metadata,
            }

            # 步骤4: 分块
            self._check_cancel(document_id)
            chunks = self.step_chunking(pages, document_id, doc_metadata, status_cb)

            return chunks

        except ProcessCanceled:
            raise
        except Exception as e:
            error_msg = str(e)
            if "encrypted" in error_msg.lower() or "damage" in error_msg.lower() or "cannot extract" in error_msg.lower():
                raise ValueError("文件加密或损坏，无法提取文本") from e
            raise
        finally:
            self._cancel_flags.pop(document_id, None)

    # ---------- 工具方法 ----------

    def get_file_hash(self, file_path: str) -> str:
        """计算文件MD5哈希"""
        hash_md5 = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()

    def get_file_type(self, filename: str) -> str:
        """获取文件类型"""
        ext = Path(filename).suffix.lower()
        type_map = {
            ".pdf": "pdf", ".docx": "docx", ".doc": "doc",
            ".txt": "txt", ".md": "markdown"
        }
        return type_map.get(ext, "unknown")

    def validate_file(self, filename: str, file_size: int) -> tuple[bool, str]:
        """验证文件"""
        ext = Path(filename).suffix.lower()
        if ext not in settings.ALLOWED_EXTENSIONS:
            return False, f"不支持的文件类型: {ext}"
        if file_size > settings.MAX_FILE_SIZE:
            return False, f"文件大小超过限制: {file_size} > {settings.MAX_FILE_SIZE}"
        return True, ""

    def load_document(self, file_path: str) -> List[Dict[str, Any]]:
        """加载文档内容"""
        file_type = self.get_file_type(file_path)
        try:
            if file_type == "pdf":
                loader = PyPDFLoader(file_path)
                pages = loader.load()
                return [{"content": p.page_content,
                         "metadata": {"page": p.metadata.get("page", i), "source": file_path, **p.metadata}}
                        for i, p in enumerate(pages)]
            elif file_type in ["docx", "doc"]:
                loader = Docx2txtLoader(file_path)
                docs = loader.load()
                return [{"content": d.page_content, "metadata": {"source": file_path, **d.metadata}} for d in docs]
            elif file_type == "txt":
                loader = TextLoader(file_path, encoding="utf-8")
                docs = loader.load()
                return [{"content": d.page_content, "metadata": {"source": file_path, **d.metadata}} for d in docs]
            elif file_type == "markdown":
                loader = UnstructuredMarkdownLoader(file_path)
                docs = loader.load()
                return [{"content": d.page_content, "metadata": {"source": file_path, **d.metadata}} for d in docs]
            else:
                return []
        except Exception as e:
            error_msg = str(e).lower()
            if "encrypted" in error_msg or "cannot extract" in error_msg:
                raise ValueError("文件加密或损坏，无法提取文本") from e
            raise

    def save_upload_file(self, file_content: bytes, filename: str) -> tuple[str, str]:
        """保存上传文件"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        unique_filename = f"{timestamp}_{filename}"
        file_path = self.upload_dir / unique_filename
        with open(file_path, "wb") as f:
            f.write(file_content)
        file_hash = self.get_file_hash(str(file_path))
        return str(file_path), file_hash

    def cleanup_file(self, file_path: str):
        """清理文件"""
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
        except Exception as e:
            logger.error(f"删除文件失败: {e}")


# 全局实例
document_processor: Optional[DocumentProcessor] = None


def get_document_processor() -> DocumentProcessor:
    global document_processor
    if document_processor is None:
        document_processor = DocumentProcessor()
    return document_processor
