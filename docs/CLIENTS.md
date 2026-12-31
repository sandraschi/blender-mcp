# MCP clients

blender-mcp runs as a standard MCP server, over **stdio** (default) or **streamable HTTP**.
It works with any MCP client, not only Claude Desktop. This page covers the clients the
generator knows by name:

**Claude Desktop**, **GitHub Copilot in VS Code** (agent mode / Copilot Chat), **Codex**
(CLI and IDE extension), and **Pendant (pi)** in VS Code.

The one-command generator writes the right file, in the right shape, with the right
timeouts for each of them.

## Which client am I using?

| Where you use the model | `--client` value | Config file the generator writes | Key name |
|-------------------------|------------------|----------------------------------|----------|
| Claude Desktop | `claude` (default) | user `claude_desktop_config.json`; `--project` writes `.mcp.json` (the Claude Code project file, not read by Claude Desktop) | `mcpServers` |
| GitHub Copilot in VS Code (local agent mode / Copilot Chat) | `vscode` (alias `copilot`) | workspace `.vscode/mcp.json` | `servers` |
| Codex CLI / Codex IDE extension | `codex` | user `~/.codex/config.toml`; `--project` writes `.codex/config.toml` | `[mcp_servers.blender-mcp]` |
| Pendant (pi) in VS Code | `pi` | user `~/.pi/agent/mcp.json`; `--project` writes `.pi/mcp.json` | `mcpServers` |

`--client all` writes every supported client.

## Before you generate a config

The generator points the client at **the Python interpreter of your blender-mcp checkout**,
so install from a clone first:

```powershell
winget install astral-sh.uv --accept-source-agreements --accept-package-agreements
winget install Git.Git --accept-source-agreements --accept-package-agreements
# Close and reopen terminal, then:
git clone https://github.com/sandraschi/blender-mcp
cd blender-mcp
uv sync --all-extras
uv run blender-mcp --version
```

**Check the version you got.** The name `blender-mcp` on PyPI belongs to an unrelated
project (`ahujasid/mcp-for-blender`, 2.0.0), so **`uvx blender-mcp` installs the wrong
server**. This project's `blender-mcp --version` prints `0.13.x`. If you see `2.0.0`, you
are running the other server. The reliable install paths are:

- **(a) Clone + `uv sync --all-extras`**, then use the active venv interpreter. This is
  the default and is exactly what the generated configs use.
- **(b) Git install over uvx:** `uvx --from git+https://github.com/sandraschi/blender-mcp blender-mcp --stdio`
- **(c) The bundled desktop/backend executable** from the
  [latest release](https://github.com/sandraschi/blender-mcp/releases/latest).

Blender itself is needed only for the 3D tools: the server lists tools and starts without
it. Blender 4.2+ (tested 4.4 and 5.3) is required to model, render or export, and
`BLENDER_EXECUTABLE` overrides auto-detection when Blender is not on `PATH`.

### Generator flags

```powershell
blender-mcp --install-config --client <name> [--project] [--transport http] [--write PATH] [--print]
```

| Flag | Meaning |
|------|---------|
| `--client {claude,vscode,copilot,codex,pi,all}` | Which client config to generate. Default `claude`. `copilot` is an alias for `vscode`. |
| `--print` | Print the config to stdout and write nothing. |
| `--write PATH` | Write to an explicit path instead of the client default. |
| `--project` | Use the project-scoped default path instead of the user path. |
| `--transport {stdio,http}` | `stdio` (default) generates a `command`/`args` entry; `http` generates a `url` entry pointing at `http://127.0.0.1:10849/mcp`. |

Whatever the client, the **stdio entry** the generator writes is:

- `command`: the active Python interpreter (the venv python of your checkout)
- `args`: `["-m", "blender_mcp.cli", "--stdio"]`
- `env`: `{"PYTHONUNBUFFERED": "1", "FASTMCP_CHECK_FOR_UPDATES": "off"}`

Paste-ready samples for every client live in [examples/mcp/](../examples/mcp/). In the
blocks below `C:\path\to\blender-mcp\.venv\Scripts\python.exe` stands for the venv
interpreter. The samples are complete files: when your config file already holds other
servers, merge just the `blender-mcp` entry into it instead of replacing the file.

---

## Claude Desktop

**Generate:**

```powershell
blender-mcp --install-config --client claude
# project-scoped instead: blender-mcp --install-config --client claude --project
```

**File and path:**

- **Windows:** `%APPDATA%\Claude\claude_desktop_config.json`
- **macOS:** `~/Library/Application Support/Claude/claude_desktop_config.json`
- **Linux:** `~/.config/Claude/claude_desktop_config.json`
- `--project`: `.mcp.json` in the current directory (this is the Claude Code project file; Claude Desktop itself only reads the user-level file above)

**Block:**

```json
{
  "mcpServers": {
    "blender-mcp": {
      "command": "C:\\path\\to\\blender-mcp\\.venv\\Scripts\\python.exe",
      "args": ["-m", "blender_mcp.cli", "--stdio"],
      "env": {
        "PYTHONUNBUFFERED": "1",
        "FASTMCP_CHECK_FOR_UPDATES": "off"
      }
    }
  }
}
```

The Desktop-app `.mcpb` path in [INSTALL.md](../INSTALL.md) stays the quickest install for
Claude Desktop; this section is for the checkout-based setup.

**Verify:** restart Claude Desktop, open **Settings → MCP Servers** and confirm
`blender-mcp` is listed, then ask *"Create a red cube in Blender and tell me what you
built."* Tool calls (`blender_mesh`, `blender_materials`, ...) should appear.

**Remove:** delete the `blender-mcp` key from `mcpServers` in the file, then restart Claude
Desktop.

---

## GitHub Copilot in VS Code (agent mode)

**Generate:**

```powershell
blender-mcp --install-config --client vscode
# --client copilot is the same thing
```

**File and path:** the workspace file `.vscode/mcp.json`. This client is workspace-scoped by
definition, so `--project` targets the same workspace file, and `.vscode/` is gitignored in
this repo: the sample lives at [examples/mcp/vscode.mcp.json](../examples/mcp/vscode.mcp.json),
copy it to `.vscode/mcp.json` or let the generator write it.

**Key name:** the top-level key is **`servers`**, not `mcpServers`.

**Block:**

```json
{
  "servers": {
    "blender-mcp": {
      "type": "stdio",
      "command": "C:\\path\\to\\blender-mcp\\.venv\\Scripts\\python.exe",
      "args": ["-m", "blender_mcp.cli", "--stdio"],
      "env": {
        "PYTHONUNBUFFERED": "1",
        "FASTMCP_CHECK_FOR_UPDATES": "off"
      }
    }
  }
}
```

**Verify:** open the workspace in VS Code, open the Command Palette and run
**MCP: List Servers**; `blender-mcp` should be listed and running (start or restart it from
there). Then open Copilot Chat, switch to **Agent** mode, open the tools picker and confirm
the Blender tools are there, and ask *"Use the blender_help tool to list the Blender
tools."*

**Remove:** delete the `blender-mcp` entry from `servers` in `.vscode/mcp.json` (or delete
the file if it holds nothing else), then reload the window.

**Caveat - cloud agents:** the *cloud* Copilot coding agent (the one that runs on GitHub's
runners) **cannot reach a local stdio server** on your machine. Local stdio is for VS Code
agent mode and Copilot Chat in the editor. Reaching the cloud agent would need the HTTP
endpoint exposed to the internet, which is out of scope and not recommended.

---

## Codex (CLI and IDE extension)

**Generate:**

```powershell
blender-mcp --install-config --client codex
# project-scoped instead: blender-mcp --install-config --client codex --project
```

**File and path:**

- user: `~/.codex/config.toml`
- `--project`: `.codex/config.toml`

**Key name:** `[mcp_servers.blender-mcp]`.

**Block** (sample: [examples/mcp/codex.config.toml](../examples/mcp/codex.config.toml)):

```toml
[mcp_servers.blender-mcp]
command = "C:\\path\\to\\blender-mcp\\.venv\\Scripts\\python.exe"
args = ["-m", "blender_mcp.cli", "--stdio"]
env = { PYTHONUNBUFFERED = "1", FASTMCP_CHECK_FOR_UPDATES = "off" }
startup_timeout_sec = 30
tool_timeout_sec = 600
```

**Why the extra keys:** Codex's default startup and tool timeouts are short. Startup
imports about 72 tool modules, which can take more than 10 seconds on a cold cache, and
renders take far longer than a default tool timeout. `startup_timeout_sec = 30` and
`tool_timeout_sec = 600` give the server room.

**Verify:** Codex reads its config at session start, so open a new session after writing
the file and ask *"Use the blender_help tool to list the Blender tools."* A tool call to
`blender-mcp` (about 72 tools on the `full` profile) means it connected.

**Remove:** delete the `[mcp_servers.blender-mcp]` block from the TOML file, and start a new
session.

---

## Pendant (pi) in VS Code

**Generate:**

```powershell
blender-mcp --install-config --client pi
# project-scoped instead: blender-mcp --install-config --client pi --project
```

**File and path:**

- user: `~/.pi/agent/mcp.json`
- `--project`: `.pi/mcp.json` in the current directory. pi only reads the project file after
  project trust has been granted.

**Key name:** `mcpServers`, the same shape as Claude Desktop. pi rejects `sse` transports;
it supports `stdio` and streamable HTTP (`url`).

**Block** (sample: [examples/mcp/pi.mcp.json](../examples/mcp/pi.mcp.json)):

```json
{
  "$schema": "https://pi.dev/schemas/mcp.schema.json",
  "mcpServers": {
    "blender-mcp": {
      "command": "C:\\path\\to\\blender-mcp\\.venv\\Scripts\\python.exe",
      "args": ["-m", "blender_mcp.cli", "--stdio"],
      "env": {
        "PYTHONUNBUFFERED": "1",
        "FASTMCP_CHECK_FOR_UPDATES": "off"
      },
      "exposure": "deferred",
      "timeout": 600,
      "description": "Blender 3D modeling, materials, animation and rendering"
    }
  }
}
```

**Why the extra keys:**

- `timeout` is per request, in seconds. pi defaults to 60, which a render will exceed;
  `600` covers long jobs.
- `exposure` controls whether the tools are declared to the model directly or reached
  through `codemode` / `tool_search`. The values are `codemode` (default), `deferred`,
  `direct` and `hidden`. `deferred` keeps a 72-tool server from flooding the context:
  by default pi surfaces MCP tools inside its `codemode` tool, and `direct` exposure of
  72 tools is not recommended.
- `description` is the one-line summary pi shows for the server.
- `env` values can use `${VAR}`, so secrets and paths can come from the environment.

**Other ways to add it:**

```powershell
pi mcp add -l blender-mcp -- <command> <args...>   # writes a project entry
pi mcp list                                        # validates the config files
```

In a session, `/mcp` shows the connected servers and their tools, and `/reload` re-reads
the config after an edit. You can also add servers from the pi VS Code extension settings
UI.

Tools are named `mcp__blender-mcp__*`.

**Verify:** run `pi mcp list`; it should parse cleanly and list `blender-mcp`. In a
session, `/mcp` should show the server with its tools, and asking pi to run a Blender tool
(with `exposure: "deferred"`, through `codemode`) should call `mcp__blender-mcp__...`.

**Remove:** delete the `blender-mcp` entry from the JSON file (and re-check with
`pi mcp list`), then `/reload` in any open session, or remove it from the extension
settings UI.

---

## Run once over HTTP instead of stdio

Instead of spawning a server per client, run one long-lived server and point the clients at
its URL:

```powershell
blender-mcp --http
# same thing with explicit flags: blender-mcp --http --host 127.0.0.1 --port 10849
```

- MCP endpoint: `http://127.0.0.1:10849/mcp`
- Health check: `http://127.0.0.1:10849/health`
- Defaults: `--host 127.0.0.1 --port 10849`

(`--http` used to crash with `'FastMCP' object is not callable`; it now serves streamable
HTTP.)

Generate every client's HTTP entry in one go:

```powershell
blender-mcp --install-config --client all --transport http
```

What each client gets with `--transport http`:

| Client | Entry |
|--------|-------|
| claude | `{"mcpServers": {"blender-mcp": {"url": "http://127.0.0.1:10849/mcp"}}}` |
| vscode | `{"servers": {"blender-mcp": {"type": "http", "url": "http://127.0.0.1:10849/mcp"}}}` |
| codex | `[mcp_servers.blender-mcp]` with `url = "http://127.0.0.1:10849/mcp"` instead of `command`/`args` |
| pi | `{"$schema": "https://pi.dev/schemas/mcp.schema.json", "mcpServers": {"blender-mcp": {"url": "http://127.0.0.1:10849/mcp", "exposure": "deferred", "timeout": 600, "description": "..."}}}` |

**Security:** the HTTP server binds to `127.0.0.1` and has **no authentication** by default.
Keep it on loopback: do not bind `0.0.0.0` or expose the port on a LAN or the internet.
Anyone who can reach the port can drive Blender.

---

## Picking a tool profile

`BLENDER_MCP_TOOL_PROFILE` controls how many tools the server registers:

| Value | Tools | When |
|-------|-------|------|
| `full` (default) | all (~72) | Claude Desktop, Pendant with `exposure: "deferred"`, normal use |
| `minimal` | about 15 curated tools | Codex / Copilot when the tool list feels heavy for the model |
| `readonly` | a read-only subset | restrictive setups where the agent must only inspect |

Set it in the client's `env` block (it is a server environment variable):

- **claude / vscode / pi:** add `"BLENDER_MCP_TOOL_PROFILE": "minimal"` to `env`
- **codex:** `env = { PYTHONUNBUFFERED = "1", FASTMCP_CHECK_FOR_UPDATES = "off", BLENDER_MCP_TOOL_PROFILE = "minimal" }`

`FASTMCP_CHECK_FOR_UPDATES = "off"` (already in the generated configs) disables the PyPI
update check FastMCP runs at startup: faster, and safe offline. `BLENDER_EXECUTABLE` and
`BLENDER_MCP_LOG_LEVEL` work the same way in any client's `env`; see
[CONFIGURATION.md](CONFIGURATION.md).

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| Client reports the server failed to start or timed out during startup | Imports of ~72 tool modules can exceed a 10 s cold start. Raise Codex `startup_timeout_sec` (generated default: 30), or the equivalent startup timeout in your client. |
| A tool call times out, especially renders | Raise Codex `tool_timeout_sec` or pi `timeout` (generated default: 600 s). Long renders need a large value. |
| Tool list not found / wrong capabilities / version `2.0.0` | You installed the unrelated PyPI `blender-mcp` (`uvx blender-mcp`). Use the checkout interpreter or `uvx --from git+https://github.com/sandraschi/blender-mcp blender-mcp --stdio`. `blender-mcp --version` must print `0.13.x`. |
| Server starts, tools list, but Blender tools fail | Blender is not found. Install Blender 4.2+ or set `BLENDER_EXECUTABLE` in `env`. |
| VS Code Copilot shows the server but no tools | Top-level key must be `servers` (not `mcpServers`) and the entry needs `"type": "stdio"`. Restart the server from **MCP: List Servers** and reload the window. |
| pi rejects the entry or lists nothing | pi does not accept `sse`; use `stdio` or `url`. For a project `.pi/mcp.json`, grant project trust. Validate with `pi mcp list`. |
| Copilot coding agent in the cloud cannot see the server | Expected: a cloud agent has no path to a local stdio server. Use VS Code agent mode locally. |
| A lot of log text on stderr | Normal. Logs go to stderr; only JSON-RPC goes to stdout. Raise `BLENDER_MCP_LOG_LEVEL` to `WARNING` to quieten it. |

More: [TROUBLESHOOTING.md](TROUBLESHOOTING.md), [CONFIGURATION.md](CONFIGURATION.md),
[INSTALL.md](../INSTALL.md).

## Related Docs

- [CONFIGURATION.md](CONFIGURATION.md) - environment variables
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md) - Blender path and port issues
- [examples/mcp/](../examples/mcp/) - sample configs for every client
