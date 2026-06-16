import time
from dataclasses import dataclass
from threading import Lock


@dataclass
class Bucket:
    window_started_at: float
    count: int


class FixedWindowRateLimiter:
    def __init__(self, limit: int, window_seconds: int = 60) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._buckets: dict[str, Bucket] = {}
        self._lock = Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()

        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None or now - bucket.window_started_at >= self.window_seconds:
                self._buckets[key] = Bucket(window_started_at=now, count=1)
                return True

            if bucket.count >= self.limit:
                return False

            bucket.count += 1
            return True

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
