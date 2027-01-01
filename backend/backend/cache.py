"""
backend/cache.py
----------------
A tiny thread-safe memory cache with an expiry time. Used so the same DOI is
never requested twice from the same registry within a few hours.
Only definite answers (found / not found) are cached - never errors.
"""
import threading
import time

from config import settings


class TTLCache:
    def __init__(self, ttl_seconds: float = None):
        self._ttl = ttl_seconds if ttl_seconds is not None else settings.CACHE_TTL_SECONDS
        self._data = {}
        self._lock = threading.Lock()

    def get(self, key):
        with self._lock:
            item = self._data.get(key)
            if not item:
                return None
            expires, value = item
            if expires < time.time():
                del self._data[key]
                return None
            return value

    def set(self, key, value):
        with self._lock:
            self._data[key] = (time.time() + self._ttl, value)

    def clear(self):
        with self._lock:
            self._data.clear()

    def __len__(self):
        with self._lock:
            return len(self._data)


lookup_cache = TTLCache()
