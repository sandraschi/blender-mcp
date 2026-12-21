"""The Material Store catalogue: every procedural material the handlers can build.

One entry per preset of `handlers/material_handler.py`. The webapp lists these,
shows a preview rendered by Blender (`scripts/render_material_previews.py`, shipped
as one sprite sheet, `webapp/frontend/public/material-previews.webp` + `.json`), and
applies one to the objects selected in the open Blender window.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class CatalogMaterial:
    id: str
    name: str  # also the Blender material name
    category: str
    kind: str  # handler family: metal, wood, stone, glass, ceramic, leather, fabric
    args: dict[str, Any] = field(default_factory=dict)

    def public(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "category": self.category, "kind": self.kind}


def _m(kind: str, category: str, preset: str, label: str, **extra: Any) -> CatalogMaterial:
    return CatalogMaterial(
        id=f"{kind}-{preset.replace('_', '-')}",
        name=label,
        category=category,
        kind=kind,
        args={f"{kind}_type": preset, **extra},
    )


CATALOG: tuple[CatalogMaterial, ...] = (
    _m("metal", "Metal", "gold", "Gold"),
    _m("metal", "Metal", "silver", "Silver"),
    _m("metal", "Metal", "copper", "Copper"),
    _m("metal", "Metal", "brass", "Brass"),
    _m("metal", "Metal", "iron", "Iron"),
    _m("metal", "Metal", "aluminum", "Aluminium"),
    _m("metal", "Metal", "chrome", "Chrome"),
    _m("wood", "Wood", "oak", "Oak"),
    _m("wood", "Wood", "mahogany", "Mahogany"),
    _m("wood", "Wood", "pine", "Pine"),
    _m("wood", "Wood", "walnut", "Walnut"),
    _m("wood", "Wood", "cherry", "Cherry"),
    _m("wood", "Wood", "maple", "Maple"),
    # Colours are linear (what Blender stores): 0.35 already renders as a light grey.
    _m("stone", "Stone", "marble", "Marble"),
    _m("stone", "Stone", "granite", "Granite", base_color=(0.25, 0.23, 0.22), roughness=0.3, polish=0.6),
    _m("stone", "Stone", "slate", "Slate", base_color=(0.06, 0.07, 0.08), roughness=0.65, polish=0.0),
    _m("stone", "Stone", "sandstone", "Sandstone", base_color=(0.55, 0.36, 0.18), roughness=0.85, polish=0.0),
    _m("stone", "Stone", "limestone", "Limestone", base_color=(0.7, 0.66, 0.55), roughness=0.6, polish=0.0),
    _m("stone", "Stone", "onyx", "Onyx", base_color=(0.01, 0.01, 0.012), roughness=0.1, polish=0.8),
    _m("glass", "Glass", "clear_glass", "Clear Glass"),
    _m("glass", "Glass", "frosted_glass", "Frosted Glass"),
    _m("glass", "Glass", "stained_glass", "Stained Glass", color=(0.05, 0.2, 0.6)),
    _m("ceramic", "Ceramic", "porcelain", "Porcelain"),
    _m(
        "ceramic",
        "Ceramic",
        "terracotta",
        "Terracotta",
        base_color=(0.5, 0.15, 0.06),
        roughness=0.8,
        glaze_strength=0.0,
    ),
    _m(
        "ceramic",
        "Ceramic",
        "earthenware",
        "Earthenware",
        base_color=(0.35, 0.2, 0.1),
        roughness=0.5,
        glaze_strength=0.5,
    ),
    _m("ceramic", "Ceramic", "stoneware", "Stoneware", base_color=(0.3, 0.3, 0.28), roughness=0.45, glaze_strength=0.4),
    _m("leather", "Leather", "leather", "Leather"),
    _m(
        "leather",
        "Leather",
        "suede",
        "Suede",
        base_color=(0.25, 0.12, 0.05),
        roughness=0.95,
        sheen=0.6,
        specular=0.2,
        wear_amount=0.1,
    ),
    _m(
        "leather",
        "Leather",
        "patent_leather",
        "Patent Leather",
        base_color=(0.005, 0.005, 0.005),
        roughness=0.05,
        specular=0.9,
        wear_amount=0.0,
    ),
    _m("fabric", "Fabric", "velvet", "Velvet", base_color=(0.25, 0.01, 0.03)),
    _m("fabric", "Fabric", "silk", "Silk", base_color=(0.6, 0.45, 0.25), roughness=0.3),
    _m("fabric", "Fabric", "cotton", "Cotton", base_color=(0.7, 0.7, 0.68), weave_scale=60.0),
    _m("fabric", "Fabric", "linen", "Linen", base_color=(0.45, 0.38, 0.27), weave_scale=40.0),
    _m("fabric", "Fabric", "wool", "Wool", base_color=(0.15, 0.16, 0.2), roughness=0.95),
    _m("fabric", "Fabric", "satin", "Satin", base_color=(0.03, 0.05, 0.25), roughness=0.25),
    _m("fabric", "Fabric", "brocade", "Brocade", base_color=(0.35, 0.2, 0.04)),
)

_BY_ID = {m.id: m for m in CATALOG}


def get(material_id: str) -> CatalogMaterial | None:
    return _BY_ID.get(material_id)


_ASSIGN_CODE = """
import json, bpy
mat = bpy.data.materials.get({name!r})
sel = [o for o in bpy.context.view_layer.objects if o.select_get() and hasattr(o.data, "materials")]
for o in sel:
    if o.data.materials:
        o.data.materials[0] = mat
    else:
        o.data.materials.append(mat)
if sel:
    bpy.ops.ed.undo_push(message="MCP: apply material " + mat.name)
print("SESSION_RESULT:" + json.dumps({{"exists": mat is not None, "assigned": [o.name for o in sel]}}))
"""

_EXISTS_CODE = """
import json, bpy
print("SESSION_RESULT:" + json.dumps({{"exists": {name!r} in bpy.data.materials}}))
"""


async def apply(material_id: str) -> dict[str, Any]:
    """Create the material in the open Blender window (once) and put it on the selected objects.

    Raises LookupError for an unknown id and RuntimeError when no window is reachable.
    An existing material of that name is reused: recreating it would strip it from
    every object that already wears it.
    """
    import asyncio

    from blender_mcp.projects import session

    m = get(material_id)
    if m is None:
        raise LookupError(f"Unknown material: {material_id}")
    state = await asyncio.to_thread(session._bridge_exec, _EXISTS_CODE.format(name=m.name), 10)
    if not state or "error" in state:
        raise RuntimeError("No Blender window to apply it in. Start Blender from the dashboard first.")
    created = False
    if not state.get("exists"):
        await creator(m.kind)(name=m.name, **m.args)
        created = True
    done = await asyncio.to_thread(session._bridge_exec, _ASSIGN_CODE.format(name=m.name), 15)
    if not done or "error" in done or not done.get("exists"):
        raise RuntimeError(f"Blender did not take the material: {(done or {}).get('error', 'no reply')}")
    return {"id": m.id, "material": m.name, "created": created, "assigned": done["assigned"]}


def creator(kind: str) -> Callable[..., Awaitable[str]]:
    """The handler that builds a material of this family (imported lazily: it pulls in the executor)."""
    from blender_mcp.handlers import material_handler as mh

    return {
        "metal": mh.create_metal_material,
        "wood": mh.create_wood_material,
        "stone": mh.create_stone_material,
        "glass": mh.create_glass_material,
        "ceramic": mh.create_ceramic_material,
        "leather": mh.create_leather_material,
        "fabric": mh.create_fabric_material,
    }[kind]
