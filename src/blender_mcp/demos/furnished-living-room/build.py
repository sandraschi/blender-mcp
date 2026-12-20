"""Furnished living room, made with the same builders as the blender_furniture tool.

Room shell (door, two windows), sofa, armchair, coffee table, bookshelf,
console table and a reading lamp, lit by daylight through the windows plus a
warm ceiling light. Each piece is one mesh with real-world dimensions.
"""

import math
import os
import sys

import bpy

side = os.environ.get("MCP_BLENDER_SIDE")
if side and side not in sys.path:  # set by the depot; points at blender_mcp/blender_side
    sys.path.insert(0, side)
import furniture_build as fb

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

L, W, H = 6.0, 4.5, 2.7
fb.build_room("Living Room", "living", "scandinavian", L, W, H, 0.15, True, 3, True, (0, 0, 0))


def piece(kind, name, sub, style, mat, loc, rot_deg=0.0, dims=()):
    fb.build_furniture(kind, name, sub, style, mat, list(dims), loc)
    obj = bpy.data.objects[name]
    obj.rotation_euler.z = math.radians(rot_deg)
    return obj


piece("sofa", "Sofa", "three_seater", "scandinavian", "oak", (0.0, 1.6, 0.0), 180)
piece("chair", "Armchair", "armchair", "mid_century", "walnut", (-2.0, 0.2, 0.0), 120)
piece("table", "Coffee Table", "coffee", "scandinavian", "oak", (0.0, 0.4, 0.0))
piece("shelf", "Bookshelf", "bookshelf", "modern", "walnut", (2.55, 1.6, 0.0), 270)
piece("table", "Console", "console", "industrial", "walnut", (2.7, -1.0, 0.0), 270)
piece("stool", "Side Stool", "step", "rustic", "pine", (-2.4, 1.5, 0.0))

# rug
bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0.6, 0.004))
rug = bpy.context.active_object
rug.name = "Rug"
rug.scale = (3.0, 2.0, 1)
rug_mat = bpy.data.materials.new("Rug")
if not rug_mat.use_nodes:
    rug_mat.use_nodes = True
rug_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.55, 0.32, 0.2, 1)
rug_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 1.0
rug.data.materials.append(rug_mat)

# floor lamp next to the armchair: pole + emissive shade
bpy.ops.mesh.primitive_cylinder_add(radius=0.015, depth=1.5, location=(-2.6, -0.4, 0.75))
pole = bpy.context.active_object
pole.name = "Lamp Pole"
bpy.ops.mesh.primitive_cone_add(radius1=0.22, radius2=0.12, depth=0.25, location=(-2.6, -0.4, 1.55))
shade = bpy.context.active_object
shade.name = "Lamp Shade"
glow = bpy.data.materials.new("Lamp Glow")
if not glow.use_nodes:
    glow.use_nodes = True
bsdf = glow.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = (1.0, 0.85, 0.6, 1)
bsdf.inputs["Emission Color"].default_value = (1.0, 0.75, 0.45, 1)
bsdf.inputs["Emission Strength"].default_value = 4.0
shade.data.materials.append(glow)

# lighting: sun through the north windows, warm lamp, soft ceiling fill
sun = bpy.data.lights.new("Daylight", "SUN")
sun.energy, sun.angle = 4.0, math.radians(2)
sun_obj = bpy.data.objects.new("Daylight", sun)
sun_obj.rotation_euler = (math.radians(55), 0, math.radians(170))
scene.collection.objects.link(sun_obj)
lamp = bpy.data.lights.new("Lamp", "POINT")
lamp.energy, lamp.color, lamp.shadow_soft_size = 120, (1.0, 0.75, 0.45), 0.15
lamp_obj = bpy.data.objects.new("Lamp", lamp)
lamp_obj.location = (-2.6, -0.4, 1.45)
scene.collection.objects.link(lamp_obj)
fill = bpy.data.lights.new("Ceiling Fill", "AREA")
fill.energy, fill.size = 220, 3.0
fill_obj = bpy.data.objects.new("Ceiling Fill", fill)
fill_obj.location = (0, 0, H - 0.05)
scene.collection.objects.link(fill_obj)

world = bpy.data.worlds.new("Sky")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.55, 0.7, 0.95, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
scene.world = world

# camera in the south-west corner, looking in; the ceiling is hidden from it
ceiling = bpy.data.objects.get("Living Room_Ceiling")
if ceiling:
    ceiling.visible_camera = False
cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 18
cam = bpy.data.objects.new("Camera", cam_data)
cam.location = (-2.75, -2.05, 1.75)
cam.rotation_euler = (math.radians(76), 0, math.radians(-50))
scene.collection.objects.link(cam)
scene.camera = cam
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
if hasattr(scene.eevee, "use_raytracing"):
    scene.eevee.use_raytracing = True
