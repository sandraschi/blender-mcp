"""Game-ready prop: a low-poly treasure chest, exported for engines.

Modelled from boxes and a half-cylinder lid (about 1,000 triangles), with
wood, iron-band and gold materials, a 0-30 frame lid-opening animation, and
exports written next to the project in exports/: GLB (with the animation)
and OBJ+MTL. The GLB drops straight into three.js, Godot or Unity.
"""

import math
import os

import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.frame_start, scene.frame_end = 1, 30


def material(name, color, roughness, metallic=0.0):
    mat = bpy.data.materials.new(name)
    if not mat.use_nodes:
        mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    return mat


WOOD = material("Wood", (0.35, 0.18, 0.08, 1), 0.7)
IRON = material("Iron", (0.12, 0.12, 0.13, 1), 0.45, 1.0)
GOLD = material("Gold", (1.0, 0.72, 0.25, 1), 0.25, 1.0)
W, D, H = 1.2, 0.75, 0.6  # body


def box(name, size, loc, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size
    bpy.ops.object.transform_apply(scale=True)
    obj.data.materials.append(mat)
    return obj


# body + iron bands + lock plate
parts = [box("Body", (W, D, H), (0, 0, H / 2), WOOD)]
for x in (-W / 2 + 0.12, W / 2 - 0.12):
    parts.append(box("Band", (0.07, D + 0.02, H + 0.01), (x, 0, H / 2), IRON))
parts.append(box("Lock", (0.16, 0.03, 0.2), (0, -D / 2 - 0.012, H - 0.12), GOLD))
for x in (-W / 2, W / 2):
    for y in (-D / 2, D / 2):
        parts.append(box("Corner", (0.08, 0.08, H + 0.02), (x, y, H / 2), IRON))
bpy.ops.object.select_all(action="DESELECT")
for p in parts:
    p.select_set(True)
bpy.context.view_layer.objects.active = parts[0]
bpy.ops.object.join()
body = bpy.context.active_object
body.name = "Chest_Body"

# lid: half cylinder along X, hinged at the back edge
bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=D / 2, depth=W, rotation=(0, math.radians(90), 0))
lid = bpy.context.active_object
bpy.ops.object.transform_apply(rotation=True)  # the axis must lie along X in the mesh itself
for v in lid.data.vertices:  # flatten the lower half to make a half-cylinder
    if v.co.z < 0:
        v.co.z = 0.0
lid.data.materials.append(WOOD)
lid_bands = []
for x in (-W / 2 + 0.12, W / 2 - 0.12):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=16, radius=D / 2 + 0.012, depth=0.07, location=(x, 0, 0), rotation=(0, math.radians(90), 0)
    )
    band = bpy.context.active_object
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    for v in band.data.vertices:
        if v.co.z < 0:
            v.co.z = 0.0
    band.data.materials.append(IRON)
    lid_bands.append(band)
bpy.ops.object.select_all(action="DESELECT")
for o in [lid, *lid_bands]:
    o.select_set(True)
bpy.context.view_layer.objects.active = lid
bpy.ops.object.join()
lid = bpy.context.active_object
lid.name = "Chest_Lid"
# move the lid's origin to the hinge (back top edge) so it rotates open
for v in lid.data.vertices:
    v.co.y -= D / 2
lid.location = (0, D / 2, H)
lid.parent = body
bpy.ops.object.select_all(action="DESELECT")
for o in (body, lid):
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.shade_flat()

# gold coins piled inside, visible when the lid opens
bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.05, depth=0.012)
coin_proto = bpy.context.active_object
coin_proto.data.materials.append(GOLD)
coin_mesh = coin_proto.data
bpy.data.objects.remove(coin_proto)
for i in range(40):
    a = i * 2.399963
    r = 0.04 * math.sqrt(i) * 1.7
    coin = bpy.data.objects.new(f"Coin.{i:02d}", coin_mesh)
    coin.location = (r * math.cos(a) * 1.4, r * math.sin(a) * 0.8, H - 0.02 + 0.006 * (i % 4))
    coin.rotation_euler = (math.radians((i * 37) % 25), math.radians((i * 53) % 25), 0)
    coin.parent = body
    scene.collection.objects.link(coin)

# lid animation: closed -> open over 30 frames (exported with the GLB)
lid.rotation_euler.x = 0.0
lid.keyframe_insert("rotation_euler", index=0, frame=1)
lid.rotation_euler.x = math.radians(-105)
lid.keyframe_insert("rotation_euler", index=0, frame=30)

# --- exports ---------------------------------------------------------------------
out_dir = os.path.join(os.environ.get("MCP_PROJECT_DIR", bpy.path.abspath("//") or "."), "exports")
os.makedirs(out_dir, exist_ok=True)
bpy.ops.object.select_all(action="DESELECT")
for obj in scene.objects:
    obj.select_set(obj.type == "MESH")
scene.frame_set(1)
bpy.ops.export_scene.gltf(
    filepath=os.path.join(out_dir, "treasure_chest.glb"),
    export_format="GLB",
    use_selection=True,
    export_animations=True,
)
bpy.ops.wm.obj_export(filepath=os.path.join(out_dir, "treasure_chest.obj"), export_selected_objects=True)
tris = sum(len(p.vertices) - 2 for o in scene.objects if o.type == "MESH" for p in o.data.polygons)
print(f"[export demo] wrote GLB and OBJ to {out_dir}; {tris} triangles")

# --- presentation: turntable-style studio shot, lid half open ----------------------
bpy.ops.mesh.primitive_plane_add(size=20)
bpy.context.active_object.data.materials.append(material("Ground", (0.2, 0.22, 0.25, 1), 0.8))
key = bpy.data.lights.new("Key", "AREA")
key.energy, key.size = 600, 3
key_obj = bpy.data.objects.new("Key", key)
key_obj.location = (-2.5, -3, 3.5)
key_obj.rotation_euler = (math.radians(45), 0, math.radians(-40))
scene.collection.objects.link(key_obj)
rim = bpy.data.lights.new("Rim", "AREA")
rim.energy, rim.size, rim.color = 400, 2, (0.6, 0.75, 1.0)
rim_obj = bpy.data.objects.new("Rim", rim)
rim_obj.location = (2.5, 3, 2.5)
rim_obj.rotation_euler = (math.radians(-50), 0, math.radians(140))
scene.collection.objects.link(rim_obj)
world = bpy.data.worlds.new("Studio")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.08, 0.09, 0.11, 1)
scene.world = world
cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 50
cam = bpy.data.objects.new("Camera", cam_data)
cam.location = (3.4, -4.6, 2.75)
cam.rotation_euler = (math.radians(68), 0, math.radians(36))
scene.collection.objects.link(cam)
scene.camera = cam
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
scene.frame_set(18)
