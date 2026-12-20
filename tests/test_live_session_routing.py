"""BlenderExecutor routes scripts into a bridged Blender window when one answers.

The bridge socket is mocked; no Blender needed.
"""

from __future__ import annotations

import pytest

from blender_mcp.exceptions import BlenderScriptError
from blender_mcp.utils import blender_runtime
from blender_mcp.utils.blender_executor import BlenderExecutor


def _executor() -> BlenderExecutor:
    ex = BlenderExecutor.__new__(BlenderExecutor)  # skip locating a Blender install
    return ex


def _fake_bridge(output: str | None = None, error: str | None = None, pong: bool = True):
    sent: list[dict] = []

    def send(host, port, cmd, timeout=0):
        sent.append(cmd)
        if cmd["type"] == "ping":
            if not pong:
                raise ConnectionRefusedError
            return {"status": "success", "result": {"pong": True}}
        code = cmd["params"]["code"]
        sid = code.split("BLENDER_SCRIPT_START: ", 1)[1].split("'", 1)[0]
        out = output if output is not None else f"BLENDER_SCRIPT_START: {sid}\nhello\nBLENDER_SCRIPT_SUCCESS: {sid}"
        return {"status": "success", "result": {"success": error is None, "output": out, "error": error}}

    return send, sent


@pytest.mark.asyncio
async def test_live_window_runs_script(monkeypatch):
    send, sent = _fake_bridge()
    monkeypatch.setattr(blender_runtime, "_send_socket_cmd", send)
    monkeypatch.delenv("BLENDER_MCP_LIVE_SESSION", raising=False)
    out = await _executor()._execute_in_live_session("print('hello')", "t1", 30)
    assert "hello" in out
    code = sent[1]["params"]["code"]
    assert "undo_push" in code  # one undo step per tool call
    assert "sys.exit" not in code  # SystemExit would kill the window's timer


@pytest.mark.asyncio
async def test_no_window_returns_none(monkeypatch):
    send, _ = _fake_bridge(pong=False)
    monkeypatch.setattr(blender_runtime, "_send_socket_cmd", send)
    assert await _executor()._execute_in_live_session("x = 1", "t2", 30) is None


@pytest.mark.asyncio
async def test_env_off_skips_window(monkeypatch):
    send, sent = _fake_bridge()
    monkeypatch.setattr(blender_runtime, "_send_socket_cmd", send)
    monkeypatch.setenv("BLENDER_MCP_LIVE_SESSION", "0")
    assert await _executor()._execute_in_live_session("x = 1", "t3", 30) is None
    assert sent == []


@pytest.mark.asyncio
async def test_env_off_also_covers_execute_bpy_script(monkeypatch):
    """Tools calling execute_bpy_script directly must not reach the window either."""
    calls: list[str] = []

    async def socket(script, timeout=0):
        calls.append("socket")
        return {"success": True, "output": "", "session_used": True, "mode": "socket"}

    async def headless(script, script_name="", timeout=0):
        calls.append("headless")
        return {"success": True, "output": "", "session_used": False, "mode": "headless"}

    monkeypatch.setattr(blender_runtime, "exec_via_socket_bridge", socket)
    monkeypatch.setattr(blender_runtime, "_exec_headless", headless)
    monkeypatch.setenv("BLENDER_MCP_LIVE_SESSION", "0")
    await blender_runtime.execute_bpy_script("x = 1")
    assert calls == ["headless"]
    # an explicit window call (no headless fallback) still goes to the window
    await blender_runtime.execute_bpy_script("x = 1", headless_fallback=False)
    assert calls == ["headless", "socket"]


@pytest.mark.asyncio
async def test_script_error_raises(monkeypatch):
    out = "BLENDER_SCRIPT_START: t4\nBLENDER_SCRIPT_ERROR: t4 - Object 'Nope' not found"
    send, _ = _fake_bridge(output=out)
    monkeypatch.setattr(blender_runtime, "_send_socket_cmd", send)
    monkeypatch.delenv("BLENDER_MCP_LIVE_SESSION", raising=False)
    with pytest.raises(BlenderScriptError, match="Nope"):
        await _executor()._execute_in_live_session("x", "t4", 30)
