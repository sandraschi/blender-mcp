"""API keys saved from the webapp (``~/.blender-mcp/keys.json``); an environment variable always wins.

Keys never leave the backend: clients only see whether one is set, where it
comes from, and its last 4 characters.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from blender_mcp.projects.depot import DepotError

KEY_FILE = Path.home() / ".blender-mcp" / "keys.json"

# service -> (environment variable, where to get a key)
SERVICES: dict[str, tuple[str, str]] = {
    "tripo": ("TRIPO_API_KEY", "the Tripo developer console"),
}


def _service(name: str) -> tuple[str, str]:
    if name not in SERVICES:
        raise DepotError(f"Unknown service '{name}'. Known: {', '.join(SERVICES)}", 404)
    return SERVICES[name]


def _saved() -> dict[str, str]:
    try:
        data = json.loads(KEY_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def get(name: str) -> str | None:
    env, _ = _service(name)
    return os.getenv(env, "").strip() or _saved().get(name) or None


def status(name: str) -> dict[str, Any]:
    env, where = _service(name)
    key = get(name)
    return {
        "configured": bool(key),
        "source": "env" if os.getenv(env, "").strip() else ("saved" if key else None),
        "hint": f"...{key[-4:]}" if key else None,
        "env_var": env,
        "where": where,
    }


def save(name: str, key: str) -> dict[str, Any]:
    """Save (or with an empty key, remove) a key. The environment variable still wins."""
    _service(name)
    key = key.strip()
    if key and not re.fullmatch(r"[A-Za-z0-9_\-.]{16,200}", key):
        raise DepotError("That does not look like an API key (copy it again from the service).", 400)
    keys = _saved()
    if key:
        keys[name] = key
    else:
        keys.pop(name, None)
    KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    KEY_FILE.write_text(json.dumps(keys, indent=2), encoding="utf-8")
    return status(name)
