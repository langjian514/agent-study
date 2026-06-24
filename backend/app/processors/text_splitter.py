"""
中文文本分块器
针对中文文档优化的分块策略
"""

from typing import List, Optional
import re
from langchain.text_splitter import RecursiveCharacterTextSplitter
from app.config import settings
import logging

logger = logging.getLogger(__name__)


class ChineseTextSplitter:
    """中文文本分块器"""
    
    def __init__(
        self,
        chunk_size: Optional[int] = None,
        chunk_overlap: Optional[int] = None
    ):
        self.chunk_size = chunk_size or settings.CHUNK_SIZE
        self.chunk_overlap = chunk_overlap or settings.CHUNK_OVERLAP
        
        # 中文分隔符优先级（从高到低）
        self.separators = [
            "\n\n",  # 段落
            "\n",    # 换行
            "。",    # 句号
            "！",   # 感叹号
            "？",    # 问号
            "；",    # 分号
            "，",    # 逗号
            " ",     # 空格
            ""       # 字符
        ]
        
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
            separators=self.separators,
            length_function=self._count_tokens
        )
    
    def _count_tokens(self, text: str) -> int:
        """
        计算文本的token数量
        简单估算：中文约1.5字符/token，英文约4字符/token
        """
        # 统计中文字符
        chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', text))
        # 统计其他字符
        other_chars = len(text) - chinese_chars
        
        # 估算token数
        tokens = int(chinese_chars / 1.5) + int(other_chars / 4)
        return max(tokens, 1)
    
    def split_text(self, text: str) -> List[str]:
        """
        分割文本
        
        Args:
            text: 待分割的文本
        
        Returns:
            分块列表
        """
        if not text or not text.strip():
            return []
        
        chunks = self.splitter.split_text(text)
        logger.info(f"文本分割完成，共 {len(chunks)} 个分块")
        return chunks
    
    def split_text_with_metadata(
        self,
        text: str,
        metadata: Optional[dict] = None
    ) -> List[dict]:
        """
        分割文本并添加元数据
        
        Args:
            text: 待分割的文本
            metadata: 元数据
        
        Returns:
            包含内容和元数据的分块列表
        """
        chunks = self.split_text(text)
        
        result = []
        for i, chunk in enumerate(chunks):
            chunk_metadata = {
                "chunk_index": i,
                "total_chunks": len(chunks),
                "char_count": len(chunk),
                **(metadata or {})
            }
            result.append({
                "content": chunk,
                "metadata": chunk_metadata
            })
        
        return result


class SemanticTextSplitter:
    """语义文本分块器（基于句子边界）"""
    
    def __init__(
        self,
        chunk_size: Optional[int] = None,
        chunk_overlap: Optional[int] = None
    ):
        self.chunk_size = chunk_size or settings.CHUNK_SIZE
        self.chunk_overlap = chunk_overlap or settings.CHUNK_OVERLAP
        
        # 句子结束符
        self.sentence_endings = r'[。！？；\n]'
    
    def split_into_sentences(self, text: str) -> List[str]:
        """将文本分割成句子"""
        sentences = re.split(f'({self.sentence_endings})', text)
        # 重新组合句子和结束符
        result = []
        for i in range(0, len(sentences) - 1, 2):
            if sentences[i].strip():
                sentence = sentences[i] + (sentences[i + 1] if i + 1 < len(sentences) else '')
                result.append(sentence.strip())
        
        # 处理最后一个可能没有结束符的句子
        if len(sentences) % 2 == 1 and sentences[-1].strip():
            result.append(sentences[-1].strip())
        
        return result
    
    def split_text(self, text: str) -> List[str]:
        """
        基于语义分割文本
        
        Args:
            text: 待分割的文本
        
        Returns:
            分块列表
        """
        sentences = self.split_into_sentences(text)
        
        chunks = []
        current_chunk = []
        current_length = 0
        
        for sentence in sentences:
            sentence_length = len(sentence)
            
            # 如果当前块加上新句子不超过限制，则添加
            if current_length + sentence_length <= self.chunk_size:
                current_chunk.append(sentence)
                current_length += sentence_length
            else:
                # 保存当前块
                if current_chunk:
                    chunks.append(''.join(current_chunk))
                
                # 开始新块（考虑重叠）
                if self.chunk_overlap > 0 and current_chunk:
                    # 取最后几个句子作为重叠
                    overlap_sentences = []
                    overlap_length = 0
                    for s in reversed(current_chunk):
                        if overlap_length + len(s) <= self.chunk_overlap:
                            overlap_sentences.insert(0, s)
                            overlap_length += len(s)
                        else:
                            break
                    current_chunk = overlap_sentences + [sentence]
                    current_length = overlap_length + sentence_length
                else:
                    current_chunk = [sentence]
                    current_length = sentence_length
        
        # 添加最后一个块
        if current_chunk:
            chunks.append(''.join(current_chunk))
        
        logger.info(f"语义分割完成，共 {len(chunks)} 个分块")
        return chunks