"""
Blender session management tools for Blender MCP.

Exposes a `blender_session` portmanteau tool that drives a live Blender window:
- status / start / stop: the bridged window (started with the bridge addon loaded,
  no install step); while it runs, every other blender_* tool acts in it.
- run_script / demo: run Python, or a named built-in demo script, in the window.
- undo / redo: step through the window's undo history (one step per tool call).
- tour_steps / tour_start / tour_step / tour_run / tour_back: the hands-on tour, real tool
  calls one at a time in the window (same as the webapp's Live tour panel).
"""

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_MUTATING = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}

_OPERATIONS = [
    "status",
    "start",
    "stop",
    "run_script",
    "demo",
    "undo",
    "redo",
    "tour_steps",
    "tour_start",
    "tour_step",
    "tour_run",
    "tour_back",
]

_HISTORY_CODE = """
import bpy
_win = bpy.context.window_manager.windows[0] if bpy.context.window_manager.windows else None
if _win is None:
    raise RuntimeError("no Blender window")
with bpy.context.temp_override(window=_win, screen=_win.screen):
    bpy.ops.ed.{op}()
print("HISTORY_DONE")
"""


def _register_session_tools() -> None:
    from blender_mcp.app import get_app

    app = get_app()

    @app.tool(annotations=_MUTATING)
    async def blender_session(
        operation: str = "status",
        blend_file: str = "",
        script: str = "",
        script_name: str = "mcp_script",
        demo_name: str = "living_room_with_car",
        force: bool = False,
        timeout: int = 30,
    ) -> dict[str, Any]:
        """
        Drive a live Blender window from the MCP server.

        While the window runs with its bridge, every other blender_* tool runs in it
        (you see each change, state persists between calls, each call is one undo
        step). Without a window, tools run headless from a factory scene.

        Operations:
        - status: is a bridged window up; its file, unsaved changes, object count
        - start: open a Blender window with the bridge (optionally blend_file);
          with a window already up, opens blend_file there (force discards unsaved changes)
        - stop: close the window this server started
        - run_script: run Python (script) in the window
        - demo: run a built-in demo script in the window
          (living_room_with_car, driver_training, garden, house_interior)
        - undo / redo: one step back / forward in the window's history
        - tour_steps: list the hands-on tour steps (tool + arguments each)
        - tour_start: open the window if needed and give the tour an empty scene
        - tour_step: run the next tour step; tour_run: run all remaining steps;
          tour_back: undo the last tour step in the window and step the tour back
        - tour_step: run the next tour step; tour_run: run all remaining steps

        Args:
            operation: one of the operations above
            blend_file: for start - .blend file to open
            script: for run_script - Python code to execute in Blender
            script_name: for run_script - label for the script
            demo_name: for demo - which demo to run
            force: for start / tour_start - discard unsaved changes in the window
            timeout: for run_script/demo - seconds to wait for the window

        Returns:
            Dict with success, message and operation-specific fields.

        ## Examples
        ```python
        await call_tool("blender_session", {"operation": "start"})
        await call_tool("blender_mesh", {"operation": "create_monkey", "name": "Suzy"})  # appears in the window
        await call_tool("blender_session", {"operation": "undo"})
        ```
        """
        from blender_mcp.projects import depot, session, tour
        from blender_mcp.utils.blender_runtime import execute_bpy_script

        async def in_window(code: str, label: str) -> dict[str, Any]:
            run = await execute_bpy_script(code, script_name=label, timeout=timeout, headless_fallback=False)
            if not run.get("session_used"):
                return {
                    "success": False,
                    "message": "No Blender window with the bridge. Use operation='start' first.",
                }
            return {
                "success": bool(run.get("success")),
                "message": run.get("error") or "Done in the Blender window.",
                "output": run.get("output", ""),
            }

        try:
            if operation == "status":
                st = await session.status()
                return {"success": True, "message": "Bridge up" if st["bridge"] else "No bridged window", **st}
            if operation == "start":
                blend = blend_file or None
                if blend and not Path(blend).is_file():
                    return {"success": False, "message": f"File not found: {blend}"}
                res = await session.start(blend, force=force)
                return {"success": True, "message": f"Blender window: {res.get('action')}", **res}
            if operation == "stop":
                return {"success": True, "message": "Blender window closed", **(await session.stop())}
            if operation == "run_script":
                if not script.strip():
                    return {"success": False, "message": "script is required for run_script"}
                return await in_window(script, script_name)
            if operation == "demo":
                demo_script = _get_demo_script(demo_name)
                if demo_script is None:
                    return {
                        "success": False,
                        "message": f"Unknown demo '{demo_name}'",
                        "available_demos": ["living_room_with_car", "driver_training", "garden", "house_interior"],
                    }
                return await in_window(demo_script, f"demo_{demo_name}")
            if operation in ("undo", "redo"):
                res = await in_window(_HISTORY_CODE.format(op=operation), f"session_{operation}")
                if res["success"]:
                    res["message"] = f"{operation.capitalize()} done in the Blender window."
                return res
            if operation == "tour_steps":
                return {"success": True, "message": f"{len(tour.STEPS)} steps", **tour.snapshot()}
            if operation == "tour_start":
                return {
                    "success": True,
                    "message": "Tour ready: empty scene in the window",
                    **(await tour.prepare(force)),
                }
            if operation == "tour_back":
                return {"success": True, "message": "Stepped back one tour step", **(await tour.back())}
            if operation in ("tour_step", "tour_run"):
                snap = await (tour.step() if operation == "tour_step" else tour.run_all())
                last = snap["results"][-1] if snap["results"] else None
                ok = bool(last and last["ok"])
                msg = f"Step {last['index'] + 1}/{len(tour.STEPS)} {last['title']}: " if last else ""
                msg += "ok" if ok else (last or {}).get("error") or "nothing run"
                return {"success": ok, "message": msg, **snap}
            return {
                "success": False,
                "message": f"Unknown operation '{operation}'",
                "available_operations": _OPERATIONS,
            }
        except depot.DepotError as e:
            return {"success": False, "message": str(e), "operation": operation}
        except Exception as e:
            logger.exception(f"blender_session '{operation}' failed: {e}")
            return {"success": False, "message": f"Operation failed: {e}", "operation": operation}


def _get_demo_script(demo_name: str) -> str | None:
    """Return the bpy script for the named demo."""
    data_dir = Path(__file__).parent.parent.parent.parent / "data" / "scripts"
    demo_file = data_dir / "demos.json"
    if demo_file.exists():
        try:
            with open(demo_file, encoding="utf-8") as f:
                demos = json.load(f)
            for d in demos:
                if d.get("name") == demo_name:
                    return d.get("script")
        except Exception as e:
            logger.warning(f"Could not load demos.json: {e}")
    return None


_register_session_tools()
