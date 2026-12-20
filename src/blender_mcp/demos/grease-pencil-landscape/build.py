"""Grease Pencil sketch (GPv3, Blender 4.3+): a hand-drawn landscape.

Filled hills, a house, a sun that rises over 48 frames, and birds drawn on
separate layers. Every stroke is made point by point through the
drawing API (layers -> frames -> drawing.add_strokes).
"""

import math

import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.frame_start, scene.frame_end = 1, 48

bpy.ops.object.grease_pencil_add(type="EMPTY")
gp_obj = bpy.context.active_object
gp_obj.name = "Landscape"
gp = gp_obj.data


def gp_material(name, stroke, fill=None):
    mat = bpy.data.materials.new(name)
    bpy.data.materials.create_gpencil_data(mat)
    style = mat.grease_pencil
    style.color = stroke
    style.show_stroke = True
    if fill:
        style.show_fill = True
        style.fill_color = fill
    gp_obj.data.materials.append(mat)
    return len(gp_obj.data.materials) - 1


INK = gp_material("Ink", (0.08, 0.06, 0.05, 1))
SKY = gp_material("Sky", (0.55, 0.75, 0.95, 1), (0.62, 0.8, 0.97, 1))
HILL_FAR = gp_material("Far Hills", (0.2, 0.35, 0.2, 1), (0.42, 0.62, 0.38, 1))
HILL_NEAR = gp_material("Near Hills", (0.12, 0.25, 0.1, 1), (0.25, 0.48, 0.2, 1))
SUN = gp_material("Sun", (0.95, 0.55, 0.1, 1), (1.0, 0.82, 0.25, 1))
WALL = gp_material("Wall", (0.08, 0.06, 0.05, 1), (0.93, 0.86, 0.72, 1))
ROOF = gp_material("Roof", (0.08, 0.06, 0.05, 1), (0.72, 0.2, 0.15, 1))


def stroke(drawing, points, mat, radius=0.03, cyclic=False):
    """Add one stroke through (x, z) points; the sketch plane is X/Z, facing -Y."""
    drawing.add_strokes([len(points)])
    s = drawing.strokes[len(drawing.strokes) - 1]
    s.material_index = mat
    s.cyclic = cyclic
    if cyclic and hasattr(s, "fill_id"):  # 5.x draws a fill only for a non-zero fill_id; 4.x has no such field
        s.fill_id = len(drawing.strokes)
    for p, (x, z) in zip(s.points, points, strict=True):
        p.position = (x, 0.0, z)
        p.radius = radius
        p.opacity = 1.0
    return s


def layer(name, frame=1):
    lay = gp.layers.get(name) or gp.layers.new(name)
    lay.use_lights = False  # flat 2D colours; 5.x new layers default to lit
    fr = next((f for f in lay.frames if f.frame_number == frame), None) or lay.frames.new(frame)
    return lay, fr.drawing


def hill(cx, width, height, base=-2.2, n=24):
    pts = [(cx - width / 2 + width * i / n, base + height * math.sin(math.pi * i / n) ** 1.5) for i in range(n + 1)]
    return [*pts, (cx + width / 2, base - 0.6), (cx - width / 2, base - 0.6)]


# Layers stack in creation order: the first is drawn at the bottom.
if gp.layers.get("Layer"):  # grease_pencil_add made a default layer; reuse it for the sky
    gp.layers["Layer"].name = "Sky"
_, sky = layer("Sky")
stroke(sky, [(-5, -3), (5, -3), (5, 3), (-5, 3)], SKY, 0.01, cyclic=True)

sun_layer = gp.layers.new("Sun")  # behind the hills; one keyed drawing per sun position
sun_layer.use_lights = False
for f, (sx, sz) in ((1, (2.6, -1.4)), (24, (2.9, 0.9)), (48, (3.1, 1.9))):
    d = sun_layer.frames.new(f).drawing
    stroke(
        d,
        [(sx + 0.65 * math.cos(a / 32 * math.tau), sz + 0.65 * math.sin(a / 32 * math.tau)) for a in range(32)],
        SUN,
        0.02,
        True,
    )

_, hills = layer("Hills")
stroke(hills, hill(-2.2, 6.5, 2.0), HILL_FAR, 0.025, cyclic=True)
stroke(hills, hill(2.4, 6.0, 1.5), HILL_FAR, 0.025, cyclic=True)
stroke(hills, hill(0.0, 11.0, 1.0, base=-2.6), HILL_NEAR, 0.03, cyclic=True)

_, house = layer("House")
hx, hz = -1.2, -1.75
stroke(house, [(hx - 0.6, hz), (hx + 0.6, hz), (hx + 0.6, hz + 0.8), (hx - 0.6, hz + 0.8)], WALL, 0.025, True)
stroke(house, [(hx - 0.75, hz + 0.8), (hx + 0.75, hz + 0.8), (hx, hz + 1.4)], ROOF, 0.025, True)
stroke(house, [(hx - 0.15, hz), (hx - 0.15, hz + 0.45), (hx + 0.15, hz + 0.45), (hx + 0.15, hz)], INK, 0.02)
stroke(
    house,
    [(hx + 0.3, hz + 0.45), (hx + 0.5, hz + 0.45), (hx + 0.5, hz + 0.65), (hx + 0.3, hz + 0.65)],
    INK,
    0.015,
    True,
)

_, birds = layer("Birds")
for bx, bz, s in ((-3.2, 2.0, 0.25), (-2.6, 2.3, 0.18), (-2.1, 1.9, 0.22), (0.6, 2.4, 0.15)):
    stroke(
        birds,
        [
            (bx - s, bz + s * 0.4),
            (bx - s * 0.5, bz + s * 0.15),
            (bx, bz),
            (bx + s * 0.5, bz + s * 0.15),
            (bx + s, bz + s * 0.4),
        ],
        INK,
        0.012,
    )

_, ground = layer("Grass")
for i in range(40):
    x = -4.6 + i * 0.235
    base = -2.75 + 0.05 * math.sin(i * 1.7)
    stroke(ground, [(x, base), (x + 0.04 * math.sin(i), base + 0.18 + 0.06 * math.cos(i * 2.3))], INK, 0.008)

cam_data = bpy.data.cameras.new("Camera")
cam_data.type = "ORTHO"
cam_data.ortho_scale = 10.0
cam = bpy.data.objects.new("Camera", cam_data)
cam.location = (0, -10, 0)
cam.rotation_euler = (math.radians(90), 0, 0)
scene.collection.objects.link(cam)
scene.camera = cam
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
world = bpy.data.worlds.new("Paper")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.95, 0.93, 0.88, 1)
scene.world = world
scene.frame_set(30)
scene.view_settings.view_transform = "Standard"  # keep the paper white and the inks true
