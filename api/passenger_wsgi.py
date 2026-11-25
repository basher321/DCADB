"""Entry point for the CloudLinux/LiteSpeed Python app on api.dcaban.org.

The server speaks WSGI; a2wsgi bridges it to the FastAPI (ASGI) app.

The bridge is created lazily *per process*: LiteSpeed imports this file once and then forks
workers, and a2wsgi's event-loop thread would not survive the fork (requests hang forever).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from app.main import app  # noqa: E402

_bridge = None
_bridge_pid = None


def application(environ, start_response):
    global _bridge, _bridge_pid
    if _bridge is None or _bridge_pid != os.getpid():
        from a2wsgi import ASGIMiddleware

        _bridge = ASGIMiddleware(app)
        _bridge_pid = os.getpid()
    return _bridge(environ, start_response)
