"""Transform operations handler for Blender MCP."""

import logging
import math
from enum import StrEnum
from typing import Any

from ..compat import *
from ..utils.script_result import script_result

logger = logging.getLogger(__name__)
from ..decorators import blender_operation
from ..utils.blender_executor import get_blender_executor

_executor = get_blender_executor()


class TransformSpace(StrEnum):
    """Coordinate spaces for transformations."""

    WORLD = "WORLD"
    LOCAL = "LOCAL"
    CURSOR = "CURSOR"
    PARENT = "PARENT"


class TransformType(StrEnum):
    """Types of transformations."""

    TRANSLATE = "TRANSLATE"
    ROTATE = "ROTATE"
    SCALE = "SCALE"


@blender_operation("set_transform", log_args=True)
async def set_transform(
    object_names: str | list[str],
    transform_type: TransformType | str,
    values: list[float] | dict[str, float],
    space: TransformSpace | str = TransformSpace.WORLD,
    **kwargs: Any,
) -> dict[str, Any]:
    """Set transform values for objects."""
    if isinstance(object_names, str):
        object_names = [object_names]

    relative = kwargs.get("relative", False)
    default = 1 if transform_type == TransformType.SCALE else 0
    if isinstance(values, dict):
        values = [values.get(axis, default) for axis in "xyz"]

    if transform_type == TransformType.TRANSLATE:
        op = f"obj.location = Vector({values})" + (" + obj.location" if relative else "")
    elif transform_type == TransformType.SCALE:
        op = f"obj.scale = Vector({values})" + (" * obj.scale" if relative else "")
    elif transform_type == TransformType.ROTATE:  # values are degrees
        turn = f"Euler({[math.radians(v) for v in values]}).to_matrix()"
        current = "obj.matrix_basis.to_euler().to_matrix()"
        if relative:
            turn = f"{current} @ {turn}" if space == TransformSpace.LOCAL else f"{turn} @ {current}"
        op = f"new = ({turn}).to_euler(); obj.rotation_mode = 'XYZ'; obj.rotation_euler = new"
    else:
        return {"status": "ERROR", "error": f"Unknown transform type: {transform_type}"}

    script = f"""
import math
from mathutils import Vector, Matrix, Quaternion, Euler

def set_transform():
    results = {{}}
    for name in {object_names}:
        obj = bpy.data.objects.get(name)
        if not obj:
            results[name] = {{"status": "ERROR", "error": "Object not found"}}
            continue

        try:
            prev_loc = tuple(obj.location)
            {op}
            bpy.context.view_layer.update()
            results[name] = {{
                "status": "SUCCESS",
                "previous_location": prev_loc,
                "new_location": tuple(obj.location),
                "rotation_degrees": [round(math.degrees(a), 4) for a in obj.rotation_euler],
                "scale": tuple(obj.scale)
            }}
        except Exception as e:
            results[name] = {{"status": "ERROR", "error": str(e)}}
    failed = any(r["status"] == "ERROR" for r in results.values())
    return {{"status": "ERROR" if failed else "SUCCESS", "objects": results}}

try:
    result = set_transform()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""

    try:
        output = await _executor.execute_script(script)
        return script_result(output)
    except Exception as e:
        logger.error(f"Transform failed: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("apply_transform", log_args=True)
async def apply_transform(
    object_names: str | list[str],
    transform_types: str | list[str] = "ALL",
    **kwargs: Any,
) -> dict[str, Any]:
    """Apply transform to objects."""
    if isinstance(object_names, str):
        object_names = [object_names]

    if isinstance(transform_types, str):
        transform_types = [transform_types]

    script = f"""

def apply_transform():
    results = {{}}
    for name in {object_names}:
        obj = bpy.data.objects.get(name)
        if not obj:
            results[name] = {{"status": "ERROR", "error": "Object not found"}}
            continue

        try:
            bpy.ops.object.select_all(action='DESELECT')
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj

            for t in {transform_types}:
                if t.upper() in ['ALL', 'LOCATION']:
                    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
                if t.upper() in ['ALL', 'ROTATION']:
                    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
                if t.upper() in ['ALL', 'SCALE']:
                    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

            results[name] = {{"status": "SUCCESS"}}
        except Exception as e:
            results[name] = {{"status": "ERROR", "error": str(e)}}
    failed = any(r["status"] == "ERROR" for r in results.values())
    return {{"status": "ERROR" if failed else "SUCCESS", "objects": results}}

try:
    result = apply_transform()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""

    try:
        output = await _executor.execute_script(script)
        return script_result(output)
    except Exception as e:
        logger.error(f"Apply transform failed: {e!s}")
        return {"status": "ERROR", "error": str(e)}
