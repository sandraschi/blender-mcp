"""Grease Pencil operations handler for Blender MCP.

Targets the Grease Pencil v3 API (object type ``GREASEPENCIL``), which
replaced GPv2 (``GPENCIL``) in Blender 4.3 and is the only one in 5.x.
Layers hold frames, each frame has a ``drawing`` whose ``strokes`` carry
``points`` with ``position`` and ``radius``. GP materials are ordinary
materials with ``grease_pencil`` data (``materials.create_gpencil_data``).
API checked against Blender 4.4.0 and 5.3.1.
"""

import logging
from enum import StrEnum
from typing import Any

from ..compat import *

logger = logging.getLogger(__name__)
from ..decorators import blender_operation
from ..utils.blender_executor import get_blender_executor

_executor = get_blender_executor()

# Shared in-script helpers, emitted at the top of every GP script.
_GP_HELPERS = """
def _gp_get(name):
    obj = bpy.data.objects.get(name)
    if obj is None:
        return None, {"status": "ERROR", "error": f"Object '{name}' not found"}
    if obj.type != 'GREASEPENCIL':
        return None, {"status": "ERROR", "error": f"'{name}' is a {obj.type} object, not GREASEPENCIL "
                      "(Grease Pencil tools need Blender 4.3+)"}
    return obj, None

def _gp_layer(gp_data, name, create=True):
    layer = gp_data.layers.get(name)
    if layer is None and create:
        layer = gp_data.layers.new(name)
        layer.use_lights = False  # 4.x default; 5.x new layers are lit (dark without lights)
    return layer

def _gp_frame(layer, number, create=True):
    for frame in layer.frames:
        if frame.frame_number == number:
            return frame
    return layer.frames.new(number) if create else None

def _gp_material(gp_data, name, stroke_rgba, fill_rgba=None):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    if mat.grease_pencil is None:
        bpy.data.materials.create_gpencil_data(mat)
    mat.grease_pencil.color = tuple(stroke_rgba)
    if fill_rgba is not None:
        mat.grease_pencil.fill_color = tuple(fill_rgba)
        mat.grease_pencil.show_fill = fill_rgba[3] > 0
    if gp_data.materials.find(mat.name) < 0:
        gp_data.materials.append(mat)
    return mat, gp_data.materials.find(mat.name)
"""


class GPStrokePlacement(StrEnum):
    """Grease Pencil stroke placement modes."""

    ORIGIN = "ORIGIN"  # Draw at origin
    CURSOR = "CURSOR"  # Draw at 3D cursor
    SURFACE = "SURFACE"  # Draw on surface under cursor
    VIEW = "VIEW"  # Draw on view plane


class GPStrokeType(StrEnum):
    """Grease Pencil stroke types."""

    LINE = "LINE"
    BOX = "BOX"
    CIRCLE = "CIRCLE"
    ARC = "ARC"
    CURVE = "CURVE"


@blender_operation("create_grease_pencil", log_args=True)
async def create_grease_pencil(
    name: str = "GPencil",
    placement: GPStrokePlacement | str = GPStrokePlacement.ORIGIN,
    **kwargs: Any,
) -> dict[str, Any]:
    """Create a new Grease Pencil object.

    Args:
        name: Name for the new Grease Pencil object
        placement: Where to place the Grease Pencil object
        **kwargs: Additional parameters
            - location: Custom location as [x, y, z] (overrides placement)
            - parent: Parent object name

    Returns:
        Dict containing creation status and details
    """
    location = kwargs.get("location")
    parent = kwargs.get("parent")

    script = f"""
def create_gp():
    if {name!r} in bpy.data.objects:
        return {{"status": "ERROR", "error": "Object '{name}' already exists"}}
    if "grease_pencil_add" not in dir(bpy.ops.object):
        return {{"status": "ERROR", "error": "Grease Pencil v3 needs Blender 4.3+ (this is "
                 + bpy.app.version_string + ")"}}

    gp_obj = None
    try:
        bpy.ops.object.grease_pencil_add(type='EMPTY')
        gp_obj = bpy.context.active_object
        gp_obj.name = {name!r}

        location = {location!r}
        if location:
            gp_obj.location = location
        elif {str(placement)!r} == 'CURSOR':
            gp_obj.location = bpy.context.scene.cursor.location

        # Default layer with a drawing on frame 1 (the EMPTY preset already
        # makes one called "Layer": rename it rather than add a second)
        layers = gp_obj.data.layers
        layer = layers[0] if len(layers) else layers.new("GP_Layer")
        layer.use_lights = False
        layer.name = "GP_Layer"
        if not len(layer.frames):
            layer.frames.new(1)

        bpy.context.view_layer.objects.active = gp_obj

        parent = {parent!r}
        if parent:
            parent_obj = bpy.data.objects.get(parent)
            if parent_obj:
                gp_obj.parent = parent_obj

        return {{
            "status": "SUCCESS",
            "object": gp_obj.name,
            "type": gp_obj.type,
            "location": tuple(gp_obj.location)
        }}
    except Exception as e:
        if gp_obj is not None and gp_obj.name in bpy.data.objects:
            bpy.data.objects.remove(gp_obj)
        return {{"status": "ERROR", "error": str(e)}}

try:
    result = create_gp()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""

    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to create Grease Pencil: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("draw_grease_pencil_stroke", log_args=True)
async def draw_grease_pencil_stroke(
    gp_object: str,
    stroke_type: GPStrokeType | str = GPStrokeType.LINE,
    points: list[tuple[float, float, float]] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Draw a stroke with the Grease Pencil.

    Args:
        gp_object: Name of the Grease Pencil object
        stroke_type: Type of stroke to draw (LINE, BOX, CIRCLE)
        points: List of points for the stroke (for LINE type)
        **kwargs: Additional parameters
            - layer_name: Layer to draw on (default: 'GP_Layer')
            - frame_number: Frame number to draw on (default: 1)
            - color: Stroke color as [r, g, b, a] (0-1 range)
            - thickness: Stroke thickness; 1.0 = 0.01 m point radius (default: 1.0)
            - cyclic: Whether to close the stroke (default: False; BOX and CIRCLE are always closed)
            - width, height: BOX size (default 2.0)
            - radius, segments: CIRCLE size and resolution (default 1.0, 32)

    Returns:
        Dict containing drawing status and details
    """
    if points is None:
        points = []

    layer_name = kwargs.get("layer_name", "GP_Layer")
    frame_number = int(kwargs.get("frame_number", 1))
    color = list(kwargs.get("color", [0.0, 0.0, 0.0, 1.0]))
    thickness = float(kwargs.get("thickness", 1.0))
    cyclic = bool(kwargs.get("cyclic", False))
    width = float(kwargs.get("width", 2.0))
    height = float(kwargs.get("height", 2.0))
    radius = float(kwargs.get("radius", 1.0))
    segments = int(kwargs.get("segments", 32))
    stroke_type = str(stroke_type)

    script = f"""
import math
{_GP_HELPERS}
def draw_stroke():
    gp_obj, err = _gp_get({gp_object!r})
    if err:
        return err

    stroke_type = {stroke_type!r}
    cyclic = {cyclic!r}
    if stroke_type == 'LINE':
        pts = [tuple(p) for p in {[list(p) for p in points]!r}]
        if len(pts) < 2:
            return {{"status": "ERROR", "error": "At least 2 points required for LINE stroke"}}
    elif stroke_type == 'BOX':
        w, h = {width!r}, {height!r}
        pts = [(-w/2, -h/2, 0), (w/2, -h/2, 0), (w/2, h/2, 0), (-w/2, h/2, 0)]
        cyclic = True
    elif stroke_type == 'CIRCLE':
        r, n = {radius!r}, max(3, {segments!r})
        pts = [(math.cos(i / n * 2 * math.pi) * r, math.sin(i / n * 2 * math.pi) * r, 0) for i in range(n)]
        cyclic = True
    else:
        return {{"status": "ERROR", "error": f"Unsupported stroke_type: {{stroke_type}} (LINE, BOX, CIRCLE)"}}

    gp_data = gp_obj.data
    layer = _gp_layer(gp_data, {layer_name!r})
    frame = _gp_frame(layer, {frame_number})
    drawing = frame.drawing

    drawing.add_strokes([len(pts)])
    stroke = drawing.strokes[len(drawing.strokes) - 1]
    stroke.cyclic = cyclic
    if cyclic and hasattr(stroke, "fill_id"):  # 5.x fills only strokes with a non-zero fill_id; 4.x has no such field
        stroke.fill_id = len(drawing.strokes)
    point_radius = 0.01 * {thickness!r}
    for i, co in enumerate(pts):
        stroke.points[i].position = co
        stroke.points[i].radius = point_radius

    color = {color!r}
    mat_name = f"GP_Mat_{{int(color[0]*255)}}_{{int(color[1]*255)}}_{{int(color[2]*255)}}"
    mat, mat_idx = _gp_material(gp_data, mat_name, color)
    stroke.material_index = mat_idx

    return {{
        "status": "SUCCESS",
        "object": gp_obj.name,
        "layer": layer.name,
        "frame": frame.frame_number,
        "stroke_points": len(stroke.points),
        "material": mat.name
    }}

try:
    result = draw_stroke()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""

    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to draw Grease Pencil stroke: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("set_gp_material", log_args=True)
async def set_gp_material(
    gp_object: str,
    material_name: str = "GP_Material",
    stroke_color: list[float] | None = None,
    fill_color: list[float] | None = None,
) -> dict[str, Any]:
    """Create and assign a Grease Pencil material with stroke/fill color.

    A fill alpha above 0 turns the material's fill on.
    """
    if stroke_color is None:
        stroke_color = [0.0, 0.0, 0.0, 1.0]
    if fill_color is None:
        fill_color = [0.0, 0.0, 0.0, 0.0]

    script = f"""
{_GP_HELPERS}
def set_gp_mat():
    gp_obj, err = _gp_get({gp_object!r})
    if err:
        return err
    mat, idx = _gp_material(gp_obj.data, {material_name!r}, {list(stroke_color)!r}, {list(fill_color)!r})
    gp_obj.active_material_index = idx
    return {{"status": "SUCCESS", "material": mat.name, "slot": idx,
             "stroke": {list(stroke_color)!r}, "fill": {list(fill_color)!r}}}

try:
    result = set_gp_mat()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""
    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to set GP material: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("set_gp_layer", log_args=True)
async def set_gp_layer(
    gp_object: str,
    layer_name: str = "GP_Layer",
    from_layer: str = "",
    to_layer: str = "",
) -> dict[str, Any]:
    """Create a Grease Pencil layer (with a frame 1 drawing) or report an existing one."""
    script = f"""
{_GP_HELPERS}
def set_gp_layers():
    gp_obj, err = _gp_get({gp_object!r})
    if err:
        return err
    layer = _gp_layer(gp_obj.data, {layer_name!r})
    if not len(layer.frames):
        layer.frames.new(1)
    return {{"status": "SUCCESS", "layer": layer.name, "opacity": layer.opacity, "visible": not layer.hide}}

try:
    result = set_gp_layers()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""
    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to set GP layer: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("animate_gp_stroke", log_args=True)
async def animate_gp_stroke(
    gp_object: str,
    layer_name: str = "GP_Layer",
    frame_number: int = 1,
) -> dict[str, Any]:
    """Keyframe Grease Pencil object transforms on a specific frame."""
    script = f"""
{_GP_HELPERS}
def animate_gp():
    gp_obj, err = _gp_get({gp_object!r})
    if err:
        return err
    layer = _gp_layer(gp_obj.data, {layer_name!r})
    _gp_frame(layer, {int(frame_number)})

    bpy.context.scene.frame_set({int(frame_number)})
    gp_obj.keyframe_insert(data_path="location")
    gp_obj.keyframe_insert(data_path="rotation_euler")
    gp_obj.keyframe_insert(data_path="scale")

    return {{"status": "SUCCESS", "object": gp_obj.name, "layer": layer.name, "frame": {int(frame_number)}}}

try:
    result = animate_gp()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""
    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to animate GP stroke: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("onion_skinning_gp", log_args=True)
async def onion_skinning_gp(
    gp_object: str,
    before_frames: int = 3,
    after_frames: int = 3,
) -> dict[str, Any]:
    """Set the onion skinning range of a Grease Pencil object.

    Display itself is a viewport overlay toggle; this sets the data-level range.
    """
    script = f"""
{_GP_HELPERS}
def onion_skin():
    gp_obj, err = _gp_get({gp_object!r})
    if err:
        return err
    gp_data = gp_obj.data
    gp_data.ghost_before_range = {int(before_frames)}
    gp_data.ghost_after_range = {int(after_frames)}
    return {{
        "status": "SUCCESS",
        "before_frames": gp_data.ghost_before_range,
        "after_frames": gp_data.ghost_after_range,
        "onion_mode": gp_data.onion_mode
    }}

try:
    result = onion_skin()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""
    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to set onion skinning: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("add_gp_modifier", log_args=True)
async def add_gp_modifier(
    gp_object: str,
    modifier_type: str = "BUILD",
    settings: str = "",
) -> dict[str, Any]:
    """Add a modifier to a Grease Pencil object (BUILD, NOISE, SIMPLIFY, SMOOTH, ...).

    Short names map to the GPv3 ids (BUILD -> GREASE_PENCIL_BUILD); full ids and
    LINEART pass through unchanged.
    """
    mod_type = modifier_type.upper()
    if not mod_type.startswith("GREASE_PENCIL_") and mod_type != "LINEART":
        mod_type = f"GREASE_PENCIL_{mod_type}"

    script = f"""
{_GP_HELPERS}
def add_gp_mod():
    gp_obj, err = _gp_get({gp_object!r})
    if err:
        return err
    mod = gp_obj.modifiers.new(name={modifier_type + "_mod"!r}, type={mod_type!r})
    if not mod:
        return {{"status": "ERROR", "error": "Failed to create modifier"}}
    return {{"status": "SUCCESS", "modifier": mod.name, "type": mod.type}}

try:
    result = add_gp_mod()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""
    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to add GP modifier: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("fill_gp_region", log_args=True)
async def fill_gp_region(
    gp_object: str,
    layer_name: str = "GP_Layer",
    frame_number: int = 1,
    fill_color: list[float] | None = None,
) -> dict[str, Any]:
    """Fill the strokes of one layer frame with a colour.

    Assigns a fill-enabled GP material to every stroke on that frame, so
    closed strokes render filled.
    """
    if fill_color is None:
        fill_color = [0.5, 0.5, 0.5, 1.0]

    script = f"""
{_GP_HELPERS}
def fill_region():
    gp_obj, err = _gp_get({gp_object!r})
    if err:
        return err
    gp_data = gp_obj.data
    layer = _gp_layer(gp_data, {layer_name!r}, create=False)
    if layer is None:
        return {{"status": "ERROR", "error": "Layer not found"}}
    frame = _gp_frame(layer, {int(frame_number)}, create=False)
    if frame is None:
        return {{"status": "ERROR", "error": "Frame {int(frame_number)} not found on layer"}}

    fill_rgba = {list(fill_color)!r}
    mat_name = f"Fill_Mat_{{int(fill_rgba[0]*255)}}_{{int(fill_rgba[1]*255)}}_{{int(fill_rgba[2]*255)}}"
    mat, idx = _gp_material(gp_data, mat_name, fill_rgba, fill_rgba)
    strokes = frame.drawing.strokes
    for stroke in strokes:
        stroke.material_index = idx

    return {{"status": "SUCCESS", "material": mat.name, "color": fill_rgba, "strokes_filled": len(strokes)}}

try:
    result = fill_region()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""
    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to fill GP region: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("interpolate_gp_frames", log_args=True)
async def interpolate_gp_frames(
    gp_object: str,
    layer_name: str = "GP_Layer",
    frame_start: int = 1,
    frame_end: int = 10,
    num_frames: int = 5,
) -> dict[str, Any]:
    """Generate in-between frames between two Grease Pencil keyframes.

    Works on the data, not the interactive interpolate operator (which needs a
    viewport): stroke k of the start frame is paired with stroke k of the end
    frame, both are resampled to the larger point count, and point position,
    radius and opacity are interpolated linearly. Unpaired strokes are left out
    of the in-betweens and counted in ``unpaired_strokes``. Frames that already
    exist between the keys are kept and reported in ``skipped_existing``.

    Args:
        gp_object: Grease Pencil object name
        layer_name: Layer holding both keyframes
        frame_start: First keyframe (must exist)
        frame_end: Last keyframe (must exist, > frame_start)
        num_frames: In-betweens to create, at most frame_end - frame_start - 1
    """
    script = f"""
{_GP_HELPERS}
def _resample(points, n):
    # Index-proportional linear resampling of (position, radius, opacity)
    src = [(tuple(p.position), p.radius, p.opacity) for p in points]
    if len(src) == n:
        return src
    out = []
    for i in range(n):
        u = i * (len(src) - 1) / (n - 1) if n > 1 else 0.0
        j = min(int(u), len(src) - 2) if len(src) > 1 else 0
        f = u - j if len(src) > 1 else 0.0
        a, b = src[j], src[min(j + 1, len(src) - 1)]
        out.append((tuple(a[0][k] + (b[0][k] - a[0][k]) * f for k in range(3)),
                    a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f))
    return out

def interpolate_gp():
    gp_obj, err = _gp_get({gp_object!r})
    if err:
        return err
    layer = _gp_layer(gp_obj.data, {layer_name!r}, create=False)
    if layer is None:
        return {{"status": "ERROR", "error": "Layer not found"}}
    start, end, count = {int(frame_start)}, {int(frame_end)}, {int(num_frames)}
    if end - start < 2:
        return {{"status": "ERROR", "error": "frame_end must be at least frame_start + 2"}}
    frame_a = _gp_frame(layer, start, create=False)
    frame_b = _gp_frame(layer, end, create=False)
    if not frame_a or not frame_b:
        return {{"status": "ERROR", "error": "Start or end frame not found"}}

    count = max(1, min(count, end - start - 1))
    targets = sorted({{round(start + (end - start) * i / (count + 1)) for i in range(1, count + 1)}})
    strokes_a, strokes_b = frame_a.drawing.strokes, frame_b.drawing.strokes
    n_a, n_b = len(strokes_a), len(strokes_b)
    pairs = min(n_a, n_b)
    # Read the keyframe data before adding frames: new frames can reallocate drawings
    keys = []
    for k in range(pairs):
        sa, sb = strokes_a[k], strokes_b[k]
        n = max(len(sa.points), len(sb.points), 2)
        keys.append((_resample(sa.points, n), _resample(sb.points, n), sa.cyclic, sa.material_index))

    created, skipped = [], []
    for fn in targets:
        if _gp_frame(layer, fn, create=False) is not None:
            skipped.append(fn)
            continue
        t = (fn - start) / (end - start)
        drawing = layer.frames.new(fn).drawing
        if keys:
            drawing.add_strokes([len(a) for a, _b, _c, _m in keys])
        for k, (a, b, cyclic, mat_idx) in enumerate(keys):
            stroke = drawing.strokes[k]
            stroke.cyclic = cyclic
            if cyclic and hasattr(stroke, "fill_id"):  # 5.x only
                stroke.fill_id = k + 1
            stroke.material_index = mat_idx
            for i, (pa, pb) in enumerate(zip(a, b)):
                pt = stroke.points[i]
                pt.position = tuple(pa[0][c] + (pb[0][c] - pa[0][c]) * t for c in range(3))
                pt.radius = pa[1] + (pb[1] - pa[1]) * t
                pt.opacity = pa[2] + (pb[2] - pa[2]) * t
        created.append(fn)

    return {{
        "status": "SUCCESS",
        "interpolated": bool(created),
        "layer": layer.name,
        "frame_start": start,
        "frame_end": end,
        "frames_created": created,
        "skipped_existing": skipped,
        "strokes_interpolated": pairs,
        "unpaired_strokes": abs(n_a - n_b)
    }}

try:
    result = interpolate_gp()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""
    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to interpolate GP frames: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("delete_gp_strokes", log_args=True)
async def delete_gp_strokes(
    gp_object: str,
    layer_name: str = "GP_Layer",
    selection_type: str = "ALL",
) -> dict[str, Any]:
    """Delete strokes from every frame of a Grease Pencil layer (ALL or VISIBLE)."""
    script = f"""
{_GP_HELPERS}
def delete_gp_strokes_fn():
    gp_obj, err = _gp_get({gp_object!r})
    if err:
        return err
    layer = _gp_layer(gp_obj.data, {layer_name!r}, create=False)
    if layer is None:
        return {{"status": "ERROR", "error": "Layer not found"}}

    count = 0
    for frame in layer.frames:
        drawing = frame.drawing
        if {selection_type!r} == 'ALL':
            idx = list(range(len(drawing.strokes)))
        else:
            # hide_stroke exists from 5.0; earlier GPv3 strokes are never hidden
            idx = [i for i, s in enumerate(drawing.strokes) if not getattr(s, 'hide_stroke', False)]
        if idx:
            drawing.remove_strokes(indices=idx)
            count += len(idx)

    return {{"status": "SUCCESS", "deleted": count, "layer": layer.name}}

try:
    result = delete_gp_strokes_fn()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""
    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to delete GP strokes: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("list_gp_layers", log_args=True)
async def list_gp_layers(gp_object: str) -> dict[str, Any]:
    """List all layers and frame info on a Grease Pencil object."""
    script = f"""
{_GP_HELPERS}
def list_layers():
    gp_obj, err = _gp_get({gp_object!r})
    if err:
        return err
    layers_info = []
    for layer in gp_obj.data.layers:
        layers_info.append({{
            "name": layer.name,
            "opacity": layer.opacity,
            "visible": not layer.hide,
            "locked": layer.lock,
            "frames": sorted(f.frame_number for f in layer.frames),
            "stroke_count": sum(len(f.drawing.strokes) for f in layer.frames)
        }})
    return {{"status": "SUCCESS", "layers": layers_info, "total_layers": len(layers_info)}}

try:
    result = list_layers()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""
    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to list GP layers: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("convert_grease_pencil", log_args=True)
async def convert_grease_pencil(gp_object: str, target_type: str = "MESH", **kwargs: Any) -> dict[str, Any]:
    """Convert a Grease Pencil object to another type.

    Args:
        gp_object: Name of the Grease Pencil object to convert
        target_type: 'MESH' or 'CURVES' (hair-curves object). The result type is
            checked: a conversion Blender silently skips is reported as an error.
        **kwargs: Additional parameters
            - keep_original: Keep the original object (default: False)
            - thickness: Mesh thickness for MESH conversion (default: 0.1)

    Returns:
        Dict containing conversion status and details
    """
    keep_original = bool(kwargs.get("keep_original", False))
    thickness = float(kwargs.get("thickness", 0.1))
    target = target_type.upper()

    script = f"""
{_GP_HELPERS}
def convert_gp():
    gp_obj, err = _gp_get({gp_object!r})
    if err:
        return err
    if {target!r} not in ('MESH', 'CURVES'):
        return {{"status": "ERROR", "error": "Unsupported target type: {target} (MESH, CURVES)"}}

    original_name = gp_obj.name
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = gp_obj
    gp_obj.select_set(True)

    kw = {{"target": {target!r}, "keep_original": {keep_original!r}}}
    if {target!r} == 'MESH':
        kw["thickness"] = max(1, int(round({thickness!r} * 100)))
    bpy.ops.object.convert(**kw)

    converted = bpy.context.active_object
    if converted is None or converted.type != {target!r}:
        got = converted.type if converted else None
        return {{"status": "ERROR", "error": f"Blender did not convert GREASEPENCIL to {target} (got {{got}})"}}
    converted.name = f"{{original_name}}_{target.lower()}"

    return {{
        "status": "SUCCESS",
        "original_object": original_name if {keep_original!r} else None,
        "converted_object": converted.name,
        "target_type": converted.type
    }}

try:
    result = convert_gp()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""

    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to convert Grease Pencil: {e!s}")
        return {"status": "ERROR", "error": str(e)}
