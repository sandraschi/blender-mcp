"""Procedural meadow: one Geometry Nodes tree does all of it.

Grid -> noise-displaced hills -> material, then trees and rocks scattered with
Distribute Points on Faces and Instance on Points (random rotation and scale).
Open the "Meadow" modifier in Blender to tweak density, seed and hill height.
"""

import math

import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def material(name, color, roughness=0.8):
    mat = bpy.data.materials.new(name)
    if not mat.use_nodes:
        mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def hidden(obj):
    obj.hide_render = True
    obj.hide_viewport = True
    return obj


# --- instance sources (hidden; the node tree references them) ------------------
bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.6, depth=1.6, location=(0, 0, 1.3))
crown = bpy.context.active_object
crown.data.materials.append(material("Pine Needles", (0.05, 0.22, 0.08, 1)))
bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.1, depth=0.6, location=(0, 0, 0.3))
trunk = bpy.context.active_object
trunk.data.materials.append(material("Bark", (0.2, 0.11, 0.05, 1)))
crown.select_set(True)
bpy.context.view_layer.objects.active = crown
bpy.ops.object.join()
tree = hidden(bpy.context.active_object)
tree.name = "Tree Source"
tree.location = (0, 0, -20)

bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.25, location=(0, 0, -25))
rock = hidden(bpy.context.active_object)
rock.name = "Rock Source"
rock.scale = (1.4, 1.0, 0.6)
rock.data.materials.append(material("Rock", (0.32, 0.31, 0.3, 1), 0.9))

# --- the node tree ---------------------------------------------------------------
tree_ng = bpy.data.node_groups.new("Meadow", "GeometryNodeTree")
iface = tree_ng.interface
iface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
iface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
for name, kind, default in (
    ("Tree Density", "NodeSocketFloat", 0.35),
    ("Rock Density", "NodeSocketFloat", 0.15),
    ("Hill Height", "NodeSocketFloat", 1.6),
    ("Seed", "NodeSocketInt", 7),
):
    sock = iface.new_socket(name, in_out="INPUT", socket_type=kind)
    sock.default_value = default

N, L = tree_ng.nodes, tree_ng.links
group_in = N.new("NodeGroupInput")
group_out = N.new("NodeGroupOutput")


def out(node, kind):
    """First enabled output of a socket type (Random Value has one per data type)."""
    return next(s for s in node.outputs if s.type == kind)


def inp(node, name, kind="VALUE"):
    return next(s for s in node.inputs if s.name == name and s.type == kind)


grid = N.new("GeometryNodeMeshGrid")
grid.inputs["Size X"].default_value = 24
grid.inputs["Size Y"].default_value = 24
grid.inputs["Vertices X"].default_value = 120
grid.inputs["Vertices Y"].default_value = 120

noise = N.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 0.12
noise.inputs["Detail"].default_value = 3.0
lift = N.new("ShaderNodeMath")
lift.operation = "MULTIPLY"
L.new(noise.outputs["Fac"], lift.inputs[0])
L.new(group_in.outputs["Hill Height"], lift.inputs[1])
offset = N.new("ShaderNodeCombineXYZ")
L.new(lift.outputs[0], offset.inputs["Z"])
hills = N.new("GeometryNodeSetPosition")
L.new(grid.outputs["Mesh"], hills.inputs["Geometry"])
L.new(offset.outputs["Vector"], hills.inputs["Offset"])
ground = N.new("GeometryNodeSetMaterial")
ground.inputs["Material"].default_value = material("Grass", (0.05, 0.16, 0.025, 1))
L.new(hills.outputs["Geometry"], ground.inputs["Geometry"])


def scatter(source, density_socket, seed_add, scale_min, scale_max):
    dist = N.new("GeometryNodeDistributePointsOnFaces")
    L.new(hills.outputs["Geometry"], dist.inputs["Mesh"])
    L.new(group_in.outputs[density_socket], dist.inputs["Density"])
    seed = N.new("ShaderNodeMath")
    seed.operation = "ADD"
    seed.inputs[1].default_value = seed_add
    L.new(group_in.outputs["Seed"], seed.inputs[0])
    L.new(seed.outputs[0], dist.inputs["Seed"])
    info = N.new("GeometryNodeObjectInfo")
    info.inputs["Object"].default_value = source
    info.transform_space = "ORIGINAL"
    inst = N.new("GeometryNodeInstanceOnPoints")
    L.new(dist.outputs["Points"], inst.inputs["Points"])
    L.new(info.outputs["Geometry"], inst.inputs["Instance"])
    spin = N.new("FunctionNodeRandomValue")
    spin.data_type = "FLOAT"
    inp(spin, "Min").default_value = 0.0
    inp(spin, "Max").default_value = math.tau
    rot = N.new("ShaderNodeCombineXYZ")
    L.new(out(spin, "VALUE"), rot.inputs["Z"])
    L.new(rot.outputs["Vector"], inst.inputs["Rotation"])
    size = N.new("FunctionNodeRandomValue")
    size.data_type = "FLOAT"
    inp(size, "Min").default_value = scale_min
    inp(size, "Max").default_value = scale_max
    L.new(out(size, "VALUE"), inst.inputs["Scale"])
    return inst


trees = scatter(tree, "Tree Density", 0, 0.6, 1.4)
rocks = scatter(rock, "Rock Density", 101, 0.5, 1.8)
join = N.new("GeometryNodeJoinGeometry")
for node in (ground, trees, rocks):
    L.new(node.outputs[0], join.inputs["Geometry"])
L.new(join.outputs["Geometry"], group_out.inputs["Geometry"])

for i, node in enumerate(N):  # tidy left-to-right layout for whoever opens the editor
    node.location = (i * 180 - 1600, (i % 4) * -160)

# --- the object carrying the modifier ---------------------------------------------
mesh = bpy.data.meshes.new("Meadow")
meadow = bpy.data.objects.new("Meadow", mesh)
scene.collection.objects.link(meadow)
mod = meadow.modifiers.new("Meadow", "NODES")
mod.node_group = tree_ng

# --- light, sky, camera ------------------------------------------------------------
sun_data = bpy.data.lights.new("Sun", "SUN")
sun_data.energy = 3.0
sun_data.angle = math.radians(3)
sun = bpy.data.objects.new("Sun", sun_data)
sun.rotation_euler = (math.radians(50), math.radians(10), math.radians(35))
scene.collection.objects.link(sun)

world = bpy.data.worlds.new("Sky")
world.use_nodes = True
sky = world.node_tree.nodes.new("ShaderNodeTexSky")
world.node_tree.links.new(sky.outputs["Color"], world.node_tree.nodes["Background"].inputs["Color"])
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.18
scene.world = world

cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 32
cam = bpy.data.objects.new("Camera", cam_data)
cam.location = (12.0, -12.0, 6.2)
cam.rotation_euler = (math.radians(68), 0, math.radians(45))
scene.collection.objects.link(cam)
scene.camera = cam
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
