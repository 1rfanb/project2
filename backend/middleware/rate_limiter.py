"""
Thread-safe, Sliding-Window In-Memory Rate Limiter for Flask.
Protects authentication endpoints from brute force and AI endpoints from abuse.
"""
import time
import logging
import threading
from functools import wraps
from flask import request, jsonify
from config import Config

logger = logging.getLogger(__name__)


class SlidingWindowRateLimiter:
    """Thread-safe sliding-window rate limiter with automated stale entry pruning."""

    def __init__(self):
        self._lock = threading.Lock()
        self._records = {}  # key -> list of float timestamps
        self._cleanup_counter = 0

    def _get_client_key(self, custom_key=None):
        """Extract client identifier from IP or custom key."""
        if custom_key:
            return str(custom_key)
        # Handle reverse proxies if present
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            ip = forwarded.split(",")[0].strip()
        else:
            ip = request.remote_addr or "127.0.0.1"
        return f"{ip}:{request.endpoint or request.path}"

    def is_rate_limited(self, key, max_requests, window_seconds):
        """
        Check if the key has exceeded max_requests within window_seconds.
        Returns (is_limited, retry_after_seconds).
        """
        now = time.time()
        cutoff = now - window_seconds

        with self._lock:
            self._cleanup_counter += 1
            # Periodic cleanup of expired records every 500 checks
            if self._cleanup_counter > 500:
                self._prune_expired(now)
                self._cleanup_counter = 0

            timestamps = self._records.get(key, [])
            # Filter timestamps inside current window
            valid_timestamps = [ts for ts in timestamps if ts > cutoff]

            if len(valid_timestamps) >= max_requests:
                earliest = valid_timestamps[0]
                retry_after = max(1, int(window_seconds - (now - earliest)))
                self._records[key] = valid_timestamps
                return True, retry_after

            valid_timestamps.append(now)
            self._records[key] = valid_timestamps
            return False, 0

    def _prune_expired(self, now):
        """Remove empty or fully expired buckets."""
        expired_keys = []
        for k, timestamps in self._records.items():
            if not timestamps or timestamps[-1] < (now - 3600):
                expired_keys.append(k)
        for k in expired_keys:
            del self._records[k]

    def reset(self):
        """Clear all rate limit records (useful for test suites)."""
        with self._lock:
            self._records.clear()
            self._cleanup_counter = 0


# Global singleton limiter
_limiter = SlidingWindowRateLimiter()


def rate_limit(max_requests=10, window_seconds=60, key_func=None):
    """
    Decorator to apply rate limiting to Flask route handlers.

    Usage:
        @auth_bp.route("/api/login", methods=["POST"])
        @rate_limit(max_requests=10, window_seconds=60)
        def login():
            ...
    """
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if not Config.RATE_LIMIT_ENABLED:
                return f(*args, **kwargs)

            key = _limiter._get_client_key(key_func() if key_func else None)
            limited, retry_after = _limiter.is_rate_limited(key, max_requests, window_seconds)

            if limited:
                logger.warning("Rate limit exceeded for %s on %s (retry_after=%ss)", key, request.path, retry_after)
                resp = jsonify({
                    "message": "Too many requests. Please slow down and try again.",
                    "retry_after": retry_after
                })
                resp.status_code = 429
                resp.headers["Retry-After"] = str(retry_after)
                return resp

            return f(*args, **kwargs)
        return wrapped
    return decorator


def reset_rate_limiter():
    """Helper for test suites."""
    _limiter.reset()
