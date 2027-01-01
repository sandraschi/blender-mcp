"""MCP client configuration rendering and writing for blender-mcp.

Supports the following MCP clients:

- ``claude``  - Claude Desktop (``claude_desktop_config.json``)
- ``vscode``  - VS Code / GitHub Copilot (``.vscode/mcp.json``, alias ``copilot``)
- ``codex``   - OpenAI Codex CLI (``~/.codex/config.toml``)
- ``pi``      - Pendant / pi VS Code extension (``~/.pi/agent/mcp.json``)

Every client supports the ``stdio`` transport and the streamable ``http``
transport (``http://HOST:PORT/mcp``).  All rendered text is LF-only, UTF-8.
"""

from __future__ import annotations

import json
import os
import platform
import re
import sys
import tempfile
import tomllib
from pathlib import Path

__all__ = [
    "CLIENTS",
    "DEFAULT_HOST",
    "DEFAULT_PORT",
    "PI_SCHEMA",
    "SERVER_NAME",
    "build_config",
    "default_path",
    "merge_json_config",
    "merge_toml_config",
    "resolve_client",
    "stdio_server_entry",
    "write_config",
]

#: Canonical client identifiers.
CLIENTS = ("claude", "vscode", "codex", "pi")

#: Accepted aliases -> canonical client id.
_ALIASES = {"copilot": "vscode"}

SERVER_NAME = "blender-mcp"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 10849
PI_SCHEMA = "https://pi.dev/schemas/mcp.schema.json"
PI_DESCRIPTION = "Blender 3D modeling, materials, animation and rendering"

CODEX_STARTUP_TIMEOUT_SEC = 30
CODEX_TOOL_TIMEOUT_SEC = 600

_TRANSPORTS = ("stdio", "http")

# Matches a TOML table header for [mcp_servers.blender-mcp] (bare or quoted key).
_CODEX_SECTION_RE = re.compile(
    r'^\s*\[\s*mcp_servers\s*\.\s*(?:blender-mcp|"blender-mcp"|\'blender-mcp\')\s*\]\s*(?:#.*)?$'
)
# A nested subtable under the server entry, e.g. [mcp_servers.blender-mcp.env].
_CODEX_SUBTABLE_RE = re.compile(r'^\s*\[\s*mcp_servers\s*\.\s*(?:blender-mcp|"blender-mcp"|\'blender-mcp\')\s*\.')
# Any TOML table header line.
_ANY_HEADER_RE = re.compile(r"^\s*\[")


def _codex_entry_defined(parsed: dict) -> bool:
    """Return True when parsed TOML already defines ``mcp_servers.blender-mcp``."""
    servers = parsed.get("mcp_servers")
    return isinstance(servers, dict) and SERVER_NAME in servers


def resolve_client(name: str) -> str:
    """Resolve a user-supplied client name to a canonical client id.

    ``copilot`` is accepted as an alias for ``vscode``.
    """
    key = str(name).strip().lower()
    key = _ALIASES.get(key, key)
    if key not in CLIENTS:
        allowed = ", ".join([*CLIENTS, *_ALIASES])
        raise ValueError(f"Unknown client {name!r}; expected one of: {allowed}")
    return key


def _http_url(host: str, port: int) -> str:
    return f"http://{host}:{port}/mcp"


def stdio_server_entry() -> dict:
    """Return the stdio server entry pointing at the active Python interpreter."""
    return {
        "command": sys.executable,
        "args": ["-m", "blender_mcp.cli", "--stdio"],
        "env": {"PYTHONUNBUFFERED": "1", "FASTMCP_CHECK_FOR_UPDATES": "off"},
    }


def _toml_string(value: str) -> str:
    """Quote a Python string as a TOML basic string.

    JSON string escaping (``json.dumps``) produces output that is valid TOML
    basic-string quoting, including Windows backslashes and quotes.
    """
    return json.dumps(value)


def _build_codex_toml(transport: str, host: str, port: int) -> str:
    lines = [f"[mcp_servers.{SERVER_NAME}]"]
    if transport == "stdio":
        entry = stdio_server_entry()
        lines.append(f"command = {_toml_string(entry['command'])}")
        lines.append("args = [" + ", ".join(_toml_string(arg) for arg in entry["args"]) + "]")
        env_pairs = ", ".join(f"{key} = {_toml_string(value)}" for key, value in entry["env"].items())
        lines.append(f"env = {{ {env_pairs} }}")
    else:
        lines.append(f"url = {_toml_string(_http_url(host, port))}")
    lines.append(f"startup_timeout_sec = {CODEX_STARTUP_TIMEOUT_SEC}")
    lines.append(f"tool_timeout_sec = {CODEX_TOOL_TIMEOUT_SEC}")
    return "\n".join(lines) + "\n"


def build_config(
    client: str,
    *,
    transport: str = "stdio",
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
) -> str:
    """Render the configuration file text for *client*.

    Args:
        client: Client name (see :func:`resolve_client`).
        transport: ``"stdio"`` or ``"http"``.
        host: Host used for the HTTP transport URL.
        port: Port used for the HTTP transport URL.

    Returns:
        Rendered configuration text (JSON or TOML), LF endings, trailing newline.
    """
    resolved = resolve_client(client)
    if transport not in _TRANSPORTS:
        raise ValueError(f"Unknown transport {transport!r}; expected one of: {', '.join(_TRANSPORTS)}")

    if resolved == "codex":
        return _build_codex_toml(transport, host, port)

    if resolved == "claude":
        if transport == "stdio":
            entry: dict = stdio_server_entry()
        else:
            entry = {"url": _http_url(host, port)}
        return json.dumps({"mcpServers": {SERVER_NAME: entry}}, indent=2) + "\n"

    if resolved == "vscode":
        if transport == "stdio":
            entry = {"type": "stdio", **stdio_server_entry()}
        else:
            entry = {"type": "http", "url": _http_url(host, port)}
        return json.dumps({"servers": {SERVER_NAME: entry}}, indent=2) + "\n"

    # pi / Pendant: mcpServers like Claude, plus exposure/timeout/description.
    if transport == "stdio":
        entry = {
            **stdio_server_entry(),
            "exposure": "deferred",
            "timeout": CODEX_TOOL_TIMEOUT_SEC,
            "description": PI_DESCRIPTION,
        }
    else:
        entry = {
            "url": _http_url(host, port),
            "exposure": "deferred",
            "timeout": CODEX_TOOL_TIMEOUT_SEC,
            "description": PI_DESCRIPTION,
        }
    payload = {"$schema": PI_SCHEMA, "mcpServers": {SERVER_NAME: entry}}
    return json.dumps(payload, indent=2) + "\n"


def _claude_user_config_path() -> Path:
    system = platform.system().lower()
    if system == "windows":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / "Claude" / "claude_desktop_config.json"
    if system == "darwin":
        return Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    return Path.home() / ".config" / "Claude" / "claude_desktop_config.json"


def default_path(client: str, project: bool = False) -> Path:
    """Return the default config path for *client*.

    ``project=True`` selects the project/workspace-scoped path where one exists.
    VS Code always resolves to the workspace ``.vscode/mcp.json``; its user-level
    ``mcp.json`` lives inside the VS Code profile directory, which is not a
    stable location to write to.
    """
    resolved = resolve_client(client)

    if resolved == "claude":
        if project:
            return Path.cwd() / ".mcp.json"
        return _claude_user_config_path()

    if resolved == "vscode":
        return Path.cwd() / ".vscode" / "mcp.json"

    if resolved == "codex":
        base = Path.cwd() if project else Path.home()
        return base / ".codex" / "config.toml"

    # pi / Pendant
    if project:
        return Path.cwd() / ".pi" / "mcp.json"
    return Path.home() / ".pi" / "agent" / "mcp.json"


def merge_json_config(path: Path, client: str, text: str) -> str:
    """Merge rendered JSON *text* into an existing JSON file at *path*.

    Only the ``blender-mcp`` server entry is replaced; unrelated servers and
    other top-level keys are preserved.  The ``$schema`` key is kept for pi.

    If *path* does not exist, *text* is returned unchanged.  If the existing
    file is not valid JSON, a ``ValueError`` is raised instead of clobbering it.
    """
    resolved = resolve_client(client)
    if resolved == "codex":
        raise ValueError("merge_json_config does not apply to codex (TOML); use merge_toml_config")
    path = Path(path)
    if not path.exists():
        return text

    try:
        existing = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Existing config {path} is not valid JSON; refusing to overwrite: {exc}") from exc
    if not isinstance(existing, dict):
        raise ValueError(f"Existing config {path} must contain a JSON object; refusing to overwrite")

    new_data = json.loads(text)
    servers_key = "servers" if resolved == "vscode" else "mcpServers"
    new_servers = new_data.get(servers_key, {})

    existing_servers = existing.get(servers_key)
    if servers_key in existing and not isinstance(existing_servers, dict):
        raise ValueError(f"Existing config {path} has a non-object {servers_key!r} value; refusing to overwrite it")
    if existing_servers is None:
        existing_servers = {}
    existing_servers.update(new_servers)
    existing[servers_key] = existing_servers

    schema = new_data.get("$schema")
    if resolved == "pi" and schema and "$schema" not in existing:
        existing["$schema"] = schema

    return json.dumps(existing, indent=2) + "\n"


def merge_toml_config(path: Path, text: str) -> str:
    """Merge *text* into an existing Codex TOML config file at *path*.

    If the existing file already has a ``[mcp_servers.blender-mcp]`` section,
    only that section is replaced; otherwise the new section is appended with a
    blank-line separator.  The merged result is validated with ``tomllib`` and a
    ``ValueError`` is raised if the existing file is unparseable or the merged
    text would not parse.
    """
    path = Path(path)
    new_body = text.replace("\r\n", "\n").strip("\n")

    if not path.exists():
        merged = new_body + "\n"
    else:
        existing_text = path.read_text(encoding="utf-8")
        try:
            parsed = tomllib.loads(existing_text)
        except tomllib.TOMLDecodeError as exc:
            raise ValueError(f"Existing config {path} is not valid TOML; refusing to overwrite: {exc}") from exc

        lines = existing_text.replace("\r\n", "\n").split("\n")
        start = next((idx for idx, line in enumerate(lines) if _CODEX_SECTION_RE.match(line)), None)
        has_subtable = any(_CODEX_SUBTABLE_RE.match(line) for line in lines)
        if _codex_entry_defined(parsed) and (start is None or has_subtable):
            raise ValueError(
                f"Existing config {path} already defines mcp_servers.{SERVER_NAME} in a layout that cannot "
                "be replaced safely (an inline table, dotted keys, or nested subtables such as "
                f"[mcp_servers.{SERVER_NAME}.env]). Remove that entry by hand and re-run, or write the "
                "new section to a different file with --write."
            )
        try:
            tomllib.loads(existing_text)
        except tomllib.TOMLDecodeError as exc:
            raise ValueError(f"Existing config {path} is not valid TOML; refusing to overwrite: {exc}") from exc

        lines = existing_text.replace("\r\n", "\n").split("\n")
        start = next((idx for idx, line in enumerate(lines) if _CODEX_SECTION_RE.match(line)), None)

        if start is None:
            existing_body = existing_text.replace("\r\n", "\n").strip("\n")
            merged = f"{existing_body}\n\n{new_body}\n" if existing_body else f"{new_body}\n"
        else:
            end = next(
                (idx for idx in range(start + 1, len(lines)) if _ANY_HEADER_RE.match(lines[idx])),
                len(lines),
            )
            before = "\n".join(lines[:start]).strip("\n")
            after = "\n".join(lines[end:]).strip("\n")
            chunks = [chunk for chunk in (before, new_body, after) if chunk]
            merged = "\n\n".join(chunks) + "\n"

    try:
        tomllib.loads(merged)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError(f"Refusing to write invalid TOML to {path}: {exc}") from exc
    return merged


def _prepare_payload(client: str, path: Path, text: str) -> str:
    if client == "codex":
        payload = merge_toml_config(path, text)
    else:
        payload = merge_json_config(path, client, text)
    payload = payload.replace("\r\n", "\n")
    if not payload.endswith("\n"):
        payload += "\n"
    return payload


def write_config(client: str, path: Path, text: str) -> Path:
    """Merge and atomically write the rendered config for *client* to *path*.

    Creates parent directories, writes a temp file in the same directory and
    replaces the target with ``os.replace``.  Output is UTF-8, no BOM, LF only.
    """
    resolved = resolve_client(client)
    path = Path(path)
    payload = _prepare_payload(resolved, path, text)

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return path
