"""
向量存储管理模块
"""

from typing import List, Dict, Optional, Any
from app.db.milvus_db import get_milvus_manager
from app.core.embedding import get_embedding_manager
from app.config import settings
import logging
import uuid

logger = logging.getLogger(__name__)


class VectorStoreManager:
    """向量存储管理器"""
    
    def __init__(self):
        self.milvus = get_milvus_manager()
        self.embedding_manager = get_embedding_manager()
    
    def initialize(self):
        """初始化向量存储"""
        # 连接Milvus
        self.milvus.connect()
        # 创建集合
        self.milvus.create_collection()
        # 加载集合到内存
        self.milvus.load_collection()
        logger.info("向量存储初始化完成")
    
    def add_documents(
        self,
        document_id: int,
        chunks: List[Dict[str, Any]]
    ) -> List[str]:
        """
        添加文档向量
        
        Args:
            document_id: 文档ID
            chunks: 分块列表，每个分块包含 content, chunk_id, metadata
        
        Returns:
            向量ID列表
        """
        # 提取文本内容
        texts = [chunk["content"] for chunk in chunks]
        
        # 生成向量
        logger.info(f"正在为文档 {document_id} 生成 {len(texts)} 个向量...")
        embeddings = self.embedding_manager.encode(texts)
        
        # 生成向量ID
        vector_ids = [str(uuid.uuid4()) for _ in chunks]
        
        # 准备数据
        document_ids = [document_id] * len(chunks)
        chunk_ids = [chunk["chunk_id"] for chunk in chunks]
        contents = texts
        metadatas = [chunk.get("metadata", {}) for chunk in chunks]
        
        # 插入Milvus
        self.milvus.insert_vectors(
            ids=vector_ids,
            document_ids=document_ids,
            chunk_ids=chunk_ids,
            contents=contents,
            embeddings=embeddings,
            metadatas=metadatas
        )
        
        logger.info(f"文档 {document_id} 的向量添加成功")
        return vector_ids
    
    def search(
        self,
        query: str,
        top_k: int = 10,
        filter_expr: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        向量搜索
        
        Args:
            query: 查询文本
            top_k: 返回结果数量
            filter_expr: 过滤表达式
        
        Returns:
            搜索结果列表
        """
        # 生成查询向量
        query_embedding = self.embedding_manager.encode_single(query)
        
        # 执行搜索
        results = self.milvus.search(
            query_embedding=query_embedding,
            top_k=top_k,
            filter_expr=filter_expr
        )
        
        return results
    
    def delete_document(self, document_id: int):
        """删除文档的所有向量"""
        self.milvus.delete_by_document_id(document_id)
        logger.info(f"文档 {document_id} 的向量已删除")
    
    def delete_vectors(self, vector_ids: List[str]):
        """删除指定向量"""
        self.milvus.delete_by_ids(vector_ids)
        logger.info(f"{len(vector_ids)} 个向量已删除")
    
    def get_stats(self) -> Dict[str, Any]:
        """获取向量存储统计信息"""
        return self.milvus.get_collection_stats()


# 全局实例
vector_store_manager: Optional[VectorStoreManager] = None


def get_vector_store_manager() -> VectorStoreManager:
    """获取向量存储管理器实例"""
    global vector_store_manager
    if vector_store_manager is None:
        vector_store_manager = VectorStoreManager()
    return vector_store_manager