"""Runs inside Blender after a project build (or on its own for a thumbnail).

Environment (set by blender_mcp.projects.runner):
    MCP_BLEND_PATH   where to save the scene (skipped when MCP_SKIP_SAVE=1)
    MCP_THUMB_PATH   where to write the thumbnail (640 px wide, scene aspect)
    MCP_THUMB_FRAME  optional frame to render

Saves first, then changes render settings for the thumbnail, so the saved
.blend keeps the resolution and engine the build chose. Prints one
``PROJECT_RESULT:<json>`` line.
"""

import json
import os
import time

import bpy
from mathutils import Vector


def _eevee_id():
    ids = {item.identifier for item in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
    for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        if engine in ids:
            return engine
    return "BLENDER_WORKBENCH"


def _has_strips(scene):
    ed = scene.sequence_editor
    if not ed:
        return False
    strips = getattr(ed, "strips_all", None)
    if strips is None:
        strips = getattr(ed, "sequences_all", [])
    return len(strips) > 0


def _ensure_camera(scene):
    if scene.camera:
        return
    objs = [o for o in scene.objects if o.type not in {"CAMERA", "LIGHT"}]
    corners = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box] or [Vector((0, 0, 0))]
    lo = Vector(min(c[i] for c in corners) for i in range(3))
    hi = Vector(max(c[i] for c in corners) for i in range(3))
    center = (lo + hi) / 2
    size = max((hi - lo).length, 1.0)
    cam_data = bpy.data.cameras.new("ThumbCam")
    cam = bpy.data.objects.new("ThumbCam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = center + Vector((1.0, -1.2, 0.8)).normalized() * size * 1.6
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam


def _ensure_light(scene):
    if any(o.type == "LIGHT" for o in scene.objects):
        return
    world = scene.world or bpy.data.worlds.new("World")
    scene.world = world
    if world.use_nodes and world.node_tree:
        bg = world.node_tree.nodes.get("Background")
        if bg:
            bg.inputs["Strength"].default_value = max(bg.inputs["Strength"].default_value, 1.0)


def main():
    started = time.time()
    scene = bpy.context.scene
    result = {"ok": True, "saved": False, "thumbnail": False}
    blend = os.environ.get("MCP_BLEND_PATH")
    if blend and os.environ.get("MCP_SKIP_SAVE") != "1":
        bpy.ops.wm.save_as_mainfile(filepath=blend, compress=True)
        result["saved"] = True

    thumb = os.environ.get("MCP_THUMB_PATH")
    if thumb:
        frame = os.environ.get("MCP_THUMB_FRAME")
        if frame:
            scene.frame_set(int(frame))
        render = scene.render
        if not _has_strips(scene):
            _ensure_camera(scene)
            _ensure_light(scene)
            if render.engine != "BLENDER_WORKBENCH":  # Cycles thumbnails would take minutes
                render.engine = _eevee_id()
            if render.engine.startswith("BLENDER_EEVEE"):
                try:
                    scene.eevee.taa_render_samples = 32
                except AttributeError:
                    pass
        # Scale by percentage, never by changing resolution_x/y: sequencer strips
        # (text sizes, scene strips) are laid out in the scene's pixels and would
        # otherwise be cropped or blown up.
        render.resolution_percentage = max(1, min(100, round(64000 / max(render.resolution_x, 1))))
        render.pixel_aspect_x = render.pixel_aspect_y = 1.0
        if hasattr(render.image_settings, "media_type"):  # 5.x: pick the media type first
            render.image_settings.media_type = "IMAGE"
        render.image_settings.file_format = "PNG"
        render.filepath = thumb
        bpy.ops.render.render(write_still=True)
        result["thumbnail"] = os.path.isfile(thumb)
        result["engine"] = render.engine

    result["blender_version"] = bpy.app.version_string
    result["seconds"] = round(time.time() - started, 1)
    print("PROJECT_RESULT:" + json.dumps(result))


main()
