"""
Furniture and complex object creation tools for Blender MCP.

Provides tools for creating complex objects like furniture, buildings, and structures.
"""

import logging

from blender_mcp.app import get_app
from blender_mcp.compat import *

logger = logging.getLogger(__name__)

_READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
_MUTATING = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}
_DESTRUCTIVE = {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False}


def _register_furniture_tools():
    """Register all furniture and complex object tools."""
    app = get_app()

    @app.tool(annotations=_MUTATING)
    async def blender_furniture(
        operation: str = "create_chair",
        name: str = "Furniture",
        style: str = "modern",
        dimensions: list[float] | None = None,
        location: tuple[float, float, float] = (0, 0, 0),
        material: str = "wood",
        chair_type: str = "dining",
        table_type: str = "dining",
        bed_type: str = "single",
        sofa_type: str = "three_seater",
        cabinet_type: str = "kitchen",
        desk_type: str = "office",
        shelf_type: str = "bookshelf",
        stool_type: str = "bar",
        # Room parameters
        room_type: str = "living",
        length: float = 4.0,
        width: float = 4.0,
        height: float = 2.7,
        wall_thickness: float = 0.2,
        has_windows: bool = True,
        window_count: int = 2,
        has_door: bool = True,
    ) -> dict[str, Any]:
        """
        Create furniture and complex objects in Blender.

        Supports multiple operations through the operation parameter:
        - create_chair: chair_type dining, armchair, office
        - create_table: table_type dining, coffee, side, console
        - create_bed: bed_type single, double, queen, king, bunk
        - create_sofa: sofa_type loveseat, three_seater, sectional
        - create_cabinet: cabinet_type kitchen, wardrobe, bathroom, storage
        - create_shelf: shelf_type bookshelf, wall, cube
        - create_desk: desk_type office, writing, standing, corner
        - create_stool: stool_type bar, counter, step
        - create_room: floor, walls with door and windows, ceiling (own collection)

        Args:
            operation: Furniture creation operation
            name: Object name (an existing object with this name is replaced)
            style: modern, contemporary, minimalist, scandinavian, mid_century, classic,
                traditional, vintage, bohemian, coastal, rustic, farmhouse, industrial
                (black metal legs), luxury (gold legs)
            dimensions: [width, depth, height] in metres; omit for the type's real-world default
            location: Floor-centre position [x, y, z]
            material: wood, oak, walnut, pine, metal, black_metal, gold, fabric, linen,
                leather, glass, plastic, stone, tile, paint

        Returns:
            Dict: status, object, kind, type, dimensions (requested), measured (real
            bounding box from Blender), parts, vertices, faces, materials. Rooms return
            collection, objects, interior, door, windows. Errors: status "error", error.

        ## Examples
        ```python
        await call_tool("blender_furniture", {"operation": "create_chair", "name": "DiningChair"})
        ```
        """

        from blender_mcp.handlers.furniture_handler import (
            create_bed,
            create_cabinet,
            create_chair,
            create_desk,
            create_room,
            create_shelf,
            create_sofa,
            create_stool,
            create_table,
        )

        logger.info(f"blender_furniture called with operation='{operation}', name='{name}'")

        try:
            # Convert tuple parameters to proper formats
            dimensions_tuple = tuple(float(x) for x in (dimensions or ()))
            location_tuple = (
                tuple(float(x) for x in location)
                if hasattr(location, "__iter__") and not isinstance(location, str)
                else location
            )

            # Validate 3-element vectors
            if len(dimensions_tuple) not in (0, 3):
                return {
                    "status": "error",
                    "error": f"dimensions must be empty or 3 numbers, got {len(dimensions_tuple)}",
                }
            if len(location_tuple) != 3:
                return {"status": "error", "error": f"location must be 3 numbers, got {len(location_tuple)}"}

            if operation == "create_chair":
                return await create_chair(
                    name=name,
                    chair_type=chair_type,
                    style=style,
                    dimensions=dimensions_tuple,
                    location=location_tuple,
                    material=material,
                )

            elif operation == "create_table":
                return await create_table(
                    name=name,
                    table_type=table_type,
                    style=style,
                    dimensions=dimensions_tuple,
                    location=location_tuple,
                    material=material,
                )

            elif operation == "create_bed":
                return await create_bed(
                    name=name,
                    bed_type=bed_type,
                    style=style,
                    dimensions=dimensions_tuple,
                    location=location_tuple,
                    material=material,
                )

            elif operation == "create_sofa":
                return await create_sofa(
                    name=name,
                    sofa_type=sofa_type,
                    style=style,
                    dimensions=dimensions_tuple,
                    location=location_tuple,
                    material=material,
                )

            elif operation == "create_cabinet":
                return await create_cabinet(
                    name=name,
                    cabinet_type=cabinet_type,
                    style=style,
                    dimensions=dimensions_tuple,
                    location=location_tuple,
                    material=material,
                )

            elif operation == "create_desk":
                return await create_desk(
                    name=name,
                    desk_type=desk_type,
                    style=style,
                    dimensions=dimensions_tuple,
                    location=location_tuple,
                    material=material,
                )

            elif operation == "create_shelf":
                return await create_shelf(
                    name=name,
                    shelf_type=shelf_type,
                    style=style,
                    dimensions=dimensions_tuple,
                    location=location_tuple,
                    material=material,
                )

            elif operation == "create_stool":
                return await create_stool(
                    name=name,
                    stool_type=stool_type,
                    style=style,
                    dimensions=dimensions_tuple,
                    location=location_tuple,
                    material=material,
                )

            elif operation == "create_room":
                return await create_room(
                    name=name,
                    location=location_tuple,
                    room_type=room_type,
                    style=style,
                    length=length,
                    width=width,
                    height=height,
                    wall_thickness=wall_thickness,
                    has_windows=has_windows,
                    window_count=window_count,
                    has_door=has_door,
                )

            else:
                return {"status": "error", "error": f"Unknown furniture operation: {operation}"}

        except Exception as e:
            logger.error(f"Error in furniture operation '{operation}': {e!s}")
            return {"status": "error", "error": f"Error in furniture operation {operation!r}: {e!s}"}


_register_furniture_tools()
