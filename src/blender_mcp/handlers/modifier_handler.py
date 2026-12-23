"""Modifier operations handler for Blender MCP."""

import ast
import json
import logging
from enum import StrEnum
from typing import Any

from ..decorators import blender_operation

logger = logging.getLogger(__name__)
from ..utils.blender_executor import get_blender_executor

_executor = get_blender_executor()


from ..compat import *


def _parse_result(output: str) -> dict[str, Any]:
    """Return the result dict a modifier script printed, not a blanket SUCCESS.

    Each script prints ``str(result)`` as its last dict line; a script that never
    got that far (syntax error, crash) has none and is reported as an error.
    """
    for line in reversed((output or "").splitlines()):
        line = line.strip()
        if line.startswith("{") and "'status'" in line:
            try:
                parsed = ast.literal_eval(line)
            except (ValueError, SyntaxError):
                continue
            if isinstance(parsed, dict):
                return parsed
    return {"status": "ERROR", "error": "Blender script printed no result", "output": (output or "")[-500:]}


class ModifierType(StrEnum):
    """Types of modifiers."""

    ARRAY = "ARRAY"
    BEVEL = "BEVEL"
    BOOLEAN = "BOOLEAN"
    BUILD = "BUILD"
    DECIMATE = "DECIMATE"
    EDGE_SPLIT = "EDGE_SPLIT"
    MASK = "MASK"
    MIRROR = "MIRROR"
    MULTIRES = "MULTIRES"
    REMESH = "REMESH"
    SCREW = "SCREW"
    SKIN = "SKIN"
    SOLIDIFY = "SOLIDIFY"
    SUBSURF = "SUBSURF"
    TRIANGULATE = "TRIANGULATE"
    WIREFRAME = "WIREFRAME"
    ARMATURE = "ARMATURE"
    CAST = "CAST"
    CURVE = "CURVE"
    DISPLACE = "DISPLACE"
    HOOK = "HOOK"
    LAPLACIANDEFORM = "LAPLACIANDEFORM"
    LAPLACIANSMOOTH = "LAPLACIANSMOOTH"
    LATTICE = "LATTICE"
    MESH_DEFORM = "MESH_DEFORM"
    SHRINKWRAP = "SHRINKWRAP"
    SIMPLE_DEFORM = "SIMPLE_DEFORM"
    SMOOTH = "SMOOTH"
    WARP = "WARP"
    WAVE = "WAVE"
    CLOTH = "CLOTH"
    COLLISION = "COLLISION"
    DYNAMIC_PAINT = "DYNAMIC_PAINT"
    EXPLODE = "EXPLODE"
    FLUID = "FLUID"
    OCEAN = "OCEAN"
    PARTICLE_INSTANCE = "PARTICLE_INSTANCE"
    PARTICLE_SYSTEM = "PARTICLE_SYSTEM"
    SOFT_BODY = "SOFT_BODY"
    SURFACE = "SURFACE"


@blender_operation("add_modifier", log_args=True)
async def add_modifier(
    object_name: str,
    modifier_type: ModifierType | str,
    name: str | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Add a modifier to an object.

    Args:
        object_name: Name of the object to add the modifier to
        modifier_type: Type of modifier to add
        name: Name for the new modifier (optional)
        **kwargs: Modifier properties to set

    Returns:
        Dict containing modifier creation status and details
    """
    if not name:
        name = f"{str(modifier_type).lower()}_mod"

    # Properties travel as JSON (a ``{levels=2}`` literal is not valid Python).
    # Pointer properties (e.g. Boolean ``object``) take an object name.
    props_json = json.dumps(kwargs)

    script = f"""
import json

def add_modifier():
    obj = bpy.data.objects.get({object_name!r})
    if not obj:
        return {{"status": "ERROR", "error": "Object not found: " + {object_name!r}}}
    if {name!r} in obj.modifiers:
        return {{"status": "ERROR", "error": "Modifier already exists: " + {name!r}}}
    mod = obj.modifiers.new({name!r}, {str(modifier_type)!r})
    if not mod:
        return {{"status": "ERROR", "error": "Failed to create modifier of type " + {str(modifier_type)!r}}}
    try:
        for k, v in json.loads({props_json!r}).items():
            prop = mod.bl_rna.properties.get(k)
            if prop is None:
                raise ValueError(f"{{mod.type}} modifier has no property {{k!r}}")
            if prop.type == "POINTER" and isinstance(v, str):
                target = bpy.data.objects.get(v)
                if target is None:
                    raise ValueError(f"Object not found for {{k}}: {{v!r}}")
                v = target
            elif prop.type == "ENUM" and v not in {{e.identifier for e in prop.enum_items}}:
                # Boolean solver FAST was renamed FLOAT in Blender 5.0.
                alias = {{"FAST": "FLOAT", "FLOAT": "FAST"}}.get(v)
                if alias in {{e.identifier for e in prop.enum_items}}:
                    setattr(mod, k, alias)
                    continue
                raise ValueError(
                    f"{{k}}={{v!r}} not supported here; options: {{[e.identifier for e in prop.enum_items]}}"
                )
            setattr(mod, k, v)
    except Exception as e:
        obj.modifiers.remove(mod)
        return {{"status": "ERROR", "error": str(e)}}
    settings = {{}}
    for k in json.loads({props_json!r}):
        val = getattr(mod, k)
        if hasattr(val, "name"):
            val = val.name
        settings[k] = val if isinstance(val, (bool, int, float, str)) else str(val)
    return {{
        "status": "SUCCESS",
        "modifier": mod.name,
        "type": mod.type,
        "object": obj.name,
        "settings": settings,
    }}

try:
    result = add_modifier()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""

    try:
        output = await _executor.execute_script(script)
        return _parse_result(output)
    except Exception as e:
        logger.error(f"Failed to add modifier: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("remove_modifier", log_args=True)
async def remove_modifier(object_name: str, modifier_name: str, **kwargs: Any) -> dict[str, Any]:
    """Remove a modifier from an object.

    Args:
        object_name: Name of the object
        modifier_name: Name of the modifier to remove

    Returns:
        Dict containing removal status
    """
    script = f"""

def remove_modifier():
    obj = bpy.data.objects.get('{object_name}')
    if not obj:
        return {{"status": "ERROR", "error": "Object not found"}}

    if '{modifier_name}' not in obj.modifiers:
        return {{"status": "ERROR", "error": "Modifier not found: {modifier_name}"}}

    try:
        # Store modifier info before removal
        mod = obj.modifiers['{modifier_name}']
        mod_info = {{
            "name": mod.name,
            "type": mod.type,
            "show_viewport": getattr(mod, 'show_viewport', True),
            "show_render": getattr(mod, 'show_render', True),
            "show_in_editmode": getattr(mod, 'show_in_editmode', False)
        }}

        # Remove the modifier
        obj.modifiers.remove(mod)

        return {{
            "status": "SUCCESS",
            "removed_modifier": mod_info,
            "remaining_modifiers": [m.name for m in obj.modifiers]
        }}
    except Exception as e:
        return {{"status": "ERROR", "error": str(e)}}

try:
    result = remove_modifier()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""

    try:
        output = await _executor.execute_script(script)
        return _parse_result(output)
    except Exception as e:
        logger.error(f"Failed to remove modifier: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("get_modifiers", log_args=True)
async def get_modifiers(
    object_name: str, modifier_type: ModifierType | str | None = None, **kwargs: Any
) -> dict[str, Any]:
    """Get information about modifiers on an object.

    Args:
        object_name: Name of the object
        modifier_type: Optional filter for modifier type

    Returns:
        Dict containing modifier information
    """
    script = f"""

def get_modifiers():
    obj = bpy.data.objects.get('{object_name}')
    if not obj:
        return {{"status": "ERROR", "error": "Object not found"}}

    try:
        modifiers = []
        for mod in obj.modifiers:
            # Skip if type filter is specified and doesn't match
            if '{modifier_type or ""}' and mod.type != '{modifier_type or ""}':
                continue

            # Get common properties
            mod_info = {{
                "name": mod.name,
                "type": mod.type,
                "show_viewport": getattr(mod, 'show_viewport', True),
                "show_render": getattr(mod, 'show_render', True),
                "show_in_editmode": getattr(mod, 'show_in_editmode', False),
                "show_on_cage": getattr(mod, 'show_on_cage', False),
                "show_expanded": getattr(mod, 'show_expanded', True)
            }}

            # Add type-specific properties
            if hasattr(mod, 'levels'):
                mod_info['levels'] = mod.levels
            if hasattr(mod, 'render_levels'):
                mod_info['render_levels'] = mod.render_levels
            if hasattr(mod, 'strength'):
                mod_info['strength'] = mod.strength

            modifiers.append(mod_info)

        return {{
            "status": "SUCCESS",
            "object": obj.name,
            "modifiers": modifiers,
            "count": len(modifiers)
        }}
    except Exception as e:
        return {{"status": "ERROR", "error": str(e)}}

try:
    result = get_modifiers()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""

    try:
        output = await _executor.execute_script(script)
        return _parse_result(output)
    except Exception as e:
        logger.error(f"Failed to get modifiers: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("apply_modifier", log_args=True)
async def apply_modifier(object_name: str, modifier_name: str, **kwargs: Any) -> dict[str, Any]:
    """Apply a modifier to the object's geometry.

    Args:
        object_name: Name of the object
        modifier_name: Name of the modifier to apply

    Returns:
        Dict containing apply status
    """
    script = f"""

def apply_modifier():
    obj = bpy.data.objects.get('{object_name}')
    if not obj:
        return {{"status": "ERROR", "error": "Object not found"}}

    if '{modifier_name}' not in obj.modifiers:
        return {{"status": "ERROR", "error": "Modifier not found: {modifier_name}"}}

    try:
        # Store modifier info before applying
        mod = obj.modifiers['{modifier_name}']
        mod_info = {{
            "name": mod.name,
            "type": mod.type
        }}

        # Make the object active
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)

        # Apply the modifier
        bpy.ops.object.modifier_apply(modifier=mod.name)

        return {{
            "status": "SUCCESS",
            "applied_modifier": mod_info,
            "remaining_modifiers": [m.name for m in obj.modifiers]
        }}
    except Exception as e:
        return {{"status": "ERROR", "error": str(e)}}

try:
    result = apply_modifier()
    print(str(result))
except Exception as e:
    print(str({{'status': 'ERROR', 'error': str(e)}}))
"""

    try:
        output = await _executor.execute_script(script)
        return _parse_result(output)
    except Exception as e:
        logger.error(f"Failed to apply modifier: {e!s}")
        return {"status": "ERROR", "error": str(e)}
