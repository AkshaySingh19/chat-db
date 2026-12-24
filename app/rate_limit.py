"""A tiny in-memory rate limiter: at most N requests per key in a time window."""

import threading
import time
from collections import deque

MAX_KEYS = 1000


class SlidingWindowLimiter:
    """Allow at most `limit` calls per key during the last `window_seconds`."""

    def __init__(self, limit, window_seconds, clock=time.monotonic):
        self.limit = limit
        self.window_seconds = window_seconds
        self.clock = clock
        self._hits = {}
        self._lock = threading.Lock()

    def allow(self, key):
        """Record a call for `key` and return False if it is over the limit."""
        now = self.clock()
        cutoff = now - self.window_seconds
        with self._lock:
            if len(self._hits) >= MAX_KEYS:
                self._hits = {
                    k: q for k, q in self._hits.items() if q and q[-1] > cutoff
                }
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True

    def reset(self):
        """Forget all recorded calls (used by tests)."""
        with self._lock:
            self._hits.clear()
