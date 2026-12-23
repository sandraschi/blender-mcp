---
name: pipeline-automation
description: Use when preparing, checking, optimizing, converting or exporting Blender assets for Unity, Unreal, VRChat, Resonite, the web or 3D printing, or when processing many files or objects in one go.
---

# Pipeline Automation

Order matters: apply transforms, reduce, unwrap, check, export, then import the exported file and
look at it. Exporting first and checking later ships the mistakes.

Work in an open window (`blender_session(operation="start")`) or do the whole job in one
`script_execute` call; separate calls without a window share nothing (see `blender-expert`).

## One asset

The scene holds a mesh named `Prop`:

```python
blender_transform(operation="apply_transform", object_names="Prop")
blender_modifiers(operation="add_decimate", object_name="Prop")
blender_modifiers(operation="apply_modifier", object_name="Prop", modifier_name="decimate_mod")
blender_uv(operation="smart_project", object_name="Prop", margin=0.02)
blender_validation(operation="validate_model", object_name="Prop")
blender_validation(operation="check_polycount", object_name="Prop", polycount_limit=5000)
blender_export(operation="export_glb", output_path="C:/work/prop.glb", object_names=["Prop"])
```

- Decimate halves the face count (ratio 0.5, fixed). Repeat it, or use `script_execute` for another
  ratio. Skip it when the count is already within budget.
- `apply_transform` also moves the object's origin to the world origin.
- `smart_project` replaces existing UVs. Skip it for assets that already have a texture layout.

Prove the file: import it into an empty scene, after saving anything the user still needs.

```python
blender_scene(operation="clear_scene")
blender_import(operation="import_gltf", filepath="C:/work/prop.glb")
scene_get_hierarchy()
```

## Which export

| Target | Call |
|---|---|
| Web, Resonite, three.js | `blender_export`, `export_glb` |
| Unity | `blender_export`, `export_unity` |
| Unreal | `blender_export`, `export_unreal` |
| VRChat | `blender_export_presets`, `export_with_preset`, `platform="VRCHAT"` (FBX) |
| VRM avatar | `blender_export`, `export_vrm`; needs the VRM add-on in Blender |
| 3D printing | `blender_export`, `export_stl`, after `check_manifold` passes |
| Studio pipelines | `blender_export`, `export_usd` |

VR avatars: `blender_validation(operation="validate_avatar", object_name="Body", target_platform="vrchat")`
reports triangles, materials, bones, transforms and textures. Current limits per platform:
`blender_export_presets(operation="get_platform_presets")`.

## Many at once

- **Objects in the open scene:**
  `blender_batch(operation="export", output_dir="C:/work/batch", name_pattern="Prop", export_format="glb")`
  writes one file for each mesh whose name contains the pattern.
- **Images in a folder:**
  `blender_batch(operation="resize", input_dir="C:/work/textures", output_dir="C:/work/small", width=1024, height=1024)`
- **Files in a folder:** one `script_execute` that loops: empty the scene, import, process, export,
  print one line per file. Try it on two files before running all of them.
- **Long renders and bakes:** `blender_jobs` with `operation="submit"` and a script returns a job
  id at once; ask for it later with `operation="status"`.

Write to a new folder. Never overwrite the source files. Report how many files went in, how many
came out, and which failed.
