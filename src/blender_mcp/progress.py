"""Progress reporting helper for Blender MCP tools."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def _has_progress_token(ctx: Any) -> bool:
    """Return True only when the client supplied an MCP progress token."""
    try:
        request_context = getattr(ctx, "request_context", None)
        if request_context is None:
            return False
        meta = getattr(request_context, "meta", None)
        if meta is None:
            return False
        return getattr(meta, "progressToken", None) is not None
    except Exception:
        return False


async def report_progress(ctx: Any, current: float, total: float, message: str = "") -> None:
    """Send a progress notification when possible; never break a tool call.

    No-op when *ctx* is None or when the client did not provide a progress token.
    FastMCP 3.4.16's signature is
    ``Context.report_progress(progress: float, total: float | None = None,
    message: str | None = None)``.
    """
    if ctx is None:
        return
    if not _has_progress_token(ctx):
        return
    try:
        await ctx.report_progress(progress=current, total=total, message=message)
    except Exception:
        logger.debug("Progress notification failed", exc_info=True)
