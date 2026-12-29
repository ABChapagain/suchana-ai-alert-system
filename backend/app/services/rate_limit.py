"""Bounded in-memory sliding-window rate limiter for single-worker FastAPI."""

import math
import threading
import time
from collections import deque

from fastapi import HTTPException, Request


def client_ip(request: Request, trusted_proxies: list[str] | None = None) -> str:
    host = request.client.host if request.client else "unknown"
    if trusted_proxies and host in trusted_proxies:
        forwarded = request.headers.get("x-forwarded-for", "")
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    return host


class SlidingWindowLimiter:
    """Thread-safe bounded sliding-window rate limiter."""

    def __init__(self, max_attempts: int, window_seconds: int, max_keys: int = 10000):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._ops = 0

    def _prune_locked(self, now: float):
        cutoff = now - self.window_seconds
        stale = []
        for key, dq in self._buckets.items():
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if not dq:
                stale.append(key)
        for key in stale:
            del self._buckets[key]
        while len(self._buckets) > self.max_keys:
            oldest_key = next(iter(self._buckets))
            del self._buckets[oldest_key]

    def check(self, key: str, now: float | None = None) -> tuple[bool, int]:
        current = time.monotonic() if now is None else now
        cutoff = current - self.window_seconds
        with self._lock:
            self._ops += 1
            if self._ops % 256 == 0:
                self._prune_locked(current)
            dq = self._buckets.get(key)
            if not dq:
                return True, 0
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if not dq:
                del self._buckets[key]
                return True, 0
            if len(dq) >= self.max_attempts:
                retry_after = max(1, math.ceil(self.window_seconds - (current - dq[0])))
                return False, retry_after
            return True, 0

    def record(self, key: str, now: float | None = None):
        current = time.monotonic() if now is None else now
        cutoff = current - self.window_seconds
        with self._lock:
            if len(self._buckets) >= self.max_keys and key not in self._buckets:
                self._prune_locked(current)
            dq = self._buckets.setdefault(key, deque())
            while dq and dq[0] <= cutoff:
                dq.popleft()
            dq.append(current)

    def hit(self, key: str, now: float | None = None) -> tuple[bool, int]:
        current = time.monotonic() if now is None else now
        allowed, retry_after = self.check(key, now=current)
        if not allowed:
            return False, retry_after
        self.record(key, now=current)
        return True, 0

    def reset(self, key: str):
        with self._lock:
            self._buckets.pop(key, None)


def enforce_limit(limiter: SlidingWindowLimiter, key: str):
    allowed, retry_after = limiter.hit(key)
    if not allowed:
        raise HTTPException(
            429,
            "Too many requests; retry later",
            headers={"Retry-After": str(retry_after)},
        )
