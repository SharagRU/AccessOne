from __future__ import annotations

import json
import os
import time
from threading import Lock
from typing import Any


class CacheStore:
    def __init__(self, redis_url: str | None = None) -> None:
        self.redis_url = redis_url if redis_url is not None else os.getenv("REDIS_URL", "")
        self._lock = Lock()
        self._memory: dict[str, tuple[float, str]] = {}
        self._redis = None

        if self.redis_url:
            try:
                import redis

                client = redis.Redis.from_url(self.redis_url, decode_responses=True, socket_connect_timeout=0.5)
                client.ping()
                self._redis = client
            except Exception:
                self._redis = None

    @staticmethod
    def _idem_key(user_id: str, key: str) -> str:
        return f"accessone:idem:{user_id}:{key}"

    def get_json(self, user_id: str, key: str | None) -> dict[str, Any] | None:
        if not key:
            return None
        namespaced = self._idem_key(user_id, key)
        if self._redis is not None:
            try:
                raw = self._redis.get(namespaced)
                return json.loads(raw) if raw else None
            except Exception:
                pass

        with self._lock:
            item = self._memory.get(namespaced)
            if not item:
                return None
            expires_at, raw = item
            if time.monotonic() > expires_at:
                del self._memory[namespaced]
                return None
            return json.loads(raw)

    def set_json(self, user_id: str, key: str | None, value: dict[str, Any], ttl_seconds: int = 3600) -> None:
        if not key:
            return
        namespaced = self._idem_key(user_id, key)
        serialized = json.dumps(value)
        if self._redis is not None:
            try:
                self._redis.setex(namespaced, ttl_seconds, serialized)
                return
            except Exception:
                pass

        with self._lock:
            self._memory[namespaced] = (time.monotonic() + ttl_seconds, serialized)