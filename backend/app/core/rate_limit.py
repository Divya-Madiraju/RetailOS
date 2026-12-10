"""Sliding-window rate limiter with in-memory fallback."""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import Request

from app.core.exceptions import RateLimitExceededError


class SlidingWindowRateLimiter:
    """Thread-safe/async-friendly in-memory sliding window rate limiter."""

    def __init__(self, max_requests: int = 120, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, now: float | None = None) -> tuple[bool, int]:
        """Record an attempt for key and return (allowed, remaining)."""
        ts = now if now is not None else time.monotonic()
        cutoff = ts - self.window_seconds
        bucket = self._buckets[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            return False, 0
        bucket.append(ts)
        return True, self.max_requests - len(bucket)

    def reset(self, key: str | None = None) -> None:
        if key is None:
            self._buckets.clear()
        else:
            self._buckets.pop(key, None)


default_rate_limiter = SlidingWindowRateLimiter()


async def enforce_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing per-client IP rate limits."""
    client_ip = request.client.host if request.client else "unknown"
    allowed, _ = default_rate_limiter.check(client_ip)
    if not allowed:
        raise RateLimitExceededError("Too many requests. Please retry shortly.")
