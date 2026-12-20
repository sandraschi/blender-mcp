"""Model search and download (utils/asset_sources.py): Poly Haven and Sketchfab - no network."""

from __future__ import annotations

import io
import zipfile
from typing import Any

import httpx
import pytest

from blender_mcp.projects.depot import DepotError
from blender_mcp.utils import asset_sources as a
from blender_mcp.utils import keys

SF_ID = "4fe520e0583b45f4a4cd3cdb594970ea"
PH_ASSETS = {
    "WoodenChair_01": {
        "name": "Wooden Chair 01",
        "tags": ["chair", "wood"],
        "categories": ["furniture"],
        "authors": {"A": "All"},
    },
    "chinese_armchair": {
        "name": "Chinese Armchair",
        "tags": ["wood"],
        "categories": ["seating"],
        "authors": {"B": "All"},
    },
    "Barrel_01": {
        "name": "Barrel 01",
        "tags": ["wood"],
        "categories": ["props"],
        "description": "a chair-height barrel",
    },
}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("BLENDER_MCP_PROJECTS_DIR", str(tmp_path / "depot"))
    monkeypatch.setattr(keys, "KEY_FILE", tmp_path / "keys.json")
    a._ph_cache.update(at=0.0, assets={})


def _mock_http(monkeypatch, handler):
    real = httpx.AsyncClient

    def client(*args: Any, **kw: Any) -> httpx.AsyncClient:
        kw["transport"] = httpx.MockTransport(handler)
        return real(*args, **kw)

    monkeypatch.setattr(a.httpx, "AsyncClient", client)


class TestPolyHaven:
    async def test_search_ranks_name_over_tags_over_description(self, monkeypatch):
        seen = {}

        def handler(r: httpx.Request) -> httpx.Response:
            seen["ua"] = r.headers["user-agent"]
            return httpx.Response(200, json=PH_ASSETS)

        _mock_http(monkeypatch, handler)
        r = await a.search("polyhaven", "chair")
        assert [i["id"] for i in r["items"]] == ["WoodenChair_01", "chinese_armchair", "Barrel_01"]
        assert r["items"][0]["license"] == "CC0" and "blender-mcp" in seen["ua"]
        assert [i["id"] for i in (await a.search("polyhaven", "wooden chair"))["items"]] == ["WoodenChair_01"]
        assert (await a.search("polyhaven", ""))["total"] == 3

    async def test_download_gltf_with_includes_and_license(self, monkeypatch):
        files = {
            "gltf": {
                "1k": {
                    "gltf": {
                        "url": "https://dl.polyhaven.org/x/WoodenChair_01.gltf",
                        "include": {
                            "WoodenChair_01.bin": {"url": "https://dl.polyhaven.org/x/c.bin"},
                            "textures/diff_1k.jpg": {"url": "https://dl.polyhaven.org/x/diff.jpg"},
                        },
                    }
                }
            }
        }

        def handler(r: httpx.Request) -> httpx.Response:
            if r.url.path == "/assets":
                return httpx.Response(200, json=PH_ASSETS)
            if r.url.path.startswith("/files/"):
                return httpx.Response(200, json=files)
            return httpx.Response(200, content=r.url.path.encode())

        _mock_http(monkeypatch, handler)
        got = await a.download("polyhaven", "WoodenChair_01")
        folder = a.asset_dir("polyhaven", "WoodenChair_01")
        assert got["file"] == "WoodenChair_01.gltf" and (folder / "textures" / "diff_1k.jpg").is_file()
        lic = (folder / "LICENSE.txt").read_text(encoding="utf-8")
        assert "CC0" in lic and "Author: A" in lic and "polyhaven.com/a/WoodenChair_01" in lic
        assert a.local("polyhaven", "WoodenChair_01")["path"].endswith("WoodenChair_01.gltf")

    async def test_hostile_include_path_refused(self, monkeypatch):
        files = {
            "gltf": {"1k": {"gltf": {"url": "https://x/a.gltf", "include": {"../../evil.txt": {"url": "https://x/e"}}}}}
        }
        _mock_http(
            monkeypatch, lambda r: httpx.Response(200, json=files) if "/files/" in r.url.path else httpx.Response(200)
        )
        with pytest.raises(DepotError, match="unsafe"):
            await a.download("polyhaven", "WoodenChair_01")


class TestSketchfab:
    BODY = {
        "name": "Steam Donkey",
        "author": "someone",
        "license": "CC Attribution",
        "page_url": "https://sketchfab.com/x",
    }

    async def test_search_is_browser_side(self):
        with pytest.raises(DepotError, match="browser"):
            await a.search("sketchfab", "donkey")

    @pytest.mark.parametrize(
        "url",
        [
            "http://sketchfab-prod-media.s3.amazonaws.com/a.glb",  # not https
            "https://evil.example.com/a.glb",
            "https://127.0.0.1/a.glb",
            "https://someone-else.s3.amazonaws.com/a.glb",  # S3 but not Sketchfab's bucket
        ],
    )
    async def test_only_sketchfab_links_fetched(self, url):
        with pytest.raises(DepotError, match="not a Sketchfab download link"):
            await a.download("sketchfab", SF_ID, {**self.BODY, "glb_url": url})

    async def test_glb_stored_with_attribution(self, monkeypatch):
        _mock_http(monkeypatch, lambda r: httpx.Response(200, content=b"glTF-binary"))
        got = await a.download(
            "sketchfab",
            SF_ID,
            {**self.BODY, "glb_url": "https://sketchfab-prod-media.s3.amazonaws.com/archives/a.glb?sig"},
        )
        folder = a.asset_dir("sketchfab", SF_ID)
        assert got["file"] == "model.glb" and (folder / "model.glb").read_bytes() == b"glTF-binary"
        lic = (folder / "LICENSE.txt").read_text(encoding="utf-8")
        assert "CC Attribution" in lic and "someone" in lic and "Sketchfab (sketchfab.com)" in lic

    async def test_gltf_zip_unpacked(self, monkeypatch):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("scene.gltf", "{}")
            z.writestr("scene.bin", b"\0")
            z.writestr("textures/a.png", b"png")
        _mock_http(monkeypatch, lambda r: httpx.Response(200, content=buf.getvalue()))
        got = await a.download(
            "sketchfab",
            SF_ID,
            {**self.BODY, "gltf_url": "https://sketchfab-prod-media.s3.amazonaws.com/archives/a.zip"},
        )
        assert got["file"] == "scene.gltf" and (a.asset_dir("sketchfab", SF_ID) / "textures" / "a.png").is_file()

    async def test_zip_slip_refused(self, monkeypatch):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("../outside.gltf", "{}")
        _mock_http(monkeypatch, lambda r: httpx.Response(200, content=buf.getvalue()))
        with pytest.raises(DepotError, match="unsafe"):
            await a.download(
                "sketchfab", SF_ID, {**self.BODY, "gltf_url": "https://sketchfab-prod-media.s3.amazonaws.com/a.zip"}
            )

    async def test_expired_link_message(self, monkeypatch):
        _mock_http(monkeypatch, lambda r: httpx.Response(403))
        with pytest.raises(DepotError, match="expire"):
            await a.download(
                "sketchfab", SF_ID, {**self.BODY, "glb_url": "https://sketchfab-prod-media.s3.amazonaws.com/a.glb"}
            )


def test_bad_ids_and_sources_refused():
    with pytest.raises(DepotError):
        a.asset_dir("polyhaven", "../x")
    with pytest.raises(DepotError):
        a.asset_dir("turbosquid", "abc")
    with pytest.raises(DepotError):
        keys.status("nope")
