"""Tiny in-memory TTL cache (specs/backend/10_reports_assistant.md). One process: each Passenger
worker keeps its own copy, which is fine for 60-second dashboards and 5-minute reports."""
import threading
import time
from typing import Any, Callable, Hashable

_store: dict[Hashable, tuple[float, Any]] = {}
_lock = threading.Lock()


def get_or_set(key: Hashable, ttl_seconds: float, make: Callable[[], Any]) -> Any:
    now = time.monotonic()
    with _lock:
        hit = _store.get(key)
        if hit is not None and hit[0] > now:
            return hit[1]
    value = make()  # outside the lock: a slow query must not block other keys
    with _lock:
        _store[key] = (time.monotonic() + ttl_seconds, value)
        if len(_store) > 500:  # drop expired entries now and then
            for k in [k for k, (exp, _) in _store.items() if exp <= time.monotonic()]:
                _store.pop(k, None)
    return value


def clear() -> None:
    with _lock:
        _store.clear()
