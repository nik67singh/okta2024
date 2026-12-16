"""
Shared thread-safe LRU cache with TTL support.

Single implementation used by DatabaseManager, PromptService, and LLM factory
to avoid duplicate cache code across the codebase.
"""
import time
from collections import OrderedDict
from threading import Lock
from typing import Any, Optional


class LRUCache:
    """Thread-safe LRU cache with TTL support."""

    def __init__(self, max_size: int = 1000, ttl: int = 300):
        self.max_size = max_size
        self.ttl = ttl
        self._data: OrderedDict = OrderedDict()
        self._timestamps: dict[str, float] = {}
        self._lock = Lock()

    def get(self, key, default: Any = None) -> Optional[Any]:
        with self._lock:
            if key not in self._data:
                return default
            if time.time() - self._timestamps.get(key, 0) >= self.ttl:
                self._data.pop(key, None)
                self._timestamps.pop(key, None)
                return default
            self._data.move_to_end(key)
            return self._data[key]

    def set(self, key, value: Any):
        with self._lock:
            if key not in self._data and len(self._data) >= self.max_size:
                oldest_key = next(iter(self._data))
                self._data.pop(oldest_key, None)
                self._timestamps.pop(oldest_key, None)
            self._data[key] = value
            self._data.move_to_end(key)
            self._timestamps[key] = time.time()

    def clear(self, key=None):
        with self._lock:
            if key is not None:
                self._data.pop(key, None)
                self._timestamps.pop(key, None)
            else:
                self._data.clear()
                self._timestamps.clear()
