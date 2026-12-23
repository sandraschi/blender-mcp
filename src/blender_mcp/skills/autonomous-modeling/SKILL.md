---
name: autonomous-modeling
description: Use when asked to model, design or refine a 3D object or prop in Blender from a description or reference picture, or when a modeled object looks wrong, has gaps, or its parts do not fit together.
---

# Autonomous Modeling

Model in rounds: block out, look, fix the biggest mistake, look again. Never deliver an object you
have only read success messages about.

Open a window first with `blender_session(operation="start")`; without it nothing is kept between
calls (see `blender-expert`).

## Rounds

1. **Size it.** Write down real dimensions in metres and split the object into named parts.
2. **Block out** every part with primitives, then look.
3. **Shape** with booleans, bevels, mirror and array, then look.
4. **Join and shade**, then look from several sides.
5. **Fix** the most visible mistake and go back to looking. Stop when a round finds nothing worth
   fixing, or after about four rounds, and tell the user what is still off.

## Working example: a mug

```python
blender_session(operation="start")
blender_scene(operation="clear_scene")
blender_mesh(operation="create_cylinder", name="Mug", location=[0, 0, 0.5], radius=0.4, depth=1.0, vertices=64)
blender_mesh(operation="create_cylinder", name="Hollow", location=[0, 0, 0.6], radius=0.34, depth=1.0, vertices=64)
blender_modifiers(operation="add_boolean", object_name="Mug", target_object="Hollow", boolean_operation="DIFFERENCE")
blender_modifiers(operation="apply_modifier", object_name="Mug", modifier_name="boolean_mod")
blender_mesh(operation="delete_object", name="Hollow")
blender_mesh(operation="create_torus", name="Handle", location=[0.45, 0, 0.5], radius=0.25)
blender_transform(operation="set_rotation", object_names="Handle", rotation_x=90)
blender_mesh(operation="join", join_names=["Mug", "Handle"])
blender_materials(operation="create_ceramic", name="Glaze", ceramic_type="porcelain", base_color=[0.1, 0.3, 0.6])
blender_materials(operation="assign_to_object", object_name="Mug", material_name="Glaze")
blender_lighting(operation="setup_three_point")
blender_render(
    operation="render_multi_angle",
    output_dir="C:/work/angles",
    angles=4,
    elevation_deg=35,
    camera_radius=5.0,
    resolution_x=640,
    resolution_y=480,
    samples=16,
)
```

Apply a boolean before deleting its cutter. `join` keeps the first name in the list.

## Looking

- `render_multi_angle` orbits the world origin, not your object. Build at the origin and set
  `camera_radius` to about five times the object's height, or the top is cut off.
- `blender_vision_refine(operation="capture", output_path="C:/work/view.png")` is the quick look:
  it saves what the window shows.
- Open every image. Check silhouette and proportions first, then gaps and overlaps, then material.

## Checking the mesh

```python
blender_validation(operation="validate_geometry", object_name="Mug")
blender_validation(operation="check_manifold", object_name="Mug")
```

Both must pass before 3D printing or a further boolean. `merge_vertices` in `blender_mesh` closes
seams between touching parts.

## Generators

- `construct_object` and `agentic_blender_workflow` ask the connected client's language model to
  write the script. If the client does not support that, they return an error; model it yourself
  with the steps above.
- `blender_ai_generate` calls a paid outside service and needs a key. Ask the user before using it.
- Check `manage_asset_library` for a ready-made free model before modeling a common prop.
- Shapes no tool offers (curves, lathes, loops of varied parts): write bpy with `script_execute`
  in the open window.
