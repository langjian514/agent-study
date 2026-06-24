"""
重排序模块
使用BGE-Reranker-v2-m3模型进行文档重排序
支持GPU自动检测、CPU多线程推理、结果缓存
"""

from typing import List, Dict, Any, Optional
from sentence_transformers import CrossEncoder
from app.config import settings
from app.core.cache import get_cache_manager
import hashlib
import json
import logging
import os

logger = logging.getLogger(__name__)


def _detect_device() -> str:
    """自动检测可用设备"""
    try:
        import torch
        if torch.cuda.is_available():
            logger.info(f"检测到CUDA设备: {torch.cuda.get_device_name(0)}")
            return "cuda"
    except Exception:
        pass
    return "cpu"


class RerankerManager:
    """重排序管理器"""

    def __init__(self):
        self.model_name = settings.RERANKER_MODEL_NAME
        self.device = _detect_device()
        self.top_k = settings.RERANKER_TOP_K
        self.model: Optional[CrossEncoder] = None
        # CPU 并发线程数
        self.num_workers = min(os.cpu_count() or 4, 8)

    def load_model(self):
        """加载模型"""
        try:
            logger.info(f"正在加载Reranker模型: {self.model_name} 设备={self.device}")
            kwargs = {
                "model_name": self.model_name,
                "max_length": 512,
                "device": self.device,
            }
            # CPU模式启用多线程

            self.model = CrossEncoder(**kwargs)
            logger.info(
                f"Reranker模型加载成功 设备={self.device} "
                f"{'num_workers=' + str(self.num_workers) if self.device == 'cpu' else ''}"
            )
        except Exception as e:
            logger.error(f"加载Reranker模型失败: {e}")
            raise

    def _cache_key(self, query: str, docs: list) -> str:
        """生成重排缓存的key"""
        content = query + "|||" + "|".join(d.get("content", "")[:200] for d in docs)
        return hashlib.md5(content.encode("utf-8")).hexdigest()

    def rerank(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        对文档进行重排序

        Args:
            query: 查询文本
            documents: 文档列表，每个文档包含 content 字段
            top_k: 返回的文档数量

        Returns:
            重排序后的文档列表
        """
        if self.model is None:
            self.load_model()

        if top_k is None:
            top_k = self.top_k

        if not documents:
            return []

        # 尝试缓存命中
        try:
            cache = get_cache_manager()
            ckey = self._cache_key(query, documents)
            cached = cache.get(f"rerank:{ckey}")
            if cached is not None:
                logger.info(f"重排序缓存命中: {len(documents)} 条")
                return cached[:top_k]
        except Exception:
            pass

        # 提取文档内容
        doc_contents = [doc.get("content", "") for doc in documents]
        pairs = [[query, doc] for doc in doc_contents]

        try:
            # 计算重排序分数
            kwargs = {"batch_size": min(len(pairs), 32)}
            if self.device == "cpu":
                kwargs["num_workers"] = self.num_workers

            scores = self.model.predict(pairs, **kwargs)

            # 添加分数到文档
            for i, doc in enumerate(documents):
                doc["rerank_score"] = float(scores[i])

            # 按分数排序
            reranked_docs = sorted(
                documents,
                key=lambda x: x["rerank_score"],
                reverse=True
            )

            result = reranked_docs[:top_k]

            # 缓存结果
            try:
                cache.set(f"rerank:{ckey}", result, expire=300)
            except Exception:
                pass

            return result

        except Exception as e:
            logger.error(f"重排序失败: {e}")
            raise

    def rerank_with_content(
        self,
        query: str,
        contents: List[str],
        top_k: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """对文本内容进行重排序"""
        if self.model is None:
            self.load_model()

        if top_k is None:
            top_k = self.top_k

        if not contents:
            return []

        pairs = [[query, content] for content in contents]

        try:
            kwargs = {"batch_size": min(len(pairs), 32)}
            if self.device == "cpu":
                kwargs["num_workers"] = self.num_workers

            scores = self.model.predict(pairs, **kwargs)

            results = [
                {
                    "index": i,
                    "content": contents[i],
                    "rerank_score": float(scores[i])
                }
                for i in range(len(contents))
            ]

            reranked_results = sorted(
                results,
                key=lambda x: x["rerank_score"],
                reverse=True
            )

            return reranked_results[:top_k]

        except Exception as e:
            logger.error(f"重排序失败: {e}")
            raise


# 全局实例
reranker_manager: Optional[RerankerManager] = None


def get_reranker_manager() -> RerankerManager:
    """获取重排序管理器实例"""
    global reranker_manager
    if reranker_manager is None:
        reranker_manager = RerankerManager()
    return reranker_manager
