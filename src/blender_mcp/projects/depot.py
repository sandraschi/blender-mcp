"""Filesystem side of the project depot: list, read, create, duplicate, delete.

Nothing here starts Blender; see ``runner.py`` for builds and ``session.py`` for the GUI.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROJECT_FILE = "project.json"
BUILD_FILE = "build.py"
BLEND_FILE = "scene.blend"
THUMB_FILE = "thumbnail.png"
EXPORTS_DIR = "exports"
TRASH_DIR = ".trash"
SEEDED_FILE = ".seeded.json"

DEMOS_DIR = Path(__file__).resolve().parent.parent / "demos"

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")

DEFAULT_BUILD = '''"""Starter scene: replace this with your own bpy code.

Runs headless in a fresh factory scene; the depot saves scene.blend and renders
thumbnail.png afterwards, so the script only has to build the scene.
"""

import bpy

bpy.ops.mesh.primitive_monkey_add(location=(0, 0, 1))
bpy.ops.object.shade_smooth()
bpy.ops.mesh.primitive_plane_add(size=10)
bpy.ops.object.camera_add(location=(5, -5, 3.5), rotation=(1.15, 0, 0.785))
bpy.context.scene.camera = bpy.context.active_object
bpy.ops.object.light_add(type="SUN", location=(3, -2, 6))
bpy.context.active_object.data.energy = 3
'''


class DepotError(Exception):
    """A request the depot refuses; ``status`` is the HTTP status to answer with."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def now_iso() -> str:
    """Current UTC time, ISO 8601, second precision."""
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def _default_root() -> Path:
    env = os.environ.get("BLENDER_MCP_PROJECTS_DIR")
    if env:
        return Path(env).expanduser()
    repo = Path(__file__).resolve().parents[3]
    if (repo / "pyproject.toml").is_file() and (repo / "src" / "blender_mcp").is_dir():
        return repo / "projects"
    return Path.home() / ".blender-mcp" / "projects"


def depot_root() -> Path:
    """The depot folder, created on first use."""
    root = _default_root()
    root.mkdir(parents=True, exist_ok=True)
    return root


def slugify(title: str) -> str:
    """Lowercase ASCII slug from a title; never empty."""
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:48].strip("-")
    return slug or "project"


def _unique_slug(base: str) -> str:
    root = depot_root()
    slug, n = base, 2
    while (root / slug).exists():
        slug = f"{base}-{n}"
        n += 1
    return slug


def project_dir(slug: str) -> Path:
    """Folder of an existing project; refuses anything that is not a plain slug."""
    if not _SLUG_RE.match(slug or ""):
        raise DepotError(f"Invalid project id: {slug!r}")
    path = depot_root() / slug
    if not (path / PROJECT_FILE).is_file():
        raise DepotError(f"No project {slug!r}", status=404)
    return path


def read_meta(path: Path) -> dict[str, Any]:
    try:
        return json.loads((path / PROJECT_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {"title": path.name, "description": f"project.json unreadable: {e}"}


def write_meta(path: Path, meta: dict[str, Any]) -> None:
    tmp = path / (PROJECT_FILE + ".tmp")
    tmp.write_text(json.dumps(meta, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    tmp.replace(path / PROJECT_FILE)


def _mtime_iso(path: Path) -> str | None:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, UTC).replace(microsecond=0).isoformat()
    except OSError:
        return None


def describe(path: Path) -> dict[str, Any]:
    """The JSON shape the webapp gets for one project."""
    meta = read_meta(path)
    blend = path / BLEND_FILE
    thumb = path / THUMB_FILE
    exports = path / EXPORTS_DIR
    slug = path.name
    return {
        "slug": slug,
        "title": meta.get("title") or slug,
        "description": meta.get("description", ""),
        "category": meta.get("category", "general"),
        "tags": meta.get("tags", []),
        "source": meta.get("source", "user"),
        "min_blender": meta.get("min_blender"),
        "created": meta.get("created"),
        "updated": _mtime_iso(blend) or meta.get("updated") or meta.get("created"),
        "has_build": (path / BUILD_FILE).is_file(),
        "has_blend": blend.is_file(),
        "blend_path": str(blend),
        "blend_bytes": blend.stat().st_size if blend.is_file() else 0,
        "thumbnail_url": (
            f"/api/v1/projects/{slug}/thumbnail?v={int(thumb.stat().st_mtime)}" if thumb.is_file() else None
        ),
        "exports": sorted(p.name for p in exports.iterdir()) if exports.is_dir() else [],
        "last_build": meta.get("last_build"),
        "folder": str(path),
    }


def list_projects() -> list[dict[str, Any]]:
    seed_demos()
    root = depot_root()
    out = []
    for path in sorted(root.iterdir()):
        if path.is_dir() and not path.name.startswith(".") and (path / PROJECT_FILE).is_file():
            out.append(describe(path))
    return out


def build_source(slug: str) -> str | None:
    build = project_dir(slug) / BUILD_FILE
    return build.read_text(encoding="utf-8") if build.is_file() else None


# ---------------------------------------------------------------------------
# Demo seeding
# ---------------------------------------------------------------------------


def _seeded(root: Path) -> set[str]:
    try:
        return set(json.loads((root / SEEDED_FILE).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return set()


def seed_demos(force: bool = False) -> list[str]:
    """Copy bundled demos into the depot once each.

    A demo the user deleted is not brought back unless ``force`` is set (the
    webapp's "Restore demos" button); a demo folder that already exists is never
    overwritten.
    """
    if not DEMOS_DIR.is_dir():
        return []
    root = depot_root()
    done = _seeded(root)
    added = []
    for demo in sorted(DEMOS_DIR.iterdir()):
        if not (demo / PROJECT_FILE).is_file():
            continue
        target = root / demo.name
        if target.exists() or (demo.name in done and not force):
            continue
        shutil.copytree(demo, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        meta = read_meta(target)
        meta.update({"source": "demo", "created": now_iso()})
        write_meta(target, meta)
        done.add(demo.name)
        added.append(demo.name)
    if added:
        (root / SEEDED_FILE).write_text(json.dumps(sorted(done)), encoding="utf-8")
    return added


# ---------------------------------------------------------------------------
# Mutations
# ---------------------------------------------------------------------------


def create_project(title: str, description: str = "", category: str = "general", with_build: bool = True) -> Path:
    title = (title or "").strip()
    if not title:
        raise DepotError("A project needs a title")
    path = depot_root() / _unique_slug(slugify(title))
    path.mkdir(parents=True)
    if with_build:
        (path / BUILD_FILE).write_text(DEFAULT_BUILD, encoding="utf-8")
    write_meta(
        path,
        {
            "title": title,
            "description": description.strip(),
            "category": category or "general",
            "tags": [],
            "source": "user",
            "created": now_iso(),
        },
    )
    return path


def duplicate_project(slug: str, title: str | None = None) -> Path:
    src = project_dir(slug)
    meta = read_meta(src)
    new_title = (title or "").strip() or f"{meta.get('title', slug)} (copy)"
    dst = depot_root() / _unique_slug(slugify(new_title))
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("*.blend1", "__pycache__"))
    meta.update({"title": new_title, "source": "user", "created": now_iso(), "duplicated_from": slug})
    write_meta(dst, meta)
    return dst


def update_meta(slug: str, changes: dict[str, Any]) -> Path:
    path = project_dir(slug)
    meta = read_meta(path)
    for key in ("title", "description", "category"):
        if key in changes and isinstance(changes[key], str):
            meta[key] = changes[key].strip()
    if isinstance(changes.get("tags"), list):
        meta["tags"] = [str(t).strip() for t in changes["tags"] if str(t).strip()]
    if not meta.get("title"):
        raise DepotError("A project needs a title")
    write_meta(path, meta)
    return path


def delete_project(slug: str) -> str:
    """Move a project to ``<depot>/.trash/`` (recoverable); returns the trash path."""
    path = project_dir(slug)
    trash = depot_root() / TRASH_DIR
    trash.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    dest = trash / f"{slug}-{stamp}"
    shutil.move(str(path), str(dest))
    return str(dest)
