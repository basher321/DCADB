"""Small in-memory rate limiter (specs/api/05_auth.md). Per process, reset on restart; enough
while the API runs as one small Passenger app. A shared limiter is a deployment-step concern."""
import math
import threading
import time
from collections import defaultdict, deque

from .errors import AppError

_hits: dict[tuple[str, str], deque] = defaultdict(deque)
_lock = threading.Lock()


def hit(bucket: str, key: str | None, limit: int, window_seconds: int) -> None:
    """Count one attempt; raise 429 too_many_requests (with Retry-After) above the limit."""
    if not key:
        return
    now = time.monotonic()
    with _lock:
        q = _hits[(bucket, key.lower())]
        while q and q[0] <= now - window_seconds:
            q.popleft()
        if len(q) >= limit:
            retry = max(1, math.ceil(q[0] + window_seconds - now))
            raise AppError("too_many_requests", "Too many attempts. Please wait a little and try again.", 429,
                           {"retry_after_seconds": retry}, headers={"Retry-After": str(retry)})
        q.append(now)


def reset() -> None:
    with _lock:
        _hits.clear()
