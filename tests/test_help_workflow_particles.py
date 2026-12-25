"""blender_help must describe the real tools, blender_workflow must not hide errors, particle settings must arrive."""

import asyncio
import json
import re
from unittest.mock import AsyncMock

import pytest
from fastmcp import Client

import blender_mcp.server as srv


def call(tool: str, **kwargs) -> str:
    async def run():
        async with Client(srv.app) as client:
            return (await client.call_tool(tool, kwargs)).content[0].text

    return asyncio.run(run())


def registered() -> set[str]:
    async def run():
        return {t.name for t in await srv.app.list_tools()}

    return asyncio.run(run())


# --- blender_help ---------------------------------------------------------


def test_list_tools_is_exactly_the_registered_tools():
    listed = set(re.findall(r"^  - (\w+)", call("blender_help", operation="list_tools"), re.M))
    assert listed == registered()


def test_every_tool_has_a_category():
    assert "Other (" not in call("blender_help", operation="categories")


def test_tool_info_shows_parameters_and_operations():
    text = call("blender_help", operation="tool_info", tool_name="blender_scene")
    assert "clear_scene" in text
    assert "light_type" in text


def test_search_finds_the_tool_that_has_an_operation():
    assert "blender_mesh" in call("blender_help", operation="search", query="create_torus")


@pytest.mark.parametrize(
    "args", [{}, {"detail_level": "brief"}, {"category": "modeling"}, {"function_name": "blender_mesh"}]
)
def test_help_names_real_tools(args):
    text = call("blender_help", operation="help", **args)
    assert "blender_mesh" in text or args == {"detail_level": "brief"}
    assert "vanity" not in text.lower()


# --- blender_workflow -----------------------------------------------------


def run_steps(*steps, **kwargs):
    return json.loads(call("blender_workflow", operation="execute", steps=list(steps), **kwargs))


HELP = {"tool": "blender_help", "operation": "categories"}


@pytest.mark.parametrize(
    "bad",
    [
        {"tool": "blender_particles", "operation": "no_such_operation"},
        {"tool": "blender_particles", "operation": "create_particle_system"},  # object_name missing
        {"tool": "blender_help", "operation": "tool_info", "tool_name": "nope"},
    ],
)
def test_a_step_whose_tool_returned_an_error_stops_the_workflow(bad):
    reply = run_steps(HELP, bad, HELP)
    assert reply["success"] is False
    assert reply["step"] == 2
    assert len(reply["results"]) == 1


def test_continuing_after_an_error_still_reports_it():
    reply = run_steps({"tool": "blender_particles", "operation": "nope"}, HELP, stop_on_error=False)
    assert reply["success"] is False
    assert reply["failed_steps"] == [1]
    assert len(reply["results"]) == 2


@pytest.mark.parametrize(
    ("result", "failed"),
    [
        ("Created cube 'Error'", False),
        ("Error in blender_mesh(join): boom", True),
        ("object_name parameter required", True),
        ({"status": "ERROR", "error": "Object not found"}, True),
        ('{"success": false, "message": "no"}', True),
        ('{"status": "SUCCESS"}', False),
        ("**Status:** ERROR", True),
        ("**Status:** CRITICAL", False),  # a finding about the model, not a failed call
    ],
)
def test_step_error(result, failed):
    from blender_mcp.tools.workflow.workflow_tools import step_error

    assert bool(step_error(result)) is failed


# --- blender_particles ----------------------------------------------------


@pytest.fixture
def scripts(monkeypatch):
    from blender_mcp.handlers import particle_handler

    sent: list[str] = []

    async def execute_script(script, *args, **kwargs):
        sent.append(script)
        return "{'status': 'SUCCESS'}"

    executor = AsyncMock()
    executor.execute_script = execute_script
    monkeypatch.setattr(particle_handler, "_executor", executor)
    return sent


def test_particle_settings_reach_blender(scripts):
    call(
        "blender_particles",
        operation="create_particle_system",
        object_name="Cube",
        particle_count=77,
        start_frame=5,
        end_frame=66,
        particle_size=0.33,
    )
    for expected in ("count = 77", "frame_start = 5", "frame_end = 66", "particle_size = 0.33"):
        assert expected in scripts[0]


def test_every_documented_particle_operation_sends_a_script_that_compiles(scripts):
    async def description():
        return (await srv.app.get_tool("blender_particles")).description

    operations = re.findall(r"^\s*- (\w+): ", asyncio.run(description()), re.M)
    assert len(operations) >= 6
    for operation in operations:
        scripts.clear()
        reply = call("blender_particles", operation=operation, object_name="Cube")
        assert "Unknown" not in reply, reply
        assert scripts, operation
        compile(scripts[0], operation, "exec")
        assert "SMOKE'" not in scripts[0]


def test_vrm_template_asks_for_the_file_before_clearing_the_scene():
    assert "filepath" in call("blender_workflow", operation="execute", template="vrm_import")


def test_template_params_only_reach_steps_that_have_them():
    reply = json.loads(
        call("blender_workflow", operation="execute", template="vrm_import", params={"filepath": "C:/missing.vrm"})
    )
    assert reply["step"] == 2, reply  # clearing worked, the import of a missing file is what fails
