"""Tripo v3 client (utils/tripo.py): key handling, library, download - no network."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from blender_mcp.projects.depot import DepotError
from blender_mcp.utils import keys, tripo

TASK = "a1b2c3d4-0000-4000-8000-000000000001"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(keys, "KEY_FILE", tmp_path / "keys.json")
    monkeypatch.setenv("BLENDER_MCP_PROJECTS_DIR", str(tmp_path / "depot"))
    monkeypatch.delenv("TRIPO_API_KEY", raising=False)


def _mock_http(monkeypatch, handler):
    real = httpx.AsyncClient

    def client(*a: Any, **kw: Any) -> httpx.AsyncClient:
        kw["transport"] = httpx.MockTransport(handler)
        return real(*a, **kw)

    monkeypatch.setattr(tripo.httpx, "AsyncClient", client)


class TestKey:
    def test_saved_key_is_masked_and_env_wins(self, monkeypatch):
        st = tripo.save_key("tsk_abcdefghijklmnop1234")
        assert {k: st[k] for k in ("configured", "source", "hint")} == {
            "configured": True,
            "source": "saved",
            "hint": "...1234",
        }
        assert "abcdef" not in json.dumps(tripo.key_status())
        monkeypatch.setenv("TRIPO_API_KEY", "tsk_fromenvironment9999")
        assert tripo.api_key() == "tsk_fromenvironment9999" and tripo.key_status()["source"] == "env"

    def test_empty_key_removes_it(self):
        tripo.save_key("tsk_abcdefghijklmnop1234")
        assert tripo.save_key("")["configured"] is False

    def test_rejects_junk(self):
        with pytest.raises(DepotError):
            tripo.save_key("not a key")

    def test_mesh_backend_sees_saved_key(self):
        from blender_mcp.utils.ai_mesh_backends import MeshBackend, _api_key

        tripo.save_key("tsk_abcdefghijklmnop1234")
        assert _api_key(MeshBackend.TRIPO) == "tsk_abcdefghijklmnop1234"


class TestHttp:
    async def test_no_key_is_a_clear_error(self):
        with pytest.raises(DepotError, match="No Tripo API key"):
            await tripo.balance()

    async def test_error_envelope_becomes_message(self, monkeypatch):
        tripo.save_key("tsk_abcdefghijklmnop1234")
        _mock_http(
            monkeypatch,
            lambda r: httpx.Response(401, json={"code": 1002, "message": "Invalid key", "suggestion": "check it"}),
        )
        with pytest.raises(DepotError) as e:
            await tripo.balance()
        assert e.value.status == 401 and "Invalid key (check it)" in str(e.value)

    async def test_bearer_header_and_v3_base(self, monkeypatch):
        tripo.save_key("tsk_abcdefghijklmnop1234")
        seen = {}

        def handler(r: httpx.Request) -> httpx.Response:
            seen["url"], seen["auth"] = str(r.url), r.headers["authorization"]
            return httpx.Response(200, json={"code": 0, "data": {"balance": 100.0}})

        _mock_http(monkeypatch, handler)
        assert (await tripo.balance())["balance"] == 100.0
        assert seen == {
            "url": "https://openapi.tripo3d.ai/v3/account/balance",
            "auth": "Bearer tsk_abcdefghijklmnop1234",
        }


class TestLibrary:
    async def test_generate_remembers_prompt_and_search_finds_it(self, monkeypatch):
        calls: list[tuple[str, str, Any]] = []

        async def fake(method: str, path: str, **kw: Any) -> Any:
            calls.append((method, path, kw))
            if path == "/generation/text-to-model":
                return {"task_id": TASK}
            if path == "/account/usage/history":
                return {"items": [{"task_id": "zzzzzzzz-other"}], "has_more": False}
            if path == "/tasks/list":
                return {
                    "tasks": {
                        t: {"task_id": t, "status": "success", "output": {"rendered_image_url": "https://x/t.webp"}}
                        for t in kw["json"]["task_ids"]
                    }
                }
            raise AssertionError(path)

        monkeypatch.setattr(tripo, "_call", fake)
        await tripo.generate("a small grey donkey")
        assert calls[0][2]["json"] == {"prompt": "a small grey donkey", "model": tripo.MODEL}
        lib = await tripo.library("donkey")
        assert [r["task_id"] for r in lib["items"]] == [TASK]
        assert lib["items"][0]["thumbnail_url"] == "https://x/t.webp"
        assert len((await tripo.library())["items"]) == 2
        hist = next(c for c in calls if c[1] == "/account/usage/history")[2]["params"]
        assert hist["start_time"].endswith("Z") and hist["page_size"] == 100

    async def test_days_clamped_to_tripo_limit(self, monkeypatch):
        seen = {}

        async def fake(method: str, path: str, **kw: Any) -> Any:
            if path == "/account/usage/history":
                seen.update(kw["params"])
            return {"items": [], "tasks": {}}

        monkeypatch.setattr(tripo, "_call", fake)
        assert (await tripo.library(days=400))["days"] == 31


class TestDownload:
    async def test_saves_model_and_thumbnail(self, monkeypatch):
        async def fake_task(task_id: str) -> dict[str, Any]:
            return {
                "task_id": task_id,
                "status": "success",
                "output": {
                    "model_url": "https://cdn/x/model.glb?sig=1",
                    "rendered_image_url": "https://cdn/x/r.webp?s",
                },
            }

        monkeypatch.setattr(tripo, "task", fake_task)
        _mock_http(monkeypatch, lambda r: httpx.Response(200, content=b"GLB" if "glb" in r.url.path else b"IMG"))
        row = await tripo.download(TASK)
        assert row["model_file"] == f"{TASK}.glb" and row["thumb_file"] == f"{TASK}_thumb.webp"
        assert tripo.local_file(TASK, "model").read_bytes() == b"GLB"
        assert tripo.local_file(TASK, "thumb").read_bytes() == b"IMG"

    async def test_expired_files_are_410(self, monkeypatch):
        async def fake_task(task_id: str) -> dict[str, Any]:
            return {"task_id": task_id, "status": "success", "files_expired": True}

        monkeypatch.setattr(tripo, "task", fake_task)
        with pytest.raises(DepotError) as e:
            await tripo.download(TASK)
        assert e.value.status == 410

    async def test_running_task_is_409(self, monkeypatch):
        async def fake_task(task_id: str) -> dict[str, Any]:
            return {"task_id": task_id, "status": "running"}

        monkeypatch.setattr(tripo, "task", fake_task)
        with pytest.raises(DepotError) as e:
            await tripo.download(TASK)
        assert e.value.status == 409

    def test_bad_task_id_rejected(self):
        with pytest.raises(DepotError):
            tripo.local_file("../../etc/passwd", "model")
