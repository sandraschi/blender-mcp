"""Render the Material Store previews into one sprite sheet.

Captures the exact script each material handler sends to Blender (no Blender
needed for that), then runs them all in one headless Blender that renders each
material on a sphere under a studio HDRI and packs the frames into a WebP sheet.

    uv run python scripts/render_material_previews.py
    uv run python scripts/render_material_previews.py --only metal-gold,wood-oak --tiles <dir>

Writes webapp/frontend/public/material-previews.webp and material-previews.json
(the sheet's layout: tile size, columns, ids in order). --only renders single PNG
frames into --tiles for a look, and leaves the shipped sheet alone.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PUBLIC = REPO / "webapp" / "frontend" / "public"
ATLAS = PUBLIC / "material-previews.webp"  # not under /materials: that is the page's route
INDEX = PUBLIC / "material-previews.json"
BLENDER_SIDE = Path(__file__).resolve().parent / "material_preview_blender.py"
COLS = 6


class _Capture:
    """Stands in for the Blender executor: keeps the script instead of running it."""

    def __init__(self) -> None:
        self.script = ""

    async def execute_script(self, script: str, **_: object) -> str:
        self.script = script
        return ""


async def _capture_all(only: set[str]) -> list[dict[str, str]]:
    from blender_mcp import materials_catalog as cat
    from blender_mcp.handlers import material_handler as mh
    from blender_mcp.utils.bpy_compat import with_compat

    cap = _Capture()
    mh._executor = cap  # type: ignore[assignment]
    jobs = []
    for m in cat.CATALOG:
        if only and m.id not in only:
            continue
        await cat.creator(m.kind)(name=m.name, **m.args)
        jobs.append({"id": m.id, "name": m.name, "script": with_compat("import bpy\n" + cap.script)})
    return jobs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="comma-separated ids: frames only, no sheet")
    ap.add_argument("--tiles", default="", help="where --only writes its PNG frames")
    ap.add_argument("--size", type=int, default=256)
    ap.add_argument("--samples", type=int, default=48)
    args = ap.parse_args()

    sys.path.insert(0, str(REPO / "src"))
    from blender_mcp.projects.runner import blender_executable

    only = {s for s in args.only.split(",") if s}
    if only and not args.tiles:
        ap.error("--only needs --tiles")
    jobs = asyncio.run(_capture_all(only))
    with tempfile.TemporaryDirectory() as tmp:
        tiles = Path(args.tiles) if only else Path(tmp)
        tiles.mkdir(parents=True, exist_ok=True)
        spec = Path(tmp) / "jobs.json"
        spec.write_text(
            json.dumps(
                {
                    "jobs": jobs,
                    "out": str(tiles),
                    "atlas": None if only else str(ATLAS),
                    "cols": COLS,
                    "size": args.size,
                    "samples": args.samples,
                }
            ),
            encoding="utf-8",
        )
        cmd = [blender_executable(), "-b", "--factory-startup", "-P", str(BLENDER_SIDE), "--", str(spec)]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith(("PREVIEW_", "Traceback", "Error"))]
    print("\n".join(lines))
    if proc.returncode != 0 or any(ln.startswith("PREVIEW_FAIL") for ln in lines):
        print(proc.stderr[-2000:], file=sys.stderr)
        return 1
    if not only:
        index = {"tile": args.size, "cols": COLS, "ids": [j["id"] for j in jobs]}
        INDEX.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"{len(jobs)} previews in {ATLAS.name} ({ATLAS.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
