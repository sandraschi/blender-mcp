"""Call each blender-mcp tool once through a real MCP client (BUG-105 guard).

FastMCP advertises an outputSchema built from each tool's return annotation; a
tool that returns something else is rejected by validating clients
("Invalid structured content"). Calls run in a fresh headless Blender.

Usage:
    $env:BLENDER_EXECUTABLE = "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe"
    uv run python scripts/tool_result_probe.py [tool_name ...]
"""

import asyncio
import os
import sys

os.environ.setdefault("BLENDER_MCP_LIVE_SESSION", "0")  # probe headless; never touch an open window

from fastmcp import Client

from blender_mcp.server import app

CALLS = [
    ("blender_animation", {"operation": "set_keyframe", "object_name": "Cube", "frame": 1}),
    ("blender_camera", {"operation": "create_camera", "camera_name": "ProbeCam"}),
    ("blender_grease_pencil", {"operation": "list_layers", "gp_object": "NoGP"}),
    ("blender_import", {"operation": "import_fbx", "filepath": "C:/nonexistent/probe.fbx"}),
    ("blender_lighting", {"operation": "create_point", "light_name": "ProbePoint"}),
    ("blender_materials", {"operation": "create_metal", "name": "ProbeMetal"}),
    ("blender_mesh", {"operation": "create_cube", "name": "ProbeCube", "prefer_session": False}),
    ("blender_particles", {"operation": "create_particle_system", "object_name": "Cube"}),
    ("blender_physics", {"operation": "enable_rigid_body", "object_name": "Cube"}),
    ("blender_render", {"operation": "set_engine", "render_engine": "CYCLES"}),
    ("blender_rigging", {"operation": "create_armature", "armature_name": "ProbeArm"}),
    ("blender_scene", {"operation": "list_scenes"}),
    ("blender_selection", {"operation": "select_all"}),
    ("blender_textures", {"operation": "create_noise", "name": "ProbeNoise"}),
    ("blender_transform", {"operation": "set_location", "object_names": ["Cube"], "x": 1.0}),
    ("blender_uv", {"operation": "get_uv_info", "object_name": "Cube"}),
    ("blender_vse", {"operation": "list_strips"}),
    ("create_scene", {"scene_name": "ProbeScene"}),
    ("list_scenes", {}),
    ("clear_scene", {}),
    ("scene_get_hierarchy", {}),
    ("set_active_scene", {"scene_name": "Scene"}),
    ("create_collection", {"collection_name": "ProbeCol"}),
    ("add_to_collection", {"collection_name": "ProbeCol", "object_name": "Cube"}),
]


async def main() -> int:
    only = set(sys.argv[1:])
    bad = 0
    async with Client(app, timeout=180) as c:
        for name, args in CALLS:
            if only and name not in only:
                continue
            try:
                r = await c.call_tool(name, args, raise_on_error=False)
                kind = type(r.data).__name__
                text = str(r.data if r.data is not None else r.content)[:110].replace("\n", " ")
                status = "TOOL_ERROR" if r.is_error else "OK"
                print(f"{status:11} {name:22} {kind:5} {text}")
            except Exception as exc:
                msg = str(exc).splitlines()[0][:110]
                status = "REJECTED" if "Invalid structured content" in msg else "EXCEPTION"
                bad += status == "REJECTED"
                print(f"{status:11} {name:22} {msg}")
    print(f"rejected: {bad}")
    return 1 if bad else 0


sys.exit(asyncio.run(main()))
