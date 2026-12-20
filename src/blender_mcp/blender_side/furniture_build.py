"""Parametric furniture and room builders that run INSIDE Blender.

The MCP server never imports this module. handlers/furniture_handler.py reads
its source, appends a call to ``_mcp_furniture_main`` and sends the result
through the normal script executor, so the geometry code is plain bpy/bmesh.

Conventions: x = width, y = depth, z = height, metres. Every piece stands on
z = 0 with its footprint centred on the object origin. The result is printed
as one ``FURNITURE_RESULT:<json>`` line.

The executor indents this whole file under ``try:``, so it must not use
``from __future__`` or multi-line string literals with significant content.
"""

import json
import math

import bmesh
import bpy
from mathutils import Euler, Matrix


class FurnitureError(Exception):
    """A bad parameter: reported as an error result, not a traceback."""


# key: (base RGBA, metallic, roughness, transmission)
PALETTE = {
    "wood": ((0.42, 0.26, 0.14, 1.0), 0.0, 0.55, 0.0),
    "oak": ((0.66, 0.49, 0.30, 1.0), 0.0, 0.5, 0.0),
    "walnut": ((0.26, 0.15, 0.09, 1.0), 0.0, 0.45, 0.0),
    "pine": ((0.80, 0.63, 0.40, 1.0), 0.0, 0.6, 0.0),
    "metal": ((0.72, 0.72, 0.74, 1.0), 1.0, 0.3, 0.0),
    "black_metal": ((0.04, 0.04, 0.045, 1.0), 1.0, 0.4, 0.0),
    "gold": ((1.0, 0.77, 0.34, 1.0), 1.0, 0.25, 0.0),
    "fabric": ((0.33, 0.38, 0.47, 1.0), 0.0, 0.9, 0.0),
    "linen": ((0.86, 0.83, 0.77, 1.0), 0.0, 0.9, 0.0),
    "leather": ((0.33, 0.17, 0.09, 1.0), 0.0, 0.45, 0.0),
    "glass": ((0.9, 0.95, 1.0, 1.0), 0.0, 0.02, 1.0),
    "plastic": ((0.88, 0.88, 0.86, 1.0), 0.0, 0.35, 0.0),
    "stone": ((0.86, 0.86, 0.83, 1.0), 0.0, 0.2, 0.0),
    "tile": ((0.78, 0.80, 0.80, 1.0), 0.0, 0.25, 0.0),
    "paint": ((0.90, 0.89, 0.86, 1.0), 0.0, 0.7, 0.0),
}

# style: (round legs, leg thickness factor, leg material override)
STYLES = {
    "modern": (False, 1.0, None),
    "contemporary": (False, 1.0, None),
    "minimalist": (False, 0.8, None),
    "scandinavian": (True, 0.9, None),
    "mid_century": (True, 0.9, None),
    "classic": (True, 1.3, None),
    "traditional": (True, 1.3, None),
    "vintage": (True, 1.1, None),
    "bohemian": (True, 1.0, None),
    "coastal": (True, 1.0, None),
    "rustic": (False, 1.6, None),
    "farmhouse": (False, 1.4, None),
    "industrial": (False, 0.9, "black_metal"),
    "luxury": (True, 1.2, "gold"),
}

# kind -> subtype -> default (width, depth, height)
DEFAULTS = {
    "table": {
        "dining": (1.6, 0.9, 0.75),
        "coffee": (1.1, 0.6, 0.42),
        "side": (0.5, 0.5, 0.55),
        "console": (1.2, 0.35, 0.8),
    },
    "chair": {"dining": (0.45, 0.5, 0.9), "armchair": (0.8, 0.8, 0.85), "office": (0.62, 0.62, 1.05)},
    "stool": {"bar": (0.4, 0.4, 0.76), "counter": (0.4, 0.4, 0.65), "step": (0.45, 0.4, 0.42)},
    "sofa": {"loveseat": (1.5, 0.9, 0.85), "three_seater": (2.1, 0.9, 0.85), "sectional": (2.6, 1.7, 0.85)},
    "bed": {
        "single": (0.9, 2.0, 1.0),
        "double": (1.4, 2.0, 1.05),
        "queen": (1.6, 2.03, 1.1),
        "king": (1.8, 2.03, 1.15),
        "bunk": (0.9, 2.0, 1.65),
    },
    "cabinet": {
        "kitchen": (0.8, 0.6, 0.9),
        "wardrobe": (1.0, 0.6, 2.0),
        "bathroom": (0.8, 0.45, 0.85),
        "storage": (0.8, 0.4, 1.0),
    },
    "desk": {
        "office": (1.4, 0.7, 0.75),
        "writing": (1.1, 0.55, 0.75),
        "standing": (1.4, 0.7, 1.1),
        "corner": (1.6, 1.4, 0.75),
    },
    "shelf": {"bookshelf": (0.8, 0.3, 1.8), "wall": (0.9, 0.22, 1.5), "cube": (0.8, 0.4, 0.8)},
}

# kind -> accent material (upholstery, mattress, hardware, countertop)
ACCENTS = {
    "table": "metal",
    "chair": "fabric",
    "stool": "fabric",
    "sofa": "fabric",
    "bed": "linen",
    "cabinet": "metal",
    "desk": "metal",
    "shelf": "metal",
}


class Builder:
    """Collects boxes and cylinders into one bmesh, one material slot per role."""

    def __init__(self):
        self.bm = bmesh.new()
        self.parts = 0

    def _tag(self, verts, mat):
        for face in {f for v in verts for f in v.link_faces}:
            face.material_index = mat
        self.parts += 1

    def box(self, center, size, mat=0, rot_z=0.0):
        rot = Euler((0.0, 0.0, rot_z)).to_quaternion() if rot_z else None
        geom = bmesh.ops.create_cube(self.bm, size=1.0, matrix=Matrix.LocRotScale(center, rot, size))
        self._tag(geom["verts"], mat)

    def span(self, x0, x1, y0, y1, z0, z1, mat=0):
        """Box from its min/max corners (skipped when degenerate)."""
        if x1 - x0 > 1e-4 and y1 - y0 > 1e-4 and z1 - z0 > 1e-4:
            self.box(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (x1 - x0, y1 - y0, z1 - z0), mat)

    def cyl(self, center, radius, depth, mat=0, segments=16, axis="Z"):
        rot = None
        if axis == "X":
            rot = Euler((0.0, math.pi / 2, 0.0)).to_quaternion()
        elif axis == "Y":
            rot = Euler((math.pi / 2, 0.0, 0.0)).to_quaternion()
        geom = bmesh.ops.create_cone(
            self.bm,
            cap_ends=True,
            segments=segments,
            radius1=radius,
            radius2=radius,
            depth=depth,
            matrix=Matrix.LocRotScale(center, rot, (1.0, 1.0, 1.0)),
        )
        self._tag(geom["verts"], mat)

    def leg(self, x, y, z0, z1, thick, round_, mat=0):
        if round_:
            self.cyl((x, y, (z0 + z1) / 2), thick / 2, z1 - z0, mat, segments=12)
        else:
            self.span(x - thick / 2, x + thick / 2, y - thick / 2, y + thick / 2, z0, z1, mat)

    def corner_legs(self, w, d, z0, z1, thick, round_, inset=0.0, mat=0):
        for sx in (-1, 1):
            for sy in (-1, 1):
                x = sx * (w / 2 - inset - thick / 2)
                y = sy * (d / 2 - inset - thick / 2)
                self.leg(x, y, z0, z1, thick, round_, mat)


def _material(key):
    if key not in PALETTE:
        raise FurnitureError(f"Unknown material '{key}'. Use one of: {', '.join(sorted(PALETTE))}")
    rgba, metallic, roughness, transmission = PALETTE[key]
    name = f"MCP_{key}"
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        if getattr(mat, "node_tree", None) is None:
            mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf is not None:
            bsdf.inputs["Base Color"].default_value = rgba
            bsdf.inputs["Metallic"].default_value = metallic
            bsdf.inputs["Roughness"].default_value = roughness
            bsdf.inputs["Transmission Weight"].default_value = transmission
        mat.diffuse_color = rgba
        mat.metallic = metallic
        mat.roughness = roughness
    return mat


def _finish(name, builder, material_keys, location, collection=None, bevel=0.004):
    old = bpy.data.objects.get(name)
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)
    mesh = bpy.data.meshes.new(name)
    builder.bm.to_mesh(mesh)
    builder.bm.free()
    obj = bpy.data.objects.new(name, mesh)
    (collection or bpy.context.scene.collection).objects.link(obj)
    for key in material_keys:
        mesh.materials.append(_material(key))
    obj.location = location
    if bevel:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 2
        mod.limit_method = "ANGLE"
    return obj


def _dims(kind, subtype, dimensions):
    table = DEFAULTS[kind]
    if subtype not in table:
        raise FurnitureError(f"Unknown {kind} type '{subtype}'. Use one of: {', '.join(table)}")
    if not dimensions:
        return table[subtype]
    dims = tuple(float(v) for v in dimensions)
    if len(dims) != 3 or min(dims) <= 0:
        raise FurnitureError("dimensions must be three positive numbers (width, depth, height) in metres")
    return dims


def _style(style):
    if style not in STYLES:
        raise FurnitureError(f"Unknown style '{style}'. Use one of: {', '.join(STYLES)}")
    return STYLES[style]


# ---------------------------------------------------------------- builders
# Each returns nothing; it fills the Builder. Slot 0 = main material,
# slot 1 = accent, slot 2 = leg material (style override or main).


def _table(b, sub, w, d, h, round_, lt):
    top = 0.04
    b.span(-w / 2, w / 2, -d / 2, d / 2, h - top, h, 0)
    leg = 0.05 * lt
    b.corner_legs(w, d, 0.0, h - top, leg, round_, inset=0.04, mat=2)
    if sub in ("dining", "console"):
        z0, z1 = h - top - 0.08, h - top
        ix, iy = w / 2 - 0.04 - leg, d / 2 - 0.04 - leg
        b.span(-ix, ix, -iy - 0.02, -iy, z0, z1, 0)
        b.span(-ix, ix, iy, iy + 0.02, z0, z1, 0)
        b.span(-ix - 0.02, -ix, -iy, iy, z0, z1, 0)
        b.span(ix, ix + 0.02, -iy, iy, z0, z1, 0)
    if sub == "coffee":
        b.span(-w / 2 + 0.06, w / 2 - 0.06, -d / 2 + 0.06, d / 2 - 0.06, 0.1, 0.12, 0)


def _chair(b, sub, w, d, h, round_, lt):
    if sub == "dining":
        seat = 0.46
        leg = 0.04 * lt
        b.corner_legs(w, d, 0.0, seat - 0.04, leg, round_, mat=2)
        b.span(-w / 2, w / 2, -d / 2, d / 2, seat - 0.04, seat, 0)
        b.span(-w / 2 + 0.02, w / 2 - 0.02, -d / 2 + 0.02, d / 2 - 0.02, seat, seat + 0.04, 1)
        for sx in (-1, 1):  # back posts continue the rear legs
            b.leg(sx * (w / 2 - leg / 2), d / 2 - leg / 2, seat, h, leg, round_, 2)
        for z in (h - 0.12, h - 0.3):
            b.span(-w / 2 + leg, w / 2 - leg, d / 2 - 0.03, d / 2 - 0.01, z, z + 0.08, 0)
    elif sub == "armchair":
        seat, arm = 0.42, 0.14
        b.corner_legs(w, d, 0.0, 0.1, 0.05 * lt, round_, inset=0.03, mat=2)
        b.span(-w / 2, w / 2, -d / 2, d / 2, 0.1, seat - 0.12, 0)
        b.span(-w / 2 + arm, w / 2 - arm, -d / 2, d / 2 - 0.2, seat - 0.12, seat, 1)
        b.span(-w / 2 + arm, w / 2 - arm, d / 2 - 0.2, d / 2, seat - 0.12, h, 1)
        for sx in (-1, 1):
            b.span(
                sx * w / 2 - (arm if sx > 0 else 0), sx * w / 2 + (0 if sx > 0 else arm), -d / 2, d / 2, 0.1, 0.62, 0
            )
    else:  # office
        seat = 0.5
        b.cyl((0, 0, 0.09), 0.03, 0.1, 2)
        for i in range(5):  # five-star base with casters
            a = i * 2 * math.pi / 5
            r = w / 2 - 0.03  # caster (radius 0.03) edge lands on the footprint
            b.box((math.cos(a) * r / 2, math.sin(a) * r / 2, 0.07), (r, 0.05, 0.03), 2, rot_z=a)
            b.cyl((math.cos(a) * r, math.sin(a) * r, 0.03), 0.03, 0.03, 2, segments=10, axis="Y")
        b.cyl((0, 0, (0.14 + seat - 0.06) / 2), 0.025, seat - 0.06 - 0.14, 2)
        b.span(-w / 2 + 0.04, w / 2 - 0.04, -d / 2 + 0.04, d / 2 - 0.08, seat - 0.06, seat + 0.02, 1)
        b.span(-0.03, 0.03, d / 2 - 0.08, d / 2 - 0.04, seat - 0.02, seat + 0.2, 2)
        b.span(-w / 2 + 0.06, w / 2 - 0.06, d / 2 - 0.1, d / 2 - 0.02, seat + 0.12, h, 1)


def _stool(b, sub, w, d, h, round_, lt):
    if sub == "step":
        b.span(-w / 2, w / 2, -d / 2, d / 2, h / 2 - 0.03, h / 2, 0)
        b.span(-w / 2, w / 2, 0.0, d / 2, h - 0.03, h, 0)
        for sx in (-1, 1):
            x0, x1 = (w / 2 - 0.03, w / 2) if sx > 0 else (-w / 2, -w / 2 + 0.03)
            b.span(x0, x1, -d / 2, d / 2, 0.0, h / 2 - 0.03, 0)
            b.span(x0, x1, 0.0, d / 2, h / 2, h - 0.03, 0)
        return
    leg = 0.035 * lt
    b.corner_legs(w * 0.85, d * 0.85, 0.0, h - 0.04, leg, round_, mat=2)
    b.cyl((0, 0, h - 0.02), min(w, d) / 2, 0.04, 1, segments=24)
    ring = 0.3 * h
    half = w * 0.85 / 2 - leg / 2
    for sy in (-1, 1):
        b.span(-half, half, sy * half - 0.01, sy * half + 0.01, ring, ring + 0.02, 2)
    for sx in (-1, 1):
        b.span(sx * half - 0.01, sx * half + 0.01, -half, half, ring, ring + 0.02, 2)


def _sofa(b, sub, w, d, h, round_, lt):
    base, seat, arm = 0.12, 0.44, 0.18
    n = 2 if sub == "loveseat" else 3
    depth = 0.9 if sub == "sectional" else d
    y0, y1 = (d / 2 - depth, d / 2) if sub == "sectional" else (-d / 2, d / 2)
    for sx in (-1, 1):
        for y in (y0 + 0.07, y1 - 0.07):
            b.leg(sx * (w / 2 - 0.07), y, 0.0, 0.1, 0.05 * lt, round_, 2)
    b.span(-w / 2, w / 2, y0, y1, 0.1, base + 0.1, 0)
    inner = w - 2 * arm
    cw = inner / n
    for i in range(n):
        x0 = -w / 2 + arm + i * cw
        b.span(x0 + 0.005, x0 + cw - 0.005, y0, y1 - 0.2, base + 0.1, seat, 1)
        b.span(x0 + 0.005, x0 + cw - 0.005, y1 - 0.2, y1, base + 0.1, h, 1)
    for sx in (-1, 1):
        b.span(sx * w / 2 - (arm if sx > 0 else 0), sx * w / 2 + (0 if sx > 0 else arm), y0, y1, 0.1, 0.62, 1)
    if sub == "sectional":  # chaise on the left, running toward -y
        cx0, cx1 = -w / 2, -w / 2 + 0.9
        b.span(cx0, cx1, -d / 2, y0, 0.1, base + 0.1, 0)
        b.span(cx0 + arm, cx1, -d / 2, y0, base + 0.1, seat, 1)
        b.leg(cx0 + 0.07, -d / 2 + 0.07, 0.0, 0.1, 0.05 * lt, round_, 2)
        b.leg(cx1 - 0.07, -d / 2 + 0.07, 0.0, 0.1, 0.05 * lt, round_, 2)


def _bed_frame(b, w, d, z, round_, lt, mattress=0.2):
    rail = 0.05
    b.span(-w / 2 - rail, w / 2 + rail, -d / 2 - rail, d / 2 + rail, z, z + 0.08, 0)
    b.span(-w / 2, w / 2, -d / 2, d / 2, z + 0.08, z + 0.08 + mattress, 1)
    return z + 0.08 + mattress


def _bed(b, sub, w, d, h, round_, lt):
    leg = 0.06 * lt
    if sub == "bunk":
        post = 0.06
        for sx in (-1, 1):
            for sy in (-1, 1):
                b.leg(sx * (w / 2 + 0.05), sy * (d / 2 + 0.05), 0.0, h, post, round_, 2)
        _bed_frame(b, w, d, 0.18, round_, lt, mattress=0.15)
        top = _bed_frame(b, w, d, h - 0.55, round_, lt, mattress=0.15)
        b.span(-w / 2, -w / 2 + 0.03, -d / 2, d / 2 - 0.6, top + 0.05, top + 0.1, 0)  # guard rail
        lx = w / 2 + 0.08  # ladder at the foot, outside the frame
        for sy in (-1, 1):
            b.span(lx, lx + 0.03, -d / 2 + 0.2 + sy * 0.2 - 0.015, -d / 2 + 0.2 + sy * 0.2 + 0.015, 0.0, top, 0)
        for z in [0.3 + i * 0.3 for i in range(int((top - 0.3) / 0.3) + 1)]:
            b.span(lx, lx + 0.03, -d / 2, -d / 2 + 0.4, z, z + 0.03, 0)
        return
    b.corner_legs(w + 0.1, d + 0.1, 0.0, 0.2, leg, round_, mat=2)
    top = _bed_frame(b, w, d, 0.2, round_, lt)
    b.span(-w / 2 - 0.05, w / 2 + 0.05, d / 2 + 0.05, d / 2 + 0.11, 0.0, h, 0)  # headboard
    b.span(-w / 2 - 0.05, w / 2 + 0.05, -d / 2 - 0.11, -d / 2 - 0.05, 0.0, top - 0.1, 0)  # footboard
    pillows = 1 if w < 1.2 else 2
    pw = (w - 0.1) / pillows
    for i in range(pillows):
        x0 = -w / 2 + 0.05 + i * pw
        b.span(x0 + 0.02, x0 + pw - 0.02, d / 2 - 0.45, d / 2 - 0.1, top, top + 0.12, 1)


def _cabinet(b, sub, w, d, h, round_, lt):
    plinth = 0.1 if sub != "wardrobe" else 0.06
    b.span(-w / 2 + 0.03, w / 2 - 0.03, -d / 2 + 0.05, d / 2, 0.0, plinth, 0)
    body_top = h - (0.04 if sub == "kitchen" else 0.0)
    b.span(-w / 2, w / 2, -d / 2 + 0.02, d / 2, plinth, body_top, 0)
    if sub == "kitchen":  # stone countertop with overhang
        b.span(-w / 2 - 0.01, w / 2 + 0.01, -d / 2 - 0.02, d / 2, body_top, h, 3)
    doors = 1 if w <= 0.6 else 2
    gap = 0.004
    dw = w / doors
    if sub == "storage":  # drawers instead of doors
        rows = 3
        dh = (body_top - plinth) / rows
        for r in range(rows):
            z0 = plinth + r * dh
            b.span(-w / 2 + gap, w / 2 - gap, -d / 2, -d / 2 + 0.02, z0 + gap, z0 + dh - gap, 0)
            b.span(-0.08, 0.08, -d / 2 - 0.03, -d / 2, z0 + dh / 2 - 0.01, z0 + dh / 2 + 0.01, 1)
        return
    for i in range(doors):
        x0 = -w / 2 + i * dw
        b.span(x0 + gap, x0 + dw - gap, -d / 2, -d / 2 + 0.02, plinth + gap, body_top - gap, 0)
        hx = x0 + dw - 0.05 if i == 0 else x0 + 0.05
        hz = body_top - 0.12 if sub != "wardrobe" else (plinth + body_top) / 2
        b.span(hx - 0.01, hx + 0.01, -d / 2 - 0.03, -d / 2, hz - 0.08, hz + 0.08, 1)


def _desk(b, sub, w, d, h, round_, lt):
    top = 0.03
    if sub == "corner":
        b.span(-w / 2, w / 2, d / 2 - 0.7, d / 2, h - top, h, 0)
        b.span(-w / 2, -w / 2 + 0.7, -d / 2, d / 2 - 0.7, h - top, h, 0)
        for x, y in (
            (w / 2 - 0.05, d / 2 - 0.05),
            (w / 2 - 0.05, d / 2 - 0.65),
            (-w / 2 + 0.05, d / 2 - 0.05),
            (-w / 2 + 0.05, -d / 2 + 0.05),
            (-w / 2 + 0.65, -d / 2 + 0.05),
        ):
            b.leg(x, y, 0.0, h - top, 0.05 * lt, round_, 2)
        return
    b.span(-w / 2, w / 2, -d / 2, d / 2, h - top, h, 0)
    if sub == "standing":  # two T-frame legs with a crossbar, metal
        for sx in (-1, 1):
            x = sx * (w / 2 - 0.12)
            b.span(x - 0.035, x + 0.035, -0.035, 0.035, 0.03, h - top, 1)
            b.span(x - 0.035, x + 0.035, -d / 2 + 0.04, d / 2 - 0.04, 0.0, 0.04, 1)
        b.span(-w / 2 + 0.12, w / 2 - 0.12, -0.02, 0.02, h - 0.2, h - 0.16, 1)
        return
    leg = 0.045 * lt
    if sub == "office":  # drawer pedestal on the right
        px0, px1 = w / 2 - 0.42, w / 2 - 0.02
        b.span(px0, px1, -d / 2 + 0.02, d / 2 - 0.02, 0.0, h - top, 0)
        dh = (h - top) / 3
        for r in range(3):
            z0 = r * dh
            b.span(px0 + 0.004, px1 - 0.004, -d / 2, -d / 2 + 0.02, z0 + 0.004, z0 + dh - 0.004, 0)
            b.span(
                (px0 + px1) / 2 - 0.06,
                (px0 + px1) / 2 + 0.06,
                -d / 2 - 0.03,
                -d / 2,
                z0 + dh / 2 - 0.01,
                z0 + dh / 2 + 0.01,
                1,
            )
        for sy in (-1, 1):
            b.leg(-w / 2 + 0.04, sy * (d / 2 - 0.04), 0.0, h - top, leg, round_, 2)
        return
    b.corner_legs(w, d, 0.0, h - top, leg, round_, inset=0.02, mat=2)
    b.span(-w / 2 + 0.25, w / 2 - 0.25, -d / 2 + 0.02, d / 2 - 0.05, h - top - 0.1, h - top, 0)  # drawer box
    b.span(-0.07, 0.07, -d / 2 - 0.01, -d / 2 + 0.02, h - top - 0.06, h - top - 0.04, 1)


def _shelf(b, sub, w, d, h, round_, lt):
    t = 0.02
    if sub == "wall":  # one plank on two brackets; height = mounting height
        b.span(-w / 2, w / 2, -d / 2, d / 2, h - t, h, 0)
        for sx in (-1, 1):
            x = sx * (w / 2 - 0.12)
            b.span(x - 0.01, x + 0.01, d / 2 - 0.01, d / 2, h - 0.2, h - t, 1)
            b.span(x - 0.01, x + 0.01, -d / 2 + 0.03, d / 2, h - t - 0.01, h - t, 1)
        return
    b.span(-w / 2, -w / 2 + t, -d / 2, d / 2, 0.0, h, 0)
    b.span(w / 2 - t, w / 2, -d / 2, d / 2, 0.0, h, 0)
    b.span(-w / 2 + t, w / 2 - t, d / 2 - 0.006, d / 2, 0.0, h, 0)  # back panel
    if sub == "cube":
        for z in (0.0, h / 2 - t / 2, h - t):
            b.span(-w / 2 + t, w / 2 - t, -d / 2, d / 2 - 0.006, z, z + t, 0)
        b.span(-t / 2, t / 2, -d / 2, d / 2 - 0.006, 0.0, h, 0)
        return
    count = max(2, round(h / 0.36))
    for i in range(count + 1):
        z = 0.05 + i * (h - 0.05 - t) / count
        b.span(-w / 2 + t, w / 2 - t, -d / 2, d / 2 - 0.006, z, z + t, 0)
    b.span(-w / 2 + t, w / 2 - t, -d / 2, -d / 2 + t, 0.0, 0.05, 0)  # kick plate


BUILDERS = {
    "table": _table,
    "chair": _chair,
    "stool": _stool,
    "sofa": _sofa,
    "bed": _bed,
    "cabinet": _cabinet,
    "desk": _desk,
    "shelf": _shelf,
}


def build_furniture(kind, name, subtype, style, material, dimensions, location):
    round_, lt, leg_override = _style(style)
    w, d, h = _dims(kind, subtype, dimensions)
    b = Builder()
    BUILDERS[kind](b, subtype, w, d, h, round_, lt)
    keys = [material, ACCENTS[kind], leg_override or material]
    if kind == "cabinet":
        keys.append("stone")
    obj = _finish(name, b, keys, tuple(location))
    bpy.context.view_layer.update()
    return {
        "status": "success",
        "object": obj.name,
        "kind": kind,
        "type": subtype,
        "style": style,
        "materials": [m.name for m in obj.data.materials],
        "dimensions": [round(v, 3) for v in (w, d, h)],
        "measured": [round(v, 3) for v in obj.dimensions],
        "location": list(obj.location),
        "parts": b.parts,
        "vertices": len(obj.data.vertices),
        "faces": len(obj.data.polygons),
    }


# ---------------------------------------------------------------- room

FLOORS = {"bathroom": "tile", "kitchen": "tile"}
ROOM_TYPES = ("living", "bedroom", "kitchen", "bathroom", "office", "dining")


def _wall(b, along_x, fixed, half_len, t, height, openings, mat=0):
    """Wall centred on ``fixed`` (y if along_x, else x), with rectangular openings.

    openings: (centre offset along the wall, width, bottom, top).
    """

    def piece(a0, a1, z0, z1):
        if along_x:
            b.span(a0, a1, fixed - t / 2, fixed + t / 2, z0, z1, mat)
        else:
            b.span(fixed - t / 2, fixed + t / 2, a0, a1, z0, z1, mat)

    cur = -half_len
    for c, ow, bottom, top in sorted(openings):
        piece(cur, c - ow / 2, 0.0, height)
        piece(c - ow / 2, c + ow / 2, 0.0, bottom)
        piece(c - ow / 2, c + ow / 2, top, height)
        cur = c + ow / 2
    piece(cur, half_len, 0.0, height)


def build_room(
    name, room_type, style, length, width, height, wall_thickness, has_windows, window_count, has_door, location
):
    if room_type not in ROOM_TYPES:
        raise FurnitureError(f"Unknown room_type '{room_type}'. Use one of: {', '.join(ROOM_TYPES)}")
    _style(style)
    L, W, H, t = float(length), float(width), float(height), float(wall_thickness)
    if min(L, W) < 1.5 or H < 2.2 or not 0.05 <= t <= 0.6:
        raise FurnitureError("room needs length/width >= 1.5 m, height >= 2.2 m, wall_thickness 0.05-0.6 m")

    coll = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if coll.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(coll)

    door_w, door_h = 0.9, min(2.1, H - 0.2)
    win_w, win_b, win_t = min(1.2, L / 3), 0.9, min(2.1, H - 0.25)
    south, north, east = [], [], []
    if has_door:
        south.append((0.0, door_w, 0.0, door_h))
    n = max(0, int(window_count)) if has_windows else 0
    on_north = min(n, max(1, int(L // 2)))
    for i in range(on_north):
        north.append((-L / 2 + (i + 1) * L / (on_north + 1), win_w, win_b, win_t))
    rest = n - on_north
    for i in range(rest):
        east.append((-W / 2 + (i + 1) * W / (rest + 1), min(win_w, W / (rest + 1) - 0.2), win_b, win_t))

    walls = Builder()
    outer_x, outer_y = L / 2 + t / 2, W / 2 + t / 2
    _wall(walls, True, -outer_y, L / 2 + t, t, H, south)
    _wall(walls, True, outer_y, L / 2 + t, t, H, north)
    _wall(walls, False, outer_x, W / 2, t, H, east)
    _wall(walls, False, -outer_x, W / 2, t, H, [])
    for c, ow, bottom, top in north:  # glass panes, slot 2
        walls.span(c - ow / 2, c + ow / 2, outer_y - 0.005, outer_y + 0.005, bottom, top, 2)
    for c, ow, bottom, top in east:
        walls.span(outer_x - 0.005, outer_x + 0.005, c - ow / 2, c + ow / 2, bottom, top, 2)
    for c, ow, bottom, top in south:  # door leaf, slot 1
        walls.span(c - ow / 2 + 0.01, c + ow / 2 - 0.01, -outer_y - 0.02, -outer_y + 0.02, bottom, top - 0.01, 1)
    wall_obj = _finish(f"{name}_Walls", walls, ["paint", "oak", "glass"], location, coll, bevel=0.0)

    floor = Builder()
    floor.span(-L / 2 - t, L / 2 + t, -W / 2 - t, W / 2 + t, -0.05, 0.0, 0)
    floor_obj = _finish(f"{name}_Floor", floor, [FLOORS.get(room_type, "oak")], location, coll, bevel=0.0)

    ceil = Builder()
    ceil.span(-L / 2 - t, L / 2 + t, -W / 2 - t, W / 2 + t, H, H + 0.05, 0)
    ceil_obj = _finish(f"{name}_Ceiling", ceil, ["paint"], location, coll, bevel=0.0)

    return {
        "status": "success",
        "collection": coll.name,
        "objects": [wall_obj.name, floor_obj.name, ceil_obj.name],
        "room_type": room_type,
        "interior": [L, W, H],
        "wall_thickness": t,
        "door": bool(south),
        "windows": len(north) + len(east),
        "location": list(wall_obj.location),
    }


def _mcp_furniture_main(kind, params):
    try:
        if kind == "room":
            result = build_room(**params)
        else:
            result = build_furniture(kind, **params)
    except FurnitureError as exc:
        result = {"status": "error", "error": str(exc)}
    print("FURNITURE_RESULT:" + json.dumps(result))
