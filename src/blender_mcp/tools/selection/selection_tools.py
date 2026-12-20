"""
Selection tools for Blender MCP.

Provides tools for selecting objects and elements in Blender scenes.
"""

import logging
from typing import Any

logger = logging.getLogger(__name__)

from blender_mcp.app import get_app
from blender_mcp.compat import *

_READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
_MUTATING = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}
_DESTRUCTIVE = {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False}


def _register_selection_tools():
    """Register all selection-related tools."""
    app = get_app()

    @app.tool(annotations=_READ_ONLY)
    async def blender_selection(
        operation: str = "select_objects",
        object_names: list[str] | None = None,
        object_type: str = "MESH",
        material_name: str = "",
        mode: str = "REPLACE",
        active_object: str = "",
    ) -> dict[str, Any] | str:
        """
        Select objects and elements in Blender scenes.

        Supports multiple operations through the operation parameter:
        - select_objects: Select specific objects by name
        - select_by_type: Select all objects of a specific type
        - select_by_material: Select objects using a specific material
        - select_all: Select all objects in scene
        - select_none: Deselect all objects
        - invert_selection: Invert current selection

        Args:
            operation: Selection operation type
            object_names: List of object names to select
            object_type: Type of objects to select (MESH, CURVE, LIGHT, etc.)
            material_name: Material name to select objects by
            mode: Selection mode (REPLACE, ADD, SUBTRACT)
            active_object: Object to set as active after selection

        Returns:
            Success message with selection details

        ## Return Format
        Standard string with operation result details

        ## Examples
        ```python
        await call_tool("blender_selection", {"operation": "select_objects", "object_names": ["Cube"]})
        ```
        """
        from blender_mcp.handlers.selection_handler import (
            select_by_material,
            select_by_type,
            select_objects,
        )

        if object_names is None:
            object_names = []
        try:
            if operation == "select_objects":
                if not object_names:
                    return "object_names parameter required for object selection"
                return await select_objects(
                    object_names=object_names,
                    mode=mode,
                    active_object=active_object if active_object else None,
                )

            elif operation == "select_by_type":
                return await select_by_type(object_type=object_type, mode=mode)

            elif operation == "select_by_material":
                if not material_name:
                    return "material_name parameter required for material selection"
                return await select_by_material(material_name=material_name, mode=mode)

            elif operation in ("select_all", "select_none", "invert_selection"):
                # select_set on view-layer objects: works headless and in the live window
                # (bpy.ops.object.select_all needs a 3D-view context the bridge timer lacks).
                rule = {"select_all": "True", "select_none": "False", "invert_selection": "not o.select_get()"}[
                    operation
                ]
                script = f"""
import bpy
for o in bpy.context.view_layer.objects:
    o.select_set({rule})
print("SELECTED_COUNT:" + str(len([o for o in bpy.context.view_layer.objects if o.select_get()])))
"""
                from ...utils.blender_runtime import execute_bpy_script

                run = await execute_bpy_script(script, script_name=f"selection_{operation}")
                if not run.get("success"):
                    return {"status": "ERROR", "operation": operation, "error": run.get("error")}
                count = next(
                    (int(ln.split(":", 1)[1]) for ln in run["output"].splitlines() if ln.startswith("SELECTED_COUNT:")),
                    None,
                )
                return {"status": "SUCCESS", "operation": operation, "selected_count": count, "mode": run.get("mode")}

            else:
                return f"Unknown selection operation: {operation}. Available: select_objects, select_by_type, select_by_material, select_all, select_none, invert_selection"

        except Exception as e:
            return f"Error in selection operation '{operation}': {e!s}"


_register_selection_tools()
