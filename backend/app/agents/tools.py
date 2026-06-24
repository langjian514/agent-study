"""
Agent工具模块
定义RAG系统可用的工具
"""

from typing import List, Dict, Any, Optional, Type
from pydantic import BaseModel, Field
from langchain_core.tools import BaseTool
from app.core.vectorstore import get_vector_store_manager
from app.core.reranker import get_reranker_manager
from app.core.cache import get_cache_manager
import logging

logger = logging.getLogger(__name__)


class DocumentRetrieverInput(BaseModel):
    """文档检索工具输入"""
    query: str = Field(description="用户查询文本")
    top_k: int = Field(default=10, description="返回的文档数量")


class DocumentRetrieverTool(BaseTool):
    """文档检索工具"""
    
    name: str = "document_retriever"
    description: str = "从向量数据库中检索相关文档。输入用户查询，返回相关文档列表。"
    args_schema: Type[BaseModel] = DocumentRetrieverInput
    
    def _run(
        self,
        query: str,
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """执行检索"""
        try:
            # 检查缓存
            cache = get_cache_manager()
            cached_result = cache.get_cached_query(query, prefix="retrieval")
            if cached_result:
                logger.info("从缓存获取检索结果")
                return cached_result[:top_k]
            
            # 执行向量检索
            vector_store = get_vector_store_manager()
            results = vector_store.search(query, top_k=top_k)
            
            # 缓存结果
            cache.cache_query_result(query, results, prefix="retrieval")
            
            return results
        except Exception as e:
            logger.error(f"文档检索失败: {e}")
            return []
    
    async def _arun(
        self,
        query: str,
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """异步执行检索"""
        return self._run(query, top_k)


class RerankerInput(BaseModel):
    """重排序工具输入"""
    query: str = Field(description="用户查询文本")
    documents: List[Dict[str, Any]] = Field(description="待重排序的文档列表")
    top_k: int = Field(default=5, description="返回的文档数量")


class RerankerTool(BaseTool):
    """重排序工具"""
    
    name: str = "document_reranker"
    description: str = "对检索到的文档进行重排序，提高相关性。输入查询和文档列表，返回重排序后的文档。"
    args_schema: Type[BaseModel] = RerankerInput
    
    def _run(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """执行重排序"""
        try:
            reranker = get_reranker_manager()
            reranked = reranker.rerank(query, documents, top_k=top_k)
            return reranked
        except Exception as e:
            logger.error(f"文档重排序失败: {e}")
            return documents[:top_k]
    
    async def _arun(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """异步执行重排序"""
        return self._run(query, documents, top_k)


class KnowledgeBaseInput(BaseModel):
    """知识库查询输入"""
    question: str = Field(description="用户问题")
    context: Optional[str] = Field(default=None, description="上下文信息")


class KnowledgeBaseTool(BaseTool):
    """知识库查询工具（组合检索和重排序）"""
    
    name: str = "knowledge_base"
    description: str = "从知识库中查询相关信息。输入问题，返回最相关的文档内容。"
    args_schema: Type[BaseModel] = KnowledgeBaseInput
    
    retrieval_top_k: int = 10
    rerank_top_k: int = 5
    
    def _run(
        self,
        question: str,
        context: Optional[str] = None
    ) -> str:
        """执行知识库查询"""
        try:
            # 组合查询
            query = question
            if context:
                query = f"{context}\n{question}"
            
            # 检索
            retriever = DocumentRetrieverTool()
            documents = retriever._run(query, top_k=self.retrieval_top_k)
            
            if not documents:
                return "未找到相关信息。"
            
            # 重排序
            reranker = RerankerTool()
            reranked_docs = reranker._run(query, documents, top_k=self.rerank_top_k)
            
            # 格式化结果
            result_parts = []
            for i, doc in enumerate(reranked_docs, 1):
                content = doc.get("content", "")
                score = doc.get("rerank_score", doc.get("score", 0))
                result_parts.append(f"[文档{i}] (相关度: {score:.4f})\n{content}")
            
            return "\n\n".join(result_parts)
            
        except Exception as e:
            logger.error(f"知识库查询失败: {e}")
            return f"查询失败: {str(e)}"
    
    async def _arun(
        self,
        question: str,
        context: Optional[str] = None
    ) -> str:
        """异步执行知识库查询"""
        return self._run(question, context)


def get_rag_tools() -> List[BaseTool]:
    """获取RAG工具列表"""
    return [
        DocumentRetrieverTool(),
        RerankerTool(),
        KnowledgeBaseTool()
    ]
