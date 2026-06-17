"""Redis 缓存服务"""
from __future__ import annotations

import json
from typing import Any, Optional

from app.config import settings


class CacheService:
    """Redis 缓存"""

    def __init__(self):
        self._client = None

    async def _get_client(self):
        if self._client is None:
            import redis.asyncio as redis
            try:
                self._client = redis.Redis(
                    host=settings.REDIS_HOST,
                    port=settings.REDIS_PORT,
                    db=settings.REDIS_DB,
                    password=settings.REDIS_PASSWORD or None,
                    decode_responses=True,
                    socket_connect_timeout=2,
                )
                await self._client.ping()
            except Exception:
                self._client = None
        return self._client

    async def get(self, key: str) -> Optional[Any]:
        client = await self._get_client()
        if not client:
            return None
        try:
            data = await client.get(key)
            if data:
                return json.loads(data)
        except Exception:
            pass
        return None

    async def set(self, key: str, value: Any, ttl: int = None) -> bool:
        client = await self._get_client()
        if not client:
            return False
        try:
            ttl = ttl or settings.CACHE_TTL
            await client.set(key, json.dumps(value, ensure_ascii=False), ex=ttl)
            return True
        except Exception:
            return False

    async def delete(self, key: str) -> bool:
        client = await self._get_client()
        if not client:
            return False
        try:
            await client.delete(key)
            return True
        except Exception:
            return False

    async def clear_pattern(self, pattern: str) -> int:
        """按模式清除缓存"""
        client = await self._get_client()
        if not client:
            return 0
        try:
            keys = await client.keys(pattern)
            if keys:
                return await client.delete(*keys)
        except Exception:
            pass
        return 0

    def make_key(self, prefix: str, *parts: str) -> str:
        """生成缓存键"""
        return f"kb:{prefix}:" + ":".join(str(p) for p in parts)


# 全局单例
_cache_service: Optional[CacheService] = None


def get_cache_service() -> CacheService:
    global _cache_service
    if _cache_service is None:
        _cache_service = CacheService()
    return _cache_service
