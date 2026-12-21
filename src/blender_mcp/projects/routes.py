"""Starlette routes for the project depot and the Blender session (mounted by server.py)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

from blender_mcp.projects import depot, llm, prompt, runner, session, tour
from blender_mcp.projects.stepper import call_tool, failed
from blender_mcp.utils import asset_sources, keys, tripo

logger = logging.getLogger(__name__)

Handler = Callable[[Request], Awaitable[Response]]


def _guard(fn: Callable[[Request], Awaitable[Any]]) -> Handler:
    """Turn DepotError into a JSON error with its status; wrap plain results in JSON."""

    async def wrapped(request: Request) -> Response:
        try:
            result = await fn(request)
        except depot.DepotError as e:
            return JSONResponse({"success": False, "error": str(e)}, status_code=e.status)
        except Exception as e:  # unexpected: log it, answer honestly
            logger.exception("projects route failed")
            return JSONResponse({"success": False, "error": f"{type(e).__name__}: {e}"}, status_code=500)
        if isinstance(result, Response):
            return result
        return JSONResponse({"success": True, "data": result})

    return wrapped


async def _body(request: Request) -> dict[str, Any]:
    try:
        data = await request.json()
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _with_busy(p: dict[str, Any]) -> dict[str, Any]:
    p["building"] = runner.busy(p["slug"])
    return p


async def list_projects(request: Request) -> Any:
    projects = [_with_busy(p) for p in depot.list_projects()]
    return {"root": str(depot.depot_root()), "projects": projects}


async def get_project(request: Request) -> Any:
    slug = request.path_params["slug"]
    project = _with_busy(depot.describe(depot.project_dir(slug)))
    project["build_source"] = depot.build_source(slug)
    return project


async def thumbnail(request: Request) -> Any:
    thumb = depot.project_dir(request.path_params["slug"]) / depot.THUMB_FILE
    if not thumb.is_file():
        return JSONResponse({"success": False, "error": "No thumbnail yet"}, status_code=404)
    return FileResponse(thumb, media_type="image/png", headers={"Cache-Control": "no-cache"})


async def create_project(request: Request) -> Any:
    body = await _body(request)
    from_session = bool(body.get("from_session"))
    path = depot.create_project(
        body.get("title", ""), body.get("description", ""), body.get("category", "general"), with_build=not from_session
    )
    if from_session:
        try:
            await session.save_session_to(path / depot.BLEND_FILE)
        except depot.DepotError:
            depot.delete_project(path.name)
            raise
        await runner.render_thumbnail(path.name)
    return depot.describe(path)


async def update_project(request: Request) -> Any:
    path = depot.update_meta(request.path_params["slug"], await _body(request))
    return depot.describe(path)


async def rebuild(request: Request) -> Any:
    return await runner.build(request.path_params["slug"])


async def render_thumb(request: Request) -> Any:
    return await runner.render_thumbnail(request.path_params["slug"])


async def open_project(request: Request) -> Any:
    slug = request.path_params["slug"]
    body = await _body(request)
    path = depot.project_dir(slug)
    built = None
    if not (path / depot.BLEND_FILE).is_file():
        built = await runner.build(slug)  # demos arrive without a .blend
        if not built["ok"]:
            return JSONResponse(
                {"success": False, "error": f"Build failed: {built['build']['error']}", "data": built}, status_code=500
            )
    result = await session.start(str(path / depot.BLEND_FILE), force=bool(body.get("force")))
    return {"session": result, "built": bool(built)}


async def duplicate(request: Request) -> Any:
    body = await _body(request)
    return depot.describe(depot.duplicate_project(request.path_params["slug"], body.get("title")))


async def delete(request: Request) -> Any:
    slug = request.path_params["slug"]
    if runner.busy(slug):
        raise depot.DepotError("A build for this project is running; wait for it to finish.", status=409)
    return {"trashed_to": depot.delete_project(slug)}


async def restore_demos(request: Request) -> Any:
    return {"restored": depot.seed_demos(force=True)}


async def session_status(request: Request) -> Any:
    return await session.status()


async def session_start(request: Request) -> Any:
    return await session.start()


async def session_stop(request: Request) -> Any:
    return await session.stop()


_tour_task: asyncio.Task | None = None


async def tour_get(request: Request) -> Any:
    return tour.snapshot()


async def tour_prepare(request: Request) -> Any:
    return await tour.prepare(force=bool((await _body(request)).get("force")))


async def tour_step(request: Request) -> Any:
    return await tour.step()


async def tour_run(request: Request) -> Any:
    """Start the remaining steps in the background; poll GET /api/v1/tour to follow."""
    global _tour_task
    if _tour_task and not _tour_task.done():
        raise depot.DepotError("The tour is already running.", status=409)
    if not tour.snapshot()["prepared"]:
        raise depot.DepotError("Start the tour first (it opens an empty scene in Blender).", status=409)
    _tour_task = asyncio.create_task(tour.run_all())
    await asyncio.sleep(0)
    return {**tour.snapshot(), "running": True}


async def tour_back(request: Request) -> Any:
    return await tour.back()


async def tour_pause(request: Request) -> Any:
    return tour.pause_run()


_build_task: asyncio.Task | None = None


async def build_get(request: Request) -> Any:
    return prompt.snapshot()


async def build_models(request: Request) -> Any:
    """Models the webapp can offer, and the one the builder would use with no choice made."""
    try:
        default = (await llm.resolve({})).public()
    except depot.DepotError:
        default = None
    return {"default": default, **(await llm.available())}


async def build_plan(request: Request) -> Any:
    b = await _body(request)
    return await prompt.plan(
        str(b.get("prompt", "")), b.get("llm") or {}, keep_scene=bool(b.get("keep_scene")), force=bool(b.get("force"))
    )


async def build_step(request: Request) -> Any:
    return await prompt.BUILD.step()


async def build_run(request: Request) -> Any:
    """Start the remaining steps in the background; poll GET /api/v1/build to follow."""
    global _build_task
    if _build_task and not _build_task.done():
        raise depot.DepotError("The build is already running.", status=409)
    if not prompt.BUILD.state["prepared"] or not prompt.BUILD.steps:
        raise depot.DepotError("Plan a build first.", status=409)
    _build_task = asyncio.create_task(prompt.BUILD.run_all())
    await asyncio.sleep(0)
    return {**prompt.snapshot(), "running": True}


async def build_back(request: Request) -> Any:
    await prompt.BUILD.back()
    return prompt.snapshot()


async def build_skip(request: Request) -> Any:
    prompt.BUILD.skip()
    return prompt.snapshot()


async def build_pause(request: Request) -> Any:
    prompt.BUILD.pause_run()
    return prompt.snapshot()


async def build_review(request: Request) -> Any:
    return await prompt.review((await _body(request)).get("llm") or {})


async def tripo_key_get(request: Request) -> Any:
    return tripo.key_status()


async def tripo_key_put(request: Request) -> Any:
    return tripo.save_key(str((await _body(request)).get("key") or ""))


async def tripo_balance(request: Request) -> Any:
    return await tripo.balance()


async def tripo_library(request: Request) -> Any:
    q = request.query_params
    return await tripo.library(q.get("q", ""), int(q.get("days", "31") or 31))


async def tripo_generate(request: Request) -> Any:
    return await tripo.generate(str((await _body(request)).get("prompt") or ""))


async def tripo_task(request: Request) -> Any:
    return await tripo.task(request.path_params["task_id"])


async def tripo_download(request: Request) -> Any:
    return await tripo.download(request.path_params["task_id"])


async def tripo_import(request: Request) -> Any:
    """Into the open Blender window (downloads first if needed)."""
    task_id = request.path_params["task_id"]
    path = tripo.local_file(task_id, "model")
    if path is None:
        path = Path((await tripo.download(task_id))["path"])
    return {"task_id": task_id, **await _import_into_blender(path)}


async def _import_into_blender(path: Path) -> dict[str, Any]:
    """A downloaded model file into the open Blender window, through blender_import."""
    fmt = path.suffix.lstrip(".").lower() or "glb"
    result = await call_tool("blender_import", {"operation": f"import_{fmt}", "filepath": str(path)})
    why = failed(result)
    if why:
        raise depot.DepotError(f"Import failed: {why}", 502)
    return {"path": str(path), "result": result}


async def key_get(request: Request) -> Any:
    return keys.status(request.path_params["service"])


async def key_put(request: Request) -> Any:
    return keys.save(request.path_params["service"], str((await _body(request)).get("key") or ""))


async def assets_search(request: Request) -> Any:
    q = request.query_params
    return await asset_sources.search(q.get("source", "polyhaven"), q.get("q", ""))


async def assets_downloaded(request: Request) -> Any:
    return asset_sources.downloaded_ids(request.path_params["source"])


async def assets_download(request: Request) -> Any:
    pp = request.path_params
    return await asset_sources.download(pp["source"], pp["asset_id"], await _body(request))


async def assets_import(request: Request) -> Any:
    """Into the open Blender window (downloads first if needed)."""
    pp = request.path_params
    have = asset_sources.local(pp["source"], pp["asset_id"]) or await asset_sources.download(
        pp["source"], pp["asset_id"], await _body(request)
    )
    return {"source": pp["source"], "id": pp["asset_id"], **await _import_into_blender(Path(have["path"]))}


async def materials_list(request: Request) -> Any:
    from blender_mcp import materials_catalog

    return {"materials": [m.public() for m in materials_catalog.CATALOG]}


async def materials_apply(request: Request) -> Any:
    from blender_mcp import materials_catalog

    try:
        return await materials_catalog.apply(request.path_params["material_id"])
    except LookupError as e:
        raise depot.DepotError(str(e), 404) from e
    except RuntimeError as e:
        raise depot.DepotError(str(e), 409) from e


async def tripo_thumb(request: Request) -> Any:
    path = tripo.local_file(request.path_params["task_id"], "thumb")
    if path is None:
        raise depot.DepotError("No local thumbnail.", 404)
    return FileResponse(path)


def routes() -> list[Route]:
    p = "/api/v1/projects"
    return [
        Route(p, _guard(list_projects), methods=["GET"]),
        Route(p, _guard(create_project), methods=["POST"]),
        Route(p + "/restore-demos", _guard(restore_demos), methods=["POST"]),
        Route(p + "/{slug}", _guard(get_project), methods=["GET"]),
        Route(p + "/{slug}", _guard(update_project), methods=["PATCH"]),
        Route(p + "/{slug}", _guard(delete), methods=["DELETE"]),
        Route(p + "/{slug}/thumbnail", _guard(thumbnail), methods=["GET"]),
        Route(p + "/{slug}/thumbnail", _guard(render_thumb), methods=["POST"]),
        Route(p + "/{slug}/rebuild", _guard(rebuild), methods=["POST"]),
        Route(p + "/{slug}/open", _guard(open_project), methods=["POST"]),
        Route(p + "/{slug}/duplicate", _guard(duplicate), methods=["POST"]),
        Route("/api/v1/blender/session", _guard(session_status), methods=["GET"]),
        Route("/api/v1/blender/session/start", _guard(session_start), methods=["POST"]),
        Route("/api/v1/blender/session/stop", _guard(session_stop), methods=["POST"]),
        Route("/api/v1/tour", _guard(tour_get), methods=["GET"]),
        Route("/api/v1/tour/prepare", _guard(tour_prepare), methods=["POST"]),
        Route("/api/v1/tour/step", _guard(tour_step), methods=["POST"]),
        Route("/api/v1/tour/run", _guard(tour_run), methods=["POST"]),
        Route("/api/v1/tour/back", _guard(tour_back), methods=["POST"]),
        Route("/api/v1/tour/pause", _guard(tour_pause), methods=["POST"]),
        Route("/api/v1/build", _guard(build_get), methods=["GET"]),
        Route("/api/v1/build/models", _guard(build_models), methods=["GET"]),
        Route("/api/v1/build/plan", _guard(build_plan), methods=["POST"]),
        Route("/api/v1/build/step", _guard(build_step), methods=["POST"]),
        Route("/api/v1/build/run", _guard(build_run), methods=["POST"]),
        Route("/api/v1/build/back", _guard(build_back), methods=["POST"]),
        Route("/api/v1/build/skip", _guard(build_skip), methods=["POST"]),
        Route("/api/v1/build/pause", _guard(build_pause), methods=["POST"]),
        Route("/api/v1/build/review", _guard(build_review), methods=["POST"]),
        Route("/api/v1/keys/{service}", _guard(key_get), methods=["GET"]),
        Route("/api/v1/keys/{service}", _guard(key_put), methods=["PUT"]),
        Route("/api/v1/assets/search", _guard(assets_search), methods=["GET"]),
        Route("/api/v1/assets/{source}/downloaded", _guard(assets_downloaded), methods=["GET"]),
        Route("/api/v1/assets/{source}/{asset_id}/download", _guard(assets_download), methods=["POST"]),
        Route("/api/v1/assets/{source}/{asset_id}/import", _guard(assets_import), methods=["POST"]),
        Route("/api/v1/materials", _guard(materials_list), methods=["GET"]),
        Route("/api/v1/materials/{material_id}/apply", _guard(materials_apply), methods=["POST"]),
        Route("/api/v1/tripo/key", _guard(tripo_key_get), methods=["GET"]),
        Route("/api/v1/tripo/key", _guard(tripo_key_put), methods=["PUT"]),
        Route("/api/v1/tripo/balance", _guard(tripo_balance), methods=["GET"]),
        Route("/api/v1/tripo/library", _guard(tripo_library), methods=["GET"]),
        Route("/api/v1/tripo/generate", _guard(tripo_generate), methods=["POST"]),
        Route("/api/v1/tripo/tasks/{task_id}", _guard(tripo_task), methods=["GET"]),
        Route("/api/v1/tripo/tasks/{task_id}/download", _guard(tripo_download), methods=["POST"]),
        Route("/api/v1/tripo/tasks/{task_id}/import", _guard(tripo_import), methods=["POST"]),
        Route("/api/v1/tripo/tasks/{task_id}/thumbnail", _guard(tripo_thumb), methods=["GET"]),
    ]
