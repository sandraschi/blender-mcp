"""Blender side of render_material_previews.py (runs inside `blender -b -P`)."""

import json
import math
import os
import sys
import traceback

import bpy

spec = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))

# Scene: empty, Cycles, small square frames
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = spec["samples"]
scene.cycles.use_denoising = True
scene.render.resolution_x = scene.render.resolution_y = spec["size"]
scene.render.film_transparent = True  # the card behind it shows through; the floor only catches shadow
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.view_settings.view_transform = (
    "AgX"
    if "AgX" in [v.identifier for v in scene.view_settings.bl_rna.properties["view_transform"].enum_items]
    else "Filmic"
)

# World: a studio HDRI that ships with Blender, so metals and glass have something to reflect
world = bpy.data.worlds.new("Preview") if not scene.world else scene.world
scene.world = world
world.use_nodes = True
wn = world.node_tree.nodes
wl = world.node_tree.links
for n in list(wn):
    wn.remove(n)
bg = wn.new("ShaderNodeBackground")
out = wn.new("ShaderNodeOutputWorld")
hdr_dir = bpy.utils.system_resource("DATAFILES", path="studiolights/world")
hdr = next(
    (
        os.path.join(hdr_dir, f)
        for f in ("interior.exr", "city.exr", "forest.exr")
        if os.path.isfile(os.path.join(hdr_dir, f))
    ),
    None,
)
if hdr:
    env = wn.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(hdr)
    wl.new(env.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0
else:
    bg.inputs["Color"].default_value = (0.6, 0.6, 0.62, 1)
wl.new(bg.outputs["Background"], out.inputs["Surface"])

# Backdrop the camera sees (soft grey), sphere, key light, camera
bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, -1))
floor = bpy.context.object
fm = bpy.data.materials.new("Floor")
fm.use_nodes = True
fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.18, 0.18, 0.2, 1)
fm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
floor.data.materials.append(fm)
floor.is_shadow_catcher = True

bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=1, location=(0, 0, 0))
sphere = bpy.context.object
bpy.ops.object.shade_smooth()

bpy.ops.object.light_add(type="AREA", location=(2.5, -2.5, 3.5))
key = bpy.context.object
key.data.energy = 400
key.data.size = 3
key.rotation_euler = (math.radians(45), 0, math.radians(45))

bpy.ops.object.camera_add(location=(0, -4.2, 1.1), rotation=(math.radians(78), 0, 0))
scene.camera = bpy.context.object
scene.camera.data.lens = 60

ok = 0
for job in spec["jobs"]:
    try:
        before = set(bpy.data.materials.keys())
        # The scripts are the ones our own material handlers generate (captured, not user input)
        exec(compile(job["script"], job["id"], "exec"), {"__name__": "__preview__"})  # noqa: S102
        mat = bpy.data.materials.get(job["name"])
        if mat is None:
            new = [k for k in bpy.data.materials.keys() if k not in before]
            mat = bpy.data.materials[new[-1]] if new else None
        if mat is None:
            raise RuntimeError("script created no material")
        sphere.data.materials.clear()
        sphere.data.materials.append(mat)
        scene.render.filepath = os.path.join(spec["out"], job["id"] + ".png")
        bpy.ops.render.render(write_still=True)
        print("PREVIEW_OK", job["id"], flush=True)
        ok += 1
    except Exception:
        print("PREVIEW_FAIL", job["id"], traceback.format_exc().replace("\n", " | "), flush=True)


# One sprite sheet (WebP) instead of a file per material
if spec["atlas"] and ok == len(spec["jobs"]):
    import numpy as np

    size, cols = spec["size"], spec["cols"]
    rows = -(-ok // cols)
    sheet = np.zeros((rows * size, cols * size, 4), dtype=np.float32)
    for i, job in enumerate(spec["jobs"]):
        tile = bpy.data.images.load(os.path.join(spec["out"], job["id"] + ".png"))
        px = np.empty(size * size * 4, dtype=np.float32)
        tile.pixels.foreach_get(px)
        y0 = (rows - 1 - i // cols) * size  # Blender rows run bottom-up
        x0 = (i % cols) * size
        sheet[y0 : y0 + size, x0 : x0 + size] = px.reshape(size, size, 4)
        bpy.data.images.remove(tile)
    atlas = bpy.data.images.new("material-previews", cols * size, rows * size, alpha=True)
    atlas.pixels.foreach_set(sheet.ravel())
    atlas.filepath_raw = spec["atlas"]
    atlas.file_format = "WEBP"
    atlas.save(quality=88)
    print("PREVIEW_ATLAS", spec["atlas"], flush=True)

print("PREVIEW_DONE", ok, len(spec["jobs"]), flush=True)
