"""Material showcase: eight Principled BSDF looks on studio spheres.

Gold, brushed steel, glass, car paint (coat), rubber, jade (subsurface),
glowing emission and a procedural marble, lit by three area lights.
"""

import math

import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def principled(name, **inputs):
    mat = bpy.data.materials.new(name)
    if not mat.use_nodes:
        mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    for key, value in inputs.items():
        bsdf.inputs[key].default_value = value
    return mat


def marble():
    mat = principled("Marble", Roughness=0.15)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    wave = nodes.new("ShaderNodeTexWave")
    wave.inputs["Scale"].default_value = 3.0
    wave.inputs["Distortion"].default_value = 12.0
    wave.inputs["Detail"].default_value = 6.0
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.95, 0.94, 0.92, 1)
    ramp.color_ramp.elements[1].position = 0.9
    ramp.color_ramp.elements[1].color = (0.18, 0.2, 0.24, 1)
    links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], nodes["Principled BSDF"].inputs["Base Color"])
    return mat


materials = [
    ("Gold", principled("Gold", **{"Base Color": (1.0, 0.71, 0.29, 1), "Metallic": 1.0, "Roughness": 0.18})),
    (
        "Brushed Steel",
        principled(
            "Brushed Steel",
            **{"Base Color": (0.6, 0.6, 0.62, 1), "Metallic": 1.0, "Roughness": 0.35, "Anisotropic": 0.8},
        ),
    ),
    ("Glass", principled("Glass", **{"Transmission Weight": 1.0, "Roughness": 0.0, "IOR": 1.45})),
    (
        "Car Paint",
        principled(
            "Car Paint",
            **{
                "Base Color": (0.55, 0.02, 0.04, 1),
                "Metallic": 0.6,
                "Roughness": 0.4,
                "Coat Weight": 1.0,
                "Coat Roughness": 0.03,
            },
        ),
    ),
    ("Rubber", principled("Rubber", **{"Base Color": (0.02, 0.02, 0.02, 1), "Roughness": 0.85})),
    (
        "Jade",
        principled(
            "Jade",
            **{
                "Base Color": (0.2, 0.55, 0.35, 1),
                "Subsurface Weight": 0.6,
                "Subsurface Radius": (0.3, 0.8, 0.4),
                "Roughness": 0.25,
            },
        ),
    ),
    (
        "Emission",
        principled(
            "Emission",
            **{"Base Color": (0.1, 0.4, 1.0, 1), "Emission Color": (0.2, 0.6, 1.0, 1), "Emission Strength": 6.0},
        ),
    ),
    ("Marble", marble()),
]

for i, (label, mat) in enumerate(materials):
    x = (i % 4 - 1.5) * 1.3
    y = (i // 4) * 1.4
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=0.5, location=(x, y, 0.5))
    sphere = bpy.context.active_object
    sphere.name = label
    bpy.ops.object.shade_smooth()
    sphere.data.materials.append(mat)
    bpy.ops.object.text_add(location=(x, y - 0.62, 0.002))
    text = bpy.context.active_object
    text.name = f"Label {label}"
    text.data.body = label
    text.data.size = 0.16
    text.data.align_x = "CENTER"
    text.data.materials.append(principled(f"Label {label}", **{"Base Color": (0.05, 0.05, 0.05, 1)}))

# Seamless backdrop: a plane bent up behind the spheres
# profile in Y/Z: floor, quarter circle (r=1.5), wall; swept along X
profile = [(-6.0, 0.0)]
for s in range(17):
    angle = s / 16 * math.pi / 2
    profile.append((3.0 + 1.5 * math.sin(angle), 1.5 - 1.5 * math.cos(angle)))
profile.append((4.5, 7.5))
verts = [(x, y, z) for (y, z) in profile for x in (-8.0, 8.0)]
faces = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(profile) - 1)]
mesh = bpy.data.meshes.new("Backdrop")
mesh.from_pydata(verts, [], faces)
mesh.update()
for poly in mesh.polygons:
    poly.use_smooth = True
backdrop = bpy.data.objects.new("Backdrop", mesh)
scene.collection.objects.link(backdrop)
mesh.materials.append(principled("Backdrop", **{"Base Color": (0.8, 0.8, 0.82, 1), "Roughness": 0.6}))


def area(name, loc, rot, energy, size, color=(1, 1, 1)):
    data = bpy.data.lights.new(name, "AREA")
    data.energy, data.size, data.color = energy, size, color
    obj = bpy.data.objects.new(name, data)
    obj.location, obj.rotation_euler = loc, rot
    scene.collection.objects.link(obj)


area("Key", (-4, -3, 4), (math.radians(50), 0, math.radians(-50)), 900, 3)
area("Fill", (5, -2, 2.5), (math.radians(65), 0, math.radians(65)), 300, 4, (0.85, 0.9, 1.0))
area("Rim", (0, 4, 5), (math.radians(-40), 0, 0), 500, 2)

cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 50
cam = bpy.data.objects.new("Camera", cam_data)
cam.location = (0, -7.6, 4.6)
cam.rotation_euler = (math.radians(62), 0, 0)
scene.collection.objects.link(cam)
scene.camera = cam

world = bpy.data.worlds.new("Studio")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.35, 0.36, 0.4, 1)
scene.world = world
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
if hasattr(scene.eevee, "use_raytracing"):  # 4.2+: real reflections/refraction for glass and metal
    scene.eevee.use_raytracing = True
