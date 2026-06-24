"""
Redis缓存模块
"""

from typing import Optional, Any
import redis
import json
import hashlib
from app.config import settings
import logging

logger = logging.getLogger(__name__)


class CacheManager:
    """缓存管理器"""
    
    def __init__(self):
        self.host = settings.REDIS_HOST
        self.port = settings.REDIS_PORT
        self.password = settings.REDIS_PASSWORD
        self.db = settings.REDIS_DB
        self.expire_seconds = settings.CACHE_EXPIRE_SECONDS
        self.client: Optional[redis.Redis] = None
    
    def connect(self):
        """连接Redis"""
        try:
            self.client = redis.Redis(
                host=self.host,
                port=self.port,
                password=self.password,
                db=self.db,
                decode_responses=True
            )
            # 测试连接
            self.client.ping()
            logger.info(f"成功连接到Redis: {self.host}:{self.port}")
        except Exception as e:
            logger.error(f"连接Redis失败: {e}")
            raise
    
    def disconnect(self):
        """断开连接"""
        if self.client:
            self.client.close()
            logger.info("Redis连接已关闭")
    
    def _generate_key(self, prefix: str, content: str) -> str:
        """生成缓存键"""
        content_hash = hashlib.md5(content.encode()).hexdigest()
        return f"{prefix}:{content_hash}"
    
    def get(self, key: str) -> Optional[Any]:
        """
        获取缓存
        
        Args:
            key: 缓存键
        
        Returns:
            缓存值，不存在返回None
        """
        try:
            value = self.client.get(key)
            if value:
                return json.loads(value)
            return None
        except Exception as e:
            logger.error(f"获取缓存失败: {e}")
            return None
    
    def set(
        self,
        key: str,
        value: Any,
        expire: Optional[int] = None
    ) -> bool:
        """
        设置缓存
        
        Args:
            key: 缓存键
            value: 缓存值
            expire: 过期时间（秒）
        
        Returns:
            是否成功
        """
        try:
            if expire is None:
                expire = self.expire_seconds
            
            serialized = json.dumps(value, ensure_ascii=False)
            return self.client.setex(key, expire, serialized)
        except Exception as e:
            logger.error(f"设置缓存失败: {e}")
            return False
    
    def delete(self, key: str) -> bool:
        """删除缓存"""
        try:
            return bool(self.client.delete(key))
        except Exception as e:
            logger.error(f"删除缓存失败: {e}")
            return False
    
    def exists(self, key: str) -> bool:
        """检查缓存是否存在"""
        try:
            return bool(self.client.exists(key))
        except Exception as e:
            logger.error(f"检查缓存失败: {e}")
            return False
    
    def cache_query_result(
        self,
        query: str,
        result: Any,
        prefix: str = "query"
    ) -> bool:
        """
        缓存查询结果
        
        Args:
            query: 查询文本
            result: 查询结果
            prefix: 缓存键前缀
        
        Returns:
            是否成功
        """
        key = self._generate_key(prefix, query)
        return self.set(key, result)
    
    def get_cached_query(
        self,
        query: str,
        prefix: str = "query"
    ) -> Optional[Any]:
        """
        获取缓存的查询结果
        
        Args:
            query: 查询文本
            prefix: 缓存键前缀
        
        Returns:
            缓存结果，不存在返回None
        """
        key = self._generate_key(prefix, query)
        return self.get(key)
    
    def cache_embedding(
        self,
        text: str,
        embedding: list,
        prefix: str = "embedding"
    ) -> bool:
        """缓存文本向量"""
        key = self._generate_key(prefix, text)
        return self.set(key, embedding, expire=86400)  # 24小时
    
    def get_cached_embedding(
        self,
        text: str,
        prefix: str = "embedding"
    ) -> Optional[list]:
        """获取缓存的文本向量"""
        key = self._generate_key(prefix, text)
        return self.get(key)
    
    def clear_pattern(self, pattern: str) -> int:
        """清除匹配模式的所有缓存"""
        try:
            keys = self.client.keys(pattern)
            if keys:
                return self.client.delete(*keys)
            return 0
        except Exception as e:
            logger.error(f"清除缓存失败: {e}")
            return 0


# 全局实例
cache_manager: Optional[CacheManager] = None


def get_cache_manager() -> CacheManager:
    """获取缓存管理器实例"""
    global cache_manager
    if cache_manager is None:
        cache_manager = CacheManager()
    return cache_manager