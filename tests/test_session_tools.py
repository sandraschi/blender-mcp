"""
Unit tests for the blender_session tool (session_tools.py).

No live Blender required: the window session (projects.session) and the bridge
(execute_bpy_script) are mocked, so a Blender window open on this machine does
not change the outcome.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from blender_mcp.projects import depot

_SESSION = "blender_mcp.projects.session"
_EXEC = "blender_mcp.utils.blender_runtime.execute_bpy_script"


async def _call(args: dict) -> dict:
    from blender_mcp.app import get_app

    result = await get_app().call_tool("blender_session", args)
    text = result.content[0].text if hasattr(result, "content") else str(result)
    return json.loads(text)


def _status(bridge: bool) -> dict:
    return {"running": bridge, "bridge": bridge, "started_here": bridge, "pid": 1234 if bridge else None}


class TestSessionStatus:
    @pytest.mark.asyncio
    async def test_status_not_running(self):
        with patch(f"{_SESSION}.status", AsyncMock(return_value=_status(False))):
            data = await _call({"operation": "status"})
        assert data["success"] is True
        assert data["running"] is False
        assert data["bridge"] is False

    @pytest.mark.asyncio
    async def test_status_running(self):
        with patch(f"{_SESSION}.status", AsyncMock(return_value=_status(True))):
            data = await _call({"operation": "status"})
        assert data["bridge"] is True
        assert data["pid"] == 1234


class TestSessionStart:
    @pytest.mark.asyncio
    async def test_start_launches_window(self):
        start = AsyncMock(return_value={"action": "started", **_status(True)})
        with patch(f"{_SESSION}.start", start):
            data = await _call({"operation": "start"})
        assert data["success"] is True
        assert data["action"] == "started"
        start.assert_awaited_once_with(None, force=False)

    @pytest.mark.asyncio
    async def test_start_opens_file(self, tmp_path):
        blend = tmp_path / "x.blend"
        blend.write_bytes(b"BLENDER")
        start = AsyncMock(return_value={"action": "opened_in_running"})
        with patch(f"{_SESSION}.start", start):
            data = await _call({"operation": "start", "blend_file": str(blend), "force": True})
        assert data["success"] is True
        start.assert_awaited_once_with(str(blend), force=True)

    @pytest.mark.asyncio
    async def test_start_missing_file(self):
        data = await _call({"operation": "start", "blend_file": "/nonexistent/x.blend"})
        assert data["success"] is False
        assert "not found" in data["message"].lower()

    @pytest.mark.asyncio
    async def test_start_refused_dirty(self):
        err = depot.DepotError("Blender has unsaved changes", status=409)
        with patch(f"{_SESSION}.start", AsyncMock(side_effect=err)):
            data = await _call({"operation": "start", "blend_file": __file__})
        assert data["success"] is False
        assert "unsaved" in data["message"]


class TestSessionStop:
    @pytest.mark.asyncio
    async def test_stop_when_running(self):
        with patch(f"{_SESSION}.stop", AsyncMock(return_value=_status(False))):
            data = await _call({"operation": "stop"})
        assert data["success"] is True

    @pytest.mark.asyncio
    async def test_stop_when_not_running(self):
        err = depot.DepotError("No Blender window started from here is running.", status=409)
        with patch(f"{_SESSION}.stop", AsyncMock(side_effect=err)):
            data = await _call({"operation": "stop"})
        assert data["success"] is False
        assert "no blender window" in data["message"].lower()


class TestSessionRunScript:
    @pytest.mark.asyncio
    async def test_run_script_requires_script(self):
        data = await _call({"operation": "run_script", "script": "  "})
        assert data["success"] is False

    @pytest.mark.asyncio
    async def test_run_script_no_bridge(self):
        run = AsyncMock(return_value={"success": False, "session_used": False, "mode": "unavailable"})
        with patch(_EXEC, run):
            data = await _call({"operation": "run_script", "script": "print(1)"})
        assert data["success"] is False
        assert "start" in data["message"]
        assert run.await_args.kwargs["headless_fallback"] is False

    @pytest.mark.asyncio
    async def test_run_script_via_bridge(self):
        run = AsyncMock(return_value={"success": True, "session_used": True, "output": "42", "error": None})
        with patch(_EXEC, run):
            data = await _call({"operation": "run_script", "script": "print(42)"})
        assert data["success"] is True
        assert data["output"] == "42"

    @pytest.mark.asyncio
    async def test_undo_runs_in_window(self):
        run = AsyncMock(return_value={"success": True, "session_used": True, "output": "HISTORY_DONE"})
        with patch(_EXEC, run):
            data = await _call({"operation": "undo"})
        assert data["success"] is True
        assert "bpy.ops.ed.undo()" in run.await_args.args[0]


class TestSessionDemo:
    @pytest.mark.asyncio
    async def test_demo_unknown(self):
        data = await _call({"operation": "demo", "demo_name": "nonexistent_xyz"})
        assert data["success"] is False
        assert "available_demos" in data

    def test_demo_living_room_with_car(self):
        """Demo script should be loadable from data/scripts/demos.json."""
        import blender_mcp.tools.session_tools as st

        if not (Path(__file__).parent.parent / "data" / "scripts" / "demos.json").exists():
            pytest.skip("demos.json not found")
        script = st._get_demo_script("living_room_with_car")
        assert script is not None
        assert "bpy" in script


class TestSessionTour:
    @pytest.mark.asyncio
    async def test_tour_steps_lists_real_tools(self):
        from blender_mcp.app import get_app

        data = await _call({"operation": "tour_steps"})
        assert data["success"] is True
        tool_names = {t.name for t in await get_app().list_tools()}
        for step in data["steps"]:
            assert step["tool"] in tool_names, step

    @pytest.mark.asyncio
    async def test_tour_step_needs_start(self):
        from blender_mcp.projects import tour

        tour._state.update(prepared=False, next=0, results=[])
        data = await _call({"operation": "tour_step"})
        assert data["success"] is False
        assert "start the tour" in data["message"].lower()


class TestSessionUnknown:
    @pytest.mark.asyncio
    async def test_unknown_op(self):
        data = await _call({"operation": "explode"})
        assert data["success"] is False
        assert "tour_run" in data["available_operations"]
