"""Lightweight TTL cache abstraction with optional Redis integration."""

from __future__ import annotations

import json
import time
from typing import Any


class MemoryTTLCache:
    """In-process TTL key-value cache used in tests and standalone deployments."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[Any, float | None]] = {}

    async def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        value, expires_at = entry
        if expires_at is not None and time.monotonic() > expires_at:
            self._store.pop(key, None)
            return None
        return value

    async def set(self, key: str, value: Any, ttl_seconds: int = 300) -> None:
        expires_at = time.monotonic() + ttl_seconds if ttl_seconds > 0 else None
        self._store[key] = (value, expires_at)

    async def delete(self, key: str) -> None:
        self._store.pop(key, None)

    async def clear(self) -> None:
        self._store.clear()

    def serialize(self, value: Any) -> str:
        return json.dumps(value, default=str)


cache_backend = MemoryTTLCache()
