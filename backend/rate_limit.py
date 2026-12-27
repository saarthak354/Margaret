import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    """
    Sliding-window rate limiter kept in memory.
    Counts are per server process and reset on restart, which matches the
    single-process setup the background processing already assumes.
    """

    def __init__(self, limit: int, window_seconds: int):
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str) -> float | None:
        """
        Records an attempt for key. Returns None if it's allowed, otherwise
        the number of seconds until the next attempt will be.
        """
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - self.window:
                hits.popleft()

            if len(hits) >= self.limit:
                return hits[0] + self.window - now

            hits.append(now)
            return None
