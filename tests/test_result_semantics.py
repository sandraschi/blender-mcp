"""Tests for result normalization semantics and progress helper."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastmcp.tools.base import ToolResult
from mcp.types import TextContent

from blender_mcp.progress import report_progress
from blender_mcp.tool_surface import ResultSemanticsMiddleware, normalize_tool_result

_SENTINEL = object()
_WRAP_META = {"fastmcp": {"wrap_result": True}}


def _make_result(text: str, structured_content=_SENTINEL, meta=_WRAP_META) -> ToolResult:
    kwargs = {"content": [TextContent(type="text", text=text)]}
    if structured_content is not _SENTINEL:
        kwargs["structured_content"] = structured_content
    if meta is not None:
        kwargs["meta"] = meta
    return ToolResult(**kwargs)


def test_payload_success_false_marks_error():
    payload = {"success": False, "error": "nope"}
    result = _make_result(json.dumps(payload), structured_content=payload)
    normalized = normalize_tool_result(result)
    assert normalized.is_error is True
    assert normalized.structured_content == payload


def test_payload_success_true_is_never_error():
    payload = {"success": True, "error": "just a warning"}
    result = _make_result(json.dumps(payload), structured_content=payload)
    normalized = normalize_tool_result(result)
    assert normalized.is_error is False
    assert normalized.structured_content == payload


def test_truthy_error_without_success_true_marks_error():
    for key in ("error", "isError", "is_error"):
        payload = {key: "boom"}
        result = _make_result(json.dumps(payload), structured_content=payload)
        assert normalize_tool_result(result).is_error is True


def test_json_string_payload_unwrapped_and_marked_error():
    payload = {"success": False, "error": "bad operation"}
    text = json.dumps(payload)
    result = _make_result(text, structured_content={"result": text})
    normalized = normalize_tool_result(result)
    assert normalized.is_error is True
    assert normalized.structured_content == payload
    assert [block.text for block in normalized.content] == [text]
    assert normalized.meta == _WRAP_META


def test_plain_text_error_not_flipped():
    text = "Error: something broke"
    result = _make_result(text, structured_content={"result": text})
    normalized = normalize_tool_result(result)
    assert normalized.is_error is False
    assert normalized.structured_content == {"result": text}
    assert [block.text for block in normalized.content] == [text]


def test_non_json_wrapper_left_alone():
    text = "hello world"
    result = _make_result(text, structured_content={"result": text})
    normalized = normalize_tool_result(result)
    assert normalized.structured_content == {"result": text}
    assert normalized.is_error is False


def test_json_array_payload_left_wrapped():
    # CallToolResult.structuredContent must be a mapping, so a top-level JSON array
    # cannot be unwrapped there (it would fail MCP result validation).
    text = "[1, 2]"
    result = _make_result(text, structured_content={"result": text})
    normalized = normalize_tool_result(result)
    assert normalized.structured_content == {"result": text}
    assert normalized.is_error is False
    assert [block.text for block in normalized.content] == [text]


def test_unknown_operation_text_marks_error():
    text = "Unknown operation: bogus"
    result = _make_result(text, structured_content={"result": text})
    normalized = normalize_tool_result(result)
    assert normalized.is_error is True
    assert normalized.structured_content == {"result": text}


async def test_middleware_normalizes_tool_result():
    payload = {"success": False, "error": "boom"}
    text = json.dumps(payload)
    raw = _make_result(text, structured_content={"result": text})
    middleware = ResultSemanticsMiddleware()
    call_next = AsyncMock(return_value=raw)
    out = await middleware.on_call_tool(MagicMock(), call_next)
    assert out.is_error is True
    assert out.structured_content == payload
    assert [block.text for block in out.content] == [text]


async def test_blender_mesh_bogus_operation_is_error_via_app():
    from blender_mcp.app import get_app

    result = await get_app().call_tool("blender_mesh", {"operation": "definitely_not_an_operation"})
    assert result.is_error is True
    assert "Unknown operation: definitely_not_an_operation" in [block.text for block in result.content]
    mcp_result = result.to_mcp_result()
    assert getattr(mcp_result, "isError", False) is True


async def test_report_progress_noop_when_ctx_none_or_no_token():
    await report_progress(None, 1, 10, "ignored")

    ctx = SimpleNamespace(request_context=None, report_progress=AsyncMock())
    await report_progress(ctx, 1, 10, "ignored")
    ctx.report_progress.assert_not_awaited()

    ctx_no_token = SimpleNamespace(
        request_context=SimpleNamespace(meta=SimpleNamespace(progressToken=None)),
        report_progress=AsyncMock(),
    )
    await report_progress(ctx_no_token, 1, 10, "ignored")
    ctx_no_token.report_progress.assert_not_awaited()


async def test_report_progress_calls_context_when_token_present():
    ctx = SimpleNamespace(
        request_context=SimpleNamespace(meta=SimpleNamespace(progressToken="token-1")),
        report_progress=AsyncMock(),
    )
    await report_progress(ctx, 2.0, 4.0, "halfway")
    ctx.report_progress.assert_awaited_once_with(progress=2.0, total=4.0, message="halfway")


async def test_report_progress_swallows_send_errors():
    ctx = SimpleNamespace(
        request_context=SimpleNamespace(meta=SimpleNamespace(progressToken="token-1")),
        report_progress=AsyncMock(side_effect=RuntimeError("session gone")),
    )
    await report_progress(ctx, 1.0, 2.0, "still safe")


def test_missing_provider_internals_fails_loudly():
    # Silent no-op would leave a readonly profile unrestricted; must raise instead.
    from blender_mcp.tool_surface import apply_tool_profile, registered_tool_names

    class _Provider:
        pass

    class _Server:
        local_provider = _Provider()

    with pytest.raises(RuntimeError, match="_components"):
        apply_tool_profile(_Server(), "minimal")
    with pytest.raises(RuntimeError, match="_components"):
        registered_tool_names(_Server())
