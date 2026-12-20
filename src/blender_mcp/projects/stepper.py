"""Step through a list of real MCP tool calls in the open Blender window.

Shared by the hands-on tour (fixed steps) and the prompt builder (steps an LLM
planned). Every step goes through the server's own MCP tools (an in-process
FastMCP client), so what you watch in Blender is exactly what an agent's call
does. With the bridge running, the executor routes each call into the window
(see ``BlenderExecutor._execute_in_live_session``); each call is one undo step
there, which is what ``back`` relies on.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import Any

from blender_mcp.projects import depot, session

logger = logging.getLogger(__name__)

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


# Tools whose scripts run through blender_runtime.execute_bpy_script, which (unlike the
# executor) records no undo step: the stepper records one, so Back stays one step per call.
SELF_UNDO = {"blender_ai_generate"}

_PUSH_UNDO_CODE = """
import json, bpy
bpy.ops.ed.undo_push(message="MCP: {title}")
print("SESSION_RESULT:" + json.dumps({{"pushed": True}}))
"""


def failed(data: Any) -> str | None:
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


async def call_tool(tool: str, args: dict[str, Any]) -> Any:
    """Call one of this server's MCP tools in-process, as an agent would."""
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


async def reset_scene(force: bool, noun: str) -> str:
    """Bring up the bridged window and give it an empty scene; returns the session action."""
    started = await session.start()
    if not (await session.status())["bridge"]:
        raise depot.DepotError("Blender is still starting; try again in a few seconds.", status=409)
    # A window that just started answers ping before its main-thread timer runs code: retry briefly.
    res = None
    token = uuid.uuid4().hex
    for _ in range(6):
        res = await asyncio.to_thread(session._bridge_exec, _RESET_CODE.format(force=force, token=token), 10)
        logger.debug("scene reset attempt: %s", res)
        if res and ("reset" in res or "dirty" in res):
            break
        await asyncio.sleep(2.0)
    if res and res.get("dirty"):
        raise depot.DepotError(
            f"Blender has unsaved changes in {res.get('file') or 'an unsaved scene'}. "
            f"Save them in Blender, or start {noun} anyway and discard them.",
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
    return str(started.get("action"))


class Stepper:
    """Steps, progress and controls (step, run, pause, back) for one list of tool calls."""

    def __init__(self, noun: str, steps: list[dict[str, Any]] | None = None) -> None:
        self.noun = noun  # "the tour", "the build": used in messages
        self.steps: list[dict[str, Any]] = steps if steps is not None else []
        self.state: dict[str, Any] = {"prepared": False, "next": 0, "results": [], "running": False, "stop": False}
        self.lock = asyncio.Lock()

    def snapshot(self) -> dict[str, Any]:
        return {
            "steps": [{k: s.get(k) for k in ("title", "say", "tool", "args")} for s in self.steps],
            "prepared": self.state["prepared"],
            "next": self.state["next"],
            "running": self.state["running"],
            "results": self.state["results"],
            "done": self.state["next"] >= len(self.steps),
        }

    def mark_ready(self) -> None:
        self.state.update(prepared=True, next=0, results=[])

    async def prepare(self, force: bool = False) -> dict[str, Any]:
        """Empty scene in the bridged window, progress back to step 1."""
        action = await reset_scene(force, self.noun)
        self.mark_ready()
        return {"session": action, **self.snapshot()}

    async def step(self) -> dict[str, Any]:
        """Run the next step; stop at the first failure so it can be retried."""
        async with self.lock:
            if not self.state["prepared"]:
                raise depot.DepotError(f"Start {self.noun} first (it opens an empty scene in Blender).", status=409)
            i = self.state["next"]
            if i >= len(self.steps):
                return self.snapshot()
            s = self.steps[i]
            t0 = time.perf_counter()
            try:
                data = await call_tool(s["tool"], s["args"])
                error = failed(data)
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
            self.state["results"] = [r for r in self.state["results"] if r["index"] != i] + [entry]
            if error is None:
                if s["tool"] in SELF_UNDO:
                    title = str(s["title"]).replace('"', "'")[:60]
                    await asyncio.to_thread(session._bridge_exec, _PUSH_UNDO_CODE.format(title=title), 10)
                self.state["next"] = i + 1
            return self.snapshot()

    def skip(self) -> dict[str, Any]:
        """Leave a failed step behind and move on (planned steps can be wrong)."""
        if self.state["running"]:
            raise depot.DepotError("Pause first.", status=409)
        if self.state["next"] < len(self.steps):
            self.state["next"] += 1
        return self.snapshot()

    async def run_all(self, pause: float = 1.2) -> dict[str, Any]:
        """Run the remaining steps with a pause between them, so each change can be seen.

        Stops after the current step when pause_run() is called, or at a failed step.
        """
        self.state.update(running=True, stop=False)
        try:
            while self.state["next"] < len(self.steps) and not self.state["stop"]:
                before = self.state["next"]
                await self.step()
                if self.state["next"] == before:  # failed: leave it for a retry
                    break
                await asyncio.sleep(pause)
        finally:
            self.state.update(running=False, stop=False)
        return self.snapshot()

    def pause_run(self) -> dict[str, Any]:
        """Ask a running run_all to stop after the step in progress."""
        if self.state["running"]:
            self.state["stop"] = True
        return self.snapshot()

    async def back(self) -> dict[str, Any]:
        """Undo the last completed step in Blender (each tool call is one undo step)."""
        async with self.lock:
            if self.state["running"]:
                raise depot.DepotError(f"Pause {self.noun} first.", status=409)
            if not self.state["prepared"] or self.state["next"] == 0:
                raise depot.DepotError("Nothing to step back from.", status=409)
            i = self.state["next"] - 1
            # A step that failed and was skipped changed nothing, so it has no undo entry.
            last = next((r for r in self.state["results"] if r["index"] == i), None)
            if last is not None and last["ok"]:
                res = await asyncio.to_thread(session._bridge_exec, _UNDO_CODE, 10)
                if not res or not res.get("undone"):
                    raise depot.DepotError(
                        f"Undo in Blender failed: {(res or {}).get('error', 'no window')}", status=502
                    )
            self.state["next"] = i
            self.state["results"] = [r for r in self.state["results"] if r["index"] < i]
            return self.snapshot()
