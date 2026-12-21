"""Material Store catalogue: every entry builds, has a preview, and the routes serve it."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from blender_mcp import materials_catalog as cat
from blender_mcp.handlers import material_handler as mh

PUBLIC = Path(__file__).resolve().parent.parent / "webapp" / "frontend" / "public"


class _Capture:
    def __init__(self) -> None:
        self.script = ""

    async def execute_script(self, script: str, **_: object) -> str:
        self.script = script
        return ""


@pytest.fixture
def captured(monkeypatch: pytest.MonkeyPatch) -> _Capture:
    cap = _Capture()
    monkeypatch.setattr(mh, "_executor", cap)
    return cap


def _script(m: cat.CatalogMaterial, cap: _Capture) -> str:
    asyncio.run(cat.creator(m.kind)(name=m.name, **m.args))
    return cap.script


def test_ids_unique_and_every_kind_has_a_creator() -> None:
    ids = [m.id for m in cat.CATALOG]
    assert len(ids) == len(set(ids))
    for m in cat.CATALOG:
        assert callable(cat.creator(m.kind))


@pytest.mark.parametrize("m", cat.CATALOG, ids=lambda m: m.id)
def test_every_entry_builds_a_script(m: cat.CatalogMaterial, captured: _Capture) -> None:
    script = _script(m, captured)
    compile(script, m.id, "exec")  # valid Python for Blender to run
    assert f'bpy.data.materials.new(name="{m.name}")' in script


def test_preview_sheet_matches_the_catalogue() -> None:
    import json

    index = json.loads((PUBLIC / "material-previews.json").read_text(encoding="utf-8"))
    assert index["ids"] == [m.id for m in cat.CATALOG], "re-run scripts/render_material_previews.py"
    sheet = (PUBLIC / "material-previews.webp").read_bytes()
    assert sheet[:4] == b"RIFF" and sheet[8:12] == b"WEBP"


def test_stones_get_their_own_pattern(captured: _Capture) -> None:
    marble = _script(cat.get("stone-marble"), captured)
    granite = _script(cat.get("stone-granite"), captured)
    assert "ShaderNodeTexWave" in marble and "'DIAGONAL'" in marble
    assert "ShaderNodeTexNoise" in granite and "'CONSTANT'" in granite


def test_wood_has_grain_and_ceramic_glaze_keeps_its_colour(captured: _Capture) -> None:
    wood = _script(cat.get("wood-walnut"), captured)
    assert "bands_direction = 'X'" in wood and "outputs['Object']" in wood
    terracotta = _script(cat.get("ceramic-earthenware"), captured)
    assert "glaze_bsdf.inputs['Base Color'].default_value = (0.35, 0.2, 0.1, 1.0)" in terracotta


def test_apply_unknown_id_is_a_lookup_error() -> None:
    with pytest.raises(LookupError):
        asyncio.run(cat.apply("no-such-material"))


def test_apply_without_a_window_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    from blender_mcp.projects import session

    monkeypatch.setattr(session, "_bridge_exec", lambda code, timeout=10: None)
    with pytest.raises(RuntimeError, match="Start Blender"):
        asyncio.run(cat.apply("metal-gold"))


def test_materials_route_lists_the_catalogue() -> None:
    from starlette.applications import Starlette
    from starlette.testclient import TestClient

    from blender_mcp.projects.routes import routes

    client = TestClient(Starlette(routes=routes()))
    body = client.get("/api/v1/materials").json()
    assert body["success"] is True
    assert len(body["data"]["materials"]) == len(cat.CATALOG)
    assert client.post("/api/v1/materials/nope/apply").status_code == 404
