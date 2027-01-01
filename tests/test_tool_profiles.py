"""Tests for tool profiles and surface filtering."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest

from blender_mcp.tool_surface import (
    MINIMAL_TOOLS,
    PROFILES,
    READONLY_TOOLS,
    active_profile,
    filter_tools,
)


def test_profiles_constant():
    assert PROFILES == {"full", "minimal", "readonly"}


def test_active_profile_default_is_full(monkeypatch):
    monkeypatch.delenv("BLENDER_MCP_TOOL_PROFILE", raising=False)
    assert active_profile() == "full"


@pytest.mark.parametrize("value", ["minimal", "readonly", "full", " MINIMAL "])
def test_active_profile_reads_env(monkeypatch, value):
    monkeypatch.setenv("BLENDER_MCP_TOOL_PROFILE", value)
    assert active_profile() == value.strip().lower()


def test_active_profile_unknown_falls_back_to_full_with_warning(monkeypatch, caplog):
    monkeypatch.setenv("BLENDER_MCP_TOOL_PROFILE", "bogus-profile")
    with caplog.at_level(logging.WARNING, logger="blender_mcp.tool_surface"):
        assert active_profile() == "full"
    assert "bogus-profile" in caplog.text
    assert "falling back to 'full'" in caplog.text


def test_allowlists_are_explicit_and_curated():
    assert isinstance(MINIMAL_TOOLS, tuple)
    assert isinstance(READONLY_TOOLS, tuple)
    assert 12 <= len(MINIMAL_TOOLS) <= 20
    assert len(set(MINIMAL_TOOLS)) == len(MINIMAL_TOOLS)
    assert len(set(READONLY_TOOLS)) == len(READONLY_TOOLS)


def test_filter_tools_full_passthrough_and_allowlist_filtering():
    names = ["blender_mesh", "not_a_tool", "blender_status", "blender_render", "server_info"]
    assert filter_tools(names, "full") == names
    assert filter_tools(names, "minimal") == [
        "blender_mesh",
        "blender_status",
        "blender_render",
        "server_info",
    ]
    assert filter_tools(names, "readonly") == ["blender_status", "server_info"]


def test_filter_tools_unknown_profile_falls_back_to_full(caplog):
    names = ["blender_mesh", "blender_status"]
    with caplog.at_level(logging.WARNING, logger="blender_mcp.tool_surface"):
        assert filter_tools(names, "nope") == names
    assert "falling back to 'full'" in caplog.text


def test_allowlist_names_are_real_registered_tools():
    from blender_mcp.app import get_app

    names = {tool.name for tool in asyncio.run(get_app().list_tools())}
    missing_minimal = set(MINIMAL_TOOLS) - names
    missing_readonly = set(READONLY_TOOLS) - names
    assert not missing_minimal, f"Unknown MINIMAL_TOOLS: {sorted(missing_minimal)}"
    assert not missing_readonly, f"Unknown READONLY_TOOLS: {sorted(missing_readonly)}"


def test_minimal_profile_registers_only_minimal_tools_in_subprocess():
    repo_root = Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    env["BLENDER_MCP_TOOL_PROFILE"] = "minimal"
    env["PYTHONPATH"] = os.pathsep.join([str(repo_root / "src"), env.get("PYTHONPATH", "")])
    code = (
        "import asyncio, json\n"
        "from blender_mcp.app import get_app\n"
        "async def main():\n"
        "    names = sorted(t.name for t in await get_app().list_tools())\n"
        "    print('TOOLS_JSON=' + json.dumps(names))\n"
        "asyncio.run(main())\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(repo_root),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout[-2000:]}\nstderr={proc.stderr[-2000:]}"
    marker = next((line for line in proc.stdout.splitlines() if line.startswith("TOOLS_JSON=")), None)
    assert marker is not None, f"missing TOOLS_JSON marker in stdout: {proc.stdout[-2000:]}"
    names = json.loads(marker.removeprefix("TOOLS_JSON="))
    assert set(names) == set(MINIMAL_TOOLS)
    assert len(names) == len(MINIMAL_TOOLS)
