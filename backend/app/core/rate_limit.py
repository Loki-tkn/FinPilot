"""Small in-process fixed-window limiter.

Good enough for a single-instance MVP; swap for Redis when running multiple
workers. Limits are keyed by authenticated user, so one account cannot exhaust
another account's AI budget.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from app.core.errors import AppError

_LOCK = threading.Lock()
_BUCKETS: dict[tuple[str, str], deque[float]] = defaultdict(deque)


def check_rate_limit(key: str, scope: str, limit: int, window_seconds: int = 3600) -> None:
    if limit <= 0:
        return

    now = time.monotonic()
    bucket_key = (key, scope)
    with _LOCK:
        bucket = _BUCKETS[bucket_key]
        while bucket and now - bucket[0] > window_seconds:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_in = max(1, int(window_seconds - (now - bucket[0])))
            raise AppError(
                f"Bạn đã dùng hết hạn mức trong giờ. Thử lại sau {retry_in} giây.",
                429,
            )
        bucket.append(now)


def reset_rate_limits() -> None:
    """Test helper."""
    with _LOCK:
        _BUCKETS.clear()
