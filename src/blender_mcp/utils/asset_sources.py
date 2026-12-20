"""Search and download ready-made models: Poly Haven (CC0, no key) and Sketchfab (browser-driven, token kept in the browser).

Downloads land in the depot under ``_assets/<source>/<id>/`` with a
``LICENSE.txt``; ``local()`` gives the file to hand to ``blender_import``.

Poly Haven: api.polyhaven.com. Their terms ask for an identifying User-Agent.
Sketchfab: searched and asked for download links by the browser (see the
Sketchfab section); the backend stores the archive. Sketchfab requires
showing each model's licence and author and crediting Sketchfab, so results
carry both and every download writes them next to the files.
"""

from __future__ import annotations

import io
import json
import re
import time
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

import httpx

from blender_mcp.projects.depot import DepotError, depot_root, now_iso

UA = {"User-Agent": "blender-mcp (+https://github.com/sandraschi/blender-mcp)"}
POLYHAVEN = "https://api.polyhaven.com"
SOURCES = ("polyhaven", "sketchfab")
_ID = re.compile(r"^[A-Za-z0-9_-]{2,80}$")
_ph_cache: dict[str, Any] = {"at": 0.0, "assets": {}}


def _check(source: str, asset_id: str) -> None:
    if source not in SOURCES:
        raise DepotError(f"Unknown source '{source}'. Use one of: {', '.join(SOURCES)}", 404)
    if not _ID.fullmatch(asset_id or ""):
        raise DepotError("Not a valid model id.", 400)


def asset_dir(source: str, asset_id: str) -> Path:
    _check(source, asset_id)
    return depot_root() / "_assets" / source / asset_id


def _meta_path(source: str, asset_id: str) -> Path:
    return asset_dir(source, asset_id) / "asset.json"


def local(source: str, asset_id: str) -> dict[str, Any] | None:
    """What was downloaded for this model, or None."""
    try:
        meta = json.loads(_meta_path(source, asset_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    path = asset_dir(source, asset_id) / meta.get("file", "")
    return {**meta, "path": str(path)} if meta.get("file") and path.is_file() else None


def downloaded_ids(source: str) -> list[str]:
    """Ids of the models of ``source`` that are in the depot."""
    if source not in SOURCES:
        raise DepotError(f"Unknown source '{source}'.", 404)
    folder = depot_root() / "_assets" / source
    return sorted(p.name for p in folder.iterdir() if (p / "asset.json").is_file()) if folder.is_dir() else []


def _downloaded(source: str, asset_id: str) -> bool:
    try:
        return local(source, asset_id) is not None
    except DepotError:
        return False


async def _get(url: str, **kw: Any) -> httpx.Response:
    async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
        r = await client.get(url, **kw)
    return r


# -- Poly Haven ----------------------------------------------------------------


async def _ph_assets() -> dict[str, Any]:
    """The model list (about 500), cached for an hour."""
    if _ph_cache["assets"] and time.time() - _ph_cache["at"] < 3600:
        return _ph_cache["assets"]
    r = await _get(f"{POLYHAVEN}/assets", params={"t": "models"}, headers=UA)
    if r.status_code != 200:
        raise DepotError(f"Poly Haven: HTTP {r.status_code}", 502)
    _ph_cache.update(at=time.time(), assets=r.json())
    return _ph_cache["assets"]


def _ph_score(q: list[str], a: dict[str, Any], asset_id: str) -> int:
    hay = {
        "name": f"{a.get('name', '')} {asset_id}".lower(),
        "tags": " ".join(a.get("tags", []) + a.get("categories", [])).lower(),
        "desc": str(a.get("description", "")).lower(),
    }
    score = 0
    for w in q:
        if w in hay["name"]:
            score += 3
        elif w in hay["tags"]:
            score += 2
        elif w in hay["desc"]:
            score += 1
        else:
            return 0  # every word must match somewhere
    return score


async def search_polyhaven(query: str, limit: int = 48) -> dict[str, Any]:
    assets = await _ph_assets()
    words = query.lower().split()
    scored = (
        [(_ph_score(words, a, k), k, a) for k, a in assets.items()] if words else [(1, k, a) for k, a in assets.items()]
    )
    hits = sorted((s for s in scored if s[0] > 0), key=lambda s: (-s[0], s[1]))[:limit]
    return {
        "items": [
            {
                "source": "polyhaven",
                "id": k,
                "name": a.get("name", k),
                "thumbnail_url": f"https://cdn.polyhaven.com/asset_img/thumbs/{k}.png?width=256",
                "author": ", ".join(a.get("authors", {})),
                "license": "CC0",
                "faces": a.get("polycount"),
                "page_url": f"https://polyhaven.com/a/{k}",
                "downloaded": _downloaded("polyhaven", k),
            }
            for _, k, a in hits
        ],
        "total": sum(1 for s in scored if s[0] > 0),
        "next": None,
    }


async def download_polyhaven(asset_id: str, resolution: str = "1k") -> dict[str, Any]:
    """glTF plus its .bin and textures, at 1k/2k/4k textures."""
    _check("polyhaven", asset_id)
    r = await _get(f"{POLYHAVEN}/files/{asset_id}", headers=UA)
    if r.status_code == 404:
        raise DepotError("Poly Haven has no model with that id.", 404)
    if r.status_code != 200:
        raise DepotError(f"Poly Haven: HTTP {r.status_code}", 502)
    gltf = r.json().get("gltf") or {}
    entry = (gltf.get(resolution) or gltf.get("1k") or next(iter(gltf.values()), {})).get("gltf")
    if not entry:
        raise DepotError("Poly Haven offers no glTF for this model.", 404)
    files = {f"{asset_id}.gltf": entry["url"], **{k: v["url"] for k, v in (entry.get("include") or {}).items()}}
    folder = asset_dir("polyhaven", asset_id)
    async with httpx.AsyncClient(timeout=300.0, follow_redirects=True, headers=UA) as client:
        for rel, url in files.items():
            dest = _safe_join(folder, rel)
            resp = await client.get(url)
            resp.raise_for_status()
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(resp.content)
    info = (await _ph_assets()).get(asset_id, {})
    return _finish(
        "polyhaven",
        asset_id,
        f"{asset_id}.gltf",
        name=info.get("name", asset_id),
        author=", ".join(info.get("authors", {})),
        license="CC0 1.0 (public domain)",
        page_url=f"https://polyhaven.com/a/{asset_id}",
        credit="Poly Haven (polyhaven.com)",
    )


# -- Sketchfab -----------------------------------------------------------------
# Sketchfab's API sits behind an AWS WAF that challenges server-side clients
# (HTTP 202, x-amzn-waf-action: challenge) and allows cross-origin calls from
# browsers. So the webapp searches and asks for the download links itself, with
# the user's token kept in the browser; the backend only fetches the archive
# from Sketchfab's storage link it is handed and files it with the licence.

_SF_HOSTS = re.compile(r"^(?:[a-z0-9-]+\.)*(?:sketchfab\.com|s3\.amazonaws\.com|amazonaws\.com)$")


def _check_sf_url(url: str) -> None:
    host = httpx.URL(url).host if url.startswith("https://") else ""
    if not host or not _SF_HOSTS.fullmatch(host) or ("amazonaws.com" in host and "sketchfab" not in host):
        raise DepotError("That is not a Sketchfab download link.", 400)


async def store_sketchfab(asset_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Download a model from the links the browser got from Sketchfab: GLB if given, else the glTF zip."""
    _check("sketchfab", asset_id)
    glb, gltf = str(body.get("glb_url") or ""), str(body.get("gltf_url") or "")
    if not glb and not gltf:
        raise DepotError("Sketchfab offers no glTF or GLB for this model.", 404)
    url = glb or gltf
    _check_sf_url(url)
    folder = asset_dir("sketchfab", asset_id)
    folder.mkdir(parents=True, exist_ok=True)
    async with httpx.AsyncClient(timeout=600.0, follow_redirects=True) as client:
        resp = await client.get(url)
    if resp.status_code != 200:
        raise DepotError(f"Sketchfab storage answered HTTP {resp.status_code} (links expire after a few minutes).", 502)
    if glb:
        (folder / "model.glb").write_bytes(resp.content)
        main = "model.glb"
    else:
        main = _unzip(resp.content, folder)
    return _finish(
        "sketchfab",
        asset_id,
        main,
        name=str(body.get("name") or asset_id),
        author=body.get("author"),
        license=body.get("license"),
        page_url=str(body.get("page_url") or f"https://sketchfab.com/3d-models/{asset_id}"),
        credit="Sketchfab (sketchfab.com)",
    )


# -- shared --------------------------------------------------------------------


def _safe_join(folder: Path, rel: str) -> Path:
    """A path inside ``folder``; refuses absolute paths and '..'."""
    p = PurePosixPath(rel.replace("\\", "/"))
    if p.is_absolute() or ".." in p.parts or not p.parts:
        raise DepotError(f"Refusing an unsafe file path in the download: {rel}", 502)
    return folder.joinpath(*p.parts)


def _unzip(data: bytes, folder: Path) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        for n in names:
            dest = _safe_join(folder, n)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(n))
    gltfs = sorted((n for n in names if n.lower().endswith((".gltf", ".glb"))), key=lambda n: (n.count("/"), n))
    if not gltfs:
        raise DepotError("The Sketchfab archive has no .gltf file.", 502)
    return gltfs[0]


def _finish(source: str, asset_id: str, main: str, **meta: Any) -> dict[str, Any]:
    folder = asset_dir(source, asset_id)
    lines = [
        f"{meta.get('name')}",
        f"Author: {meta.get('author') or 'unknown'}",
        f"License: {meta.get('license') or 'see the model page'}",
        f"Source: {meta.get('page_url')}",
        f"Provided by {meta.get('credit')}. Keep this attribution with the model wherever it is used.",
    ]
    (folder / "LICENSE.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    record = {"source": source, "id": asset_id, "file": main, "downloaded_at": now_iso(), **meta}
    _meta_path(source, asset_id).write_text(json.dumps(record, indent=2), encoding="utf-8")
    return {**record, "path": str(folder / main)}


async def search(source: str, query: str) -> dict[str, Any]:
    if source == "polyhaven":
        return await search_polyhaven(query)
    if source == "sketchfab":
        raise DepotError("Sketchfab is searched from the browser (its API refuses server clients).", 400)
    raise DepotError(f"Unknown source '{source}'.", 404)


async def download(source: str, asset_id: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Poly Haven by id; Sketchfab from the links the browser got (see ``store_sketchfab``)."""
    _check(source, asset_id)
    if source == "polyhaven":
        return await download_polyhaven(asset_id)
    return await store_sketchfab(asset_id, body or {})
