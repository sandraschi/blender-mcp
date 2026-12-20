"""Tripo 3D (openapi.tripo3d.ai v3): key, balance, your generations, download into the depot.

Tripo has no public model catalogue in its API. What you can list is your own
work: ``/account/usage/history`` gives the ids of your successful tasks (at
most 31 days per query, no prompts) and ``/tasks/list`` their details
(thumbnail and model URLs while the files are kept, 7 days). So the library
here is your Tripo history merged with a local index of everything generated
or downloaded through blender-mcp, which keeps the prompt and the files.

The key comes from ``TRIPO_API_KEY`` or, failing that, from the key saved in
the webapp (``~/.blender-mcp/keys.json``). It is never sent back to a client.
"""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from blender_mcp.projects.depot import DepotError, depot_root, now_iso

BASE = "https://openapi.tripo3d.ai/v3"
MODEL = "v3.1-20260211"  # Tripo's recommended H-series model; v2.5 was retired 2026-12-01
KEY_FILE = Path.home() / ".blender-mcp" / "keys.json"
DONE = {"success"}
FAILED = {"failed", "cancelled", "banned", "expired"}
_TASK_ID = re.compile(r"^[A-Za-z0-9_-]{6,80}$")


# -- key -----------------------------------------------------------------------


def _saved_keys() -> dict[str, str]:
    try:
        data = json.loads(KEY_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def api_key() -> str | None:
    """TRIPO_API_KEY wins; otherwise the key saved from the webapp."""
    return os.getenv("TRIPO_API_KEY", "").strip() or _saved_keys().get("tripo") or None


def key_status() -> dict[str, Any]:
    """Whether a key is set and where from; only its last 4 characters."""
    env = os.getenv("TRIPO_API_KEY", "").strip()
    key = api_key()
    return {
        "configured": bool(key),
        "source": "env" if env else ("saved" if key else None),
        "hint": f"...{key[-4:]}" if key else None,
    }


def save_key(key: str) -> dict[str, Any]:
    """Save (or with an empty key, remove) the webapp key. The env var still wins."""
    key = key.strip()
    if key and not re.fullmatch(r"[A-Za-z0-9_\-.]{16,200}", key):
        raise DepotError("That does not look like a Tripo API key (copy it from the Tripo console).", 400)
    keys = _saved_keys()
    if key:
        keys["tripo"] = key
    else:
        keys.pop("tripo", None)
    KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    KEY_FILE.write_text(json.dumps(keys, indent=2), encoding="utf-8")
    return key_status()


# -- HTTP ----------------------------------------------------------------------


async def _call(method: str, path: str, **kw: Any) -> Any:
    key = api_key()
    if not key:
        raise DepotError("No Tripo API key. Add one in Settings, or set TRIPO_API_KEY.", 400)
    async with httpx.AsyncClient(timeout=60.0) as client:
        r = await client.request(method, BASE + path, headers={"Authorization": f"Bearer {key}"}, **kw)
    try:
        payload = r.json()
    except ValueError:
        payload = {}
    if r.status_code >= 400 or payload.get("code", 0) != 0:
        msg = payload.get("message") or r.reason_phrase or "request failed"
        hint = payload.get("suggestion")
        status = 401 if r.status_code in (401, 403) else 502
        raise DepotError(f"Tripo: {msg}" + (f" ({hint})" if hint else ""), status)
    return payload.get("data")


async def balance() -> dict[str, Any]:
    """Credits left (1 credit = 0.01 USD)."""
    return await _call("GET", "/account/balance")


async def task(task_id: str) -> dict[str, Any]:
    _check_id(task_id)
    return await _call("GET", f"/tasks/{task_id}")


async def generate(prompt: str, model: str = MODEL) -> dict[str, Any]:
    """Start a text-to-model task; returns the task id. Costs credits."""
    prompt = prompt.strip()
    if not prompt:
        raise DepotError("Describe what to generate.", 400)
    data = await _call("POST", "/generation/text-to-model", json={"prompt": prompt[:1024], "model": model})
    task_id = str((data or {}).get("task_id") or "")
    if not task_id:
        raise DepotError("Tripo did not return a task id.", 502)
    _remember(task_id, prompt=prompt, created_at=now_iso())
    return {"task_id": task_id}


def _check_id(task_id: str) -> None:
    if not _TASK_ID.fullmatch(task_id or ""):
        raise DepotError("Not a Tripo task id.", 400)


# -- local index ---------------------------------------------------------------


def assets_dir() -> Path:
    d = depot_root() / "_assets" / "tripo"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _index_path() -> Path:
    return assets_dir() / "index.json"


def _index() -> dict[str, dict[str, Any]]:
    try:
        data = json.loads(_index_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _remember(task_id: str, **fields: Any) -> dict[str, Any]:
    idx = _index()
    row = idx.get(task_id, {"task_id": task_id})
    row.update({k: v for k, v in fields.items() if v is not None})
    idx[task_id] = row
    _index_path().write_text(json.dumps(idx, indent=2), encoding="utf-8")
    return row


def local_file(task_id: str, kind: str) -> Path | None:
    """The downloaded model or thumbnail of a task, if it is here."""
    _check_id(task_id)
    name = _index().get(task_id, {}).get("model_file" if kind == "model" else "thumb_file")
    path = assets_dir() / name if name else None
    return path if path and path.is_file() else None


# -- library -------------------------------------------------------------------


def _row(t: dict[str, Any], local: dict[str, Any] | None) -> dict[str, Any]:
    local = local or {}
    out = t.get("output") or {}
    return {
        "task_id": t.get("task_id") or local.get("task_id"),
        "type": t.get("type") or local.get("type") or "text_to_model",
        "status": t.get("status") or local.get("status") or "success",
        "progress": t.get("progress"),
        "prompt": local.get("prompt"),
        "created_at": t.get("created_at") or local.get("created_at"),
        "thumbnail_url": out.get("rendered_image_url") or out.get("generated_image_url"),
        "model_url_live": bool(out.get("model_url")),
        "files_expire_at": t.get("files_expire_at"),
        "files_expired": bool(t.get("files_expired")),
        "downloaded": bool(local.get("model_file")),
        "credits": t.get("credits_consumed") or local.get("credits"),
        "error": t.get("error_message"),
    }


async def library(query: str = "", days: int = 31) -> dict[str, Any]:
    """Your Tripo generations of the last ``days`` (max 31) plus everything kept locally."""
    days = max(1, min(int(days), 31))
    idx = _index()
    end = datetime.now(UTC).replace(microsecond=0)
    params: dict[str, Any] = {
        "start_time": (end - timedelta(days=days)).isoformat().replace("+00:00", "Z"),
        "end_time": end.isoformat().replace("+00:00", "Z"),
        "page_size": 100,
    }
    ids: list[str] = []
    for _ in range(10):  # 1000 tasks is plenty for a month
        page = await _call("GET", "/account/usage/history", params=params) or {}
        ids += [str(i["task_id"]) for i in page.get("items", []) if i.get("task_id")]
        if not page.get("has_more") or not page.get("next_cursor"):
            break
        params["cursor"] = page["next_cursor"]
    # tasks started here that are still running are not in the history yet
    ids += [t for t, row in idx.items() if t not in ids and not row.get("model_file")]
    remote: dict[str, dict[str, Any]] = {}
    for i in range(0, len(ids), 100):
        data = await _call("POST", "/tasks/list", json={"task_ids": ids[i : i + 100]}) or {}
        remote.update(data.get("tasks") or {})
    rows = [_row(remote.get(t, {}), idx.get(t)) for t in dict.fromkeys(ids + list(idx))]
    q = query.strip().lower()
    if q:
        rows = [r for r in rows if q in (r["prompt"] or "").lower() or q in (r["task_id"] or "").lower()]
    rows.sort(key=lambda r: r["created_at"] or "", reverse=True)
    return {"items": rows, "days": days}


async def download(task_id: str) -> dict[str, Any]:
    """Save a finished task's model (GLB) and thumbnail into the depot."""
    t = await task(task_id)
    status = t.get("status")
    if status not in DONE:
        raise DepotError(f"Task is {status}, nothing to download yet.", 409)
    out = t.get("output") or {}
    if t.get("files_expired") or not out.get("model_url"):
        raise DepotError("Tripo no longer keeps the files of this task (kept 7 days).", 410)
    files: dict[str, str] = {}
    async with httpx.AsyncClient(timeout=300.0, follow_redirects=True) as client:
        for kind, url in (("model", out.get("model_url")), ("thumb", out.get("rendered_image_url"))):
            if not url:
                continue
            r = await client.get(url)
            r.raise_for_status()
            ext = Path(url.split("?")[0]).suffix.lower() or (".glb" if kind == "model" else ".webp")
            name = f"{task_id}{'' if kind == 'model' else '_thumb'}{ext}"
            (assets_dir() / name).write_bytes(r.content)
            files[f"{kind}_file"] = name
    row = _remember(
        task_id,
        type=t.get("type"),
        status=status,
        created_at=t.get("created_at"),
        credits=t.get("credits_consumed"),
        downloaded_at=now_iso(),
        **files,
    )
    return {**row, "path": str(assets_dir() / row["model_file"])}
