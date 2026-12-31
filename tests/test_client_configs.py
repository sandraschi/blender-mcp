"""Pure-function tests for blender_mcp.client_configs (no filesystem side effects)."""

from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path

import pytest

from blender_mcp import client_configs

# ---------------------------------------------------------------------------
# Client resolution and stdio entry
# ---------------------------------------------------------------------------


def test_clients_tuple_is_exact():
    assert client_configs.CLIENTS == ("claude", "vscode", "codex", "pi")


@pytest.mark.parametrize("name", ["claude", "vscode", "codex", "pi", "copilot", "COPILOT", " VSCODE "])
def test_resolve_client_accepts_valid_names(name):
    expected = "vscode" if name.strip().lower() in {"copilot", "vscode"} else name.strip().lower()
    assert client_configs.resolve_client(name) == expected


def test_resolve_client_copilot_alias():
    assert client_configs.resolve_client("copilot") == "vscode"


def test_resolve_client_rejects_unknown():
    with pytest.raises(ValueError, match="Unknown client"):
        client_configs.resolve_client("emacs")


def test_stdio_server_entry_shape():
    entry = client_configs.stdio_server_entry()
    assert entry["command"] == sys.executable
    assert entry["args"] == ["-m", "blender_mcp.cli", "--stdio"]
    # Contract: args contain "-m", "blender_mcp.cli", "--stdio" in that order.
    assert " ".join(entry["args"]) == "-m blender_mcp.cli --stdio"
    assert entry["env"] == {"PYTHONUNBUFFERED": "1", "FASTMCP_CHECK_FOR_UPDATES": "off"}


# ---------------------------------------------------------------------------
# Rendering + round-trip parsing
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("client", ["claude", "vscode", "pi"])
@pytest.mark.parametrize("transport", ["stdio", "http"])
def test_json_clients_render_parses_back(client, transport):
    text = client_configs.build_config(client, transport=transport)
    assert text.endswith("\n")
    assert "\r\n" not in text
    data = json.loads(text)
    assert isinstance(data, dict)
    servers_key = "servers" if client == "vscode" else "mcpServers"
    assert "blender-mcp" in data[servers_key]
    entry = data[servers_key]["blender-mcp"]

    if transport == "stdio":
        assert entry["args"] == ["-m", "blender_mcp.cli", "--stdio"]
        assert entry["command"] == sys.executable
        assert entry["env"]["PYTHONUNBUFFERED"] == "1"
    else:
        assert entry["url"] == "http://127.0.0.1:10849/mcp"
        assert "command" not in entry


def test_claude_uses_mcp_servers_top_level():
    data = json.loads(client_configs.build_config("claude"))
    assert list(data) == ["mcpServers"]


def test_vscode_uses_servers_top_level():
    data = json.loads(client_configs.build_config("vscode"))
    assert list(data) == ["servers"], "VS Code requires the top-level 'servers' key, not 'mcpServers'"
    assert data["servers"]["blender-mcp"]["type"] == "stdio"


def test_vscode_http_entry_has_type_and_url():
    data = json.loads(client_configs.build_config("vscode", transport="http"))
    entry = data["servers"]["blender-mcp"]
    assert entry == {"type": "http", "url": "http://127.0.0.1:10849/mcp"}


def test_copilot_alias_renders_vscode_config():
    assert client_configs.build_config("copilot") == client_configs.build_config("vscode")


def test_pi_has_exposure_and_schema():
    data = json.loads(client_configs.build_config("pi"))
    assert data["$schema"] == "https://pi.dev/schemas/mcp.schema.json"
    entry = data["mcpServers"]["blender-mcp"]
    assert entry["exposure"] == "deferred"
    assert entry["timeout"] == 600
    assert entry["description"]
    assert entry["args"] == ["-m", "blender_mcp.cli", "--stdio"]


@pytest.mark.parametrize("transport", ["stdio", "http"])
def test_codex_renders_valid_toml(transport):
    text = client_configs.build_config("codex", transport=transport)
    assert text.endswith("\n")
    assert "\r\n" not in text
    data = tomllib.loads(text)
    section = data["mcp_servers"]["blender-mcp"]
    assert section["startup_timeout_sec"] == 30
    assert section["tool_timeout_sec"] == 600
    if transport == "stdio":
        assert section["command"] == sys.executable
        assert section["args"] == ["-m", "blender_mcp.cli", "--stdio"]
        assert section["env"] == {"PYTHONUNBUFFERED": "1", "FASTMCP_CHECK_FOR_UPDATES": "off"}
    else:
        assert section["url"] == "http://127.0.0.1:10849/mcp"
        assert "command" not in section


def test_codex_toml_escapes_windows_paths(monkeypatch):
    monkeypatch.setattr(sys, "executable", r"C:\Users\dev\venv\Scripts\python.exe")
    text = client_configs.build_config("codex")
    assert r"C:\\Users\\dev\\venv\\Scripts\\python.exe" in text
    data = tomllib.loads(text)
    assert data["mcp_servers"]["blender-mcp"]["command"] == r"C:\Users\dev\venv\Scripts\python.exe"


@pytest.mark.parametrize("client", ["claude", "vscode", "pi"])
def test_http_rendering_contains_default_url(client):
    text = client_configs.build_config(client, transport="http")
    assert "http://127.0.0.1:10849/mcp" in text


@pytest.mark.parametrize("client", client_configs.CLIENTS)
def test_http_rendering_honors_custom_host_port(client):
    text = client_configs.build_config(client, transport="http", host="10.1.2.3", port=9001)
    assert "http://10.1.2.3:9001/mcp" in text


def test_build_config_rejects_unknown_transport():
    with pytest.raises(ValueError, match="Unknown transport"):
        client_configs.build_config("claude", transport="sse")


def test_build_config_rejects_unknown_client():
    with pytest.raises(ValueError, match="Unknown client"):
        client_configs.build_config("nope")


# ---------------------------------------------------------------------------
# JSON merging
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("client,servers_key", [("claude", "mcpServers"), ("vscode", "servers"), ("pi", "mcpServers")])
def test_merge_json_preserves_unrelated_servers(tmp_path, client, servers_key):
    path = tmp_path / "config.json"
    existing = {servers_key: {"other-server": {"command": "other"}, "blender-mcp": {"command": "stale"}}}
    if client == "pi":
        existing["$schema"] = client_configs.PI_SCHEMA
    path.write_text(json.dumps(existing), encoding="utf-8")

    text = client_configs.build_config(client)
    merged = json.loads(client_configs.merge_json_config(path, client, text))

    assert merged[servers_key]["other-server"] == {"command": "other"}
    assert merged[servers_key]["blender-mcp"]["args"] == ["-m", "blender_mcp.cli", "--stdio"]
    assert merged[servers_key]["blender-mcp"]["command"] == sys.executable


def test_merge_json_preserves_pi_schema_and_other_keys(tmp_path):
    path = tmp_path / "mcp.json"
    path.write_text(
        json.dumps({"$schema": "https://example.invalid/custom.json", "mcpServers": {}}),
        encoding="utf-8",
    )
    merged = json.loads(client_configs.merge_json_config(path, "pi", client_configs.build_config("pi")))
    assert merged["$schema"] == "https://example.invalid/custom.json"


def test_merge_json_no_existing_file_returns_rendered_text(tmp_path):
    path = tmp_path / "missing.json"
    text = client_configs.build_config("claude")
    assert client_configs.merge_json_config(path, "claude", text) == text
    assert not path.exists()


def test_merge_json_refuses_invalid_existing_json(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid JSON"):
        client_configs.merge_json_config(path, "claude", client_configs.build_config("claude"))
    assert path.read_text(encoding="utf-8") == "{not json"


def test_merge_json_rejects_codex():
    with pytest.raises(ValueError, match="codex"):
        client_configs.merge_json_config(Path("unused.json"), "codex", "{}")


# ---------------------------------------------------------------------------
# TOML merging (codex)
# ---------------------------------------------------------------------------


def test_merge_toml_appends_section(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('model = "o3"\n\n[mcp_servers.other]\ncommand = "other"\n', encoding="utf-8")

    merged = client_configs.merge_toml_config(path, client_configs.build_config("codex"))
    data = tomllib.loads(merged)

    assert data["model"] == "o3"
    assert data["mcp_servers"]["other"] == {"command": "other"}
    assert data["mcp_servers"]["blender-mcp"]["args"] == ["-m", "blender_mcp.cli", "--stdio"]
    assert "\n\n[mcp_servers.blender-mcp]" in merged


def test_merge_toml_replaces_existing_section_in_place(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(
        'model = "o3"\n\n'
        "[mcp_servers.blender-mcp]\n"
        'command = "stale-python"\n'
        "args = []\n"
        "\n"
        "[mcp_servers.other]\n"
        'command = "other"\n',
        encoding="utf-8",
    )

    merged = client_configs.merge_toml_config(path, client_configs.build_config("codex"))
    data = tomllib.loads(merged)

    assert data["model"] == "o3"
    assert data["mcp_servers"]["blender-mcp"]["command"] == sys.executable
    assert "stale-python" not in merged
    assert data["mcp_servers"]["other"] == {"command": "other"}
    assert merged.count("[mcp_servers.blender-mcp]") == 1


def test_merge_toml_refuses_unparseable_existing(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("[mcp_servers.blender-mcp\ncommand = \n", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid TOML"):
        client_configs.merge_toml_config(path, client_configs.build_config("codex"))
    assert path.read_text(encoding="utf-8") == "[mcp_servers.blender-mcp\ncommand = \n"


# ---------------------------------------------------------------------------
# default_path
# ---------------------------------------------------------------------------


@pytest.fixture
def fake_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    return home


def test_default_path_claude_windows(fake_home, tmp_path, monkeypatch):
    appdata = tmp_path / "Roaming"
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setattr(client_configs.platform, "system", lambda: "Windows")
    assert client_configs.default_path("claude") == appdata / "Claude" / "claude_desktop_config.json"


def test_default_path_claude_macos(fake_home, monkeypatch):
    monkeypatch.setattr(client_configs.platform, "system", lambda: "Darwin")
    expected = fake_home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    assert client_configs.default_path("claude") == expected


def test_default_path_claude_linux(fake_home, monkeypatch):
    monkeypatch.setattr(client_configs.platform, "system", lambda: "Linux")
    expected = fake_home / ".config" / "Claude" / "claude_desktop_config.json"
    assert client_configs.default_path("claude") == expected


def test_default_path_claude_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert client_configs.default_path("claude", project=True) == tmp_path / ".mcp.json"


def test_default_path_vscode_always_workspace(tmp_path, fake_home, monkeypatch):
    monkeypatch.chdir(tmp_path)
    expected = tmp_path / ".vscode" / "mcp.json"
    assert client_configs.default_path("vscode") == expected
    assert client_configs.default_path("vscode", project=True) == expected
    assert client_configs.default_path("copilot") == expected


def test_default_path_codex(fake_home, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert client_configs.default_path("codex") == fake_home / ".codex" / "config.toml"
    assert client_configs.default_path("codex", project=True) == tmp_path / ".codex" / "config.toml"


def test_default_path_pi(fake_home, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert client_configs.default_path("pi") == fake_home / ".pi" / "agent" / "mcp.json"
    assert client_configs.default_path("pi", project=True) == tmp_path / ".pi" / "mcp.json"


# ---------------------------------------------------------------------------
# write_config
# ---------------------------------------------------------------------------


def test_write_config_creates_parent_dirs_and_lf_utf8(tmp_path):
    path = tmp_path / "nested" / "dir" / "config.json"
    returned = client_configs.write_config("claude", path, client_configs.build_config("claude"))
    assert returned == path
    raw = path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" not in raw
    assert json.loads(raw.decode("utf-8"))["mcpServers"]["blender-mcp"]["command"] == sys.executable


def test_write_config_merges_existing_json(tmp_path):
    path = tmp_path / "mcp.json"
    path.write_text(json.dumps({"servers": {"other": {"type": "stdio", "command": "other"}}}), encoding="utf-8")
    client_configs.write_config("vscode", path, client_configs.build_config("vscode"))
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["servers"]["other"] == {"type": "stdio", "command": "other"}
    assert data["servers"]["blender-mcp"]["type"] == "stdio"


def test_write_config_merges_existing_toml(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('model = "o3"\n', encoding="utf-8")
    client_configs.write_config("codex", path, client_configs.build_config("codex"))
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    assert data["model"] == "o3"
    assert data["mcp_servers"]["blender-mcp"]["tool_timeout_sec"] == 600
    assert b"\r\n" not in path.read_bytes()


def test_write_config_leaves_no_temp_files(tmp_path):
    out_dir = tmp_path / "out"
    path = out_dir / "config.json"
    client_configs.write_config("claude", path, client_configs.build_config("claude"))
    assert [p.name for p in out_dir.iterdir()] == ["config.json"]


def test_write_config_refuses_corrupt_existing_file(tmp_path):
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    path = out_dir / "config.json"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid JSON"):
        client_configs.write_config("claude", path, client_configs.build_config("claude"))
    assert path.read_text(encoding="utf-8") == "{broken"
    assert [p.name for p in out_dir.iterdir()] == ["config.json"]


def test_merge_json_refuses_non_object_servers_key(tmp_path):
    # A pre-existing non-object value must not be silently replaced with {}.
    path = tmp_path / "config.json"
    path.write_text('{"mcpServers": null}', encoding="utf-8")
    with pytest.raises(ValueError, match="non-object"):
        client_configs.merge_json_config(path, "claude", client_configs.build_config("claude"))
    path.write_text('{"servers": ["nope"]}', encoding="utf-8")
    with pytest.raises(ValueError, match="non-object"):
        client_configs.merge_json_config(path, "vscode", client_configs.build_config("vscode"))


def test_merge_toml_refuses_inline_table_layout(tmp_path):
    # Codex accepts blender-mcp as an inline table; we cannot textually replace that.
    path = tmp_path / "config.toml"
    path.write_text(
        'model = "o3"\n[mcp_servers]\nblender-mcp = { command = "python", args = ["-m", "x"] }\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match=r"inline table|nested subtables"):
        client_configs.merge_toml_config(path, client_configs.build_config("codex"))


def test_merge_toml_refuses_nested_subtable_layout(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(
        '[mcp_servers.blender-mcp]\ncommand = "python"\n[mcp_servers.blender-mcp.env]\nFOO = "1"\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="nested subtables"):
        client_configs.merge_toml_config(path, client_configs.build_config("codex"))
