"""Headless Blender runs for the depot: build a project, render its thumbnail."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import time
from pathlib import Path
from typing import Any

from blender_mcp.projects import depot

logger = logging.getLogger(__name__)

BLENDER_SIDE = Path(__file__).resolve().parent.parent / "blender_side"
FINALIZE = BLENDER_SIDE / "project_finalize.py"
BUILD_TIMEOUT = int(os.environ.get("BLENDER_MCP_BUILD_TIMEOUT", "900"))

_locks: dict[str, asyncio.Lock] = {}


def blender_executable() -> str:
    """The Blender the server uses (config discovery or BLENDER_EXECUTABLE)."""
    from blender_mcp.config import BLENDER_EXECUTABLE

    exe = BLENDER_EXECUTABLE or ""
    if not exe or not Path(exe).is_file():
        raise depot.DepotError(
            "Blender not found. Install Blender 4.2+ or set BLENDER_EXECUTABLE to blender.exe.", status=503
        )
    return exe


def busy(slug: str) -> bool:
    lock = _locks.get(slug)
    return bool(lock and lock.locked())


def _tail(text: str, lines: int = 40) -> str:
    return "\n".join(text.splitlines()[-lines:])


def _run(cmd: list[str], env: dict[str, str], cwd: Path) -> tuple[int, str]:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.run(
        cmd,
        env=env,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=BUILD_TIMEOUT,
        creationflags=flags,
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


async def _blender_job(slug: str, rebuild: bool) -> dict[str, Any]:
    path = depot.project_dir(slug)
    exe = blender_executable()
    blend = path / depot.BLEND_FILE
    meta = depot.read_meta(path)
    env = {
        **os.environ,
        "MCP_PROJECT_DIR": str(path),
        "MCP_BLENDER_SIDE": str(BLENDER_SIDE),
        "MCP_BLEND_PATH": str(blend),
        "MCP_THUMB_PATH": str(path / depot.THUMB_FILE),
        "PYTHONIOENCODING": "utf-8",
    }
    if meta.get("thumbnail_frame"):
        env["MCP_THUMB_FRAME"] = str(meta["thumbnail_frame"])

    if rebuild:
        if not (path / depot.BUILD_FILE).is_file():
            raise depot.DepotError("This project has no build.py; it can only be re-rendered.", status=409)
        cmd = [exe, "--background", "--factory-startup", "--python-exit-code", "1"]
        cmd += ["--python", str(path / depot.BUILD_FILE), "--python", str(FINALIZE)]
    else:
        if not blend.is_file():
            raise depot.DepotError("No scene.blend yet: rebuild the project first.", status=409)
        env["MCP_SKIP_SAVE"] = "1"
        cmd = [exe, "--background", str(blend), "--python-exit-code", "1", "--python", str(FINALIZE)]

    lock = _locks.setdefault(slug, asyncio.Lock())
    if lock.locked():
        raise depot.DepotError("A build for this project is already running.", status=409)
    async with lock:
        started = time.time()
        try:
            code, log = await asyncio.to_thread(_run, cmd, env, path)
        except subprocess.TimeoutExpired:
            code, log = -1, f"Blender did not finish within {BUILD_TIMEOUT}s"
        seconds = round(time.time() - started, 1)

    marker = next((ln for ln in log.splitlines() if ln.startswith("PROJECT_RESULT:")), None)
    result = json.loads(marker.split(":", 1)[1]) if marker else {}
    ok = code == 0 and bool(result)
    record = {
        "ok": ok,
        "kind": "build" if rebuild else "thumbnail",
        "at": depot.now_iso(),
        "seconds": seconds,
        "blender_version": result.get("blender_version"),
        "error": None if ok else _first_error(log),
        "log_tail": _tail(log),
    }
    meta = depot.read_meta(path)
    meta["last_build"] = record
    depot.write_meta(path, meta)
    logger.info("project %s %s: ok=%s in %ss", slug, record["kind"], ok, seconds)
    return {"ok": ok, "build": record, "project": depot.describe(path)}


def _first_error(log: str) -> str:
    lines = log.splitlines()
    for i, ln in enumerate(lines):
        if ln.startswith("Traceback"):
            tail = [x for x in lines[i:] if x.strip()]
            return tail[-1] if tail else ln
    for ln in reversed(lines):
        if "Error" in ln or "error" in ln:
            return ln.strip()
    return "Blender exited without a result (see log)"


async def build(slug: str) -> dict[str, Any]:
    """Run build.py in a fresh factory scene, save scene.blend and render the thumbnail."""
    return await _blender_job(slug, rebuild=True)


async def render_thumbnail(slug: str) -> dict[str, Any]:
    """Re-render thumbnail.png from the saved scene.blend."""
    return await _blender_job(slug, rebuild=False)
