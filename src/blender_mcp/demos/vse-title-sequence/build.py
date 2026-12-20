"""VSE title sequence: an edit built entirely in the Video Sequencer.

A 3D "Shot" scene (orbiting camera around a monkey) is cut in as a Scene
strip between colour title cards, with text strips, cross-dissolves and a
fade to black. Render the "Edit" scene (Ctrl+F12) for the 6-second 1080p film.
"""

import math

import bpy

bpy.ops.wm.read_factory_settings(use_empty=True)
edit = bpy.context.scene
edit.name = "Edit"
FPS = 24
edit.render.fps = FPS
edit.frame_start, edit.frame_end = 1, 6 * FPS
edit.render.resolution_x, edit.render.resolution_y = 1920, 1080


def strips_of(ed):
    """5.x calls the collection ``strips``; 4.x ``sequences``."""
    return ed.strips if hasattr(ed, "strips") else ed.sequences


def new_effect(col, name, effect_type, channel, frame_start, length, input1=None, input2=None):
    """``new_effect`` across versions (5.x: length/input1/input2, 4.x: frame_end/seq1/seq2).

    Effects with inputs take their length from the inputs.
    """
    params = {p.identifier for p in col.bl_rna.functions["new_effect"].parameters}
    kw = {"name": name, "type": effect_type, "channel": channel, "frame_start": frame_start}
    if input1 is None:
        if "length" in params:
            kw["length"] = length
        else:
            kw["frame_end"] = frame_start + length
    else:
        first, second = ("input1", "input2") if "input1" in params else ("seq1", "seq2")
        kw[first] = input1
        if input2 is not None:
            kw[second] = input2
    return col.new_effect(**kw)


def material(name, color, roughness=0.3, metallic=0.0):
    mat = bpy.data.materials.new(name)
    if not mat.use_nodes:
        mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    return mat


# --- the 3D shot: objects are built here, then moved into their own scene -------
shot = bpy.data.scenes.new("Shot")
shot.render.fps = FPS
shot.render.resolution_x, shot.render.resolution_y = 1920, 1080
shot.frame_start, shot.frame_end = 1, 3 * FPS


def move_to_shot(obj):
    shot.collection.objects.link(obj)
    for coll in list(obj.users_collection):
        if coll is not shot.collection:
            coll.objects.unlink(obj)
    return obj


bpy.ops.mesh.primitive_monkey_add(size=1.6, location=(0, 0, 0.9))
monkey = bpy.context.active_object
bpy.ops.object.shade_smooth()
monkey.modifiers.new("Smooth", "SUBSURF").levels = 2
monkey.data.materials.append(material("Brass", (0.9, 0.6, 0.25, 1), 0.25, 1.0))
move_to_shot(monkey)

bpy.ops.mesh.primitive_cylinder_add(radius=2.0, depth=0.12, location=(0, 0, -0.06))
plinth = move_to_shot(bpy.context.active_object)
plinth.data.materials.append(material("Plinth", (0.05, 0.05, 0.06, 1), 0.5))

for name, loc, energy, color in (("Key", (-3, -3, 4), 900, (1, 0.9, 0.8)), ("Rim", (3, 3, 3), 700, (0.5, 0.7, 1.0))):
    data = bpy.data.lights.new(name, "AREA")
    data.energy, data.size, data.color = energy, 2.5, color
    light = bpy.data.objects.new(name, data)
    light.location = loc
    light.rotation_euler = (0, 0, 0)
    track = light.constraints.new("TRACK_TO")
    track.target = monkey
    shot.collection.objects.link(light)

pivot = bpy.data.objects.new("Orbit", None)
shot.collection.objects.link(pivot)
cam_data = bpy.data.cameras.new("Shot Camera")
cam_data.lens = 50
cam = bpy.data.objects.new("Shot Camera", cam_data)
cam.location = (0, -6.5, 1.8)
cam.parent = pivot
aim = cam.constraints.new("TRACK_TO")
aim.target = monkey
shot.collection.objects.link(cam)
shot.camera = cam
pivot.rotation_euler = (0, 0, math.radians(-40))
pivot.keyframe_insert("rotation_euler", frame=1)
pivot.rotation_euler = (0, 0, math.radians(40))
pivot.keyframe_insert("rotation_euler", frame=3 * FPS)
shot_world = bpy.data.worlds.new("Shot World")
shot_world.use_nodes = True
shot_world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.01, 0.012, 0.02, 1)
shot.world = shot_world
eevee_ids = {i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
shot.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in eevee_ids else "BLENDER_EEVEE"

# --- the edit -----------------------------------------------------------------------
ed = edit.sequence_editor_create()
col = strips_of(ed)

# 0-2 s: title card; 1.5-4.5 s: the shot; 4-6 s: end card; dissolves where they overlap
card1 = new_effect(col, "Title Card", "COLOR", 1, 1, 2 * FPS)
card1.color = (0.06, 0.08, 0.16)
clip = col.new_scene("Shot", shot, 2, int(1.5 * FPS) + 1)
clip.frame_final_duration = 3 * FPS
card2 = new_effect(col, "End Card", "COLOR", 3, 4 * FPS + 1, 2 * FPS + 1)
card2.color = (0.14, 0.05, 0.08)

new_effect(col, "Dissolve In", "CROSS", 4, int(1.5 * FPS) + 1, 0, input1=card1, input2=clip)
new_effect(col, "Dissolve Out", "CROSS", 5, 4 * FPS + 1, 0, input1=clip, input2=card2)


def title(name, text, channel, start, length, size, y, color=(1, 1, 1, 1)):
    strip = new_effect(col, name, "TEXT", channel, start, length)
    strip.text = text
    strip.font_size = size
    strip.location = (0.5, y)
    strip.color = color
    strip.use_shadow = True
    strip.blend_type = "ALPHA_OVER"
    return strip


title("Title", "BLENDER MCP", 6, 1, int(1.6 * FPS), 140, 0.56)
title("Subtitle", "a sequence built from Python", 7, 1, int(1.6 * FPS), 54, 0.42, (0.75, 0.82, 1.0, 1))
title("Lower Third", "Shot 1 - brass monkey, orbit", 8, int(2.2 * FPS), int(1.8 * FPS), 44, 0.1)
title("End", "made with blender-mcp", 9, int(4.4 * FPS), int(1.6 * FPS), 90, 0.5)

# fade to black over the last half second
fade = new_effect(col, "Fade", "COLOR", 10, int(5.5 * FPS) + 1, FPS // 2)
fade.color = (0, 0, 0)
fade.blend_type = "ALPHA_OVER"
fade.blend_alpha = 0.0
fade.keyframe_insert("blend_alpha", frame=int(5.5 * FPS) + 1)
fade.blend_alpha = 1.0
fade.keyframe_insert("blend_alpha", frame=6 * FPS)

edit.frame_set(int(2.6 * FPS))
