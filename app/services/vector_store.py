"""Milvus 向量数据库服务"""
from __future__ import annotations

from typing import Any, Optional

from pymilvus import Collection, CollectionSchema, DataType, FieldSchema, connections, utility

from app.config import settings


class VectorStore:
    """Milvus 向量数据库操作封装"""

    def __init__(
        self,
        host: str = None,
        port: int = None,
        collection_name: str = None,
        dimension: int = None,
    ):
        self.host = host or settings.MILVUS_HOST
        self.port = port or settings.MILVUS_PORT
        self.collection_name = collection_name or settings.MILVUS_COLLECTION
        self.dimension = dimension or settings.MILVUS_DIMENSION
        self._connected = False

    def connect(self):
        """连接 Milvus"""
        if self._connected:
            return
        connections.connect(
            alias="default",
            host=self.host,
            port=self.port,
        )
        self._connected = True

    def close(self):
        """断开连接"""
        if self._connected:
            connections.disconnect("default")
            self._connected = False

    def create_collection(self, force: bool = False):
        """创建集合"""
        self.connect()

        if utility.has_collection(self.collection_name):
            if force:
                utility.drop_collection(self.collection_name)
            else:
                return

        fields = [
            FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
            FieldSchema(name="chunk_id", dtype=DataType.INT64),
            FieldSchema(name="document_id", dtype=DataType.INT64),
            FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=self.dimension),
            FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=8192),
            FieldSchema(name="department", dtype=DataType.VARCHAR, max_length=128),
        ]

        schema = CollectionSchema(fields=fields, description="知识库文档向量")
        collection = Collection(name=self.collection_name, schema=schema)

        index_params = {
            "metric_type": "COSINE",
            "index_type": "IVF_FLAT",
            "params": {"nlist": 128},
        }
        collection.create_index(field_name="embedding", index_params=index_params)
        collection.load()

    def insert(self, chunk_ids: list[int], document_ids: list[int],
               embeddings: list[list[float]], contents: list[str],
               departments: list[str]) -> list[int]:
        """插入向量数据"""
        self.connect()
        collection = Collection(name=self.collection_name)
        collection.load()

        entities = [
            chunk_ids,
            document_ids,
            embeddings,
            contents,
            departments,
        ]
        insert_result = collection.insert(entities)
        collection.flush()
        return insert_result.primary_keys

    def search(
        self,
        query_embedding: list[float],
        top_k: int = None,
        department: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """向量检索"""
        self.connect()
        collection = Collection(name=self.collection_name)
        collection.load()

        top_k = top_k or settings.VECTOR_SEARCH_TOP_K

        expr = None
        if department:
            expr = f'department == "{department}"'

        search_params = {
            "metric_type": "COSINE",
            "params": {"nprobe": 16},
        }

        results = collection.search(
            data=[query_embedding],
            anns_field="embedding",
            param=search_params,
            limit=top_k,
            expr=expr,
            output_fields=["chunk_id", "document_id", "content", "department"],
        )

        hits = []
        if results:
            for hit in results[0]:
                hits.append({
                    "id": hit.id,
                    "chunk_id": hit.entity.get("chunk_id"),
                    "document_id": hit.entity.get("document_id"),
                    "content": hit.entity.get("content"),
                    "department": hit.entity.get("department"),
                    "score": hit.score,
                })
        return hits

    def delete_by_document(self, document_id: int):
        """删除文档的所有向量"""
        self.connect()
        collection = Collection(name=self.collection_name)
        collection.load()
        collection.delete(f"document_id == {document_id}")

    def get_collection_stats(self) -> dict:
        """获取集合统计"""
        self.connect()
        if not utility.has_collection(self.collection_name):
            return {"entity_count": 0}
        collection = Collection(name=self.collection_name)
        collection.load()
        return {"entity_count": collection.num_entities}


# 全局单例
_vector_store: Optional[VectorStore] = None


def get_vector_store() -> Optional[VectorStore]:
    """获取向量存储实例（连接失败时返回 None）"""
    global _vector_store
    if _vector_store is None:
        try:
            _vector_store = VectorStore()
            _vector_store.connect()
        except Exception as e:
            print(f"[WARN] Milvus 连接失败: {e}")
            _vector_store = None
    return _vector_store
