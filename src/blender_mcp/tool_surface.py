"""Tool surface controls for third-party MCP clients.

Provides tool profiles (env-var controlled, default ``full`` unchanged) and a
FastMCP middleware that normalizes tool results (error flagging and structured
content unwrapping) without touching individual tool implementations.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Iterable, Sequence
from typing import Any

from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext

logger = logging.getLogger(__name__)

PROFILES = {"full", "minimal", "readonly"}

# Curated small surface for clients whose model struggles with ~72 tools.
MINIMAL_TOOLS: tuple[str, ...] = (
    "blender_status",
    "blender_scene",
    "blender_mesh",
    "blender_materials",
    "blender_transform",
    "blender_render",
    "blender_export",
    "blender_import",
    "blender_session",
    "blender_help",
    "blender_lighting",
    "blender_camera",
    "blender_uv",
    "blender_modifiers",
    "server_info",
)

# Inspect-only surface for restrictive setups.
READONLY_TOOLS: tuple[str, ...] = (
    "blender_status",
    "blender_scene",
    "blender_help",
    "server_info",
    "blender_logs",
    "blender_session",
    "blender_api_docs",
    "blender_validation",
    "list_scenes",
    "scene_get_hierarchy",
)


def _resolve_profile(profile: str | None) -> str:
    """Normalize a profile name, logging and falling back to ``full`` if unknown."""
    raw = profile if isinstance(profile, str) else "full"
    normalized = raw.strip().lower() or "full"
    if normalized not in PROFILES:
        logger.warning("Unknown BLENDER_MCP_TOOL_PROFILE %r; falling back to 'full'", raw)
        return "full"
    return normalized


def active_profile() -> str:
    """Return the active tool profile from ``BLENDER_MCP_TOOL_PROFILE`` (default full)."""
    return _resolve_profile(os.environ.get("BLENDER_MCP_TOOL_PROFILE", "full"))


def _allowlist(profile: str) -> tuple[str, ...] | None:
    if profile == "minimal":
        return MINIMAL_TOOLS
    if profile == "readonly":
        return READONLY_TOOLS
    return None


def filter_tools(tool_names: Iterable[str], profile: str) -> list[str]:
    """Filter *tool_names* to the allowlist for *profile*, preserving input order.

    ``full`` passes every name through unchanged (same order).
    """
    names = list(tool_names)
    resolved = _resolve_profile(profile)
    allowlist = _allowlist(resolved)
    if allowlist is None:
        return names
    allowed = set(allowlist)
    return [name for name in names if name in allowed]


def apply_tool_profile(server: Any, profile: str | None = None) -> int:
    """Remove tools not allowed by *profile* from *server*'s local provider.

    Returns the number of registered tools remaining. With ``full`` no tools are
    removed, so the default surface is unchanged.
    """
    from blender_mcp.compat import Tool

    resolved = active_profile() if profile is None else _resolve_profile(profile)
    provider = server.local_provider
    components = _local_components(server)
    registered = [component.name for component in components.values() if isinstance(component, Tool)]
    allowed = set(filter_tools(registered, resolved))
    if resolved != "full":
        for name in registered:
            if name not in allowed:
                try:
                    provider.remove_tool(name)
                except KeyError:
                    pass
    return len(allowed)


def relax_wrapped_output_schemas(server: Any) -> int:
    """Make wrapped tool output schemas accept unwrapped structured content.

    FastMCP publishes ``{"properties": {"result": ...}, "required": ["result"],
    "x-fastmcp-wrap-result": true}`` for tools returning strings/JSON strings.
    After ResultSemanticsMiddleware unwraps structuredContent, MCP clients that
    validate structuredContent against the tool output schema would reject the
    parsed object. Keep the wrap flag (so FastMCP still produces the wrapper) but
    allow any object shape in the published schema.
    """
    from blender_mcp.compat import Tool

    components = _local_components(server)
    relaxed = 0
    for component in components.values():
        if not isinstance(component, Tool):
            continue
        schema = component.output_schema
        if isinstance(schema, dict) and schema.get("x-fastmcp-wrap-result"):
            component.output_schema = {
                "type": "object",
                "additionalProperties": True,
                "x-fastmcp-wrap-result": True,
            }
            relaxed += 1
    return relaxed


_MISSING = object()
_ERROR_FIELDS = ("error", "isError", "is_error")
# Explicit portmanteau-dispatch rejection text, e.g. "Unknown operation: bogus".
_FAILURE_TEXT_PREFIXES = ("Unknown operation:",)
# blender_workflow returns its own multi-step outcome report (success/results);
# callers (and existing clients) consume that report as a normal tool result.
_ERROR_FLAG_EXEMPT_TOOLS = frozenset({"blender_workflow"})


def _try_parse_json(text: Any) -> Any:
    if not isinstance(text, str):
        return _MISSING
    stripped = text.strip()
    if not stripped:
        return _MISSING
    try:
        return json.loads(stripped)
    except (TypeError, ValueError):
        return _MISSING


def _unwrap_structured_content(structured_content: Any) -> tuple[Any, bool]:
    """Unwrap FastMCP's ``{"result": "<json string>"}`` wrapper when it parses as a JSON object.

    Only JSON objects are unwrapped: the MCP ``CallToolResult.structuredContent``
    field is typed as a mapping, so a top-level array cannot be carried there and
    would make the response fail validation.
    """
    if (
        isinstance(structured_content, dict)
        and len(structured_content) == 1
        and "result" in structured_content
        and isinstance(structured_content["result"], str)
    ):
        parsed = _try_parse_json(structured_content["result"])
        if parsed is not _MISSING and isinstance(parsed, dict):
            return parsed, True
    return structured_content, False


def _extract_failure_payload(result: Any) -> dict[str, Any] | None:
    """Return a top-level JSON object payload suitable for error inspection."""
    structured_content = getattr(result, "structured_content", None)
    unwrapped, _ = _unwrap_structured_content(structured_content)
    if isinstance(unwrapped, dict):
        return unwrapped
    for block in getattr(result, "content", None) or []:
        text = getattr(block, "text", None)
        parsed = _try_parse_json(text)
        if isinstance(parsed, dict):
            return parsed
    return None


def _has_explicit_failure_text(result: Any) -> bool:
    for block in getattr(result, "content", None) or []:
        text = getattr(block, "text", None)
        if isinstance(text, str) and text.lstrip().startswith(_FAILURE_TEXT_PREFIXES):
            return True
    return False


def is_failure_result(result: Any) -> bool:
    """Return True when *result* clearly indicates failure.

    Exact rule (conservative):
    - Extract the JSON payload from structured content (unwrapping FastMCP's
      ``{"result": "<json string>"}`` wrapper) or, if needed, from JSON content text.
    - A payload with ``success`` exactly ``True`` is never treated as failure.
    - A payload with ``success`` exactly ``False`` is a failure.
    - A payload without ``success: True`` that has a truthy ``error``, ``isError``
      or ``is_error`` field is a failure.
    - Plain non-JSON text is not scanned for failure words (for example plain
      ``"Error: x"`` is NOT flipped), with one explicit exception: text starting
      with ``"Unknown operation:"`` (a portmanteau dispatch rejection) is a failure.
    """
    payload = _extract_failure_payload(result)
    if isinstance(payload, dict):
        if payload.get("success") is True:
            return False
        if payload.get("success") is False:
            return True
        if any(payload.get(field) for field in _ERROR_FIELDS):
            return True
    return _has_explicit_failure_text(result)


def normalize_tool_result(result: Any, flag_errors: bool = True) -> Any:
    """Apply result semantics to a FastMCP ToolResult.

    - Unwraps ``structured_content == {"result": "<json string>"}`` into the parsed
      dict/list when the string is valid JSON; leaves content text intact. Invalid
      JSON leaves structured_content untouched.
    - Marks the result as an error when :func:`is_failure_result` says it clearly
      indicates failure; never clears an existing error flag. Pass
      ``flag_errors=False`` to unwrap only.
    """
    structured_content = getattr(result, "structured_content", None)
    unwrapped, should_unwrap = _unwrap_structured_content(structured_content)
    updates: dict[str, Any] = {}
    if should_unwrap:
        updates["structured_content"] = unwrapped
    if flag_errors and is_failure_result(result) and not getattr(result, "is_error", False):
        updates["is_error"] = True
    if not updates:
        return result
    if hasattr(result, "model_copy"):
        return result.model_copy(update=updates)
    for key, value in updates.items():
        setattr(result, key, value)
    return result


class ResultSemanticsMiddleware(Middleware):
    """Normalize tool results for third-party MCP clients.

    On every ``tools/call`` this middleware:

    1. Unwraps FastMCP's double-encoded ``structuredContent`` wrapper
       ``{"result": "<json string>"}`` into the parsed JSON object (dict/list)
       when the string parses as JSON. If it is not JSON the wrapper is left alone.
       The ``content`` text is kept intact.
    2. Sets ``isError: true`` when the result clearly indicates failure. Exact rule:
       the parsed payload has ``success`` exactly ``False``, or (without
       ``success: True``) a truthy ``error`` / ``isError`` / ``is_error`` field,
       or plain text begins with the explicit ``"Unknown operation:"`` dispatch
       rejection. Payloads with ``success: True`` are never flipped, and plain
       non-JSON text such as ``"Error: x"`` is not flipped merely for containing
       the word error. Compatibility carve-out: ``blender_workflow`` results are
       unwrapped but not error-flagged, because that tool's payload is its own
       multi-step outcome report (see ``_ERROR_FLAG_EXEMPT_TOOLS``).
    """

    async def on_call_tool(
        self,
        context: MiddlewareContext[Any],
        call_next: CallNext[Any, Any],
    ) -> Any:
        result = await call_next(context)
        tool_name = getattr(getattr(context, "message", None), "name", None)
        return normalize_tool_result(result, flag_errors=tool_name not in _ERROR_FLAG_EXEMPT_TOOLS)


def registered_tool_names(server: Any) -> Sequence[str]:
    """Return names of tools currently registered on *server*'s local provider."""
    from blender_mcp.compat import Tool

    components = _local_components(server)
    return [component.name for component in components.values() if isinstance(component, Tool)]


def _local_components(server: Any) -> dict[str, Any]:
    """Return FastMCP's registered component map, failing loudly if internals moved.

    Tool profile filtering and output-schema relaxation both need the local
    provider's component registry. If a FastMCP upgrade renames or removes the
    private ``_components`` attribute these helpers must not silently no-op (a
    silent no-op would leave a ``readonly`` profile unrestricted, or leave
    wrapped output schemas in place while results are unwrapped).
    """
    provider = getattr(server, "local_provider", None)
    components = getattr(provider, "_components", None)
    if not isinstance(components, dict):
        raise RuntimeError(
            "FastMCP local provider internals changed: cannot read '_components' from "
            "server.local_provider, so tool profile filtering / output-schema relaxation "
            "cannot be applied. Check the installed fastmcp version."
        )
    return components
