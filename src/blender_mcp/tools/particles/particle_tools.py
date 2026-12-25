"""
Particle tools for Blender MCP.

Provides tools for creating particle systems and effects.
"""

from typing import Any

from blender_mcp.app import get_app
from blender_mcp.compat import *

_READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
_MUTATING = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}
_DESTRUCTIVE = {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False}


def _register_particle_tools():
    """Register all particle-related tools."""
    app = get_app()

    @app.tool(annotations=_MUTATING)
    async def blender_particles(
        operation: str = "create_particle_system",
        object_name: str = "",
        particle_count: int = 1000,
        lifetime: float = 50.0,
        start_frame: int = 1,
        end_frame: int = 250,
        emission_rate: int | None = None,
        particle_size: float = 0.05,
    ) -> dict[str, Any] | str:
        """
        Create and manage particle systems and effects.

        Supports multiple operations through the operation parameter:
        - create_particle_system: Emit particles from the object
        - control_emission: Change count, frames, lifetime and size of an existing emitter
        - create_hair_particles: Grow hair on the object
        - create_fire_effect: Make the object burn (flames and smoke, fluid simulation)
        - create_water_effect: Pour water from the object (fluid simulation)
        - bake_particles: Bake the object's emitter systems

        Fire and water add a domain box around the object. They are computed while the
        timeline plays, so play or render from start_frame on, not a single late frame.

        Args:
            operation: Particle operation type
            object_name: Name of the object that emits, burns or pours (required)
            particle_count: Total number of particles
            lifetime: Lifetime of each particle in frames
            start_frame: Frame when emission or simulation starts
            end_frame: Frame when emission or simulation ends
            emission_rate: Particles per frame; replaces particle_count when given
            particle_size: Size of individual particles

        Returns:
            Dict with status and the created or changed system

        ## Return Format
        Dict with status SUCCESS or ERROR, plus details or an error text

        ## Examples
        ```python
        await call_tool("blender_particles", {"operation": "create_particle_system", "object_name": "Cube"})
        ```
        """
        from blender_mcp.handlers import particle_handler as handler

        if not object_name:
            return "object_name parameter required"
        count = particle_count if emission_rate is None else emission_rate * max(1, end_frame - start_frame)

        try:
            if operation == "create_particle_system":
                return await handler.create_particle_system(
                    object_name=object_name,
                    count=count,
                    lifetime=lifetime,
                    frame_start=start_frame,
                    frame_end=end_frame,
                    size=particle_size,
                )
            if operation == "control_emission":
                return await handler.control_emission(
                    object_name, count, start_frame, end_frame, lifetime, particle_size
                )
            if operation == "create_hair_particles":
                return await handler.create_hair_particles(object_name, count)
            if operation in ("create_fire_effect", "create_water_effect"):
                return await handler.create_fluid_effect(
                    object_name, operation == "create_water_effect", start_frame, end_frame
                )
            if operation == "bake_particles":
                return await handler.bake_particles(object_name, frame_start=start_frame)
            return (
                f"Unknown particle operation: {operation}. Available: create_particle_system, control_emission, "
                "create_hair_particles, create_fire_effect, create_water_effect, bake_particles"
            )
        except Exception as e:
            return f"Error in particle operation '{operation}': {e!s}"


_register_particle_tools()
