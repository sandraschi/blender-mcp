# Blender MCP - AI-Powered Blender Automation

Control Blender with natural language through MCP. Tell Claude to create a steampunk robot
with glowing eyes and watch it build in Blender.

<p align="center">
  <a href="https://github.com/sandraschi/blender-mcp"><img src="https://img.shields.io/github/stars/sandraschi/blender-mcp?style=flat-square" alt="Stars"></a>
  <a href="https://github.com/sandraschi/blender-mcp/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue?style=flat-square" alt="License"></a>
  <a href="https://python.org"><img src="https://img.shields.io/badge/Python-3.13+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python"></a>
  <a href="https://github.com/PrefectHQ/fastmcp"><img src="https://img.shields.io/badge/FastMCP-3.2-7c5cfc?style=flat-square" alt="FastMCP"></a>
</p>

## Get started in 2 minutes

| Download | What it is |
|----------|------------|
| [**blender-mcp-*-setup.exe**](https://github.com/sandraschi/blender-mcp/releases/latest) | Desktop app: webapp (Projects, Start Blender) + server in one install. Unsigned: on the SmartScreen warning choose **More info > Run anyway** |
| [**blender-mcp-*.mcpb**](https://github.com/sandraschi/blender-mcp/releases/latest) | MCP server for Claude Desktop |
| [**Blender**](https://www.blender.org/download/) | 3D app (install separately, never bundled) |
| [**blender_bridge_addon.py**](https://github.com/sandraschi/blender-mcp/releases/latest/download/blender_bridge_addon.py) *(optional)* | Live viewport only - skip for headless use |

**Claude Desktop one-liner** (downloads + runs the installer from the latest release):

```powershell
irm https://github.com/sandraschi/blender-mcp/releases/latest/download/install.ps1 | iex
```

Other MCP clients (VS Code / GitHub Copilot, Codex, Pendant/pi): `blender-mcp
--install-config --client <name>` writes the right config file for each - see
**[docs/CLIENTS.md](docs/CLIENTS.md)**. Do not use `uvx blender-mcp`: that PyPI name belongs
to an unrelated project (2.0.0).

**Steps**

1. Download the `.mcpb` from [Releases](https://github.com/sandraschi/blender-mcp/releases/latest)
2. Drag it into **Claude Desktop** (Settings → MCP Servers → Install from file)
3. Install [Blender](https://www.blender.org/download/) if you have not already
4. Restart Claude Desktop and try: *Create a red cube on a gray floor with a sun lamp.*

That is enough for most tools - the server runs Blender headless in the background.

**Optional - live viewport:** install the [bridge addon](addon/blender_bridge_addon.py) in Blender to watch the scene update while you chat. See [INSTALL.md](INSTALL.md#optional-live-blender-viewport-bridge-addon).

Other install methods (npx mcpb, manual config, developer setup): **[INSTALL.md](INSTALL.md)**

## How it runs

| Mode | Host app | When |
|------|----------|------|
| **Headless (default)** | `blender --background` subprocess | Batch export, CI, agents without a display; VSE, geonodes, most mesh ops |
| **Live GUI (optional)** | Blender + [bridge addon](addon/blender_bridge_addon.py) | Watch the agent build; viewport screenshots; sculpt with live feedback |
| **Per-tool override** | `prefer_session=False` | Batch jobs force headless even if bridge is connected |
| **Global override** | `BLENDER_MCP_LIVE_SESSION=0` | Never use an open window (the smoke and probe scripts set this) |

**You do not need to open Blender's UI** for most MCP tools - the server spawns headless Blender automatically and falls back from live session when no bridge is connected.

While a bridged window is open (`blender_session` start, or **Start Blender** / **Open in Blender** in the webapp), every tool runs in it: you see each change, state carries over from call to call, and each call is one undo step (Ctrl+Z, or `blender_session` undo). Headless runs start from a factory scene each time, so they suit one-shot jobs (build, export, render), not step-by-step editing.

**Hands-on tour**: the webapp's Projects page has a tour of 12 real tool calls (floor, Suzanne, subdivision, gold metal, lights, aimed camera, a 360 degree spin) that you step through while watching the Blender window, then save to the project depot. Agents get the same with `blender_session` `tour_start` / `tour_step` / `tour_run`.

**Build from a prompt**: type "make a mid-century living room" or "make a Kyoto machiya style house" on the Projects page (or the AI Constructor page). A language model plans the scene as real tool calls (furniture, primitives, materials, lights, camera), each one checked against the tool's schema before it is shown. You then step through them in the Blender window like the tour: Back, Next, Run the rest, Pause, Skip a failed step, **Review and fix** (the model looks at the scene, with a screenshot when it has vision, and adds fix-up steps), Save to depot. It uses the model loaded in LM Studio or the first Ollama model, or the one you pick; `BLENDER_MCP_LLM_URL` / `BLENDER_MCP_LLM_MODEL` / `BLENDER_MCP_LLM_KEY` point it at any OpenAI-compatible endpoint. Rooms, houses and furniture plan well on a small local model; animals and people need a text-to-3D backend (`TRIPO_API_KEY`, `RODIN_API_KEY` or `HUNYUAN3D_API_KEY`), otherwise they come out stylised from primitives. Plan quality follows model size: a 4B model gets furniture and materials right but places cameras poorly.

**Find models**: the Repository page searches ready-made models and imports them into the open Blender window. Poly Haven (about 500 CC0 models, no account) is searched by the backend and downloaded as glTF with textures. Sketchfab (Creative Commons models) is searched and asked for download links from your browser, because its API refuses server clients; downloading needs your Sketchfab API token, which stays in the browser (Settings page). Every download lands in `projects/_assets/<source>/<id>/` with a `LICENSE.txt` naming the licence, author and source, as Sketchfab's CC licences require.

**Tripo models**: the Repository page lists your Tripo generations of the last 31 days plus everything downloaded through blender-mcp, searchable by prompt, with thumbnails and your credit balance. Generate from a prompt, download the GLB and thumbnail into the depot (`projects/_assets/tripo/`), or import straight into the open Blender window. Add the API key on the Settings page (stored in `~/.blender-mcp/keys.json`, never sent back) or set `TRIPO_API_KEY`. Tripo's API has no public model catalogue, and Tripo deletes generated files after 7 days, so download what you want to keep.

Install [Blender](https://www.blender.org/download/) separately; it is never bundled. Override path with `BLENDER_EXECUTABLE`.

> **Watch or batch** - Most tools run headless. Use `blender_session` start + the bridge addon only if you want the viewport to update live. See [INSTALL.md](INSTALL.md#optional-live-blender-viewport-bridge-addon).

## Hands-in / Hands-out

| Direction | Artifacts | Notes |
|-----------|-----------|-------|
| **Hands-in** | Natural-language scene prompts | Agent instructions; `blender_ai_*` script generation |
| **Hands-in** | `.blend`, image refs, mesh files | Webapp upload or tool params |
| **Hands-in** | Rodin / Tripo / Hunyuan mesh URLs | `blender_ai_generate` and related tools |
| **Hands-in** | Inline `bpy` scripts | `blender_script_execute`, handler-backed tools |
| **Hands-out** | `.glb`, `.gltf`, `.fbx`, `.obj`, `.usd` | `blender_export` - **headless** |
| **Hands-out** | `.vrm`, VRChat-ready avatars | Export + validation pipeline - **headless** |
| **Hands-out** | `.blend` (saved scene) | After agent edit session - headless or live bridge |
| **Hands-out** | Viewport PNG, MP4 (VSE), Gaussian splats | `blender_render`, `blender_vse`, splat tools - **headless** |

## Fleet Crossconnects (Companions)

`blender-mcp` works completely standalone. You can optionally connect it with companion servers in the `sandraschi` fleet to unlock extended features:

| Companion Server | Feature Unlocked | Status | Setup |
|---|---|---|---|
| [`qcad-mcp`](https://github.com/sandraschi/qcad-mcp) | dxf-svg-exchange, 2d-cad-to-3d-scene | Optional | [Install Guide](https://github.com/sandraschi/qcad-mcp#quick-install) |
| [`freecad-mcp`](https://github.com/sandraschi/freecad-mcp) | step-cad-import, mechanical-visualization | Optional | [Install Guide](https://github.com/sandraschi/freecad-mcp#quick-install) |
| [`resonite-mcp`](https://github.com/sandraschi/resonite-mcp) | gltf-export-to-vr, avatar-mesh-pipeline | Optional | [Install Guide](https://github.com/sandraschi/resonite-mcp#quick-install) |
| [`speech-mcp`](https://github.com/sandraschi/speech-mcp) | task-completion-readout, render-completion-announcements | Optional | [Install Guide](https://github.com/sandraschi/speech-mcp#quick-install) |

> **Self-Contained Companions**: Fleet companions operate independently. Installing companions does not trigger transitive dependency chains.

## Features

- **Natural-language 3D creation** - scenes, meshes, materials, lighting, animation
- **Live GUI bridge** - watch the agent build in Blender while you chat
- **48+ MCP tools** - mesh edit, sculpt, geonodes, compositor, VSE, export (GLB, VRM, VRChat, Unity)
- **Generative AI hooks** - Rodin/Tripo/Hunyuan mesh generation and vision refine
- **Webapp dashboard** - scene explorer, agent lab, materials, mesh/splat pipeline
- **Fleet-ready** - FastMCP 3.2, `.mcpb` packaging, Prometheus metrics, optional Docker

## What You Can Do

Try these in Claude Desktop after install:

> Create a red cube on a gray floor with a sun lamp and render a viewport screenshot.

> Build a simple chair with wood material and export as GLB.

> Start a live Blender session and add a sphere with a metallic blue shader.

## Documentation

| Doc | Contents |
|-----|----------|
| [Installation](INSTALL.md) | All install methods, prerequisites, bridge setup |
| [Configuration](docs/CONFIGURATION.md) | Env vars, Claude Desktop `env` block |
| [Tool Reference](docs/FEATURES.md) | Capabilities and tool catalog |
| [Development](docs/DEVELOPMENT.md) | Contributing, `just`, lint, build |
| [Troubleshooting](docs/TROUBLESHOOTING.md) | Common errors and fixes |
| [Architecture](docs/ARCHITECTURE.md) | System design |
| [Roadmap](docs/ROADMAP.md) | Planned improvements |
| [Monitoring](docs/MONITORING.md) | Prometheus / Grafana / Loki |
| [Docker](docs/DOCKER.md) | Optional container deploy |

Extended guides: [docs/DOCUMENTATION_INDEX.md](docs/DOCUMENTATION_INDEX.md)

## Webapp and Native App

**Dashboard** (optional): `.\start.ps1` → http://localhost:10848 - see [INSTALL.md](INSTALL.md#webapp-dashboard-optional).

**Desktop app** (webapp + server, about 34 MB, no Python needed): download `blender-mcp-<version>-setup.exe` from [Releases](https://github.com/sandraschi/blender-mcp/releases/latest). It is unsigned: on the SmartScreen warning choose **More info > Run anyway**. Building it yourself: see [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Requirements

- **Claude Desktop** (or any MCP client for manual config)
- **Blender 4.2+** (smoke-tested on 4.4 and 5.3; Grease Pencil tools need 4.3+; API renames such as the 5.1 VSE strip handles `frame_final_start/end` -> `left_handle/right_handle`, whose old names go in 6.0, are bridged in `utils/bpy_compat.py`) - installed separately, never bundled; the newest installed version is found automatically, override with `BLENDER_EXECUTABLE`
- **LLM (optional)** - Ollama, LM Studio, or cloud API for script generation; see [INSTALL.md](INSTALL.md)
- **OS:** Windows, macOS, Linux
- **Python 3.12+** - only for Options C/D (clone-from-source)

## License

MIT - [FlowEngineer sandraschi](https://github.com/sandraschi). Free for personal and commercial use.
