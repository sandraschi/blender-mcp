"""Particle system operations handler for Blender MCP."""

import logging
from enum import StrEnum
from typing import Any

from ..decorators import blender_operation
from ..utils.script_result import script_result

logger = logging.getLogger(__name__)
from ..utils.blender_executor import get_blender_executor

_executor = get_blender_executor()


class ParticleType(StrEnum):
    EMITTER = "EMITTER"
    HAIR = "HAIR"
    KEYED = "KEYED"
    FLUID_FLOW = "FLUID_FLOW"


class ParticleEmitFrom(StrEnum):
    VERT = "VERT"
    FACE = "FACE"
    VOLUME = "VOLUME"


@blender_operation("create_particle_system", log_args=True)
async def create_particle_system(
    object_name: str,
    system_name: str = "ParticleSystem",
    particle_type: ParticleType | str = ParticleType.EMITTER,
    count: int = 1000,
    frame_start: int = 1,
    frame_end: int = 200,
    lifetime: float = 50.0,
    emit_from: ParticleEmitFrom | str = ParticleEmitFrom.FACE,
    **kwargs: Any,
) -> dict[str, Any]:
    """Create a particle system on an object."""
    script = f"""

def create_particle_system():
    obj = bpy.data.objects.get('{object_name}')
    if not obj:
        return {{'status': 'ERROR', 'error': 'Object not found'}}

    # modifiers.new adds the system without an operator context (works headless and live)
    obj.modifiers.new('{system_name}', 'PARTICLE_SYSTEM')
    ps = obj.particle_systems[-1]
    ps.name = '{system_name}'
    settings = ps.settings

    settings.type = '{particle_type}'
    settings.count = {count}
    settings.frame_start = {frame_start}
    settings.frame_end = {frame_end}
    settings.lifetime = {lifetime}
    settings.particle_size = {kwargs.get("size", 0.1)}
    settings.emit_from = '{emit_from}'

    return {{'status': 'SUCCESS', 'system': ps.name}}

try:
    result = create_particle_system()
except Exception as e:
    result = {{'status': 'ERROR', 'error': str(e)}}

print(str(result))
"""
    try:
        output = await _executor.execute_script(script)
        return script_result(output)
    except Exception as e:
        logger.error(f"Failed to create particle system: {e!s}")
        return {"status": "ERROR", "error": str(e)}


async def _run_on_object(object_name: str, body: str) -> dict[str, Any]:
    """Run ``body`` (four-space indented, uses ``obj`` and returns a dict) for the named object."""
    script = f"""
import bpy
from mathutils import Vector

def run():
    obj = bpy.data.objects.get({object_name!r})
    if not obj:
        return {{'status': 'ERROR', 'error': 'Object not found'}}
{body}

try:
    result = run()
except Exception as e:
    result = {{'status': 'ERROR', 'error': str(e)}}

print(str(result))
"""
    try:
        return script_result(await _executor.execute_script(script))
    except Exception as e:
        logger.error(f"Particle script failed: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("create_hair_particles", log_args=True)
async def create_hair_particles(object_name: str, count: int = 1000) -> dict[str, Any]:
    """Grow hair on an object's faces."""
    return await _run_on_object(
        object_name,
        f"""
    obj.modifiers.new('Hair', 'PARTICLE_SYSTEM')
    ps = obj.particle_systems[-1]
    settings = ps.settings
    settings.type = 'HAIR'
    settings.count = {count}
    settings.hair_length = max(obj.dimensions) * 0.2
    settings.emit_from = 'FACE'
    return {{'status': 'SUCCESS', 'system': ps.name, 'hair_length': round(settings.hair_length, 4)}}
""",
    )


@blender_operation("control_emission", log_args=True)
async def control_emission(
    object_name: str, count: int, frame_start: int, frame_end: int, lifetime: float, size: float
) -> dict[str, Any]:
    """Change the emission settings of an object's newest emitter system."""
    return await _run_on_object(
        object_name,
        f"""
    systems = [ps for ps in obj.particle_systems if ps.settings.type == 'EMITTER']
    if not systems:
        return {{'status': 'ERROR', 'error': 'No emitter particle system on this object'}}
    settings = systems[-1].settings
    settings.count = {count}
    # Blender clamps the start to the current end, so move the end out of the way first
    settings.frame_end = max(settings.frame_end, {frame_end})
    settings.frame_start = {frame_start}
    settings.frame_end = {frame_end}
    settings.lifetime = {lifetime}
    settings.particle_size = {size}
    return {{'status': 'SUCCESS', 'system': systems[-1].name, 'count': settings.count,
            'frame_range': (settings.frame_start, settings.frame_end)}}
""",
    )


# Material of the domain: what the renderer shows of the simulation.
_FIRE_MATERIAL = """
    shader = nodes.new('ShaderNodeVolumePrincipled')
    shader.inputs['Density'].default_value = 3.0
    shader.inputs['Blackbody Intensity'].default_value = 1.0
    links.new(shader.outputs['Volume'], output.inputs['Volume'])
"""
_WATER_MATERIAL = """
    shader = nodes.new('ShaderNodeBsdfPrincipled')
    shader.inputs['Base Color'].default_value = (0.7, 0.88, 1.0, 1.0)
    shader.inputs['Roughness'].default_value = 0.05
    shader.inputs['IOR'].default_value = 1.33
    shader.inputs['Transmission Weight'].default_value = 1.0
    links.new(shader.outputs['BSDF'], output.inputs['Surface'])
"""


@blender_operation("create_fluid_effect", log_args=True)
async def create_fluid_effect(
    object_name: str, liquid: bool, frame_start: int = 1, frame_end: int = 250, resolution: int = 64
) -> dict[str, Any]:
    """Make an object burn, or pour water from it, inside a new simulation domain around it."""
    label = "Water" if liquid else "Fire"
    return await _run_on_object(
        object_name,
        f"""
    bpy.context.view_layer.update()
    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    center = sum(corners, Vector()) / 8
    size = max(max(c[i] for c in corners) - min(c[i] for c in corners) for i in range(3))

    flow = next((m for m in obj.modifiers if m.type == 'FLUID'), None) or obj.modifiers.new('Fluid', 'FLUID')
    flow.fluid_type = 'FLOW'
    flow.flow_settings.flow_type = {"LIQUID" if liquid else "BOTH"!r}
    flow.flow_settings.flow_behavior = 'INFLOW'

    name = obj.name + '_{label}Domain'
    old = bpy.data.objects.get(name)
    if old:
        bpy.data.objects.remove(old, do_unlink=True)
    # Flames rise, water falls: leave the room on that side
    center.z += size * {-1.0 if liquid else 1.5}
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    domain = bpy.context.active_object
    domain.name = name
    domain.scale = (size * 3, size * 3, size * {4 if liquid else 5})
    domain.display_type = {"TEXTURED" if liquid else "WIRE"!r}

    modifier = domain.modifiers.new('Fluid', 'FLUID')
    modifier.fluid_type = 'DOMAIN'
    settings = modifier.domain_settings
    settings.domain_type = {"LIQUID" if liquid else "GAS"!r}
    settings.resolution_max = {resolution}
    settings.cache_type = 'REPLAY'
    settings.cache_frame_end = max(settings.cache_frame_end, {frame_end})
    settings.cache_frame_start = {frame_start}
    settings.cache_frame_end = {frame_end}
    {"settings.use_mesh = True" if liquid else ""}

    material = bpy.data.materials.new(name)
    if material.node_tree is None:
        material.use_nodes = True
    nodes, links = material.node_tree.nodes, material.node_tree.links
    nodes.clear()
    output = nodes.new('ShaderNodeOutputMaterial')
{_WATER_MATERIAL if liquid else _FIRE_MATERIAL}
    domain.data.materials.append(material)
    return {{'status': 'SUCCESS', 'source': obj.name, 'domain': domain.name,
            'frame_range': ({frame_start}, {frame_end}),
            'note': 'The simulation is computed while the timeline plays from frame {frame_start}.'}}
""",
    )


@blender_operation("bake_particles", log_args=True)
async def bake_particles(object_name: str, system_name: str | None = None, frame_start: int = 1) -> dict[str, Any]:
    """Bake one particle system, or all of the object's emitter systems."""
    return await _run_on_object(
        object_name,
        f"""
    wanted = {system_name!r}
    systems = [ps for ps in obj.particle_systems
               if ps.settings.type == 'EMITTER' and wanted in (None, ps.name)]
    if not systems:
        return {{'status': 'ERROR', 'error': 'No matching emitter particle system on this object'}}
    baked = []
    for ps in systems:
        cache = ps.point_cache
        cache.frame_start = {frame_start}
        with bpy.context.temp_override(point_cache=cache):
            bpy.ops.ptcache.free_bake()
            bpy.ops.ptcache.bake(bake=True)
        if not cache.is_baked:
            return {{'status': 'ERROR', 'error': 'Blender did not bake ' + ps.name}}
        baked.append({{'system': ps.name, 'frame_range': (cache.frame_start, cache.frame_end)}})
    return {{'status': 'SUCCESS', 'baked': baked}}
""",
    )
