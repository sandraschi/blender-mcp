"""Refuses state-changing requests that a foreign web page sends to this local server."""

import re
from collections.abc import Collection

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class OriginGuard:
    """Answers 403 when the Origin header names a site that is not allowed.

    CORS only hides the answer from a foreign page; the request itself still runs. Browsers always
    send Origin with a POST. Local clients such as curl or MCP clients send none and pass.
    """

    def __init__(self, app: ASGIApp, allow_origins: Collection[str], allow_origin_regex: str) -> None:
        self.app = app
        self.allow_origins = frozenset(allow_origins)
        self.allow_origin_regex = re.compile(allow_origin_regex)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in SAFE_METHODS:
            origin = Headers(scope=scope).get("origin")
            if (
                origin is not None
                and origin not in self.allow_origins
                and not self.allow_origin_regex.fullmatch(origin)
            ):
                response = JSONResponse({"detail": "Origin not allowed"}, status_code=403)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
