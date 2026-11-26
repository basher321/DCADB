"""X-Request-ID, request logging and the safe 500 (specs/api/04_foundation.md).

A pure ASGI middleware, so it also covers errors no handler caught: the client gets the safe
500 body with its request id; the log gets the stack.
"""
import json
import logging
import time
import uuid
from contextvars import ContextVar

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
log = logging.getLogger("dcab.request")


def current_request_id() -> str | None:
    return _request_id.get()


def _valid_uuid(value: str | None) -> bool:
    try:
        return value is not None and str(uuid.UUID(value)) == value.lower()
    except ValueError:
        return False


class RequestContextMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        incoming = next((v.decode("latin-1") for k, v in scope.get("headers", []) if k == b"x-request-id"), None)
        rid = incoming.lower() if _valid_uuid(incoming) else str(uuid.uuid4())
        token = _request_id.set(rid)
        start = time.perf_counter()
        status = {"code": 500, "started": False}

        async def send_with_id(message):
            if message["type"] == "http.response.start":
                status["code"], status["started"] = message["status"], True
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"x-request-id"]
                headers.append((b"x-request-id", rid.encode()))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception:
            log.exception("unhandled error")
            if not status["started"]:
                body = json.dumps({"error": {"code": "internal_error",
                                             "message": "Something went wrong. Please try again.",
                                             "details": None, "request_id": rid}}).encode()
                await send_with_id({"type": "http.response.start", "status": 500,
                                    "headers": [(b"content-type", b"application/json"),
                                                (b"content-length", str(len(body)).encode())]})
                await send_with_id({"type": "http.response.body", "body": body})
        finally:
            log.info("request", extra={"method": scope.get("method"), "path": scope.get("path"),
                                       "status": status["code"],
                                       "duration_ms": round((time.perf_counter() - start) * 1000, 1)})
            _request_id.reset(token)
