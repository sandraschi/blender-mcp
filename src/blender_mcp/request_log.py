"""Recent requests this backend actually received (GET /api/v1/request-log).

Ground truth for "did the webview's fetch reach the backend", checked directly over
HTTP by the CUA smoke test (VERIFICATION.md, Backend Request-Log Instrumentation;
reference: browser-mcp). ``count`` is the running total since start, so a client can
diff two reads even after the 200-entry ring buffer has wrapped.
"""

from __future__ import annotations

import time
from collections import deque
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_REQUEST_LOG: deque[dict[str, Any]] = deque(maxlen=200)
_total = 0


class RequestLogMiddleware:
    """Pure ASGI middleware: records method, path, origin, client and status."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope.get("headers", [])}
        client = scope.get("client")
        entry: dict[str, Any] = {
            "ts": time.time(),
            "method": scope.get("method", ""),
            "path": scope.get("path", ""),
            "origin": headers.get("origin", ""),
            "client": client[0] if client else "",
            "status": -1,
        }

        async def _send(message: Message) -> None:
            if message["type"] == "http.response.start":
                entry["status"] = message["status"]
            await send(message)

        global _total
        try:
            await self.app(scope, receive, _send)
        finally:
            _total += 1
            _REQUEST_LOG.append(entry)


async def request_log_endpoint(request: Request) -> JSONResponse:
    """Recent requests, newest last. ``?origin_contains=tauri`` keeps webview requests only."""
    entries = list(_REQUEST_LOG)
    needle = request.query_params.get("origin_contains", "").lower()
    if needle:
        entries = [e for e in entries if needle in e["origin"].lower()]
        return JSONResponse({"count": len(entries), "requests": entries})
    return JSONResponse({"count": _total, "requests": entries})
