"""
Lightweight, thread-safe in-memory TTL cache with key invalidation.
Accelerates read-heavy calculation endpoints (e.g., priority scores and study progress).
"""
import time
import logging
import threading
from functools import wraps
from config import Config

logger = logging.getLogger(__name__)


class SimpleTTLCache:
    """Thread-safe in-memory cache with Time-To-Live support."""

    def __init__(self, default_timeout=None):
        self._default_timeout = default_timeout or Config.CACHE_DEFAULT_TIMEOUT
        self._cache = {}  # key -> (value, expiry_timestamp)
        self._lock = threading.Lock()

    def get(self, key):
        """Retrieve value if key exists and has not expired."""
        with self._lock:
            item = self._cache.get(key)
            if item is None:
                return None
            val, expiry = item
            if time.time() > expiry:
                del self._cache[key]
                return None
            return val

    def set(self, key, value, timeout=None):
        """Store key-value pair with expiration."""
        ttl = timeout if timeout is not None else self._default_timeout
        expiry = time.time() + ttl
        with self._lock:
            self._cache[key] = (value, expiry)

    def delete(self, key):
        """Delete specific key from cache."""
        with self._lock:
            self._cache.pop(key, None)

    def delete_prefix(self, prefix):
        """Invalidate all keys matching prefix (e.g., 'user_1:')."""
        with self._lock:
            to_del = [k for k in self._cache if k.startswith(prefix)]
            for k in to_del:
                del self._cache[k]

    def clear(self):
        """Clear the entire cache."""
        with self._lock:
            self._cache.clear()


# Global cache instance
cache = SimpleTTLCache()


def cached_endpoint(prefix, timeout=None, key_builder=None):
    """
    Decorator to cache endpoint responses for read-only query routes.
    """
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if key_builder:
                cache_key = f"{prefix}:{key_builder(*args, **kwargs)}"
            else:
                arg_str = "_".join(str(a) for a in args)
                kwarg_str = "_".join(f"{k}={v}" for k, v in sorted(kwargs.items()))
                cache_key = f"{prefix}:{arg_str}:{kwarg_str}"

            cached_data = cache.get(cache_key)
            if cached_data is not None:
                return cached_data

            result = f(*args, **kwargs)
            # Only cache successful 200 responses
            if isinstance(result, tuple) and len(result) >= 2 and result[1] == 200:
                cache.set(cache_key, result, timeout=timeout)
            return result
        return wrapped
    return decorator


def invalidate_user_cache(user_id):
    """Convenience helper to invalidate all cached data for a user."""
    cache.delete_prefix(f"user_{user_id}:")
