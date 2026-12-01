import hashlib
import time
from collections import OrderedDict

CACHEABLE_PREFIXES = (
    "/api/v1/sessions",
    "/api/v1/speakers",
    "/api/v1/announcements",
    "/api/v1/partnerships",
    "/api/v1/challenges",
    "/api/v1/leaderboard",
    "/api/v1/resources",
)

MUTATION_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
MAX_CACHE_ENTRIES = 500
MAX_BODY_BYTES = 512 * 1024  # 512 KB cap per cached response


class ResponseCacheMiddleware:
    """Pure ASGI TTL response cache (safe for StreamingResponse / SSE)."""

    def __init__(self, app, ttl_seconds: int = 60):
        self.app = app
        self.ttl = ttl_seconds
        self._store: OrderedDict[tuple, tuple[float, int, list, bytes]] = OrderedDict()

    def _is_cacheable_path(self, path: str) -> bool:
        return any(path == p or path.startswith(p + "/") for p in CACHEABLE_PREFIXES)

    def _auth_fingerprint(self, headers: list[tuple[bytes, bytes]]) -> str:
        auth = b""
        cookie = b""
        for k, v in headers:
            lk = k.lower()
            if lk == b"authorization":
                auth = v
            elif lk == b"cookie":
                cookie = v
        if not auth and not cookie:
            return "anon"
        return hashlib.sha256(auth + b"|" + cookie).hexdigest()[:16]

    def _get_cached(self, key: tuple):
        item = self._store.get(key)
        if not item:
            return None
        expires_at, status, headers, body = item
        if time.monotonic() > expires_at:
            self._store.pop(key, None)
            return None
        self._store.move_to_end(key)
        return status, headers, body

    def _set_cached(self, key: tuple, status: int, headers: list, body: bytes):
        if len(body) > MAX_BODY_BYTES:
            return
        self._store[key] = (time.monotonic() + self.ttl, status, headers, body)
        self._store.move_to_end(key)
        while len(self._store) > MAX_CACHE_ENTRIES:
            self._store.popitem(last=False)

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "GET").upper()
        path = scope.get("path", "")

        # Invalidate cache on any write/mutation so changes show immediately
        if method in MUTATION_METHODS:
            self._store.clear()
            await self.app(scope, receive, send)
            return

        # Pass through everything except cacheable GET endpoints
        if method != "GET" or not self._is_cacheable_path(path):
            await self.app(scope, receive, send)
            return

        query = scope.get("query_string", b"")
        auth_hash = self._auth_fingerprint(scope.get("headers", []))
        cache_key = (path, query, auth_hash)

        cached = self._get_cached(cache_key)
        if cached is not None:
            status, headers, body = cached
            out_headers = [(k, v) for k, v in headers if k.lower() != b"x-cache"]
            out_headers.append((b"x-cache", b"HIT"))
            await send({"type": "http.response.start", "status": status, "headers": out_headers})
            await send({"type": "http.response.body", "body": body, "more_body": False})
            return

        captured_status = None
        captured_headers = []
        body_chunks = []
        is_json = False

        async def send_wrapper(message):
            nonlocal captured_status, captured_headers, is_json
            if message["type"] == "http.response.start":
                captured_status = message["status"]
                raw_headers = list(message.get("headers", []))
                is_json = any(
                    k.lower() == b"content-type" and b"application/json" in v.lower()
                    for k, v in raw_headers
                )
                captured_headers = [
                    (k, v)
                    for k, v in raw_headers
                    if k.lower() not in {b"transfer-encoding", b"x-cache"}
                ]
                out_headers = list(raw_headers) + [(b"x-cache", b"MISS")]
                await send({**message, "headers": out_headers})
                return

            if message["type"] == "http.response.body":
                chunk = message.get("body", b"")
                if captured_status == 200 and is_json and chunk:
                    body_chunks.append(chunk)
                if not message.get("more_body", False) and captured_status == 200 and is_json:
                    full_body = b"".join(body_chunks)
                    clean_headers = [
                        (k, v) for k, v in captured_headers if k.lower() != b"content-length"
                    ]
                    clean_headers.append((b"content-length", str(len(full_body)).encode()))
                    self._set_cached(cache_key, captured_status, clean_headers, full_body)
                await send(message)
                return

            await send(message)

        await self.app(scope, receive, send_wrapper)
