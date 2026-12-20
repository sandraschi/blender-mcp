"""Domino spiral: 90 rigid-body dominoes on an Archimedean spiral; the outermost one starts
tipped over. The simulation is baked into the file (frames 1-320), so
scrubbing the timeline in Blender shows the chain reaction immediately.
"""

import math

import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.frame_start, scene.frame_end = 1, 320


def material(name, color, roughness=0.4):
    mat = bpy.data.materials.new(name)
    if not mat.use_nodes:
        mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


bpy.ops.rigidbody.world_add()
world_rb = scene.rigidbody_world
world_rb.point_cache.frame_start, world_rb.point_cache.frame_end = 1, 320
if hasattr(world_rb, "substeps_per_frame"):
    world_rb.substeps_per_frame = 20
world_rb.solver_iterations = 30

bpy.ops.mesh.primitive_plane_add(size=40)
floor = bpy.context.active_object
floor.name = "Floor"
floor.data.materials.append(material("Floor", (0.55, 0.5, 0.45, 1), 0.6))
bpy.ops.rigidbody.object_add(type="PASSIVE")
floor.rigid_body.friction = 0.6

# --- dominoes along r = a + b*theta, spaced evenly by arc length ---------------
W, D, H = 0.24, 0.05, 0.48
spacing = 0.22
a, b = 1.0, 0.22
theta, placed = 0.0, []
palette = [
    material(f"Domino {i}", c, 0.3)
    for i, c in enumerate([(0.9, 0.15, 0.1, 1), (0.95, 0.6, 0.05, 1), (0.1, 0.5, 0.9, 1), (0.95, 0.95, 0.92, 1)])
]
bpy.ops.mesh.primitive_cube_add(size=1)
proto = bpy.context.active_object
proto.scale = (W, D, H)
bpy.ops.object.transform_apply(scale=True)
proto_mesh = proto.data
bpy.data.objects.remove(proto)

while len(placed) < 90:
    r = a + b * theta
    x, y = r * math.cos(theta), r * math.sin(theta)
    tangent = math.atan2(b * math.sin(theta) + r * math.cos(theta), b * math.cos(theta) - r * math.sin(theta))
    dom = bpy.data.objects.new(f"Domino.{len(placed):03d}", proto_mesh.copy())
    dom.data.materials.append(palette[(len(placed) // 6) % len(palette)])
    dom.location = (x, y, H / 2)
    dom.rotation_euler = (0, 0, tangent + math.pi / 2)  # face along the path
    scene.collection.objects.link(dom)
    placed.append(dom)
    theta += spacing / math.hypot(r, b)

for dom in placed:
    bpy.ops.object.select_all(action="DESELECT")
    dom.select_set(True)
    bpy.context.view_layer.objects.active = dom
    bpy.ops.rigidbody.object_add(type="ACTIVE")
    dom.rigid_body.mass = 0.1
    dom.rigid_body.friction = 0.3
    dom.rigid_body.collision_margin = 0.002

# --- start the chain: the outermost domino begins tipped inward -------------------
# Each domino's thin local Y axis points back along the spiral (towards the
# centre), so a negative X tilt leans its top onto the next domino in.
first = placed[-1]
first.rotation_euler.x = math.radians(-22)
first.location.z = H / 2 * math.cos(math.radians(22)) + D / 2 * math.sin(math.radians(22)) + 0.002
first.data.materials.clear()
first.data.materials.append(material("Starter", (0.05, 0.05, 0.06, 1), 0.2))

# --- bake so the file opens with the motion ready ---------------------------------
with bpy.context.temp_override(scene=scene, point_cache=world_rb.point_cache):
    bpy.ops.ptcache.bake(bake=True)

# --- light and camera -----------------------------------------------------------------
sun = bpy.data.lights.new("Sun", "SUN")
sun.energy, sun.angle = 3.5, math.radians(4)
sun_obj = bpy.data.objects.new("Sun", sun)
sun_obj.rotation_euler = (math.radians(40), 0, math.radians(-30))
scene.collection.objects.link(sun_obj)
world = bpy.data.worlds.new("Soft")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.35, 0.4, 0.5, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.6
scene.world = world

cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 35
cam = bpy.data.objects.new("Camera", cam_data)
cam.location = (0.0, -11.0, 8.5)
cam.rotation_euler = (math.radians(52), 0, 0)
scene.collection.objects.link(cam)
scene.camera = cam
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
scene.frame_set(1)
