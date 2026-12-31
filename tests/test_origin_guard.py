"""A foreign web page must not start programs through the REST API."""

import json
import subprocess

import pytest
from starlette.testclient import TestClient

FOREIGN = {"Origin": "https://evil.example", "Content-Type": "text/plain"}


@pytest.fixture
def started(monkeypatch):
    calls = []
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, **kwargs: calls.append((cmd, kwargs)))
    return calls


@pytest.fixture
def repos(tmp_path, monkeypatch):
    root = tmp_path / "repos"
    (root / "some-mcp").mkdir(parents=True)
    (root / "some-mcp" / "start.ps1").write_text("")
    monkeypatch.setenv("FLEET_REPOS_ROOT", str(root))
    return root


@pytest.fixture
def client():
    from blender_mcp.server import asgi_app

    return TestClient(asgi_app)


def _launch(client, repo_path, headers=None, **extra):
    body = json.dumps({"repo_path": str(repo_path), "port": 10793, **extra})
    return client.post("/api/v1/fleet/launch", content=body, headers=headers)


@pytest.mark.parametrize("origin", ["https://evil.example", "http://evil.example:10849", "null"])
def test_foreign_page_cannot_launch(client, repos, started, origin):
    response = _launch(client, repos / "some-mcp", {**FOREIGN, "Origin": origin})
    assert response.status_code == 403
    assert started == []


def test_foreign_page_cannot_queue_a_blender_script(client):
    body = json.dumps({"script": "print(1)"})
    assert client.post("/api/v1/blender/exec", content=body, headers=FOREIGN).status_code == 403


@pytest.mark.parametrize(
    "headers",
    [
        None,
        {"Origin": "http://goliath:10848"},
        {"Origin": "http://localhost:10848"},
        {"Origin": "http://tauri.localhost"},
    ],
)
def test_dashboard_can_launch_a_fleet_repo(client, repos, started, headers):
    repo = repos / "some-mcp"
    response = _launch(client, repo, headers, env={"PATH": "X"})
    assert response.status_code == 200
    [(cmd, kwargs)] = started
    assert cmd == ["powershell.exe", "-ExecutionPolicy", "Bypass", "-File", str(repo / "start.ps1")]
    assert not kwargs.get("shell")
    assert "env" not in kwargs


@pytest.mark.parametrize("path", ["../outside", "//evil.example/share/x"])
def test_only_fleet_repos_launch(client, repos, started, path):
    outside = repos.parent / "outside"
    outside.mkdir()
    (outside / "start.ps1").write_text("")
    target = path if path.startswith("//") else f"{repos}/{path}"
    assert _launch(client, target).status_code == 403
    assert started == []


def test_mcp_http_mode_has_the_guard(monkeypatch):
    from blender_mcp import server

    seen = {}
    monkeypatch.setattr(server.app, "run", lambda **kwargs: seen.update(kwargs))
    server.main_http()
    assert [m.cls.__name__ for m in seen["middleware"]] == ["OriginGuard"]
