"""Transform, UV, mesh-edit, modifier and validation calls must send Blender a script that compiles and does the job."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from fastmcp import Client

import blender_mcp.server as srv


@pytest.fixture
def scripts(monkeypatch):
    """Capture every script sent to Blender."""
    from blender_mcp.handlers import (
        mesh_edit_handler,
        modifier_handler,
        transform_handler,
        uv_handler,
        validation_handler,
    )

    sent: list[str] = []

    async def execute_script(script, *args, **kwargs):
        sent.append(script)
        return "{'status': 'SUCCESS'}"

    async def execute_bpy_script(script, **kwargs):
        sent.append(script)
        return {"success": True, "output": ""}

    for module in (modifier_handler, transform_handler, uv_handler, validation_handler):
        executor = AsyncMock()
        executor.execute_script = execute_script
        monkeypatch.setattr(module, "_executor", executor)
    monkeypatch.setattr(mesh_edit_handler, "execute_bpy_script", execute_bpy_script)
    return sent


def call(tool: str, **kwargs) -> str:
    async def run():
        async with Client(srv.app) as client:
            return (await client.call_tool(tool, kwargs)).content[0].text

    return asyncio.run(run())


@pytest.mark.parametrize(
    "tool, kwargs",
    [
        ("blender_transform", {"operation": op, "object_names": "Cube"})
        for op in (
            "set_location",
            "set_rotation",
            "set_scale",
            "translate",
            "rotate",
            "scale",
            "apply_transform",
            "reset_transform",
        )
    ]
    + [
        ("blender_uv", {"operation": op, "object_name": "Cube"})
        for op in ("unwrap", "smart_project", "cube_project", "cylinder_project", "sphere_project")
    ]
    + [
        ("blender_mesh", {"operation": op, "name": "Cube", "source_name": "Cube", "join_names": ["Cube", "Other"]})
        for op in (
            "extrude",
            "inset",
            "bevel_modifier",
            "subdivide",
            "merge_vertices",
            "delete_faces",
            "join",
            "separate_loose",
            "triangulate",
        )
    ]
    + [("blender_modifiers", {"operation": "get_modifiers", "object_name": "Cube"})]
    + [
        ("blender_validation", {"operation": op, "object_name": "Cube"})
        for op in (
            "validate_avatar",
            "validate_model",
            "check_polycount",
            "check_materials",
            "check_rigging",
            "check_transforms",
            "check_textures",
        )
    ],
    ids=lambda v: v if isinstance(v, str) else v["operation"],
)
def test_call_sends_a_script_that_compiles(scripts, tool, kwargs):
    reply = call(tool, **kwargs)
    assert scripts, reply
    for script in scripts:
        compile(script, "<sent to Blender>", "exec")
    assert "rror" not in reply and "failed" not in reply


def test_rotation_is_given_in_degrees(scripts):
    call("blender_transform", operation="set_rotation", object_names="Cube", rotation_x=90)
    assert "1.5707" in scripts[0] and "rotation_euler" in scripts[0]


def test_get_modifiers_has_no_type_filter_by_default(scripts):
    call("blender_modifiers", operation="get_modifiers", object_name="Cube")
    assert "'None'" not in scripts[0]


def test_validation_looks_at_the_named_object(scripts):
    call("blender_validation", operation="check_polycount", object_name="Mug", polycount_limit=100)
    assert "'Mug'" in scripts[0]


def test_no_tool_asks_the_client_for_ctx():
    async def run():
        async with Client(srv.app) as client:
            return [t.name for t in await client.list_tools() if "ctx" in t.inputSchema.get("properties", {})]

    assert asyncio.run(run()) == []
