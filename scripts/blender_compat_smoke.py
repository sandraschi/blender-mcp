"""Run real handler functions headless against a given Blender binary.

Each case calls a handler coroutine. The handler builds its bpy script as
usual; this harness intercepts ``BlenderExecutor.execute_script``, prepends the
case's setup snippet (so stateful operations have something to act on in the
fresh ``--factory-startup`` scene) and runs it for real. A case passes when
Blender exits cleanly AND neither the handler result nor any line the script
printed reports an error (``status: ERROR`` / ``success: False``).

Usage:
    uv run python scripts/blender_compat_smoke.py --blender "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe"
    uv run python scripts/blender_compat_smoke.py --blender <exe> --only vse
"""

from __future__ import annotations

import argparse
import ast
import asyncio
import importlib
import json
import os
import struct
import subprocess
import sys
import tempfile
import time
import wave
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

FIXTURES = Path(tempfile.gettempdir()) / "blender_mcp_smoke_fixtures"
FIX_IMAGES = FIXTURES / "frames"
FIX_WAV = FIXTURES / "tone.wav"
FIX_MP4 = FIXTURES / "clip.mp4"
FIX_RENDER = FIXTURES / "out" / "render.mp4"
FIX_OBJ = FIXTURES / "tri.obj"
FIX_SPLAT = FIXTURES / "splat.ply"

_SPLAT_PROPS = ["x", "y", "z", "nx", "ny", "nz", "f_dc_0", "f_dc_1", "f_dc_2", "opacity"]
_SPLAT_PROPS += ["scale_0", "scale_1", "scale_2", "rot_0", "rot_1", "rot_2", "rot_3"]


def _splat_ply(path: Path, n: int = 5) -> None:
    """Minimal binary 3DGS PLY (the property layout 3DGS trainers write)."""
    header = f"ply\nformat binary_little_endian 1.0\nelement vertex {n}\n"
    header += "".join(f"property float {p}\n" for p in _SPLAT_PROPS) + "end_header\n"
    rows = b"".join(
        struct.pack("<17f", i * 0.5, 0, 0, 0, 0, 1, 0.5, 0.2, 0.1, 2.0, -3, -3, -3, 1, 0, 0, 0) for i in range(n)
    )
    path.write_bytes(header.encode() + rows)


_MAKE_MP4 = """
import bpy
sc = bpy.context.scene
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 64, 64, 100
sc.frame_start, sc.frame_end = 1, 6
sc.render.engine = "BLENDER_WORKBENCH"
if hasattr(sc.render.image_settings, "media_type"):
    sc.render.image_settings.media_type = "VIDEO"
sc.render.image_settings.file_format = "FFMPEG"
sc.render.ffmpeg.format = "MPEG4"
sc.render.ffmpeg.codec = "H264"
sc.render.filepath = r"{path}"
bpy.ops.render.render(animation=True)
"""


def _png(path: Path, rgb: tuple[int, int, int], size: int = 16) -> None:
    """Write a solid-colour PNG without third-party deps."""
    row = b"\x00" + bytes(rgb) * size
    raw = zlib.compress(row * size)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data))

    ihdr = struct.pack("!IIBBBBB", size, size, 8, 2, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", raw) + chunk(b"IEND", b""))


def make_fixtures(blender: str) -> None:
    """Create image frames, a WAV and (via Blender itself) a tiny MP4."""
    FIX_IMAGES.mkdir(parents=True, exist_ok=True)
    for i, rgb in enumerate([(255, 0, 0), (0, 255, 0), (0, 0, 255)], start=1):
        _png(FIX_IMAGES / f"frame_{i:03d}.png", rgb)
    FIX_OBJ.write_text("o Tri\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
    _splat_ply(FIX_SPLAT)
    with wave.open(str(FIX_WAV), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(b"\x00\x10" * 22050)
    if not FIX_MP4.exists():
        script = FIXTURES / "make_mp4.py"
        script.write_text(_MAKE_MP4.replace("{path}", str(FIX_MP4)))
        subprocess.run(
            [blender, "-b", "--factory-startup", "--python", str(script)], capture_output=True, timeout=300, check=False
        )
        produced = sorted(FIXTURES.glob("clip.mp4*"))
        if produced and not FIX_MP4.exists():
            produced[0].rename(FIX_MP4)
    print(f"fixtures: {FIXTURES} (mp4 {'ok' if FIX_MP4.exists() else 'MISSING'})")


KEYED_CUBE = """
import bpy
_c = bpy.data.objects["Cube"]
_c.location = (0, 0, 0)
_c.keyframe_insert("location", frame=1)
_c.location = (2, 0, 0)
_c.keyframe_insert("location", frame=20)
"""

VSE_WITH_STRIPS = """
import bpy
_sc = bpy.context.scene
_ed = _sc.sequence_editor_create()
_col = _mcp_strips(_ed)
_len_kw = "length" if bpy.app.version >= (5, 0, 0) else "frame_end"  # new_effect signature changed in 5.0
_s = _col.new_effect(name="ColorA", type="COLOR", channel=1, frame_start=1, **{_len_kw: 50 if _len_kw == "length" else 51})
_s2 = _col.new_effect(name="ColorB", type="COLOR", channel=2, frame_start=10, **{_len_kw: 50 if _len_kw == "length" else 60})
"""

GP_OBJECT = """
import bpy
bpy.ops.object.grease_pencil_add(type="EMPTY")
_gp = bpy.context.active_object
_gp.name = "GP"
_dr = _gp.data.layers.new("GP_Layer").frames.new(1).drawing
_dr.add_strokes([4])
for _i, _co in enumerate([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]):
    _dr.strokes[0].points[_i].position = _co
_dr.strokes[0].cyclic = True
"""

# Frame 1: one 4-point square. Frame 10: a 6-point hexagon plus an unpaired stroke.
GP_TWO_KEYS = (
    GP_OBJECT
    + """
import math
_dr10 = _gp.data.layers["GP_Layer"].frames.new(10).drawing
_dr10.add_strokes([6, 3])
for _i in range(6):
    _a = _i * math.pi / 3
    _dr10.strokes[0].points[_i].position = (2 + math.cos(_a), math.sin(_a), 0)
"""
)

CUTTER = """
import bpy
bpy.ops.mesh.primitive_cube_add(size=1, location=(0.5, 0.5, 0.5))
bpy.context.active_object.name = "Cutter"
"""
_BOOL = {"object": "Cutter", "operation": "DIFFERENCE"}

GN_GROUP = """
import bpy
_ng = bpy.data.node_groups.new("Grow", "GeometryNodeTree")
_ng.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
_ng.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
_ng.interface.new_socket(name="Size", in_out="INPUT", socket_type="NodeSocketFloat")
_ng.interface.new_socket(name="Offset", in_out="INPUT", socket_type="NodeSocketVector")
"""
_GN_CALL = {"object_name": "Cube", "group_name": "Grow", "prefer_session": False}


@dataclass
class Case:
    group: str
    module: str
    func: str
    kwargs: dict[str, Any] = field(default_factory=dict)
    setup: str = ""
    # On Blender 5.x the case passes only if the call fails with this text
    expect_error_on_5x: str = ""
    # On any version the case passes only if the call fails with this text
    expect_error: str = ""
    # Each string must appear in repr(handler result): proof the effect happened
    expect_in_result: tuple[str, ...] = ()
    # Run only on Blender versions in [min_version, before_version)
    min_version: tuple[int, int] = (0, 0)
    before_version: tuple[int, int] = (99, 0)


CASES: list[Case] = [
    # animation (layered actions in 5.x)
    Case("animation", "animation_handler", "set_keyframe", {"object_name": "Cube", "frame": 5, "location": (1, 2, 3)}),
    Case(
        "animation",
        "animation_handler",
        "set_interpolation",
        {"object_name": "Cube", "interpolation": "LINEAR"},
        KEYED_CUBE,
    ),
    Case("animation", "animation_handler", "set_easing", {"object_name": "Cube", "easing": "EASE_IN"}, KEYED_CUBE),
    Case("animation", "animation_handler", "list_actions", {}, KEYED_CUBE),
    Case("animation", "animation_handler", "push_action_to_nla", {"object_name": "Cube"}, KEYED_CUBE),
    Case(
        "animation",
        "animation_handler",
        "bake_action",
        {"object_name": "Cube", "frame_end": 20, "bake_types": "OBJECT"},
        KEYED_CUBE,
    ),
    Case("animation", "animation_handler", "animate_location", {"object_name": "Cube", "end_frame": 20}),
    # lighting (generated scripts used to call the server-side logger)
    Case("lighting", "lighting_handler", "create_sun_light", {"name": "Sun"}),
    Case("lighting", "lighting_handler", "create_point_light", {"name": "Point"}),
    # vse (strips in 5.x)
    Case("vse", "vse_handler", "add_color", {"channel": 3, "frame": 1, "length": 30, "strip_name": "C3"}),
    Case("vse", "vse_handler", "add_text", {"text": "Hi", "channel": 3, "frame": 1, "length": 30}),
    Case(
        "vse",
        "vse_handler",
        "add_effect",
        {
            "effect_type": "CROSS",
            "strip1_name": "ColorA",
            "strip2_name": "ColorB",
            "channel": 4,
            "frame": 10,
            "length": 20,
        },
        VSE_WITH_STRIPS,
    ),
    Case("vse", "vse_handler", "list_strips", {}, VSE_WITH_STRIPS),
    Case("vse", "vse_handler", "delete_strip", {"strip_name": "ColorA"}, VSE_WITH_STRIPS),
    Case("vse", "vse_handler", "cut_strip", {"strip_name": "ColorA", "frame": 20}, VSE_WITH_STRIPS),
    Case(
        "vse",
        "vse_handler",
        "trim_strip",
        {"strip_name": "ColorA", "frame_offset_start": 2, "frame_offset_end": 2},
        VSE_WITH_STRIPS,
    ),
    Case("vse", "vse_handler", "move_strip", {"strip_name": "ColorA", "channel": 5, "frame_start": 3}, VSE_WITH_STRIPS),
    Case("vse", "vse_handler", "mute_strip", {"strip_name": "ColorA"}, VSE_WITH_STRIPS),
    Case("vse", "vse_handler", "lock_strip", {"strip_name": "ColorA"}, VSE_WITH_STRIPS),
    Case("vse", "vse_handler", "set_speed", {"strip_name": "ColorA", "speed_factor": 2.0}, VSE_WITH_STRIPS),
    Case(
        "vse",
        "vse_handler",
        "set_blend",
        {"strip_name": "ColorB", "blend_type": "ADD", "blend_alpha": 0.5},
        VSE_WITH_STRIPS,
    ),
    Case(
        "vse",
        "vse_handler",
        "set_transform",
        {"strip_name": "ColorA", "position_x": 10, "position_y": 5},
        VSE_WITH_STRIPS,
    ),
    Case("vse", "vse_handler", "get_timeline_info", {}, VSE_WITH_STRIPS),
    Case("vse", "vse_handler", "clear_vse", {}, VSE_WITH_STRIPS),
    Case("vse", "vse_handler", "add_movie", {"filepath": str(FIX_MP4), "strip_name": "Clip"}),
    Case("vse", "vse_handler", "add_sound", {"filepath": str(FIX_WAV), "strip_name": "Tone"}),
    Case("vse", "vse_handler", "add_image_sequence", {"directory": str(FIX_IMAGES), "frame_start": 1, "frame_end": 3}),
    Case("vse", "vse_handler", "add_scene", {"strip_name": "SceneStrip", "channel": 3}),
    Case(
        "vse",
        "vse_handler",
        "render_video",
        {"output_path": str(FIX_RENDER), "resolution_x": 64, "resolution_y": 64, "frame_end": 6},
        VSE_WITH_STRIPS,
    ),
    # compositor (compositing_node_group in 5.x)
    Case("compositor", "compositor_handler", "enable_compositor", {}),
    Case(
        "compositor",
        "compositor_handler",
        "add_compositor_node",
        {"node_type": "CompositorNodeBlur", "node_name": "Blur"},
    ),
    Case("compositor", "compositor_handler", "create_glow_effect", {}),
    Case(
        "compositor",
        "compositor_handler",
        "add_compositor_node",
        {"node_type": "CompositorNodeMixRGB", "node_name": "Mix"},
    ),
    Case(
        "compositor",
        "compositor_handler",
        "add_compositor_node",
        {"node_type": "CompositorNodeMath", "node_name": "Math"},
    ),
    Case(
        "compositor",
        "compositor_handler",
        "connect_compositor_nodes",
        {"from_node": "RL", "from_socket": "Image", "to_node": "Blur", "to_socket": "Image"},
        "import bpy\n_t = _mcp_comp_tree(bpy.context.scene)\n_t.nodes.new('CompositorNodeRLayers').name = 'RL'\n_t.nodes.new('CompositorNodeBlur').name = 'Blur'\n",
    ),
    # rendering (EEVEE engine id and removed EEVEE props)
    Case("rendering", "rendering_handler", "set_render_engine", {"engine": "EEVEE"}),
    Case("rendering", "rendering_handler", "set_render_engine", {"engine": "CYCLES"}),
    Case("rendering", "rendering_handler", "setup_post_processing", {}),
    Case("rendering", "rendering_handler", "setup_post_processing", {"use_dof": True, "use_motion_blur": True}),
    Case("rendering", "rendering_handler", "configure_render_layers", {"layer_name": "Beauty"}),
    Case("rendering", "rendering_handler", "set_render_engine", {"engine": "WORKBENCH"}),
    Case(
        "rendering",
        "render_handler",
        "render_preview",
        {"output_path": str(FIXTURES / "out" / "preview.png"), "resolution_x": 64, "resolution_y": 64, "samples": 1},
    ),
    Case(
        "rendering",
        "render_handler",
        "render_turntable",
        {"output_dir": str(FIXTURES / "out" / "turntable"), "frames": 2, "resolution_x": 32, "resolution_y": 32},
    ),
    # materials (Principled BSDF socket names, shadow_method removed in 4.2)
    *[
        Case("materials", "material_handler", fn)
        for fn in (
            "create_fabric_material",
            "create_metal_material",
            "create_wood_material",
            "create_glass_material",
            "create_ceramic_material",
            "create_leather_material",
            "create_stone_material",
        )
    ],
    # furniture: every type of every kind, plus styles and a room
    *[
        Case("furniture", "furniture_handler", f"create_{kind}", {f"{kind}_type": sub, "name": f"{kind}_{sub}"})
        for kind, subs in {
            "table": ("dining", "coffee", "side", "console"),
            "chair": ("dining", "armchair", "office"),
            "stool": ("bar", "counter", "step"),
            "sofa": ("loveseat", "three_seater", "sectional"),
            "bed": ("single", "double", "queen", "king", "bunk"),
            "cabinet": ("kitchen", "wardrobe", "bathroom", "storage"),
            "desk": ("office", "writing", "standing", "corner"),
            "shelf": ("bookshelf", "wall", "cube"),
        }.items()
        for sub in subs
    ],
    Case("furniture", "furniture_handler", "create_table", {"style": "industrial", "dimensions": (2.0, 1.0, 0.75)}),
    Case("furniture", "furniture_handler", "create_chair", {"style": "luxury", "material": "walnut"}),
    Case("furniture", "furniture_handler", "create_room", {"room_type": "kitchen", "window_count": 3}),
    Case(
        "furniture",
        "furniture_handler",
        "create_table",
        {"table_type": "banquet"},
        expect_error="Unknown table type 'banquet'",
    ),
    # io (legacy import_scene.obj / *_mesh.stl|ply removed in 4.x, COLLADA in 5.0)
    Case(
        "io",
        "export_handler",
        "export_scene_format",
        {"output_path": str(FIXTURES / "out" / "cube.obj"), "file_format": "OBJ"},
    ),
    Case(
        "io",
        "export_handler",
        "export_scene_format",
        {"output_path": str(FIXTURES / "out" / "cube.stl"), "file_format": "STL"},
    ),
    Case(
        "io",
        "batch_handler",
        "batch_export_objects",
        {"output_dir": str(FIXTURES / "out" / "batch"), "export_format": "obj"},
    ),
    Case("io", "import_handler", "import_file", {"filepath": str(FIX_OBJ), "file_format": "OBJ"}),
    Case(
        "io",
        "import_handler",
        "import_file",
        {"filepath": str(FIX_OBJ), "file_format": "COLLADA"},
        expect_error_on_5x="COLLADA import/export was removed in Blender 5.0",
    ),
    # grease pencil (GPv3 since 4.3)
    Case("grease_pencil", "grease_pencil_handler", "create_grease_pencil", {"name": "GP"}),
    Case(
        "grease_pencil",
        "grease_pencil_handler",
        "draw_grease_pencil_stroke",
        {"gp_object": "GP", "points": [[0, 0, 0], [1, 0, 0], [1, 1, 0]]},
        GP_OBJECT,
    ),
    *[
        Case(
            "grease_pencil",
            "grease_pencil_handler",
            "draw_grease_pencil_stroke",
            {"gp_object": "GP", "stroke_type": t},
            GP_OBJECT,
        )
        for t in ("BOX", "CIRCLE")
    ],
    Case("grease_pencil", "grease_pencil_handler", "list_gp_layers", {"gp_object": "GP"}, GP_OBJECT),
    Case(
        "grease_pencil",
        "grease_pencil_handler",
        "set_gp_material",
        {"gp_object": "GP", "fill_color": [1, 0, 0, 1]},
        GP_OBJECT,
    ),
    Case("grease_pencil", "grease_pencil_handler", "set_gp_layer", {"gp_object": "GP", "layer_name": "Ink"}, GP_OBJECT),
    Case(
        "grease_pencil", "grease_pencil_handler", "animate_gp_stroke", {"gp_object": "GP", "frame_number": 5}, GP_OBJECT
    ),
    Case("grease_pencil", "grease_pencil_handler", "onion_skinning_gp", {"gp_object": "GP"}, GP_OBJECT),
    Case(
        "grease_pencil",
        "grease_pencil_handler",
        "add_gp_modifier",
        {"gp_object": "GP", "modifier_type": "BUILD"},
        GP_OBJECT,
    ),
    Case("grease_pencil", "grease_pencil_handler", "fill_gp_region", {"gp_object": "GP"}, GP_OBJECT),
    Case(
        "grease_pencil",
        "grease_pencil_handler",
        "interpolate_gp_frames",
        {"gp_object": "GP", "frame_start": 1, "frame_end": 10, "num_frames": 4},
        GP_TWO_KEYS,
    ),
    Case("grease_pencil", "grease_pencil_handler", "delete_gp_strokes", {"gp_object": "GP"}, GP_OBJECT),
    *[
        Case(
            "grease_pencil",
            "grease_pencil_handler",
            "convert_grease_pencil",
            {"gp_object": "GP", "target_type": t},
            GP_OBJECT,
        )
        for t in ("MESH", "CURVES")
    ],
    Case("grease_pencil", "selection_handler", "select_by_type", {"type": "GREASEPENCIL"}, GP_OBJECT),
    # modifiers (properties used to be spliced in as invalid Python and reported SUCCESS anyway)
    Case(
        "modifiers",
        "modifier_handler",
        "add_modifier",
        {"object_name": "Cube", "modifier_type": "SUBSURF", "name": "Sub", "levels": 2, "render_levels": 3},
        expect_in_result=("'levels': 2", "'render_levels': 3"),
    ),
    Case(
        "modifiers",
        "modifier_handler",
        "add_modifier",
        {"object_name": "Cube", "modifier_type": "BOOLEAN", "name": "Cut", **_BOOL, "solver": "EXACT"},
        CUTTER,
        expect_in_result=("'object': 'Cutter'", "'operation': 'DIFFERENCE'", "'solver': 'EXACT'"),
    ),
    *[
        Case(
            "modifiers",
            "modifier_handler",
            "add_modifier",
            {"object_name": "Cube", "modifier_type": "BOOLEAN", "name": "Cut", **_BOOL, "solver": "FAST"},
            CUTTER,
            expect_in_result=(f"'solver': '{name}'",),
            **window,
        )
        for name, window in (("FAST", {"before_version": (5, 0)}), ("FLOAT", {"min_version": (5, 0)}))
    ],
    Case(
        "modifiers",
        "modifier_handler",
        "add_modifier",
        {"object_name": "Cube", "modifier_type": "BOOLEAN", "name": "Cut", **_BOOL, "solver": "MANIFOLD"},
        CUTTER,
        expect_in_result=("'solver': 'MANIFOLD'",),
        min_version=(4, 5),
    ),
    Case(
        "modifiers",
        "modifier_handler",
        "add_modifier",
        {"object_name": "Cube", "modifier_type": "BOOLEAN", "name": "Cut", **_BOOL, "solver": "MANIFOLD"},
        CUTTER,
        expect_error="not supported here",
        before_version=(4, 5),
    ),
    Case(
        "modifiers",
        "modifier_handler",
        "add_modifier",
        {"object_name": "Cube", "modifier_type": "BOOLEAN", "name": "Cut", "object": "Nope"},
        expect_error="Object not found for object: 'Nope'",
    ),
    Case(
        "modifiers",
        "modifier_handler",
        "remove_modifier",
        {"object_name": "Cube", "modifier_name": "Ghost"},
        expect_error="Modifier not found: Ghost",
    ),
    # geometry nodes modifier inputs (RNA properties.inputs since 5.2, id-properties before)
    *[
        Case(
            "geonodes",
            "geonodes_handler",
            "geonodes_assign_modifier",
            {**_GN_CALL, "input_values": {"Size": 2.5, "Offset": [0, 0, 1]}},
            GN_GROUP,
            expect_in_result=("'Size': 2.5", "'Offset': [0.0, 0.0, 1.0]", f"'input_api': '{api}'"),
            **window,
        )
        for api, window in (("id_property", {"before_version": (5, 2)}), ("properties.inputs", {"min_version": (5, 2)}))
    ],
    Case(
        "geonodes",
        "geonodes_handler",
        "geonodes_assign_modifier",
        {**_GN_CALL, "input_values": {"Bogus": 1}},
        GN_GROUP,
        expect_error="No group input 'Bogus'",
    ),
    # gaussian splats: native import from 5.3, plain-PLY fallback (no addon) before
    *[
        Case(
            "splatting",
            "splatting_handler",
            "import_gaussian_splat",
            {"file_path": str(FIX_SPLAT), "setup_proxy": False},
            expect_in_result=expected,
            **window,
        )
        for expected, window in (
            (("'method': 'native'", "'point_count': 5"), {"min_version": (5, 3)}),
            (("'method': 'plain_ply'",), {"before_version": (5, 3)}),
        )
    ],
]


def _install_interceptor(results: list[dict[str, Any]]) -> dict[str, str]:
    """Patch BlenderExecutor.execute_script to inject the current case's setup."""
    from blender_mcp.utils import blender_executor as be

    current: dict[str, str] = {"setup": ""}
    original = be.BlenderExecutor.execute_script

    async def patched(self, script, *args, **kwargs):
        try:
            out = await original(self, current["setup"] + "\n" + script, *args, **kwargs)
            results.append({"ok": True, "out": out})
            return out
        except Exception as exc:
            # Keep the exact failing script so it can be rerun for a full traceback:
            #   blender -b --factory-startup --python <file>
            failed_dir = FIXTURES / "failed"
            failed_dir.mkdir(parents=True, exist_ok=True)
            dump = failed_dir / f"{current.get('label', 'case')}.py"
            from blender_mcp.utils.bpy_compat import with_compat

            dump.write_text(with_compat(current["setup"] + "\n" + script), encoding="utf-8")
            results.append({"ok": False, "err": f"{exc}\n(script saved: {dump})"})
            raise

    be.BlenderExecutor.execute_script = patched
    return current


async def _run(cases: list[Case]) -> int:
    executions: list[dict[str, Any]] = []
    current = _install_interceptor(executions)
    failures = 0
    for case in cases:
        current["setup"] = case.setup
        current["label"] = f"{case.group}.{case.module}.{case.func}"
        executions.clear()
        mod = importlib.import_module(f"blender_mcp.handlers.{case.module}")
        fn = getattr(mod, case.func)
        t0 = time.perf_counter()
        ret_err = ""
        ret: Any = None
        try:
            ret = await fn(**case.kwargs)
            ret_err = _reported_error(ret)
        except Exception as exc:
            ret_err = f"{type(exc).__name__}: {exc}"
        dt = time.perf_counter() - t0
        exec_failed = [e for e in executions if not e["ok"]]
        if not ret_err:
            # The handler may have swallowed the script's own error report: read raw stdout too
            ret_err = next((err for e in executions if e["ok"] and (err := _reported_error(e["out"]))), "")
        ok = not ret_err and not exec_failed and executions
        if ok and case.expect_in_result:
            missing = [s for s in case.expect_in_result if s not in repr(ret)]
            if missing:
                ok = False
                ret_err = f"result lacks {missing}: {repr(ret)[:300]}"
        expected = case.expect_error_on_5x or case.expect_error
        if expected:
            # Passes only when the call fails AND says why, clearly
            ok = bool(ret_err) and expected in ret_err
            ret_err = ret_err or "expected a clear error, call succeeded"
        label = f"{case.group}.{case.func}({', '.join(f'{k}={v!r}' for k, v in case.kwargs.items())})"
        if ok:
            print(f"PASS {dt:5.1f}s {label}")
        else:
            failures += 1
            detail = exec_failed[0]["err"] if exec_failed else (ret_err or "no Blender execution happened")
            print(f"FAIL {dt:5.1f}s {label}\n     {_tail(detail)}")
    print(f"\n{len(cases) - failures}/{len(cases)} passed")
    return 1 if failures else 0


def _reported_error(value: Any) -> str:
    """Return the first error a handler result or script printout reports, else "".

    Generated scripts catch their own exceptions and print ``{'status': 'ERROR', ...}``,
    so Blender still exits cleanly. Matching that text in ``str(result)`` is not enough:
    repr escapes the quotes whenever the error message itself has one (BUG-103).
    Walk the structure and parse each printed line instead.
    """
    if isinstance(value, dict):
        status = str(value.get("status", "")).upper()
        if status in ("ERROR", "FAILED", "FAILURE") or value.get("success") is False:
            return str(value.get("error") or value.get("message") or value)
        for v in value.values():
            found = _reported_error(v)
            if found:
                return found
    elif isinstance(value, list | tuple):
        for v in value:
            found = _reported_error(v)
            if found:
                return found
    elif isinstance(value, str):
        text = value.strip()
        if text.startswith("ERROR"):
            return text
        for line in value.splitlines():
            line = line.strip()
            if line.startswith(("ERROR:", "Error:")):
                # Plain-text failure report some scripts print instead of a dict
                return line
            if not (line.startswith("{") and line.endswith("}")):
                continue
            try:
                parsed = ast.literal_eval(line)
            except (ValueError, SyntaxError):
                try:
                    parsed = json.loads(line)
                except ValueError:
                    continue
            found = _reported_error(parsed)
            if found:
                return found
    return ""


def _tail(text: str, lines: int = 6) -> str:
    """Keep the informative end of a Blender error (traceback tail)."""
    keep = [ln for ln in text.replace("\\n", "\n").splitlines() if ln.strip()]
    return "\n     ".join(keep[-lines:])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--blender", required=True, help="Path to blender executable")
    ap.add_argument("--only", help="Run only this case group (animation, vse, compositor, ...)")
    args = ap.parse_args()
    os.environ["BLENDER_EXECUTABLE"] = args.blender
    os.environ["BLENDER_MCP_LIVE_SESSION"] = "0"  # cases need a factory scene, never a user's open window
    make_fixtures(args.blender)
    ver = subprocess.run([args.blender, "--version"], capture_output=True, text=True, check=False).stdout
    parts = ver.split("Blender ", 1)[1].split()[0].split(".") if "Blender " in ver else ["0", "0"]
    version = (int(parts[0]), int(parts[1]))
    major = version[0]
    cases = [c for c in CASES if not args.only or c.group == args.only]
    # Removed-feature cases only make sense where the feature is gone
    cases = [c for c in cases if not c.expect_error_on_5x or major >= 5]
    cases = [c for c in cases if c.min_version <= version < c.before_version]
    return asyncio.run(_run(cases))


if __name__ == "__main__":
    sys.exit(main())
