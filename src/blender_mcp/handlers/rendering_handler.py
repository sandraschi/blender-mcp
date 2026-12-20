"""
Rendering Handler for Blender-MCP

This module provides advanced rendering functionality for Blender scenes,
including EEVEE and Cycles render engine configuration, post-processing effects,
render layer management, and output configuration.
"""

import logging
from typing import Any

from blender_mcp.utils.blender_executor import BlenderExecutor

from ..compat import *
from ..decorators import blender_operation

# Initialize logger
logger = logging.getLogger(__name__)

# Initialize Blender executor
_executor = BlenderExecutor()

# Constants for render engines
RENDER_ENGINE_EEVEE = "BLENDER_EEVEE"
RENDER_ENGINE_CYCLES = "CYCLES"
RENDER_ENGINE_WORKBENCH = "BLENDER_WORKBENCH"


class RenderEngineType:
    """Enum for render engine types."""

    EEVEE = RENDER_ENGINE_EEVEE
    CYCLES = RENDER_ENGINE_CYCLES
    WORKBENCH = RENDER_ENGINE_WORKBENCH


@blender_operation("set_render_engine", log_args=True)
async def set_render_engine(
    engine: RenderEngineType | str = RENDER_ENGINE_EEVEE,
    device: str = "GPU",
    use_denoising: bool = True,
    samples: int = 64,
    resolution_x: int = 1920,
    resolution_y: int = 1080,
    **kwargs: Any,
) -> dict[str, Any]:
    """Set the active render engine and its basic configuration.

    Args:
        engine: Render engine to use (EEVEE, CYCLES, or WORKBENCH)
        device: Compute device to use ('CPU', 'GPU', or 'GPU_COMPATIBLE')
        use_denoising: Enable denoising for supported engines
        samples: Number of samples per pixel
        **kwargs: Additional engine-specific settings
            - use_adaptive_sampling: For Cycles (default: True)
            - adaptive_threshold: For Cycles (default: 0.01)
            - tile_size: For Cycles (default: 2048)
            - use_motion_blur: For EEVEE (default: True)
            - motion_blur_steps: For EEVEE (default: 1)
            - use_bloom: For EEVEE (default: True)
            - bloom_threshold: For EEVEE (default: 1.0)

    Returns:
        Dict containing operation status and render settings
    """
    engine = str(engine).upper()
    # Accept short names and the 4.2-4.4 id; the script resolves EEVEE per version.
    engine = {
        "EEVEE": RENDER_ENGINE_EEVEE,
        "BLENDER_EEVEE_NEXT": RENDER_ENGINE_EEVEE,
        "WORKBENCH": RENDER_ENGINE_WORKBENCH,
    }.get(engine, engine)
    valid_engines = [RENDER_ENGINE_EEVEE, RENDER_ENGINE_CYCLES, RENDER_ENGINE_WORKBENCH]
    if engine not in valid_engines:
        return {
            "status": "ERROR",
            "error": f"Invalid render engine. Must be one of: {', '.join(valid_engines)}",
        }

    # Get additional settings with defaults
    use_adaptive_sampling = kwargs.get("use_adaptive_sampling", True)
    adaptive_threshold = kwargs.get("adaptive_threshold", 0.01)
    tile_size = kwargs.get("tile_size", 2048)
    use_motion_blur = kwargs.get("use_motion_blur", True)
    motion_blur_steps = kwargs.get("motion_blur_steps", 1)
    use_bloom = kwargs.get("use_bloom", True)
    bloom_threshold = kwargs.get("bloom_threshold", 1.0)

    script = f"""

def configure_render_engine():
    scene = bpy.context.scene

    # Set the render engine (EEVEE id differs: 4.2-4.4 BLENDER_EEVEE_NEXT, 5.x BLENDER_EEVEE)
    scene.render.engine = _mcp_eevee_engine() if '{engine}' == '{RENDER_ENGINE_EEVEE}' else '{engine}'

    # Common settings (preserve resolution unless overridden via kwargs)
    res_x = {resolution_x}
    res_y = {resolution_y}
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100

    if '{engine}' == '{RENDER_ENGINE_CYCLES}':
        # Cycles specific settings
        scene.cycles.device = '{device}'
        scene.cycles.samples = {samples}
        scene.cycles.use_denoising = {str(use_denoising).lower()}
        scene.cycles.use_adaptive_sampling = {str(use_adaptive_sampling).lower()}
        scene.cycles.adaptive_threshold = {adaptive_threshold}
        scene.cycles.tile_size = {tile_size}

        # Enable a GPU backend if one exists; fall back to CPU instead of failing
        if '{device}'.upper() in ['GPU', 'GPU_COMPATIBLE']:
            prefs = bpy.context.preferences.addons['cycles'].preferences
            enabled = []
            for backend in ('OPTIX', 'CUDA', 'HIP', 'ONEAPI', 'METAL'):
                try:
                    prefs.compute_device_type = backend
                except TypeError:
                    continue
                prefs.get_devices()
                gpus = [d for d in prefs.devices if d.type != 'CPU']
                if gpus:
                    for d in gpus:
                        d.use = True  # attribute access; d['use'] was removed in 5.0
                    enabled = [d.name for d in gpus]
                    break
            if not enabled:
                scene.cycles.device = 'CPU'

    elif '{engine}' == '{RENDER_ENGINE_EEVEE}':
        # EEVEE specific settings. Bloom left EEVEE in 4.2 (use a compositor
        # Glare node instead); motion blur moved to RenderSettings in 4.2.
        scene.eevee.taa_render_samples = {samples}
        _mcp_set(scene.eevee, 'use_bloom', {use_bloom!r})
        _mcp_set(scene.eevee, 'bloom_threshold', {bloom_threshold})
        if not _mcp_set(scene.eevee, 'use_motion_blur', {use_motion_blur!r}):
            _mcp_set(scene.render, 'use_motion_blur', {use_motion_blur!r})
        _mcp_set(scene.eevee, 'motion_blur_steps', {motion_blur_steps})

    return {{
        'status': 'SUCCESS',
        'engine': scene.render.engine,
        'device': scene.cycles.device if scene.render.engine == 'CYCLES' else None,
        'samples': {samples},
        'use_denoising': {use_denoising!r},
        'skipped_settings': list(_mcp_skipped),
    }}

try:
    result = configure_render_engine()
except Exception as e:
    result = {{
        'status': 'ERROR',
        'error': str(e)
    }}

print(str(result))
"""

    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to set render engine: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("configure_render_layers", log_args=True)
async def configure_render_layers(
    layer_name: str = "RenderLayer",
    use_pass_combined: bool = True,
    use_pass_z: bool = True,
    use_pass_normal: bool = True,
    use_pass_diffuse: bool = True,
    use_pass_glossy: bool = True,
    use_pass_ambient_occlusion: bool = True,
    use_pass_shadow: bool = True,
    use_pass_emit: bool = True,
    use_pass_environment: bool = True,
    use_pass_indirect: bool = True,
    use_pass_reflection: bool = True,
    use_pass_refraction: bool = True,
    use_pass_uv: bool = False,
    use_pass_mist: bool = False,
    use_pass_object_index: bool = False,
    use_pass_material_index: bool = False,
    use_pass_vector: bool = False,
    use_pass_cryptomatte_object: bool = False,
    use_pass_cryptomatte_material: bool = False,
    use_pass_cryptomatte_asset: bool = False,
    use_pass_shadow_catcher: bool = False,
    **kwargs: Any,
) -> dict[str, Any]:
    """Configure render layers and passes for advanced rendering.

    Args:
        layer_name: Name of the render layer to configure
        use_pass_*: Enable/disable specific render passes
        **kwargs: Additional render layer settings
            - use_solid: Enable solid geometry (default: True)
            - use_halo: Enable halo effects (default: True)
            - use_ztransp: Use Z transparency (default: True)
            - use_strand: Enable strand rendering (default: True)
            - use_freestyle: Enable Freestyle rendering (default: False)
            - use_sky: Use world background (default: True)
            - use_edge_enhance: Enable edge enhancement (default: False)
            - use_all_z: Use all Z values (default: False)
            - exclude_raytrace: Exclude from raytracing (default: False)
            - light_override: Override light settings (default: None)

    Returns:
        Dict containing operation status and render layer configuration
    """
    # Get additional settings with defaults
    use_solid = kwargs.get("use_solid", True)
    use_halo = kwargs.get("use_halo", True)
    use_ztransp = kwargs.get("use_ztransp", True)
    use_strand = kwargs.get("use_strand", True)
    use_freestyle = kwargs.get("use_freestyle", False)
    use_sky = kwargs.get("use_sky", True)
    use_edge_enhance = kwargs.get("use_edge_enhance", False)
    use_all_z = kwargs.get("use_all_z", False)
    exclude_raytrace = kwargs.get("exclude_raytrace", False)
    light_override = kwargs.get("light_override", None)

    # Settings Blender removed long ago (use_halo, use_ztransp, use_strand,
    # use_sky, use_edge_enhance, use_all_z, ...) are applied only where they
    # still exist and reported in 'skipped_settings'. Passes live on the view
    # layer itself (Cycles-only passes on view_layer.cycles).
    layer_flags = {
        "use_solid": use_solid,
        "use_halo": use_halo,
        "use_ztransp": use_ztransp,
        "use_strand": use_strand,
        "use_freestyle": use_freestyle,
        "use_sky": use_sky,
        "use_edge_enhance": use_edge_enhance,
        "use_all_z": use_all_z,
        "exclude_raytraced": exclude_raytrace,
    }
    passes = {
        "use_pass_combined": use_pass_combined,
        "use_pass_z": use_pass_z,
        "use_pass_normal": use_pass_normal,
        "use_pass_diffuse_direct": use_pass_diffuse,
        "use_pass_diffuse_indirect": use_pass_diffuse,
        "use_pass_diffuse_color": use_pass_diffuse,
        "use_pass_glossy_direct": use_pass_glossy,
        "use_pass_glossy_indirect": use_pass_glossy,
        "use_pass_glossy_color": use_pass_glossy,
        "use_pass_ambient_occlusion": use_pass_ambient_occlusion,
        "use_pass_shadow": use_pass_shadow,
        "use_pass_emit": use_pass_emit,
        "use_pass_environment": use_pass_environment,
        "use_pass_indirect": use_pass_indirect,
        "use_pass_reflection": use_pass_reflection,
        "use_pass_refraction": use_pass_refraction,
        "use_pass_uv": use_pass_uv,
        "use_pass_mist": use_pass_mist,
        "use_pass_object_index": use_pass_object_index,
        "use_pass_material_index": use_pass_material_index,
        "use_pass_vector": use_pass_vector,
        "use_pass_cryptomatte_object": use_pass_cryptomatte_object,
        "use_pass_cryptomatte_material": use_pass_cryptomatte_material,
        "use_pass_cryptomatte_asset": use_pass_cryptomatte_asset,
        "use_pass_shadow_catcher": use_pass_shadow_catcher,
    }
    script = f"""

def configure_layers():
    scene = bpy.context.scene

    # Get or create the view layer (the active one is per window, not per scene)
    rl = scene.view_layers.get({layer_name!r}) or scene.view_layers.new({layer_name!r})
    if bpy.context.window is not None:
        bpy.context.window.view_layer = rl

    for attr, value in {layer_flags!r}.items():
        _mcp_set(rl, attr, value)

    cycles_rl = getattr(rl, 'cycles', None)
    for attr, value in {passes!r}.items():
        if hasattr(rl, attr):
            setattr(rl, attr, value)
        elif cycles_rl is not None and hasattr(cycles_rl, attr):
            setattr(cycles_rl, attr, value)
        else:
            _mcp_skipped.append('ViewLayer.' + attr)

    light_override = {(light_override or "")!r}
    if light_override:
        _mcp_set(rl, 'light_override', bpy.data.objects.get(light_override))

    return {{
        'status': 'SUCCESS',
        'render_layer': rl.name,
        'settings': {layer_flags!r},
        'skipped_settings': list(_mcp_skipped),
    }}

try:
    result = configure_layers()
except Exception as e:
    result = {{
        'status': 'ERROR',
        'error': str(e)
    }}

print(str(result))
"""

    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to configure render layers: {e!s}")
        return {"status": "ERROR", "error": str(e)}


@blender_operation("setup_post_processing", log_args=True)
async def setup_post_processing(
    use_bloom: bool = True,
    use_ssao: bool = True,
    use_motion_blur: bool = False,
    use_dof: bool = False,
    **kwargs: Any,
) -> dict[str, Any]:
    """Configure post-processing effects for the render.

    Args:
        use_bloom: Enable bloom effect (default: True)
        use_ssao: Enable screen space ambient occlusion (default: True)
        use_motion_blur: Enable motion blur (default: False)
        use_dof: Enable depth of field (default: False)
        **kwargs: Additional post-processing settings
            - bloom_threshold: Bloom intensity threshold (default: 1.0)
            - bloom_radius: Bloom radius (default: 6.5)
            - bloom_color: Bloom color (RGB tuple, default: (1.0, 1.0, 1.0))
            - ssao_factor: SSAO factor (default: 1.0)
            - ssao_distance: SSAO distance (default: 0.2)
            - motion_blur_shutter: Motion blur shutter speed (default: 0.5)
            - dof_focus_object: Object to focus on (name string, default: None)
            - dof_focus_distance: Manual focus distance (default: 10.0)
            - dof_fstop: Aperture f-stop (default: 2.8)
            - dof_blades: Aperture blades (default: 0 for circular)
            - use_volumetric_lights: Enable volumetric lighting (default: True)
            - use_volumetric_shadows: Enable volumetric shadows (default: True)
            - volumetric_tile_size: Volumetric tile size (default: '2')
            - volumetric_samples: Volumetric samples (default: 4)
            - use_subsurface_scattering: Enable SSS (default: True)
            - sss_samples: SSS samples (default: 4)
            - use_screen_space_reflections: Enable SSR (default: True)
            - ssr_quality: SSR quality (0.0-1.0, default: 0.5)
            - ssr_thickness: SSR thickness (default: 0.2)
            - ssr_max_roughness: SSR max roughness (0.0-1.0, default: 0.5)
            - use_taa: Enable temporal anti-aliasing (default: True)
            - taa_samples: TAA samples (default: 16)
            - use_fxaa: Enable FXAA (default: False)
            - use_high_quality_normals: Use high quality normals (default: True)
            - use_soft_shadows: Use soft shadows (default: True)
            - shadow_quality: Shadow quality ('LOW', 'MEDIUM', 'HIGH', 'ULTRA')
            - use_ambient_occlusion: Enable ambient occlusion (default: True)
            - ao_factor: AO factor (default: 1.0)
            - ao_distance: AO distance (default: 0.2)
            - use_glow: Enable glow effect (default: False)
            - glow_threshold: Glow threshold (default: 1.0)
            - glow_color: Glow color (RGB tuple, default: (1.0, 1.0, 1.0))
            - glow_radius: Glow radius (default: 3.0)
            - use_vignette: Enable vignette (default: False)
            - vignette_scale: Vignette scale (default: 1.0)
            - use_color_grading: Enable color grading (default: False)
            - exposure: Exposure compensation (default: 0.0)
            - gamma: Gamma correction (default: 1.0)
            - contrast: Contrast (default: 1.0)
            - saturation: Saturation (default: 1.0)
            - brightness: Brightness (default: 1.0)
            - rgb_curves: RGB curves as list of control points
            - use_lens_distortion: Enable lens distortion (default: False)
            - distortion: Lens distortion amount (-1.0 to 1.0, default: 0.0)
            - dispersion: Chromatic aberration (0.0-1.0, default: 0.0)
            - use_film_grain: Enable film grain (default: False)
            - grain_scale: Grain scale (default: 1.0)
            - grain_strength: Grain strength (default: 0.1)
            - use_color_ramp: Enable color ramp (default: False)
            - color_ramp: Color ramp as list of (position, (r,g,b)) tuples
            - use_z_combine: Enable Z-combine for mist/atmosphere (default: False)
            - mist_start: Mist start distance (default: 5.0)
            - mist_depth: Mist depth (default: 25.0)
            - mist_falloff: Mist falloff type ('QUADRATIC', 'LINEAR', 'INVERSE_QUADRATIC')
            - use_freestyle: Enable Freestyle rendering (default: False)
            - freestyle_line_sets: List of line set configurations
            - use_stereo: Enable stereo rendering (default: False)
            - stereo_mode: Stereo mode ('STEREO', 'ANAGLYPH', 'INTERLACED')
            - stereo_eye_separation: Eye separation (default: 0.065)
            - use_high_bitdepth: Use high bit-depth output (default: False)
            - use_transparent: Enable transparent background (default: False)
            - use_sequencer: Enable sequencer (default: False)
            - use_compositing: Enable node-based compositing (default: True)
            - use_auto_tile: Enable auto-tile rendering (default: False)
            - tile_size: Tile size for rendering (default: 2048)

    Returns:
        Dict containing operation status and post-processing settings
    """
    # Get all settings with defaults
    settings = {
        # Bloom
        "bloom_threshold": kwargs.get("bloom_threshold", 1.0),
        "bloom_radius": kwargs.get("bloom_radius", 6.5),
        "bloom_color": kwargs.get("bloom_color", (1.0, 1.0, 1.0)),
        # SSAO
        "ssao_factor": kwargs.get("ssao_factor", 1.0),
        "ssao_distance": kwargs.get("ssao_distance", 0.2),
        # Motion Blur
        "motion_blur_shutter": kwargs.get("motion_blur_shutter", 0.5),
        # Depth of Field
        "dof_focus_object": kwargs.get("dof_focus_object", ""),
        "dof_focus_distance": kwargs.get("dof_focus_distance", 10.0),
        "dof_fstop": kwargs.get("dof_fstop", 2.8),
        "dof_blades": kwargs.get("dof_blades", 0),
        # Volumetrics
        "use_volumetric_lights": kwargs.get("use_volumetric_lights", True),
        "use_volumetric_shadows": kwargs.get("use_volumetric_shadows", True),
        "volumetric_tile_size": kwargs.get("volumetric_tile_size", "2"),
        "volumetric_samples": kwargs.get("volumetric_samples", 4),
        # SSS
        "use_subsurface_scattering": kwargs.get("use_subsurface_scattering", True),
        "sss_samples": kwargs.get("sss_samples", 4),
        # Screen Space Reflections
        "use_screen_space_reflections": kwargs.get("use_screen_space_reflections", True),
        "ssr_quality": kwargs.get("ssr_quality", 0.5),
        "ssr_thickness": kwargs.get("ssr_thickness", 0.2),
        "ssr_max_roughness": kwargs.get("ssr_max_roughness", 0.5),
        # Anti-aliasing
        "use_taa": kwargs.get("use_taa", True),
        "taa_samples": kwargs.get("taa_samples", 16),
        "use_fxaa": kwargs.get("use_fxaa", False),
        # Quality
        "use_high_quality_normals": kwargs.get("use_high_quality_normals", True),
        "use_soft_shadows": kwargs.get("use_soft_shadows", True),
        "shadow_quality": kwargs.get("shadow_quality", "HIGH"),
        # Ambient Occlusion
        "use_ambient_occlusion": kwargs.get("use_ambient_occlusion", True),
        "ao_factor": kwargs.get("ao_factor", 1.0),
        "ao_distance": kwargs.get("ao_distance", 0.2),
        # Glow
        "glow_threshold": kwargs.get("glow_threshold", 1.0),
        "glow_color": kwargs.get("glow_color", (1.0, 1.0, 1.0)),
        "glow_radius": kwargs.get("glow_radius", 3.0),
        # Vignette
        "vignette_scale": kwargs.get("vignette_scale", 1.0),
        # Color Grading
        "exposure": kwargs.get("exposure", 0.0),
        "gamma": kwargs.get("gamma", 1.0),
        "contrast": kwargs.get("contrast", 1.0),
        "saturation": kwargs.get("saturation", 1.0),
        "brightness": kwargs.get("brightness", 1.0),
        "rgb_curves": kwargs.get("rgb_curves", []),
        # Lens Effects
        "distortion": kwargs.get("distortion", 0.0),
        "dispersion": kwargs.get("dispersion", 0.0),
        # Film Grain
        "grain_scale": kwargs.get("grain_scale", 1.0),
        "grain_strength": kwargs.get("grain_strength", 0.1),
        # Mist/Atmosphere
        "mist_start": kwargs.get("mist_start", 5.0),
        "mist_depth": kwargs.get("mist_depth", 25.0),
        "mist_falloff": kwargs.get("mist_falloff", "QUADRATIC"),
        # Stereo
        "stereo_mode": kwargs.get("stereo_mode", "STEREO"),
        "stereo_eye_separation": kwargs.get("stereo_eye_separation", 0.065),
        # Rendering
        "tile_size": kwargs.get("tile_size", 2048),
    }

    # Convert settings to strings for the script
    settings_str = "\n".join(f"    {k} = {v!r}" for k, v in settings.items())

    script = f"""

def setup_post_processing():
    scene = bpy.context.scene
    eevee = scene.eevee

    # Basic settings
{settings_str}

    # Many EEVEE Legacy settings were removed in 4.2 (bloom, SSR, cube/cascade
    # shadow sizes) and 5.0 (use_gtao). _mcp_set applies what this Blender has
    # and lists the rest in 'skipped_settings' instead of failing.

    # Bloom (EEVEE Legacy only; on 4.2+ use the compositor glow effect)
    _mcp_set(eevee, 'use_bloom', {use_bloom!r})
    if {use_bloom!r}:
        _mcp_set(eevee, 'bloom_threshold', bloom_threshold)
        _mcp_set(eevee, 'bloom_radius', bloom_radius)
        _mcp_set(eevee, 'bloom_color', bloom_color)

    # Ambient occlusion
    _mcp_set(eevee, 'use_gtao', {use_ssao!r})
    if {use_ssao!r}:
        _mcp_set(eevee, 'gtao_factor', ssao_factor)
        _mcp_set(eevee, 'gtao_distance', ssao_distance)

    # Motion blur (RenderSettings since 4.2)
    if not _mcp_set(eevee, 'use_motion_blur', {use_motion_blur!r}):
        scene.render.use_motion_blur = {use_motion_blur!r}
    if {use_motion_blur!r} and not _mcp_set(eevee, 'motion_blur_shutter', motion_blur_shutter):
        scene.render.motion_blur_shutter = motion_blur_shutter

    # Depth of field lives on the camera data
    if scene.camera is not None:
        dof = scene.camera.data.dof
        dof.use_dof = {use_dof!r}
        if {use_dof!r}:
            focus_obj = bpy.data.objects.get(dof_focus_object) if dof_focus_object else None
            if focus_obj:
                dof.focus_object = focus_obj
            else:
                dof.focus_distance = dof_focus_distance
            dof.aperture_fstop = dof_fstop
            dof.aperture_blades = dof_blades

    # Volumetrics
    _mcp_set(eevee, 'use_volumetric_lights', use_volumetric_lights)
    _mcp_set(eevee, 'use_volumetric_shadows', use_volumetric_shadows)
    _mcp_set(eevee, 'volumetric_tile_size', volumetric_tile_size)
    _mcp_set(eevee, 'volumetric_samples', volumetric_samples)

    # SSS
    _mcp_set(eevee, 'sss_samples', sss_samples)

    # Screen space reflections (EEVEE Legacy)
    _mcp_set(eevee, 'use_ssr', use_screen_space_reflections)
    _mcp_set(eevee, 'use_ssr_refraction', use_screen_space_reflections)
    _mcp_set(eevee, 'ssr_quality', ssr_quality)
    _mcp_set(eevee, 'ssr_thickness', ssr_thickness)
    _mcp_set(eevee, 'ssr_max_roughness', ssr_max_roughness)

    # Anti-aliasing
    eevee.taa_render_samples = taa_samples
    _mcp_set(eevee, 'use_taa_reprojection', use_taa)

    # Shadows (EEVEE Legacy sizes)
    _mcp_set(eevee, 'shadow_cube_size', '1024' if shadow_quality in ['HIGH', 'ULTRA'] else '512')
    _mcp_set(eevee, 'shadow_cascade_size', '1024' if shadow_quality == 'ULTRA' else '512')

    # Color Management
    scene.view_settings.exposure = exposure
    scene.view_settings.gamma = gamma

    return {{
        'status': 'SUCCESS',
        'settings': {{
            'bloom': {use_bloom!r},
            'ssao': {use_ssao!r},
            'motion_blur': {use_motion_blur!r},
            'dof': {use_dof!r}
        }},
        'skipped_settings': list(_mcp_skipped),
    }}

try:
    result = setup_post_processing()
except Exception as e:
    result = {{
        'status': 'ERROR',
        'error': str(e)
    }}

print(str(result))
"""

    try:
        output = await _executor.execute_script(script)
        return {"status": "SUCCESS", "output": output}
    except Exception as e:
        logger.error(f"Failed to setup post-processing: {e!s}")
        return {"status": "ERROR", "error": str(e)}
