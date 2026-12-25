---
name: blender-expert
description: Use when building, editing, lighting, animating, rendering or exporting anything in Blender through blender-mcp, or when a blender-mcp call reported success but the scene is empty, unchanged or missing objects.
---

# Blender Expert

## Open a window first

Tool calls share a scene only while a Blender window is open. Without one, every call starts
its own Blender with an empty scene, reports success, and throws the result away.

- **Several calls:** `blender_session(operation="start")` once. Everything after it lands in that
  window, and each call is one undo step.
- **No window wanted (batch, server):** put the whole job, including saving or exporting, into one
  `script_execute(code="import bpy")` call.
- **Unsure:** `blender_session(operation="status")`. Look at `bridge`.

`blender_scene(operation="clear_scene")` empties the scene. If the user had a file open, check
`dirty` in the status first and ask.

## Working example

```python
blender_session(operation="start")
blender_scene(operation="clear_scene")
blender_mesh(operation="create_plane", name="Floor", scale=[5, 5, 1])
blender_mesh(operation="create_cube", name="Body", location=[0, 0, 1])
blender_modifiers(operation="add_bevel", object_name="Body", width=0.08, segments=4)
blender_materials(operation="create_metal", name="Gold", metal_type="gold", roughness=0.25)
blender_materials(operation="assign_to_object", object_name="Body", material_name="Gold")
blender_lighting(operation="setup_three_point")
blender_camera(
    operation="create_camera", camera_name="ShotCam", location=[6, -6, 4], target_location=[0, 0, 1], lens=50
)
blender_camera(operation="set_active_camera", camera_name="ShotCam")
blender_render(
    operation="render_preview", output_path="C:/work/body.png", resolution_x=960, resolution_y=540, samples=32
)
```

Then look at the picture. A call that reports success is not proof that the result looks right.

## Which tool

| Goal | Tool |
|---|---|
| Primitives, extrude, inset, subdivide, join, triangulate | `blender_mesh` |
| Move, rotate, scale, apply transforms | `blender_transform` |
| Bevel, boolean, mirror, array, subsurf, decimate | `blender_modifiers` |
| Furniture and rooms | `blender_furniture` |
| Metal, wood, glass, fabric, ceramic | `blender_materials` |
| Custom shader graphs | `blender_shaders` |
| UV unwrap and projection | `blender_uv` |
| Lights and world HDRI | `blender_lighting` |
| Cameras | `blender_camera` |
| Stills, turntable, orbit views, screenshot | `blender_render` |
| Keyframes, actions, shape keys, constraints | `blender_animation` |
| Bones, IK, weights | `blender_rigging` |
| Procedural node groups | `blender_geonodes` |
| Particles, hair, fire, water | `blender_particles` |
| Video editing | `blender_vse` |
| Free models, textures, HDRIs | `manage_asset_library` |
| Your own saved objects | `manage_object_repo` |
| Text or image to 3D model | `blender_ai_generate` |
| Checks before delivery | `blender_validation` |
| File out, file in | `blender_export`, `blender_import` |
| What is in the scene now | `scene_get_hierarchy` |
| Look up a bpy name | `blender_api_docs` |
| Anything else | `script_execute` |

Several known calls in one go: `blender_workflow` with `operation="execute"` and a list of steps.

## Argument traps

- Units are metres, Z is up. A new cube is 2 m wide; `scale` multiplies that.
- `blender_transform` takes `object_names`; most other tools take `object_name`; `blender_mesh`
  takes `name`.
- Object and light rotations are degrees, but the camera `rotation` is radians. Aim cameras with
  `target_location` instead.
- Creating a material does not assign it. Follow with `assign_to_object`.
- Modifiers are named after their type: `bevel_mod`, `boolean_mod`, `decimate_mod`. Ask
  `blender_modifiers(operation="get_modifiers", object_name="Body")` when unsure.
- Use absolute output paths with forward slashes.

## When something fails

- **Success, but nothing there:** no window was open. Start one and repeat the calls.
- **Render is black or empty:** no active camera or no lights. Check with `scene_get_hierarchy`.
- **Wrong step:** `blender_session(operation="undo")` takes back exactly one call.
- **A tool cannot do it:** write bpy with `script_execute`, and print what you need to know.

## Related skills

`autonomous-modeling` for shaping an object and checking its look; `pipeline-automation` for
checking, optimizing and exporting.
