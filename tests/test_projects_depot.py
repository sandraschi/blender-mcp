"""Project depot: filesystem behaviour and REST routes (no Blender needed)."""

import json
from pathlib import Path

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from blender_mcp.projects import depot
from blender_mcp.projects.routes import routes


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("BLENDER_MCP_PROJECTS_DIR", str(tmp_path / "depot"))
    return tmp_path / "depot"


@pytest.fixture
def client(root):
    return TestClient(Starlette(routes=routes()))


def test_slugify_is_ascii_and_never_empty():
    assert depot.slugify("My Kitchen: v2!") == "my-kitchen-v2"
    assert depot.slugify("!!!") == "project"


@pytest.mark.parametrize("bad", ["../etc", "a/b", "", "UPPER", ".trash"])
def test_project_dir_rejects_non_slugs(root, bad):
    with pytest.raises(depot.DepotError) as e:
        depot.project_dir(bad)
    assert e.value.status == 400


def test_create_duplicate_delete_moves_to_trash(root):
    p = depot.create_project("Kitchen", "a room", "architecture")
    assert (p / depot.BUILD_FILE).is_file()
    again = depot.create_project("Kitchen")
    assert again.name == "kitchen-2"

    copy = depot.duplicate_project("kitchen")
    meta = json.loads((copy / depot.PROJECT_FILE).read_text())
    assert meta["title"] == "Kitchen (copy)" and meta["duplicated_from"] == "kitchen"

    trashed = depot.delete_project("kitchen")
    assert not p.exists()
    assert (root / depot.TRASH_DIR) in Path(trashed).parents


def test_demos_seed_once_and_stay_deleted(root):
    added = depot.seed_demos()
    assert len(added) >= 8
    first = added[0]
    depot.delete_project(first)
    assert first not in depot.seed_demos()  # a deleted demo is not resurrected
    assert first in depot.seed_demos(force=True)  # unless restored explicitly


def test_every_demo_has_metadata_and_build_script():
    demos = [d for d in depot.DEMOS_DIR.iterdir() if d.is_dir() and not d.name.startswith("_")]
    assert len(demos) >= 8
    for d in demos:
        meta = json.loads((d / depot.PROJECT_FILE).read_text(encoding="utf-8"))
        assert meta["title"] and meta["description"] and meta["category"], d.name
        assert (d / depot.BUILD_FILE).is_file(), d.name
        compile((d / depot.BUILD_FILE).read_text(encoding="utf-8"), str(d / depot.BUILD_FILE), "exec")


def test_routes_list_create_patch_delete(client, root):
    listed = client.get("/api/v1/projects").json()
    assert listed["success"] and len(listed["data"]["projects"]) >= 8

    created = client.post("/api/v1/projects", json={"title": "Test Scene", "category": "materials"}).json()
    assert created["success"] and created["data"]["slug"] == "test-scene"
    assert created["data"]["has_build"] and not created["data"]["has_blend"]

    patched = client.patch("/api/v1/projects/test-scene", json={"description": "changed"}).json()
    assert patched["data"]["description"] == "changed"

    detail = client.get("/api/v1/projects/test-scene").json()["data"]
    assert "import bpy" in detail["build_source"]

    assert client.get("/api/v1/projects/test-scene/thumbnail").status_code == 404
    assert client.get("/api/v1/projects/nope").status_code == 404
    assert client.delete("/api/v1/projects/test-scene").json()["success"]
    assert client.get("/api/v1/projects/test-scene").status_code == 404


def test_create_without_title_is_refused(client):
    r = client.post("/api/v1/projects", json={"title": "  "})
    assert r.status_code == 400 and "title" in r.json()["error"]
