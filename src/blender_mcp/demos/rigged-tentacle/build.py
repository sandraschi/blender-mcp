"""Rigged tentacle: a 6-bone armature skinned to a tapered mesh (weights blended
between neighbouring bones), animated with a travelling wave (2 s loop), plus a squash-and-stretch
bouncing ball keyed beside it. Press play in Blender to watch it.
"""

import math

import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.frame_start, scene.frame_end = 1, 48
scene.render.fps = 24

BONES, LENGTH = 6, 3.6


def material(name, color, roughness=0.5):
    mat = bpy.data.materials.new(name)
    if not mat.use_nodes:
        mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


# --- tapered tentacle mesh, standing on Z ---------------------------------------
RINGS, SIDES = 48, 24
verts, faces = [], []
for r in range(RINGS + 1):
    z = LENGTH * r / RINGS
    radius = 0.32 * (1.0 - 0.8 * r / RINGS)
    verts += [
        (radius * math.cos(s / SIDES * math.tau), radius * math.sin(s / SIDES * math.tau), z) for s in range(SIDES)
    ]
for r in range(RINGS):
    for s in range(SIDES):
        a, b = r * SIDES + s, r * SIDES + (s + 1) % SIDES
        faces.append((a, b, b + SIDES, a + SIDES))
verts.append((0, 0, LENGTH + 0.04))  # tip cap
tip = len(verts) - 1
faces += [(RINGS * SIDES + s, RINGS * SIDES + (s + 1) % SIDES, tip) for s in range(SIDES)]
mesh = bpy.data.meshes.new("Tentacle")
mesh.from_pydata(verts, [], faces)
for poly in mesh.polygons:
    poly.use_smooth = True
body = bpy.data.objects.new("Tentacle", mesh)
scene.collection.objects.link(body)
mesh.materials.append(material("Skin", (0.75, 0.18, 0.35, 1), 0.35))

# --- armature: a straight chain of bones up the mesh ------------------------------
bpy.ops.object.armature_add(enter_editmode=True, location=(0, 0, 0))
rig = bpy.context.active_object
rig.name = "Tentacle Rig"
arm = rig.data
arm.edit_bones.remove(arm.edit_bones[0])
seg = LENGTH / BONES
prev = None
for i in range(BONES):
    bone = arm.edit_bones.new(f"Seg.{i:02d}")
    bone.head, bone.tail = (0, 0, i * seg), (0, 0, (i + 1) * seg)
    if prev:
        bone.parent, bone.use_connect = prev, True
    prev = bone
bpy.ops.object.mode_set(mode="OBJECT")

# --- skin: each vertex weighted to the two nearest bones by height ------------------
groups = [body.vertex_groups.new(name=f"Seg.{i:02d}") for i in range(BONES)]
for v in mesh.vertices:
    t = min(v.co.z / seg - 0.5, BONES - 1.0)  # 0 at the middle of the first bone
    lo = max(0, min(BONES - 1, math.floor(t)))
    hi = min(BONES - 1, lo + 1)
    w_hi = max(0.0, min(1.0, t - lo))
    groups[lo].add([v.index], 1.0 - w_hi, "REPLACE")
    if hi != lo and w_hi > 0:
        groups[hi].add([v.index], w_hi, "REPLACE")
body.parent = rig
skin = body.modifiers.new("Armature", "ARMATURE")
skin.object = rig
body.modifiers.new("Smooth", "SUBSURF").levels = 1

# --- travelling wave: each bone lags the one below ----------------------------------
for pb in rig.pose.bones:
    pb.rotation_mode = "XYZ"
for frame in range(1, 49, 4):
    phase = (frame - 1) / 48 * math.tau
    for i, pb in enumerate(rig.pose.bones):
        amp = math.radians(9 + 3 * i)
        pb.rotation_euler = (0.35 * amp * math.cos(phase - i * 0.7), 0, amp * math.sin(phase - i * 0.7))
        pb.keyframe_insert("rotation_euler", frame=frame)

# --- bouncing ball with squash and stretch -----------------------------------------
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.45, location=(2.6, 0.6, 0.45))
ball = bpy.context.active_object
ball.name = "Ball"
bpy.ops.object.shade_smooth()
ball.data.materials.append(material("Ball", (1.0, 0.75, 0.1, 1), 0.25))
keys = [  # frame, height, scale xy, scale z
    (1, 0.45, 1.25, 0.7),
    (4, 1.2, 0.9, 1.2),
    (12, 2.6, 1.0, 1.0),
    (20, 1.2, 0.9, 1.2),
    (24, 0.45, 1.25, 0.7),
    (28, 1.0, 0.92, 1.15),
    (36, 1.9, 1.0, 1.0),
    (44, 1.0, 0.92, 1.15),
    (48, 0.45, 1.25, 0.7),
]
for frame, z, sxy, sz in keys:
    ball.location.z = z - 0.45 * (1 - sz)
    ball.scale = (sxy, sxy, sz)
    ball.keyframe_insert("location", frame=frame)
    ball.keyframe_insert("scale", frame=frame)

# --- stage ----------------------------------------------------------------------------
bpy.ops.mesh.primitive_plane_add(size=30)
bpy.context.active_object.data.materials.append(material("Floor", (0.12, 0.13, 0.16, 1), 0.7))

key = bpy.data.lights.new("Key", "AREA")
key.energy, key.size = 1200, 4
key_obj = bpy.data.objects.new("Key", key)
key_obj.location = (-4, -5, 7)
key_obj.rotation_euler = (math.radians(40), 0, math.radians(-40))
scene.collection.objects.link(key_obj)
rim = bpy.data.lights.new("Rim", "SPOT")
rim.energy, rim.color = 1500, (0.5, 0.7, 1.0)
rim_obj = bpy.data.objects.new("Rim", rim)
rim_obj.location = (3, 6, 6)
rim_obj.rotation_euler = (math.radians(-45), 0, math.radians(200))
scene.collection.objects.link(rim_obj)

world = bpy.data.worlds.new("Dusk")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.02, 0.025, 0.04, 1)
scene.world = world

cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 40
cam = bpy.data.objects.new("Camera", cam_data)
cam.location = (2.2, -9.5, 3.2)
cam.rotation_euler = (math.radians(82), 0, math.radians(8))
scene.collection.objects.link(cam)
scene.camera = cam
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
scene.frame_set(14)
