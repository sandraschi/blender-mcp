"""Hands-on tour: real MCP tool calls, one step at a time, in the open Blender window.

Every step goes through the server's own MCP tools (an in-process FastMCP client),
so what you watch in Blender is exactly what an agent's call does. With the bridge
running, the executor routes each call into the window (see
``BlenderExecutor._execute_in_live_session``); each call is one undo step there.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import Any

from blender_mcp.projects import depot, session

logger = logging.getLogger(__name__)

STEPS: list[dict[str, Any]] = [
    {
        "title": "Floor",
        "say": "A plane, scaled to a 12 m floor.",
        "tool": "blender_mesh",
        "args": {"operation": "create_plane", "name": "Tour Floor", "scale": [6, 6, 1]},
    },
    {
        "title": "Pedestal",
        "say": "A short cylinder to stand the hero object on.",
        "tool": "blender_mesh",
        "args": {
            "operation": "create_cylinder",
            "name": "Tour Pedestal",
            "location": [0, 0, 0.25],
            "scale": [1.2, 1.2, 0.25],
        },
    },
    {
        "title": "Hero object",
        "say": "Suzanne, on top of the pedestal.",
        "tool": "blender_mesh",
        "args": {"operation": "create_monkey", "name": "Tour Suzanne", "location": [0, 0, 1.4]},
    },
    {
        "title": "Smooth it",
        "say": "A Subdivision Surface modifier, level 2 - watch the faceting disappear.",
        "tool": "blender_modifiers",
        "args": {"operation": "add_subsurf", "object_name": "Tour Suzanne", "levels": 2},
    },
    {
        "title": "Gold material",
        "say": "A physically based gold metal from the material presets.",
        "tool": "blender_materials",
        "args": {"operation": "create_metal", "name": "Tour Gold", "metal_type": "gold", "roughness": 0.25},
    },
    {
        "title": "Assign it",
        "say": "Gold onto Suzanne (switch the viewport to Material Preview to see it).",
        "tool": "blender_materials",
        "args": {"operation": "assign_to_object", "object_name": "Tour Suzanne", "material_name": "Tour Gold"},
    },
    {
        "title": "Key light",
        "say": "A large area light from the front left.",
        "tool": "blender_lighting",
        "args": {
            "operation": "create_area",
            "light_name": "Tour Key",
            "location": [3, -3, 4],
            "energy": 600,
            "size": 3,
        },
    },
    {
        "title": "Sun",
        "say": "A soft sun for fill and shadows.",
        "tool": "blender_lighting",
        "args": {"operation": "create_sun", "light_name": "Tour Sun", "location": [-4, 2, 6], "energy": 2},
    },
    {
        "title": "Camera",
        "say": "A camera aimed at Suzanne (made the scene camera).",
        "tool": "blender_camera",
        "args": {
            "operation": "create_camera",
            "camera_name": "Tour Cam",
            "location": [0, -7, 2.6],
            "target_location": [0, 0, 1.2],
        },
    },
    {
        "title": "Spin",
        "say": "A 360 degree turn over frames 1-120: press Space in Blender to play it.",
        "tool": "blender_animation",
        "args": {
            "operation": "animate_rotation",
            "object_name": "Tour Suzanne",
            "start_frame": 1,
            "end_frame": 120,
            "start_rotation": [0, 0, 0],
            "end_rotation": [0, 0, 360],
        },
    },
    {
        "title": "Frame range",
        "say": "Timeline set to 1-120, so playback loops exactly one turn.",
        "tool": "blender_animation",
        "args": {"operation": "set_frame_range", "start_frame": 1, "end_frame": 120},
    },
    {
        "title": "Check the scene",
        "say": "Read back what the tour built, as an agent would before going on.",
        "tool": "scene_get_hierarchy",
        "args": {},
    },
]

_state: dict[str, Any] = {"prepared": False, "next": 0, "results": [], "running": False, "stop": False}
_lock = asyncio.Lock()

_RESET_CODE = """
import json, bpy
if bpy.data.is_dirty and not {force!r}:
    print("SESSION_RESULT:" + json.dumps({{"reset": False, "dirty": True, "file": bpy.data.filepath}}))
else:
    def _mcp_tour_reset():
        bpy.ops.wm.read_homefile(use_empty=True)
        bpy.app.driver_namespace["mcp_tour_reset"] = {token!r}  # survives the file load
        return None
    bpy.app.timers.register(_mcp_tour_reset, first_interval=0.2)
    print("SESSION_RESULT:" + json.dumps({{"reset": True}}))
"""

_RESET_DONE_CODE = """
import json, bpy
print("SESSION_RESULT:" + json.dumps({"token": bpy.app.driver_namespace.get("mcp_tour_reset")}))
"""

_UNDO_CODE = """
import json, bpy
_w = bpy.context.window_manager.windows[0]
with bpy.context.temp_override(window=_w, screen=_w.screen):
    bpy.ops.ed.undo()
print("SESSION_RESULT:" + json.dumps({"undone": True}))
"""


def _failed(data: Any) -> str | None:
    """The error text when a tool result reports failure, else None."""
    if isinstance(data, dict):
        status = str(data.get("status", "")).upper()
        if status == "ERROR" or data.get("success") is False:
            return str(data.get("error") or data.get("message") or data)
        return None
    text = str(data).strip().lower()
    if text.startswith(("error", "failed", "unknown")):
        return str(data)
    return None


def snapshot() -> dict[str, Any]:
    return {
        "steps": [{k: s[k] for k in ("title", "say", "tool", "args")} for s in STEPS],
        "prepared": _state["prepared"],
        "next": _state["next"],
        "running": _state["running"],
        "results": _state["results"],
        "done": _state["next"] >= len(STEPS),
    }


async def prepare(force: bool = False) -> dict[str, Any]:
    """Bring up the bridged window and give the tour an empty scene there."""
    started = await session.start()
    if not (await session.status())["bridge"]:
        raise depot.DepotError("Blender is still starting; try again in a few seconds.", status=409)
    # A window that just started answers ping before its main-thread timer runs code: retry briefly.
    res = None
    token = uuid.uuid4().hex
    for _ in range(6):
        res = await asyncio.to_thread(session._bridge_exec, _RESET_CODE.format(force=force, token=token), 10)
        logger.info("tour reset attempt: %s", res)
        if res and ("reset" in res or "dirty" in res):
            break
        await asyncio.sleep(2.0)
    if res and res.get("dirty"):
        raise depot.DepotError(
            f"Blender has unsaved changes in {res.get('file') or 'an unsaved scene'}. "
            "Save them in Blender, or start the tour anyway and discard them.",
            status=409,
        )
    if not res or not res.get("reset"):
        raise depot.DepotError(f"Blender did not reset the scene: {(res or {}).get('error')}", status=502)
    # read_homefile runs on a later timer tick: wait until it has, or step 1 races the reload.
    for _ in range(40):
        await asyncio.sleep(0.25)
        done = await asyncio.to_thread(session._bridge_exec, _RESET_DONE_CODE, 5)
        if done and done.get("token") == token:
            break
    else:
        raise depot.DepotError("Blender did not finish resetting the scene; try again.", status=502)
    _state.update(prepared=True, next=0, results=[])
    return {"session": started.get("action"), **snapshot()}


async def _call(tool: str, args: dict[str, Any]) -> Any:
    from fastmcp import Client

    from blender_mcp.app import get_app

    async with Client(get_app()) as client:
        res = await client.call_tool(tool, args, raise_on_error=False)
    if res.is_error:
        text = " ".join(getattr(c, "text", "") for c in res.content)
        return {"status": "ERROR", "error": text or "tool error"}
    if res.structured_content is not None:
        sc = res.structured_content
        return sc.get("result", sc) if isinstance(sc, dict) and set(sc) == {"result"} else sc
    return " ".join(getattr(c, "text", "") for c in res.content)


async def step() -> dict[str, Any]:
    """Run the next step; stop the tour at the first failure so it can be retried."""
    async with _lock:
        if not _state["prepared"]:
            raise depot.DepotError("Start the tour first (it opens an empty scene in Blender).", status=409)
        i = _state["next"]
        if i >= len(STEPS):
            return snapshot()
        s = STEPS[i]
        t0 = time.perf_counter()
        try:
            data = await _call(s["tool"], s["args"])
            error = _failed(data)
        except Exception as e:  # tool crashed before returning
            data, error = None, f"{type(e).__name__}: {e}"
        entry = {
            "index": i,
            "title": s["title"],
            "ok": error is None,
            "error": error,
            "ms": round((time.perf_counter() - t0) * 1000),
            "result": data if isinstance(data, dict | list) else (str(data)[:400] if data is not None else None),
        }
        _state["results"] = [r for r in _state["results"] if r["index"] != i] + [entry]
        if error is None:
            _state["next"] = i + 1
        return snapshot()


async def run_all(pause: float = 1.2) -> dict[str, Any]:
    """Run the remaining steps with a pause between them, so each change can be seen.

    Stops after the current step when pause_run() is called, or at a failed step.
    """
    _state.update(running=True, stop=False)
    try:
        while _state["next"] < len(STEPS) and not _state["stop"]:
            before = _state["next"]
            await step()
            if _state["next"] == before:  # failed: leave it for a retry
                break
            await asyncio.sleep(pause)
    finally:
        _state.update(running=False, stop=False)
    return snapshot()


def pause_run() -> dict[str, Any]:
    """Ask a running run_all to stop after the step in progress."""
    if _state["running"]:
        _state["stop"] = True
    return snapshot()


async def back() -> dict[str, Any]:
    """Undo the last completed step in Blender (each tool call is one undo step)."""
    async with _lock:
        if _state["running"]:
            raise depot.DepotError("Pause the tour first.", status=409)
        if not _state["prepared"] or _state["next"] == 0:
            raise depot.DepotError("Nothing to step back from.", status=409)
        res = await asyncio.to_thread(session._bridge_exec, _UNDO_CODE, 10)
        if not res or not res.get("undone"):
            raise depot.DepotError(f"Undo in Blender failed: {(res or {}).get('error', 'no window')}", status=502)
        i = _state["next"] - 1
        _state["next"] = i
        _state["results"] = [r for r in _state["results"] if r["index"] < i]
        return snapshot()
