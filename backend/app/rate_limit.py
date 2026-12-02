"""Per-user sliding-window rate limiting for API routes."""

from __future__ import annotations

import math
import threading
import time
from collections import deque


class RateLimiter:
    """Thread-safe in-memory per-user sliding-window rate limiter."""

    def __init__(self, window_seconds: int = 60) -> None:
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = {}

    def check(self, *, uid: str, bucket: str, limit: int) -> tuple[bool, int]:
        """Record a request if under `limit` in the window; return (allowed, retry_after_sec)."""
        if limit <= 0:
            return False, self.window_seconds

        now = time.monotonic()
        cutoff = now - self.window_seconds
        key = (uid, bucket)

        with self._lock:
            queue = self._hits.setdefault(key, deque())
            while queue and queue[0] <= cutoff:
                queue.popleft()

            if len(queue) >= limit:
                oldest = queue[0]
                retry_after = max(1, int(math.ceil((oldest + self.window_seconds) - now)))
                return False, retry_after

            queue.append(now)
            return True, 0

    def reset(self) -> None:
        """Clear all recorded hits (useful for test isolation)."""
        with self._lock:
            self._hits.clear()
