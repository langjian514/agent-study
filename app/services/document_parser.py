"""多格式文档解析服务"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from app.config import settings


class DocumentParser:
    """文档解析器：支持 PDF、DOCX、TXT、Markdown"""

    SUPPORTED_TYPES = {
        ".pdf": "pdf",
        ".docx": "docx",
        ".txt": "txt",
        ".md": "md",
    }

    @classmethod
    def get_type(cls, filename: str) -> Optional[str]:
        ext = Path(filename).suffix.lower()
        return cls.SUPPORTED_TYPES.get(ext)

    @classmethod
    async def parse(cls, file_path: str | Path) -> str:
        """解析文档内容"""
        file_path = str(file_path)
        ext = Path(file_path).suffix.lower()

        if ext == ".pdf":
            return await cls._parse_pdf(file_path)
        elif ext == ".docx":
            return await cls._parse_docx(file_path)
        elif ext in (".txt", ".md"):
            return await cls._parse_text(file_path)
        else:
            raise ValueError(f"不支持的文件格式: {ext}")

    @staticmethod
    async def _parse_pdf(file_path: str) -> str:
        """解析 PDF 文件"""
        import pdfplumber
        text_parts = []
        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                text = page.extract_text()
                if text:
                    text_parts.append(text)
        return "\n".join(text_parts)

    @staticmethod
    async def _parse_docx(file_path: str) -> str:
        """解析 DOCX 文件"""
        import docx2txt
        return docx2txt.process(file_path)

    @staticmethod
    async def _parse_text(file_path: str) -> str:
        """解析纯文本 / Markdown 文件"""
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()


class TextSplitter:
    """文本分块工具"""

    @staticmethod
    def split(
        text: str,
        chunk_size: int = None,
        chunk_overlap: int = None,
    ) -> list[str]:
        chunk_size = chunk_size or settings.CHUNK_SIZE
        chunk_overlap = chunk_overlap or settings.CHUNK_OVERLAP

        if not text.strip():
            return []

        # 按段落分割
        paragraphs = text.split("\n")
        chunks = []
        current = []
        current_len = 0

        for para in paragraphs:
            para = para.strip()
            if not para:
                continue

            para_len = len(para)
            if current_len + para_len > chunk_size and current:
                chunks.append("\n".join(current))
                # 保留重叠部分
                overlap_text = ""
                overlap_len = 0
                for p in reversed(current):
                    if overlap_len + len(p) > chunk_overlap:
                        break
                    overlap_text = p + "\n" + overlap_text
                    overlap_len += len(p)
                current = [overlap_text.strip()] if overlap_text.strip() else []
                current_len = len(current[0]) if current else 0

            current.append(para)
            current_len += para_len

        if current:
            chunks.append("\n".join(current))

        return chunks or [text[:chunk_size]]
