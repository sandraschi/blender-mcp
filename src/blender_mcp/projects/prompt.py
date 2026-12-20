"""Prompt builder: "make a kyoto machiya style house" -> real tool calls in the open window.

A language model (see ``llm.py``) plans the build as a list of calls to this
server's own MCP tools. Every planned call is checked against the tool's real
input schema before it is shown, then the list is stepped through like the
hands-on tour (``stepper.Stepper``): one call per step, each one undo step in
Blender, with Back / Pause / Skip. ``review`` sends a viewport screenshot (vision
models) and the object list back to the model, which may append fix-up steps.

Organic subjects (animals, people, plants) only look right from a text-to-3D
backend (``blender_ai_generate``); without one configured the plan builds a
stylised version from primitives, and the result says so.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import tempfile
from pathlib import Path
from typing import Any

from blender_mcp.projects import depot, llm, session
from blender_mcp.projects.stepper import Stepper, reset_scene

logger = logging.getLogger(__name__)

MAX_STEPS = 40
MAX_FIX_STEPS = 10

# Operations the planner may use, per tool. Parameters are checked against the real schema.
ALLOWED: dict[str, set[str]] = {
    "blender_furniture": {
        "create_room",
        "create_chair",
        "create_table",
        "create_sofa",
        "create_bed",
        "create_cabinet",
        "create_shelf",
        "create_desk",
        "create_stool",
    },
    "blender_mesh": {
        "create_cube",
        "create_plane",
        "create_cylinder",
        "create_sphere",
        "create_cone",
        "create_torus",
        "create_monkey",
        "duplicate_object",
        "delete_object",
    },
    "blender_transform": {"set_location", "set_rotation", "set_scale"},
    "blender_modifiers": {"add_subsurf", "add_bevel", "add_array", "add_solidify", "add_mirror"},
    "blender_materials": {
        "create_wood",
        "create_metal",
        "create_fabric",
        "create_glass",
        "create_ceramic",
        "assign_to_object",
    },
    "blender_lighting": {"create_sun", "create_area", "create_point", "create_spot"},
    "blender_camera": {"create_camera"},
    "blender_ai_generate": {"generate"},
}

_VECTORS = {"location", "scale", "dimensions", "target_location", "base_color", "color", "rotation"}

FURNITURE_STYLES = [
    "modern",
    "contemporary",
    "minimalist",
    "scandinavian",
    "mid_century",
    "classic",
    "traditional",
    "vintage",
    "bohemian",
    "coastal",
    "rustic",
    "farmhouse",
    "industrial",
    "luxury",
]
FURNITURE_MATERIALS = [
    "wood",
    "oak",
    "walnut",
    "pine",
    "metal",
    "black_metal",
    "gold",
    "fabric",
    "linen",
    "leather",
    "glass",
    "plastic",
    "stone",
    "tile",
    "paint",
]

# Structured output: the reply is valid JSON of this shape (operations checked again in _check_step).
PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "say": {"type": "string"},
                    "tool": {"type": "string", "enum": sorted(ALLOWED)},
                    "args": {
                        "type": "object",
                        "properties": {
                            "operation": {"type": "string", "enum": sorted(set().union(*ALLOWED.values()))},
                            "style": {"type": "string", "enum": FURNITURE_STYLES},
                            "material": {"type": "string", "enum": FURNITURE_MATERIALS},
                        },
                        "required": ["operation"],
                        "additionalProperties": True,  # grammar-based servers forbid undeclared keys otherwise
                    },
                },
                "required": ["title", "tool", "args"],
            },
        },
    },
    "required": ["title", "steps"],
}

CATALOGUE = """Units are metres, Z is up, the floor is z=0. Vectors are [x, y, z]; colours are [r, g, b] in 0..1.
Every object needs a unique "name"; later steps refer to it by that name.

blender_furniture (location = floor-centre point; omit dimensions for real-world sizes)
  create_room: name, length (x), width (y), height, window_count, has_door, style - the interior is centred on location:
    a room of length 6 and width 4 at [0, 0, 0] spans x -3..3 and y -2..2; door on the -y wall, windows on +y then +x
  create_chair: name, location, style, material, chair_type dining|office|lounge|armchair|bar
  create_table: name, location, style, material, table_type dining|coffee|side|desk|console
  create_sofa: name, location, style, material, sofa_type loveseat|three_seater|sectional
  create_bed: name, location, style, material, bed_type single|double|queen|king|bunk
  create_cabinet: name, location, style, material, cabinet_type kitchen|wardrobe|bathroom|storage
  create_shelf: name, location, style, material, shelf_type bookshelf|wall|cube
  create_desk / create_stool: name, location, style, material
  style: modern|contemporary|minimalist|scandinavian|mid_century|classic|traditional|vintage|bohemian|coastal|rustic|farmhouse|industrial|luxury
  material: wood|oak|walnut|pine|metal|black_metal|gold|fabric|linen|leather|glass|plastic|stone|tile|paint
  dimensions: [width, depth, height]
blender_mesh (primitives are centred on location; size them with scale, half-extents for create_cube)
  create_cube | create_plane | create_cylinder | create_sphere | create_cone | create_torus | create_monkey: name, location, scale
  duplicate_object: source_name, name ; delete_object: name
blender_transform: set_location (x, y, z) | set_rotation (rotation_x, rotation_y, rotation_z in degrees) | set_scale (scale_x, scale_y, scale_z); object_names = the object's name
blender_modifiers: add_bevel (object_name, width, segments) | add_subsurf (object_name, levels) | add_array (object_name, count, offset) | add_solidify (object_name, thickness) | add_mirror (object_name)
blender_materials: create_wood (name, wood_type oak|walnut|pine|cherry, base_color) | create_metal (name, metal_type gold|silver|copper|steel|aluminum|brass, roughness) | create_fabric (name, fabric_type velvet|cotton|silk|wool|linen, base_color) | create_glass (name, glass_type clear|frosted|tinted) | create_ceramic (name, base_color, roughness)
  assign_to_object: object_name, material_name
blender_lighting: create_sun (light_name, location, energy 1-5) | create_area (light_name, location, energy 100-1000, size) | create_point (light_name, location, energy 50-500)
blender_camera: create_camera (camera_name, location, target_location) - it becomes the scene camera"""

_AI_LINE = (
    "blender_ai_generate: generate (prompt, object_name) - text-to-3D mesh for organic subjects "
    "(animals, people, plants, sculptures); it arrives at the origin about 1 m tall: then set_location / set_scale it"
)

RULES = """Plan the build as JSON only, no prose and no code fences:
{"title": "short title", "steps": [{"title": "3-5 words", "say": "one sentence for the viewer", "tool": "...", "args": {"operation": "...", ...}}]}
Rules:
- 8 to 30 steps, in build order: room or ground first, big pieces, then details, materials, lights, camera last.
- Use only the tools, operations and parameters listed. Give every object a unique name.
- Express the style through layout, proportions, the furniture style and material, and material colours.
- Lay things out so they do not overlap: think about each object's footprint.
- A house or other building means the outside of it: build walls, roof, porch, doors and windows from
  blender_mesh primitives (scaled cubes; tilt roof slabs with set_rotation), not a furnished room.
- Always end with at least one light and one camera aimed at the subject. Inside a room, put the camera
  inside near a corner at eye height (about 1.6 m) and the light below the ceiling."""


BUILD = Stepper("the build")
# What the builder knows besides the steps: the request, the model, notes for the viewer.
META: dict[str, Any] = {"prompt": "", "title": "", "model": None, "notes": [], "planning": False, "reviewing": False}
_plan_lock = asyncio.Lock()
_schemas: dict[str, dict[str, str]] = {}


def snapshot() -> dict[str, Any]:
    return {**BUILD.snapshot(), **META}


async def _param_names() -> dict[str, dict[str, str]]:
    """Real parameters of the allowed tools and their JSON types (from the MCP input schemas)."""
    if not _schemas:
        from fastmcp import Client

        from blender_mcp.app import get_app

        async with Client(get_app()) as client:
            for t in await client.list_tools():
                if t.name in ALLOWED:
                    props = (t.inputSchema or {}).get("properties", {})
                    _schemas[t.name] = {k: _json_type(v) for k, v in props.items()}
    return _schemas


def _ai_backends() -> list[str]:
    try:
        from blender_mcp.handlers.ai_generate_handler import get_backend_status

        return [b["backend"] for b in get_backend_status()["backends"] if b.get("configured")]
    except Exception:
        return []


def _parse_json(text: str) -> Any:
    """The JSON object in a model reply (tolerates fences, prose around it, trailing commas)."""
    text = re.sub(r"<think>[\s\S]*?</think>", "", text)  # reasoning models
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in the reply")
    blob = re.sub(r",\s*([}\]])", r"\1", text[start : end + 1])
    return json.loads(blob)


def _vec(v: Any) -> list[float] | None:
    if isinstance(v, int | float):
        return [float(v)] * 3
    if isinstance(v, list | tuple) and len(v) >= 3:
        try:
            return [float(x) for x in v[:3]]
        except (TypeError, ValueError):
            return None
    return None


def _required(tool: str, op: str) -> tuple[str, ...]:
    """Arguments without which the call can only fail."""
    if op == "assign_to_object":
        return ("object_name", "material_name")
    if tool == "blender_modifiers":
        return ("object_name",)
    if tool == "blender_transform":
        return ("object_names",)
    if op == "duplicate_object":
        return ("source_name", "name")
    if op == "delete_object":
        return ("name",)
    return ()


# Models like to apply one material or modifier to several objects in one step.
_MULTI_KEYS = ("object_names", "objects", "targets", "object_name")


def _json_type(prop: dict[str, Any]) -> str:
    """number, integer, boolean, string, array or object; nullable unions give the non-null type."""
    if prop.get("type"):
        return str(prop["type"])
    types = [a.get("type") for a in prop.get("anyOf", []) if a.get("type") not in (None, "null")]
    return str(types[0]) if len(types) == 1 else ""


def _coerce(v: Any, ptype: str | None) -> Any:
    """Fit a value to the parameter's type (models send [6, 3] for a size, "2" for a count); None drops it."""
    if ptype in ("number", "integer"):
        if isinstance(v, list | tuple):
            nums = [x for x in v if isinstance(x, int | float)]
            v = max(nums) if nums else None
        if isinstance(v, str):
            try:
                v = float(v)
            except ValueError:
                return None
        if isinstance(v, bool) or not isinstance(v, int | float):
            return None
        return round(v) if ptype == "integer" else float(v)
    if ptype == "boolean" and not isinstance(v, bool):
        return str(v).strip().lower() in ("true", "1", "yes")
    if ptype == "string" and not isinstance(v, str):
        return None if isinstance(v, dict | list) else str(v)
    return v


def _check_step(raw: Any, params: dict[str, Any], ai_ok: bool) -> tuple[list[dict[str, Any]], str | None]:
    """A planned step made safe to run (one call per object), or the reason it was dropped."""
    if not isinstance(raw, dict):
        return [], "not an object"
    tool = str(raw.get("tool", ""))
    args = raw.get("args")
    if not isinstance(args, dict):  # flat form: {"tool": ..., "operation": ..., "name": ...}
        args = {k: v for k, v in raw.items() if k not in ("tool", "title", "say", "args")}
    op = str(args.get("operation", ""))
    if tool not in ALLOWED or op not in ALLOWED[tool]:
        return [], f"{tool}.{op} is not available"
    if tool == "blender_ai_generate" and not ai_ok:
        return [], "text-to-3D is not configured"
    if op == "assign_to_object" or tool == "blender_modifiers":
        names = next((args[k] for k in _MULTI_KEYS if isinstance(args.get(k), list)), None)
        if names:
            out: list[dict[str, Any]] = []
            for n in names:
                one = {k: v for k, v in args.items() if k not in _MULTI_KEYS}
                part, why = _check_step({**raw, "args": {**one, "object_name": str(n)}}, params, ai_ok)
                if why:
                    return [], why
                out += part
            for i, s in enumerate(out):
                s["title"] = f"{s['title']} ({i + 1}/{len(out)})"
            return out, None
    if tool == "blender_transform":  # models write transforms like every other tool: translate
        args = dict(args)
        if "object_names" not in args and args.get("object_name"):
            args["object_names"] = [str(args.pop("object_name"))]
        for vec_key, prefix in (("location", ""), ("rotation", "rotation_"), ("scale", "scale_")):
            vec = _vec(args.pop(vec_key, None))
            if vec is not None:
                args.update({f"{prefix}{axis}": v for axis, v in zip("xyz", vec, strict=True)})
    known = params.get(tool, set())
    clean: dict[str, Any] = {"operation": op}
    for k, v in args.items():
        if k == "operation" or k not in known:
            continue
        if k in _VECTORS:
            vec = _vec(v)
            if vec is None:
                continue
            clean[k] = vec
        else:
            ptype = known.get(k) if isinstance(known, dict) else None
            v = _coerce(v, ptype)
            if v is None:
                continue
            clean[k] = v
    if tool == "blender_transform" and isinstance(clean.get("object_names"), str):
        clean["object_names"] = [clean["object_names"]]
    if tool == "blender_furniture":  # servers without structured output can still invent values
        if clean.get("style") not in (None, *FURNITURE_STYLES):
            clean["style"] = "minimalist"
        if clean.get("material") not in (None, *FURNITURE_MATERIALS):
            clean["material"] = "wood"
    missing = [k for k in _required(tool, op) if not clean.get(k)]
    if missing:
        return [], f"{op} without {', '.join(missing)}"
    title = str(raw.get("title") or f"{op.replace('_', ' ')}").strip()[:60]
    say = str(raw.get("say") or "").strip()[:200]
    return [{"title": title, "say": say, "tool": tool, "args": clean}], None


def _fit_to_room(steps: list[dict[str, Any]]) -> list[str]:
    """Keep furniture, lights and the camera inside a planned room (models misjudge its bounds).

    create_room centres the interior on its location: x spans length, y spans width.
    """
    room = next((s["args"] for s in steps if s["args"].get("operation") == "create_room"), None)
    if room is None:
        return []
    cx, cy, _ = room.get("location") or [0.0, 0.0, 0.0]
    hx, hy = float(room.get("length", 4.0)) / 2, float(room.get("width", 4.0)) / 2
    height = float(room.get("height", 2.7))
    moved = []
    for s in steps:
        a = s["args"]
        op = a.get("operation", "")
        if op == "create_room":
            continue
        if s["tool"] == "blender_furniture" or (s["tool"] == "blender_mesh" and op.startswith("create_")):
            key, margin, zlim = "location", 0.4, None
        elif s["tool"] == "blender_lighting" and op != "create_sun":
            key, margin, zlim = "location", 0.3, (0.5, height - 0.2)
        elif s["tool"] == "blender_camera":
            key, margin, zlim = "location", 0.3, (1.0, height - 0.3)
        else:
            continue
        loc = a.get(key)
        if not loc:
            continue
        new = [
            min(max(loc[0], cx - hx + margin), cx + hx - margin),
            min(max(loc[1], cy - hy + margin), cy + hy - margin),
            loc[2] if zlim is None else min(max(loc[2], zlim[0]), zlim[1]),
        ]
        if [round(v, 3) for v in new] != [round(v, 3) for v in loc]:
            a[key] = [round(v, 2) for v in new]
            moved.append(a.get("name") or a.get("light_name") or a.get("camera_name") or s["title"])
    return [f"Moved inside the room: {', '.join(moved)}."] if moved else []


def _ensure_light_and_camera(steps: list[dict[str, Any]]) -> list[str]:
    """Plans from small models forget these; without them the scene renders black."""
    notes = []
    if not any(s["tool"] == "blender_lighting" for s in steps):
        steps.append(
            {
                "title": "Sun",
                "say": "A sun, added because the plan had no light.",
                "tool": "blender_lighting",
                "args": {"operation": "create_sun", "light_name": "Prompt Sun", "location": [4, -4, 8], "energy": 3},
            }
        )
        notes.append("Added a sun: the plan had no light.")
    if not any(s["tool"] == "blender_camera" for s in steps):
        steps.append(
            {
                "title": "Camera",
                "say": "A camera on the scene, added because the plan had none.",
                "tool": "blender_camera",
                "args": {
                    "operation": "create_camera",
                    "camera_name": "Prompt Cam",
                    "location": [7, -7, 5],
                    "target_location": [0, 0, 1],
                },
            }
        )
        notes.append("Added a camera: the plan had none.")
    return notes


async def _ask_for_steps(cfg: llm.LLMConfig, system: str, user: str, image: bytes | None = None) -> dict[str, Any]:
    """Ask, parse, and once more with the parse error if the reply was not JSON."""
    reply = await llm.chat(cfg, system, user, image_png=image, json_schema=PLAN_SCHEMA)
    try:
        return _parse_json(reply)
    except (ValueError, json.JSONDecodeError) as e:
        logger.info("planner reply was not JSON (%s), asking again", e)
        logger.debug("unparsable reply: %s", reply[:2000])
        retry = f"{user}\n\nYour last reply could not be parsed ({e}). Reply with the JSON object only."
        reply = await llm.chat(cfg, system, retry, json_schema=PLAN_SCHEMA)
        try:
            return _parse_json(reply)
        except (ValueError, json.JSONDecodeError) as e2:
            raise depot.DepotError(f"The model did not return a usable plan: {e2}", status=502) from e2


async def plan(
    prompt: str, llm_req: dict[str, Any] | None = None, keep_scene: bool = False, force: bool = False
) -> dict[str, Any]:
    """Plan the build for ``prompt`` and get the window ready to step through it."""
    prompt = (prompt or "").strip()
    if not prompt:
        raise depot.DepotError("Describe what to build.", status=400)
    if BUILD.state["running"] or _plan_lock.locked():
        raise depot.DepotError("A build is running or being planned; pause it first.", status=409)
    async with _plan_lock:
        cfg = await llm.resolve(llm_req)
        # Scene first: a 409 for unsaved changes should come before a minute of planning.
        if keep_scene:
            await session.start()
            if not (await session.status())["bridge"]:
                raise depot.DepotError("Blender is still starting; try again in a few seconds.", status=409)
        else:
            await reset_scene(force, "the build")
        META.update(prompt=prompt, title="", model=cfg.public(), notes=[], planning=True)
        BUILD.steps = []
        BUILD.mark_ready()
        try:
            backends = _ai_backends()
            catalogue = CATALOGUE + ("\n" + _AI_LINE if backends else "")
            organic_note = (
                ""
                if backends
                else "\nThere is no text-to-3D backend: build animals or people stylised from primitives."
            )
            data = await _ask_for_steps(
                cfg, f"You build Blender scenes with tools.\n\n{catalogue}\n\n{RULES}", prompt + organic_note
            )
            params = await _param_names()
            steps, notes = [], []
            for raw in (data.get("steps") or [])[:MAX_STEPS]:
                s, why = _check_step(raw, params, bool(backends))
                if s:
                    steps.extend(s)
                else:
                    notes.append(f"Dropped a step ({why}).")
            if not steps:
                raise depot.DepotError("The model's plan had no usable steps; try rewording.", status=502)
            notes += _ensure_light_and_camera(steps)
            notes += _fit_to_room(steps)
            if not backends:
                notes.append(
                    "No text-to-3D backend is configured, so organic shapes are built from primitives. "
                    "Set TRIPO_API_KEY, RODIN_API_KEY or HUNYUAN3D_API_KEY for real meshes."
                )
            BUILD.steps = steps
            BUILD.mark_ready()
            META.update(title=str(data.get("title") or prompt)[:80], notes=notes)
        finally:
            META["planning"] = False
    return snapshot()


_SCENE_CODE = """
import json, bpy
objs = []
for o in bpy.context.scene.objects:
    d = o.dimensions
    objs.append({"name": o.name, "type": o.type, "loc": [round(v, 2) for v in o.location],
                 "size": [round(v, 2) for v in d]})
print("SESSION_RESULT:" + json.dumps({"objects": objs[:80]}))
"""


async def review(llm_req: dict[str, Any] | None = None) -> dict[str, Any]:
    """Show the model what was built (screenshot if it has vision) and append its fix-up steps."""
    if BUILD.state["running"] or _plan_lock.locked():
        raise depot.DepotError("Pause the build first.", status=409)
    if not BUILD.state["prepared"] or BUILD.state["next"] == 0:
        raise depot.DepotError("Build some steps first.", status=409)
    async with _plan_lock:
        cfg = await llm.resolve(llm_req or {})
        META["reviewing"] = True
        try:
            scene = await asyncio.to_thread(session._bridge_exec, _SCENE_CODE, 10)
            if not scene or "objects" not in scene:
                raise depot.DepotError("Could not read the scene from Blender.", status=502)
            image = None
            if cfg.vision:
                image = await _viewport_png()
            done = [s["title"] for s in BUILD.steps[: BUILD.state["next"]]]
            user = (
                f'The request was: "{META["prompt"]}".\nSteps done: {", ".join(done)}.\n'
                f"Objects (location and size in metres): {json.dumps(scene['objects'])}\n"
                + ("The image is the current viewport.\n" if image else "")
                + f"Find what is wrong or missing (overlaps, floating or misplaced objects, missing pieces, style). "
                f'Reply with {{"title": "...", "steps": [...]}} holding at most {MAX_FIX_STEPS} fix-up steps, '
                f"or an empty steps list if it is fine. Fix existing objects by name with blender_transform."
            )
            system = f"You review and fix Blender scenes built with tools.\n\n{CATALOGUE}"
            try:
                data = await _ask_for_steps(cfg, system, user, image)
            except depot.DepotError:
                if image is None:
                    raise
                data = await _ask_for_steps(cfg, system, user)  # server without image support
            params = await _param_names()
            added, notes = [], []
            for raw in (data.get("steps") or [])[:MAX_FIX_STEPS]:
                s, why = _check_step(raw, params, bool(_ai_backends()))
                if s:
                    added.extend(s)
                else:
                    notes.append(f"Dropped a fix-up step ({why}).")
            # Fix-ups go right after what was built; steps not run yet are dropped (the review replaces them).
            BUILD.steps = BUILD.steps[: BUILD.state["next"]] + added
            msg = f"Review added {len(added)} step(s)." if added else "Review found nothing to fix."
            META["notes"] = [*META["notes"], msg, *notes]
        finally:
            META["reviewing"] = False
    return snapshot()


_SHOT_CODE = """
import json, os, bpy
path = {path!r}
if os.path.exists(path):
    os.remove(path)
for _w in bpy.context.window_manager.windows:
    for _a in _w.screen.areas:
        if _a.type == "VIEW_3D":
            _a.spaces.active.shading.type = "MATERIAL"
            if bpy.context.scene.camera:  # judge the build as framed, not from wherever the view was
                _a.spaces.active.region_3d.view_perspective = "CAMERA"
            _a.tag_redraw()
            with bpy.context.temp_override(window=_w, screen=_w.screen, area=_a):
                bpy.ops.screen.screenshot_area(filepath=path)
            break
    break
if os.path.exists(path):
    img = bpy.data.images.load(path)
    w, h = img.size
    if max(w, h) > 768:
        img.scale(int(w * 768 / max(w, h)), int(h * 768 / max(w, h)))
        img.save()
    bpy.data.images.remove(img)
print("SESSION_RESULT:" + json.dumps({{"saved": os.path.exists(path)}}))
"""


async def _viewport_png() -> bytes | None:
    """The 3D viewport as PNG (Material Preview), or None; changes nothing in the scene."""
    path = str(Path(tempfile.gettempdir()) / "blender_mcp_prompt_review.png")
    res = await asyncio.to_thread(session._bridge_exec, _SHOT_CODE.format(path=path), 20)
    if not res or not res.get("saved"):
        logger.info("review screenshot failed: %s", res)
        return None
    return Path(path).read_bytes()
