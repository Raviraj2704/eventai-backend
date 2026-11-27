import time
from typing import Any, Optional

_store: dict[str, tuple[float, Any]] = {}


def get_cached(key: str) -> Optional[Any]:
    entry = _store.get(key)
    if not entry:
        return None
    expires_at, value = entry
    if time.time() > expires_at:
        _store.pop(key, None)
        return None
    return value


def set_cached(key: str, value: Any, ttl_seconds: int = 60) -> None:
    _store[key] = (time.time() + ttl_seconds, value)


def clear_cache(prefix: str = "") -> None:
    if not prefix:
        _store.clear()
        return
    for k in list(_store.keys()):
        if k.startswith(prefix):
            _store.pop(k, None)