"""Hands-on tour: real MCP tool calls, one step at a time, in the open Blender window.

Every step goes through the server's own MCP tools (an in-process FastMCP client),
so what you watch in Blender is exactly what an agent's call does. The stepping
itself (start, step, run, pause, back) lives in ``stepper.Stepper``.
"""

from __future__ import annotations

from typing import Any

from blender_mcp.projects.stepper import Stepper

STEPS: list[dict[str, Any]] = [
    {
        "title": "Floor",
        "say": "A plane, scaled to a 12 m floor.",
        "tool": "blender_mesh",
        "args": {"operation": "create_plane", "name": "Tour Floor", "scale": [6, 6, 1]},
    },
    {
        "title": "Pedestal",
        "say": "A short cylinder to stand the hero object on.",
        "tool": "blender_mesh",
        "args": {
            "operation": "create_cylinder",
            "name": "Tour Pedestal",
            "location": [0, 0, 0.25],
            "scale": [1.2, 1.2, 0.25],
        },
    },
    {
        "title": "Hero object",
        "say": "Suzanne, on top of the pedestal.",
        "tool": "blender_mesh",
        "args": {"operation": "create_monkey", "name": "Tour Suzanne", "location": [0, 0, 1.4]},
    },
    {
        "title": "Smooth it",
        "say": "A Subdivision Surface modifier, level 2 - watch the faceting disappear.",
        "tool": "blender_modifiers",
        "args": {"operation": "add_subsurf", "object_name": "Tour Suzanne", "levels": 2},
    },
    {
        "title": "Gold material",
        "say": "A physically based gold metal from the material presets.",
        "tool": "blender_materials",
        "args": {"operation": "create_metal", "name": "Tour Gold", "metal_type": "gold", "roughness": 0.25},
    },
    {
        "title": "Assign it",
        "say": "Gold onto Suzanne (switch the viewport to Material Preview to see it).",
        "tool": "blender_materials",
        "args": {"operation": "assign_to_object", "object_name": "Tour Suzanne", "material_name": "Tour Gold"},
    },
    {
        "title": "Key light",
        "say": "A large area light from the front left.",
        "tool": "blender_lighting",
        "args": {
            "operation": "create_area",
            "light_name": "Tour Key",
            "location": [3, -3, 4],
            "energy": 600,
            "size": 3,
        },
    },
    {
        "title": "Sun",
        "say": "A soft sun for fill and shadows.",
        "tool": "blender_lighting",
        "args": {"operation": "create_sun", "light_name": "Tour Sun", "location": [-4, 2, 6], "energy": 2},
    },
    {
        "title": "Camera",
        "say": "A camera aimed at Suzanne (made the scene camera).",
        "tool": "blender_camera",
        "args": {
            "operation": "create_camera",
            "camera_name": "Tour Cam",
            "location": [0, -7, 2.6],
            "target_location": [0, 0, 1.2],
        },
    },
    {
        "title": "Spin",
        "say": "A 360 degree turn over frames 1-120: press Space in Blender to play it.",
        "tool": "blender_animation",
        "args": {
            "operation": "animate_rotation",
            "object_name": "Tour Suzanne",
            "start_frame": 1,
            "end_frame": 120,
            "start_rotation": [0, 0, 0],
            "end_rotation": [0, 0, 360],
        },
    },
    {
        "title": "Frame range",
        "say": "Timeline set to 1-120, so playback loops exactly one turn.",
        "tool": "blender_animation",
        "args": {"operation": "set_frame_range", "start_frame": 1, "end_frame": 120},
    },
    {
        "title": "Check the scene",
        "say": "Read back what the tour built, as an agent would before going on.",
        "tool": "scene_get_hierarchy",
        "args": {},
    },
]


TOUR = Stepper("the tour", STEPS)
_state = TOUR.state  # same dict: tests and callers reset progress through it

snapshot = TOUR.snapshot
prepare = TOUR.prepare
step = TOUR.step
run_all = TOUR.run_all
pause_run = TOUR.pause_run
back = TOUR.back
