"""
Milvus向量数据库管理
"""

from typing import List, Dict, Optional, Any
from pymilvus import (
    connections,
    Collection,
    FieldSchema,
    CollectionSchema,
    DataType,
    utility
)
from app.config import settings
import logging

logger = logging.getLogger(__name__)


class MilvusManager:
    """Milvus向量数据库管理器"""
    
    def __init__(self):
        self.host = settings.MILVUS_HOST
        self.port = settings.MILVUS_PORT
        self.collection_name = settings.MILVUS_COLLECTION_NAME
        self.embedding_dim = settings.MILVUS_EMBEDDING_DIM
        self.collection: Optional[Collection] = None
        self._connected = False
    
    def connect(self):
        """连接到Milvus"""
        try:
            connections.connect(
                alias="default",
                host=self.host,
                port=self.port
            )
            self._connected = True
            logger.info(f"成功连接到Milvus: {self.host}:{self.port}")
        except Exception as e:
            logger.error(f"连接Milvus失败: {e}")
            raise
    
    def disconnect(self):
        """断开连接"""
        try:
            connections.disconnect("default")
            self._connected = False
            logger.info("已断开Milvus连接")
        except Exception as e:
            logger.error(f"断开Milvus连接失败: {e}")
    
    def create_collection(self):
        """创建集合"""
        if utility.has_collection(self.collection_name):
            logger.info(f"集合 {self.collection_name} 已存在")
            self.collection = Collection(self.collection_name)
            return
        
        # 定义字段
        fields = [
            FieldSchema(name="id", dtype=DataType.VARCHAR, is_primary=True, max_length=100),
            FieldSchema(name="document_id", dtype=DataType.INT64),
            FieldSchema(name="chunk_id", dtype=DataType.INT64),
            FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=65535),
            FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=self.embedding_dim),
            FieldSchema(name="metadata", dtype=DataType.JSON)
        ]
        
        # 创建schema
        schema = CollectionSchema(
            fields=fields,
            description="RAG文档向量集合"
        )
        
        # 创建集合
        self.collection = Collection(
            name=self.collection_name,
            schema=schema
        )
        
        # 创建索引
        self._create_index()
        
        logger.info(f"集合 {self.collection_name} 创建成功")
    
    def _create_index(self):
        """创建向量索引"""
        index_params = {
            "metric_type": "COSINE",
            "index_type": "HNSW",
            "params": {"M": 16, "efConstruction": 200}
        }

        self.collection.create_index(
            field_name="embedding",
            index_params=index_params
        )
        logger.info("向量索引创建成功")
    
    def load_collection(self):
        """加载集合到内存"""
        if self.collection is None:
            self.collection = Collection(self.collection_name)
        # 重建索引——如果当前不是 HNSW 则升级（原有 IVF_FLAT→HNSW 可大幅提升检索速度）
        try:
            current_index = self.collection.index().params
            if current_index.get("index_type") != "HNSW":
                logger.info("检测到旧索引，升级为 HNSW...")
                self.collection.release()
                self.collection.drop_index()
                self._create_index()
                self.collection.compact()
                logger.info("索引升级完成")
        except Exception as e:
            logger.warning(f"索引升级失败（首次加载可忽略）: {e}")
        self.collection.load()
        logger.info(f"集合 {self.collection_name} 已加载到内存")
    
    def release_collection(self):
        """释放集合内存"""
        if self.collection is not None:
            self.collection.release()
            logger.info(f"集合 {self.collection_name} 已释放内存")
    
    def insert_vectors(
        self,
        ids: List[str],
        document_ids: List[int],
        chunk_ids: List[int],
        contents: List[str],
        embeddings: List[List[float]],
        metadatas: List[Dict[str, Any]]
    ) -> int:
        """插入向量数据"""
        if self.collection is None:
            self.collection = Collection(self.collection_name)
        
        data = [
            ids,
            document_ids,
            chunk_ids,
            contents,
            embeddings,
            metadatas
        ]
        
        result = self.collection.insert(data)
        self.collection.flush()
        
        logger.info(f"成功插入 {len(ids)} 条向量数据")
        return result.insert_count
    
    def search(
        self,
        query_embedding: List[float],
        top_k: int = 10,
        filter_expr: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """向量搜索"""
        if self.collection is None:
            self.collection = Collection(self.collection_name)

        search_params = {
            "metric_type": "COSINE",
            "params": {"ef": 64}  # HNSW 搜索宽度，越大越准但略慢
        }

        results = self.collection.search(
            data=[query_embedding],
            anns_field="embedding",
            param=search_params,
            limit=top_k,
            expr=filter_expr,
            output_fields=["id", "document_id", "chunk_id", "content", "metadata"],
            timeout=30
        )
        
        # 格式化结果
        formatted_results = []
        for hits in results:
            for hit in hits:
                formatted_results.append({
                    "id": hit.entity.get("id"),
                    "document_id": hit.entity.get("document_id"),
                    "chunk_id": hit.entity.get("chunk_id"),
                    "content": hit.entity.get("content"),
                    "metadata": hit.entity.get("metadata"),
                    "score": hit.score
                })
        
        return formatted_results
    
    def delete_by_document_id(self, document_id: int):
        """根据文档ID删除向量"""
        if self.collection is None:
            self.collection = Collection(self.collection_name)
        
        expr = f'document_id == {document_id}'
        self.collection.delete(expr)
        self.collection.flush()
        
        logger.info(f"已删除文档 {document_id} 的所有向量数据")
    
    def delete_by_ids(self, ids: List[str]):
        """根据ID列表删除向量"""
        if self.collection is None:
            self.collection = Collection(self.collection_name)
        
        expr = f'id in {ids}'
        self.collection.delete(expr)
        self.collection.flush()
        
        logger.info(f"已删除 {len(ids)} 条向量数据")
    
    def get_collection_stats(self) -> Dict[str, Any]:
        """获取集合统计信息"""
        if self.collection is None:
            self.collection = Collection(self.collection_name)
        
        stats = self.collection.num_entities
        return {
            "collection_name": self.collection_name,
            "num_entities": stats
        }


# 全局实例
milvus_manager: Optional[MilvusManager] = None


def get_milvus_manager() -> MilvusManager:
    """获取Milvus管理器实例"""
    global milvus_manager
    if milvus_manager is None:
        milvus_manager = MilvusManager()
    return milvus_manager
