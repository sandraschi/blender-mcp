"""Tests for the CLI HTTP mode, config install dispatch, and the ASGI HTTP endpoint."""

from __future__ import annotations

import json
import sys
import tomllib

import httpx
import pytest

from blender_mcp import __version__, cli


@pytest.fixture(scope="module")
def asgi():
    """Import the ASGI app once (it discovers all tools, which takes a few seconds)."""
    from blender_mcp.server import asgi_app

    return asgi_app


# ---------------------------------------------------------------------------
# CLI dispatch
# ---------------------------------------------------------------------------


def test_main_http_passes_asgi_app_with_default_host_and_port(monkeypatch, asgi):
    calls = {}

    def fake_run(app, **kwargs):
        calls["app"] = app
        calls["kwargs"] = kwargs

    monkeypatch.setattr("uvicorn.run", fake_run)
    monkeypatch.setattr(sys, "argv", ["blender-mcp", "--http"])

    cli.main()

    from blender_mcp.app import app as fastmcp_app

    assert calls["app"] is asgi
    assert calls["app"] is not fastmcp_app
    assert callable(calls["app"])
    assert calls["kwargs"] == {"host": "127.0.0.1", "port": 10849, "log_level": "info"}


def test_main_http_honors_custom_host_port_and_debug(monkeypatch, asgi):
    calls = {}

    def fake_run(app, **kwargs):
        calls["app"] = app
        calls["kwargs"] = kwargs

    monkeypatch.setattr("uvicorn.run", fake_run)
    monkeypatch.setattr(sys, "argv", ["blender-mcp", "--http", "--host", "10.1.2.3", "--port", "9001", "--debug"])

    cli.main()

    assert calls["app"] is asgi
    assert calls["kwargs"] == {"host": "10.1.2.3", "port": 9001, "log_level": "debug"}


def test_version_prints_package_version(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["blender-mcp", "--version"])
    with pytest.raises(SystemExit) as exc_info:
        cli.main()
    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    assert __version__ in out
    assert "1.0.0" not in out


def test_install_config_print_writes_nothing(monkeypatch, capsys, tmp_path):
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    monkeypatch.chdir(work_dir)
    monkeypatch.setattr(sys, "argv", ["blender-mcp", "--install-config", "--client", "codex", "--print"])

    cli.main()

    out = capsys.readouterr().out
    data = tomllib.loads(out)
    assert data["mcp_servers"]["blender-mcp"]["args"] == ["-m", "blender_mcp.cli", "--stdio"]
    assert list(work_dir.iterdir()) == []


def test_install_config_write_explicit_path(monkeypatch, tmp_path):
    target = tmp_path / "custom" / "mcp.json"
    monkeypatch.setattr(sys, "argv", ["blender-mcp", "--install-config", "--client", "copilot", "--write", str(target)])

    cli.main()

    data = json.loads(target.read_text(encoding="utf-8"))
    assert data["servers"]["blender-mcp"]["type"] == "stdio"
    assert data["servers"]["blender-mcp"]["args"] == ["-m", "blender_mcp.cli", "--stdio"]


def test_install_config_project_uses_project_scoped_paths(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["blender-mcp", "--install-config", "--client", "pi", "--project"])

    cli.main()

    data = json.loads((tmp_path / ".pi" / "mcp.json").read_text(encoding="utf-8"))
    assert data["mcpServers"]["blender-mcp"]["exposure"] == "deferred"


def test_install_config_all_writes_every_client(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setattr("platform.system", lambda: "Windows")
    monkeypatch.setattr(sys, "argv", ["blender-mcp", "--install-config", "--client", "all", "--project"])

    cli.main()

    assert (tmp_path / ".mcp.json").exists()
    assert (tmp_path / ".vscode" / "mcp.json").exists()
    assert (tmp_path / ".codex" / "config.toml").exists()
    assert (tmp_path / ".pi" / "mcp.json").exists()
    out = capsys.readouterr().out
    assert "wrote" in out


def test_install_claude_config_is_back_compat_wrapper(monkeypatch):
    recorded = {}
    monkeypatch.setattr(cli, "install_client_config", lambda **kwargs: recorded.update(kwargs))

    cli.install_claude_config()

    assert recorded == {"client": "claude"}


# ---------------------------------------------------------------------------
# In-process HTTP endpoint (httpx.ASGITransport against blender_mcp.server:asgi_app)
# ---------------------------------------------------------------------------


@pytest.mark.slow
async def test_health_endpoint_ok(asgi):
    transport = httpx.ASGITransport(app=asgi)
    async with asgi.lifespan(asgi):
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "blender-mcp"


@pytest.mark.slow
async def test_mcp_initialize_over_http(asgi):
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "pytest", "version": "1.0"},
        },
    }
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    transport = httpx.ASGITransport(app=asgi)
    async with asgi.lifespan(asgi):
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post("/mcp", json=payload, headers=headers)
    assert response.status_code == 200, response.text
    assert "protocolVersion" in response.text
    assert "blender-mcp" in response.text


def test_write_flag_implies_config_install(monkeypatch, tmp_path):
    # --write must not be silently ignored (previously it started the stdio server).
    import sys as _sys

    from blender_mcp import cli as cli_mod

    target = tmp_path / "mcp.json"
    monkeypatch.setattr(_sys, "argv", ["blender-mcp", "--write", str(target)])
    monkeypatch.setattr(cli_mod, "main_stdio", lambda: pytest.fail("stdio mode should not start"), raising=False)
    cli_mod.main()
    assert target.exists()


def test_print_and_write_together_are_rejected(monkeypatch, tmp_path, capsys):
    import sys as _sys

    from blender_mcp import cli as cli_mod

    monkeypatch.setattr(
        _sys, "argv", ["blender-mcp", "--install-config", "--print", "--write", str(tmp_path / "x.json")]
    )
    with pytest.raises(SystemExit):
        cli_mod.main()
    assert not (tmp_path / "x.json").exists()


def test_http_mode_never_runs_config_install(monkeypatch):
    # Regression: a non-None --transport default once made every invocation take the
    # config path (and write the real user config during --http).
    from blender_mcp import cli as cli_mod

    calls = []
    monkeypatch.setattr(cli_mod, "install_client_config", lambda **kw: calls.append(kw))
    monkeypatch.setattr(sys, "argv", ["blender-mcp", "--http", "--host", "127.0.0.1", "--port", "9001"])
    monkeypatch.setattr("uvicorn.run", lambda *a, **k: None)
    cli_mod.main()
    assert calls == []


def test_client_flag_alone_implies_config_install(monkeypatch, tmp_path):
    from blender_mcp import cli as cli_mod

    target = tmp_path / "codex.toml"
    monkeypatch.setattr(sys, "argv", ["blender-mcp", "--client", "codex", "--write", str(target)])
    cli_mod.main()
    assert "mcp_servers" in target.read_text(encoding="utf-8")
