"""The interactive Blender window: start it, find out what it is doing, open files in it.

A window started here loads the bridge addon at startup (blender_side/gui_bootstrap.py),
so MCP tools act on it through the socket bridge. Status comes from the bridge itself,
never from "blender.exe exists on disk".
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from blender_mcp.projects import depot
from blender_mcp.projects.runner import BLENDER_SIDE, blender_executable
from blender_mcp.utils.blender_runtime import BRIDGE_HOST, BRIDGE_PORT, _send_socket_cmd

logger = logging.getLogger(__name__)

BOOTSTRAP = BLENDER_SIDE / "gui_bootstrap.py"
SESSION_LOG = Path(tempfile.gettempdir()) / "blender-mcp-session.log"  # console output of the launched window
_REPO = Path(__file__).resolve().parents[3]

_proc: subprocess.Popen | None = None
_started_at: float | None = None


def bridge_addon_path() -> Path | None:
    """The bridge addon file shipped with this checkout or bundle."""
    env = os.environ.get("MCP_BRIDGE_ADDON")
    candidates = [Path(env)] if env else []
    bundle = getattr(sys, "_MEIPASS", None)  # frozen (installed app): spec ships addon/ in the bundle
    if bundle:
        candidates.append(Path(bundle) / "addon" / "blender_bridge_addon.py")
    candidates += [
        _REPO / "addon" / "blender_bridge_addon.py",
        # .mcpb bundle: _REPO is the unpacked bundle, which ships the addon under assets/
        _REPO / "assets" / "addon" / "blender_bridge_addon.py",
        _REPO / "mcpb" / "assets" / "addon" / "blender_bridge_addon.py",
    ]
    return next((p for p in candidates if p.is_file()), None)


def _bridge(cmd: dict, timeout: float) -> dict[str, Any] | None:
    try:
        return _send_socket_cmd(BRIDGE_HOST, BRIDGE_PORT, cmd, timeout=timeout)
    except (OSError, ConnectionError, ValueError):
        return None


def _bridge_exec(code: str, timeout: float = 10) -> dict[str, Any] | None:
    """Run code in the live window; returns the JSON it printed on a SESSION_RESULT line."""
    reply = _bridge({"type": "execute_code", "params": {"code": code}}, timeout)
    if not reply:
        return None
    inner = reply.get("result", reply)
    out = inner.get("output", "") or ""
    line = next((ln for ln in out.splitlines() if ln.startswith("SESSION_RESULT:")), None)
    if line:
        return json.loads(line.split(":", 1)[1])
    return {"error": inner.get("error") or reply.get("message") or "no result"}


_INFO_CODE = """
import json, bpy
print("SESSION_RESULT:" + json.dumps({
    "file": bpy.data.filepath,
    "dirty": bool(bpy.data.is_dirty),
    "version": bpy.app.version_string,
    "objects": len(bpy.context.scene.objects) if bpy.context.scene else 0,
    "scene": bpy.context.scene.name if bpy.context.scene else "",
}))
"""


def _blender_processes() -> int:
    try:
        import psutil

        return sum(1 for p in psutil.process_iter(["name"]) if (p.info.get("name") or "").lower() == "blender.exe")
    except Exception:
        return 0


def _own_alive() -> bool:
    return _proc is not None and _proc.poll() is None


def _status_sync() -> dict[str, Any]:
    ping = _bridge({"type": "ping"}, timeout=1.5)
    info = _bridge_exec(_INFO_CODE, timeout=5) if ping else None
    try:
        exe = blender_executable()
    except depot.DepotError:
        exe = ""
    return {
        "running": bool(ping) or _own_alive(),
        "bridge": bool(ping),
        "bridge_port": BRIDGE_PORT,
        "started_here": _own_alive(),
        "pid": _proc.pid if _own_alive() else None,
        "starting": _own_alive() and not ping,
        "blender_processes": _blender_processes(),
        "log": str(SESSION_LOG) if SESSION_LOG.is_file() else None,
        "executable": exe,
        "installed": bool(exe),
        "file": (info or {}).get("file"),
        "dirty": (info or {}).get("dirty"),
        "version": (info or {}).get("version"),
        "objects": (info or {}).get("objects"),
        "scene": (info or {}).get("scene"),
    }


async def status() -> dict[str, Any]:
    return await asyncio.to_thread(_status_sync)


def _open_code(path: str, force: bool) -> str:
    return f"""
import json, bpy
_path = {path!r}
if bpy.data.is_dirty and not {force!r}:
    print("SESSION_RESULT:" + json.dumps({{"opened": False, "dirty": True, "file": bpy.data.filepath}}))
else:
    def _mcp_open_file():
        bpy.ops.wm.open_mainfile(filepath=_path)
        return None
    bpy.app.timers.register(_mcp_open_file, first_interval=0.3)
    print("SESSION_RESULT:" + json.dumps({{"opened": True, "dirty": False, "file": _path}}))
"""


def _launch(blend: str | None) -> None:
    global _proc, _started_at
    exe = blender_executable()
    addon = bridge_addon_path()
    if not addon:
        raise depot.DepotError("Bridge addon file not found (addon/blender_bridge_addon.py).", status=500)
    env = {**os.environ, "MCP_BRIDGE_ADDON": str(addon), "BLENDER_BRIDGE_PORT": str(BRIDGE_PORT)}
    cmd = [exe] + ([blend] if blend else []) + ["--python", str(BOOTSTRAP)]
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    with SESSION_LOG.open("w", encoding="utf-8") as log:  # Popen keeps its own handle
        _proc = subprocess.Popen(cmd, env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
    _started_at = time.time()
    logger.info("Started Blender pid=%s file=%s", _proc.pid, blend)


async def start(blend: str | None = None, force: bool = False, wait: float = 45) -> dict[str, Any]:
    """Bring up an interactive Blender with the bridge, optionally showing ``blend``.

    With a live bridge the file is opened in that window (refused with ``dirty``
    when it has unsaved changes, unless ``force``). Otherwise a new window starts.
    """
    ping = await asyncio.to_thread(_bridge, {"type": "ping"}, 1.5)
    if ping:
        if not blend:
            return {"action": "already_running", **(await status())}
        res = await asyncio.to_thread(_bridge_exec, _open_code(blend, force), 10)
        if res and res.get("dirty"):
            raise depot.DepotError(
                f"Blender has unsaved changes in {res.get('file') or 'an unsaved scene'}. "
                "Save them in Blender, or open anyway and discard them.",
                status=409,
            )
        if not res or not res.get("opened"):
            raise depot.DepotError(f"Blender did not open the file: {(res or {}).get('error')}", status=502)
        await asyncio.sleep(1.5)
        return {"action": "opened_in_running", **(await status())}

    if not _own_alive():
        await asyncio.to_thread(_launch, blend)
    deadline = time.time() + wait
    while time.time() < deadline:
        await asyncio.sleep(1.0)
        if not _own_alive():
            raise depot.DepotError("Blender exited right after starting (check the Blender install).", status=502)
        if await asyncio.to_thread(_bridge, {"type": "ping"}, 1.0):
            return {"action": "started", **(await status())}
    return {"action": "starting", **(await status())}


async def stop() -> dict[str, Any]:
    """Close the window this server started; other Blender windows are left alone."""
    global _proc
    if not _own_alive():
        raise depot.DepotError("No Blender window started from here is running.", status=409)
    assert _proc is not None
    _proc.terminate()
    try:
        await asyncio.to_thread(_proc.wait, 10)
    except subprocess.TimeoutExpired:
        _proc.kill()
    _proc = None
    return await status()


async def save_session_to(path: Path) -> dict[str, Any]:
    """Save a copy of the live scene to ``path`` (the session keeps its own file)."""
    code = f"""
import json, bpy
bpy.ops.wm.save_as_mainfile(filepath={str(path)!r}, copy=True, compress=True)
print("SESSION_RESULT:" + json.dumps({{"saved": True}}))
"""
    res = await asyncio.to_thread(_bridge_exec, code, 60)
    if not res or not res.get("saved"):
        raise depot.DepotError(f"Saving from Blender failed: {(res or {}).get('error', 'bridge not reachable')}", 502)
    return res
