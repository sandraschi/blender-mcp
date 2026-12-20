"""Furniture and room creation.

The geometry lives in ``blender_side/furniture_build.py``, plain bpy/bmesh
code that runs inside Blender. Each handler sends that module's source plus
one call through the script executor and parses the ``FURNITURE_RESULT``
line it prints. Defaults per kind/type, styles and materials are defined
there (``DEFAULTS``, ``STYLES``, ``PALETTE``).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from ..decorators import blender_operation
from ..utils.blender_executor import get_blender_executor

logger = logging.getLogger(__name__)

_executor = get_blender_executor()
_BUILD_SOURCE = Path(__file__).resolve().parent.parent / "blender_side" / "furniture_build.py"
_MARKER = "FURNITURE_RESULT:"

Vec3 = tuple[float, float, float]


def _parse_result(output: str) -> dict[str, Any]:
    for line in reversed(str(output).splitlines()):
        line = line.strip()
        if line.startswith(_MARKER):
            result: dict[str, Any] = json.loads(line[len(_MARKER) :])
            return result
    return {"status": "error", "error": "Blender ran the script but printed no furniture result", "output": output}


async def _build(kind: str, params: dict[str, Any]) -> dict[str, Any]:
    source = _BUILD_SOURCE.read_text(encoding="utf-8")
    script = f"{source}\n_mcp_furniture_main({kind!r}, {params!r})\n"
    try:
        output = await _executor.execute_script(script, script_name=f"furniture_{kind}")
    except Exception as exc:
        logger.error(f"Furniture build '{kind}' failed: {exc!s}")
        return {"status": "error", "error": str(exc)}
    return _parse_result(output)


async def _furniture(
    kind: str, name: str, subtype: str, style: str, dimensions: Vec3 | tuple[()], location: Vec3, material: str
) -> dict[str, Any]:
    params = {
        "name": name,
        "subtype": subtype,
        "style": str(style),
        "material": str(material),
        "dimensions": [float(v) for v in dimensions],
        "location": [float(v) for v in location],
    }
    return await _build(kind, params)


@blender_operation("create_table", log_args=True)
async def create_table(
    name: str = "Table",
    table_type: str = "dining",
    style: str = "modern",
    dimensions: Vec3 | tuple[()] = (),
    location: Vec3 = (0.0, 0.0, 0.0),
    material: str = "wood",
) -> dict[str, Any]:
    """Create a table: dining, coffee, side or console. Empty dimensions = type default."""
    return await _furniture("table", name, table_type, style, dimensions, location, material)


@blender_operation("create_chair", log_args=True)
async def create_chair(
    name: str = "Chair",
    chair_type: str = "dining",
    style: str = "modern",
    dimensions: Vec3 | tuple[()] = (),
    location: Vec3 = (0.0, 0.0, 0.0),
    material: str = "wood",
) -> dict[str, Any]:
    """Create a chair: dining, armchair or office. Empty dimensions = type default."""
    return await _furniture("chair", name, chair_type, style, dimensions, location, material)


@blender_operation("create_sofa", log_args=True)
async def create_sofa(
    name: str = "Sofa",
    sofa_type: str = "three_seater",
    style: str = "modern",
    dimensions: Vec3 | tuple[()] = (),
    location: Vec3 = (0.0, 0.0, 0.0),
    material: str = "wood",
) -> dict[str, Any]:
    """Create a sofa: loveseat, three_seater or sectional (L-shaped)."""
    return await _furniture("sofa", name, sofa_type, style, dimensions, location, material)


@blender_operation("create_bed", log_args=True)
async def create_bed(
    name: str = "Bed",
    bed_type: str = "single",
    style: str = "modern",
    dimensions: Vec3 | tuple[()] = (),
    location: Vec3 = (0.0, 0.0, 0.0),
    material: str = "wood",
) -> dict[str, Any]:
    """Create a bed: single, double, queen, king or bunk. Width/depth are the mattress size."""
    return await _furniture("bed", name, bed_type, style, dimensions, location, material)


@blender_operation("create_cabinet", log_args=True)
async def create_cabinet(
    name: str = "Cabinet",
    cabinet_type: str = "kitchen",
    style: str = "modern",
    dimensions: Vec3 | tuple[()] = (),
    location: Vec3 = (0.0, 0.0, 0.0),
    material: str = "wood",
) -> dict[str, Any]:
    """Create a cabinet: kitchen (stone top), wardrobe, bathroom or storage (drawers)."""
    return await _furniture("cabinet", name, cabinet_type, style, dimensions, location, material)


@blender_operation("create_desk", log_args=True)
async def create_desk(
    name: str = "Desk",
    desk_type: str = "office",
    style: str = "modern",
    dimensions: Vec3 | tuple[()] = (),
    location: Vec3 = (0.0, 0.0, 0.0),
    material: str = "wood",
) -> dict[str, Any]:
    """Create a desk: office (drawer pedestal), writing, standing or corner (L-shaped)."""
    return await _furniture("desk", name, desk_type, style, dimensions, location, material)


@blender_operation("create_shelf", log_args=True)
async def create_shelf(
    name: str = "Shelf",
    shelf_type: str = "bookshelf",
    style: str = "modern",
    dimensions: Vec3 | tuple[()] = (),
    location: Vec3 = (0.0, 0.0, 0.0),
    material: str = "wood",
) -> dict[str, Any]:
    """Create shelving: bookshelf, wall (height = mounting height) or cube storage."""
    return await _furniture("shelf", name, shelf_type, style, dimensions, location, material)


@blender_operation("create_stool", log_args=True)
async def create_stool(
    name: str = "Stool",
    stool_type: str = "bar",
    style: str = "modern",
    dimensions: Vec3 | tuple[()] = (),
    location: Vec3 = (0.0, 0.0, 0.0),
    material: str = "wood",
) -> dict[str, Any]:
    """Create a stool: bar, counter or step (two-step)."""
    return await _furniture("stool", name, stool_type, style, dimensions, location, material)


@blender_operation("create_room", log_args=True)
async def create_room(
    name: str = "Room",
    location: Vec3 = (0.0, 0.0, 0.0),
    room_type: str = "living",
    style: str = "modern",
    length: float = 4.0,
    width: float = 4.0,
    height: float = 2.7,
    wall_thickness: float = 0.2,
    has_windows: bool = True,
    window_count: int = 2,
    has_door: bool = True,
) -> dict[str, Any]:
    """Create a room: floor, walls with a door (south) and windows (north, then east), ceiling.

    Interior is length (x) by width (y) by height; walls stand outside it. The
    pieces go into a collection named after the room, so the ceiling can be
    hidden on its own.
    """
    params = {
        "name": name,
        "room_type": str(room_type),
        "style": str(style),
        "length": float(length),
        "width": float(width),
        "height": float(height),
        "wall_thickness": float(wall_thickness),
        "has_windows": bool(has_windows),
        "window_count": int(window_count),
        "has_door": bool(has_door),
        "location": [float(v) for v in location],
    }
    return await _build("room", params)
