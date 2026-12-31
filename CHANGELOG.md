## [Unreleased]

### Added
- **Three working skills**, served to any MCP client as `skill://<name>/SKILL.md` and shown on the
  Skills page: `blender-expert`, `autonomous-modeling`, `pipeline-automation`. The old texts mostly
  showed calls that do not exist. `tests/test_skills.py` now checks every call against the real tools.
- **Other MCP clients**: `blender-mcp --install-config` is now client-aware. `--client claude|vscode|copilot|codex|pi|all`
  writes the file, key names and timeouts each client expects (`servers` for VS Code,
  `startup_timeout_sec`/`tool_timeout_sec` for Codex, `exposure`/`timeout` for Pendant/pi),
  with `--print`, `--write PATH`, `--project` and `--transport http`. Guide in `docs/CLIENTS.md`,
  samples in `examples/mcp/`, recipes `just mcp-config` / `mcp-config-print`.
- **`BLENDER_MCP_TOOL_PROFILE`** (`full`, `minimal`, `readonly`) to trim the tool list for clients
  that do not need all ~72 tools.

### Changed
- Skills live in `src/blender_mcp/skills/`, so the wheel, the installer and the `.mcpb` contain them.
- `blender_workflow` warns when no Blender window is open, because its steps then share nothing.
- `blender_workflow` stops at a step whose tool returned an error, and reports `success: false`. It
  used to count such steps as done. With `stop_on_error=False` the reply lists `failed_steps`.
- `blender_help` reads the registered tools. Its old hand-written list named tools that do not exist.
- `blender_particles`: `set_particle_physics` is no longer listed; it never existed.
- `/api/v1/fleet/launch` only launches repos inside `FLEET_REPOS_ROOT` (default `D:/Dev/repos`) and no longer takes
  environment variables from the request.
- Long tool calls report progress while they run.
- Tool results that report an error are returned as errors instead of success payloads.
### Fixed
- **Security: a web page in the browser could make this server act.** Requests that change something now get a 403 when
  their `Origin` header names a site outside the CORS allow list. Before, a page could launch `start.ps1` from any
  folder and queue Python scripts for Blender.
- **Skills page was always empty**: `/api/skills` and `/api/skills/{name}` used a FastMCP attribute
  that no longer exists.
- **`blender_workflow` and `blender_help` failed on every call** (missing `await`, bad import).
- **`construct_object`, `manage_object_construction` and `ai_chat`** called the client's model with
  arguments FastMCP does not accept, and the first two also asked the caller for `ctx`.
- **`blender_transform`**: rotate and scale did nothing; `apply_transform` failed.
- **`blender_mesh`** editing (extrude, inset, subdivide, join, triangulate and others) sent scripts
  that did not compile.
- **`blender_uv`**: `smart_project` failed; cube, cylinder and sphere projection were missing.
- **`blender_modifiers`**: `get_modifiers` always returned an empty list.
- **`blender_validation`**: checks crashed or ignored `object_name`; triangle counts were wrong.
- **`blender_scene`**: `setup_lighting` reported an error after adding the light.
- **`blender_import`**: `link_asset` crashed. **`blender_particles`**: hair and others failed on import.
- **`blender_particles`**: count, frames and size were ignored; baking never found a system; the fire
  effect used a modifier Blender has removed. `create_water_effect` and `control_emission` were
  documented but missing, and now work.
- **`blender_workflow`**: the `vrm_import` template cleared the scene and imported nothing.- **Metrics server no longer listens on the network**: with the `monitoring` extra installed, port 9091
  was open on all interfaces, which makes Windows Firewall prompt. It now uses `127.0.0.1`; set
  `PROMETHEUS_HOST=0.0.0.0` to open it (the Docker image does).
- **`blender-mcp --http` crashed** with `'FastMCP' object is not callable`. It now serves streamable
  HTTP at `http://127.0.0.1:10849/mcp` with a `/health` check (defaults `--host 127.0.0.1
  --port 10849`).
- **`blender-mcp --version` printed a hard-coded `1.0.0`**; it now prints the package version.

## [0.13.0] - 2026-12-21

### Added
- **Find models** (Repository page; REST `/api/v1/assets/*`): Poly Haven search (name, tags,
  description; cached list) and download (glTF + .bin + textures, 1k), Sketchfab search and download
  links from the browser (its API answers server clients with an AWS WAF challenge but allows CORS),
  archive fetched by the backend from Sketchfab storage only (host allowlist), zip paths checked.
  Licence, author and source shown on every result and written to `LICENSE.txt` with each download.
  Import into the open Blender window through `blender_import`. Shared key store `utils/keys.py`
  (Tripo now uses it; `GET/PUT /api/v1/keys/{service}`).
- **Tripo models** (Repository page; REST `/api/v1/tripo/*`): API key setting (Settings page, checked
  against Tripo, stored server-side in `~/.blender-mcp/keys.json`, never returned), credit balance, your
  generations (Tripo usage history, last 31 days) merged with a local index searchable by prompt,
  generate, download GLB + thumbnail into the depot, import into the open Blender window.
- **Build from a prompt** (webapp Projects and AI Constructor pages; REST `/api/v1/build`): a language
  model (LM Studio or Ollama found automatically, or any OpenAI-compatible endpoint) plans a scene as
  real tool calls. Structured output keeps replies valid JSON; every call is checked against the tool's
  input schema (unknown tools and parameters dropped, values coerced to the schema types, multi-object
  steps expanded, furniture kept inside a planned room). Stepped through in Blender with Back, Next,
  Run, Pause, Skip, Review and fix (screenshot plus object list back to the model, fix-up steps
  appended) and Save to depot. Replaces the AI Constructor page, which called a tool that did not exist.
- **Live window for every tool.** While a Blender window with the bridge is open, the
  executor runs each tool's script there (67 handler modules used to start a fresh headless
  Blender every call: nothing showed in the window and nothing persisted between calls).
  One undo step per call; `BLENDER_MCP_LIVE_SESSION=0` turns it off.
- **Hands-on tour**: 12 real MCP tool calls, run one at a time in the window. Webapp Projects
  page panel (Start, Back, Next step, Run the rest, Pause, Save to depot); REST `/api/v1/tour`
  (`prepare`, `step`, `back`, `run`, `pause`); MCP `blender_session` `tour_steps` / `tour_start` /
  `tour_step` / `tour_run` / `tour_back`. Back undoes the last step in Blender; Pause stops a
  run after the step in progress.
- `blender_session` `undo` / `redo`; `start`/`stop`/`status` now use the bridged window
  (addon loaded at startup, no install step).
- **Material Store** (webapp; REST `GET /api/v1/materials`, `POST /api/v1/materials/{id}/apply`):
  the 36 procedural materials the handlers build (metal, wood, stone, glass, ceramic, leather,
  fabric), each with a preview rendered by Blender from the handler's own script
  (`scripts/render_material_previews.py`, one WebP sprite sheet). Apply creates the material in the
  open window and puts it on the selected objects; a material already in the file is reused, so
  objects wearing it keep it. The page was a mock: eight names drawn as CSS circles, dead buttons.
- `scripts/tool_result_probe.py`: calls every tool once through a real MCP client.
- Native Blender 5.3 Gaussian-splat import, geometry-nodes modifier inputs, boolean solver.

### Fixed
- **Claude Desktop extension (`.mcpb`) did not start** on a machine without fastmcp already
  installed: 0.12.0 launched `python src/blender_mcp/server.py` and shipped no dependencies.
  The bundle now runs `uv run --directory <bundle> python -m blender_mcp` with its own
  dependency list (`mcpb/pyproject.toml`), so uv installs them on first start (BUG-110).
- **`blender_session` `start` from the `.mcpb`** failed with "Bridge addon file not found": the
  bundle ships the addon under `assets/addon/`, a path the server never looked in. The bundled
  copy was also an older addon; a test now keeps it equal to `addon/`.
- Tripo moved to its v3 API (`openapi.tripo3d.ai/v3`); the v2 `/openapi/task` calls and the
  `model_version` field are gone. Downloads no longer send the API key to Tripo's signed file URLs, and
  `banned` / `expired` task states end the poll.
- **`blender_materials`**: `create_wood` passed `base_color` to a handler without that parameter and
  failed on every call; `create_glass` passed the colour under a name its handler ignores.
- `list_local_models` asked `localhost:1234` / `localhost:11434`, which on Windows can resolve to IPv6
  where another program (WSL's relay) answers: LM Studio was reported as having no models. Now 127.0.0.1.
- **Bridge addon**: the result slot was reset after the task was handed to the main thread, so a
  fast main thread could have its result wiped. Reload the addon in a Blender you started yourself.
- **Bridge addon, concurrent clients**: two connections at once (an agent's tool call and the
  dashboard's status poll) shared one task slot and read each other's output; a script could come
  back "done" without having run. The handoff is now serialised, and each result is matched to its
  task.
- **Materials looked wrong**: wood was a flat beige blob (no visible grain, sRGB values used as
  linear colour); all six stones shared one ring pattern and five got a black-to-white ramp; every
  ceramic was washed white by a white glaze; leather "wear" drew Voronoi polka dots; cotton and
  linen lost their weave bump to an empty normal-map node; brocade ignored `base_color`.
- **Tour start**: waits until Blender has actually reloaded the empty scene (step 1 raced the
  reload), and retries while a just-started window is not yet running code.
- **`BLENDER_MCP_LIVE_SESSION=0`** now also covers tools that call `execute_bpy_script`
  directly (`blender_selection` ran in the open window despite it).
- Handlers reported `SUCCESS` whatever the script printed (BUG-103 pattern, 60 sites in 14
  handlers); they now return the status the script printed (a missing import file is an error).
- 10 tools declared `-> str` but returned dicts; validating MCP clients rejected them (BUG-105).
- `blender_materials`: `create_metal` (wrong keyword arguments) and `assign_to_object`
  (generated script raised NameError) failed on every call.
- `blender_selection` `select_all`/`select_none`/`invert_selection` imported a missing module.
- `blender_physics`: every non-cloth call raised `KeyError 'pin_group'`.
- `blender_particles` `create_particle_system` only added a system when one already existed.
- `blender_camera` ignored `target_location`; `create_plane` ignored `scale`;
  `set_active_scene` failed outside a window context.
- VSE: `left_handle`/`right_handle` where Blender has them (`frame_final_*` goes in 6.0).

## [0.12.0] - 2026-12-20

### Added
- **Project depot.** One folder per project (`project.json`, `scene.blend`, `thumbnail.png`,
  `build.py`) under `projects/` in a checkout, `~/.blender-mcp/projects` otherwise
  (`BLENDER_MCP_PROJECTS_DIR` overrides). REST API for list, create, open, rebuild,
  thumbnail, duplicate, delete (to trash) and restore demos.
- **Projects page in the webapp**: search, category filter, sort, grid/list, paging,
  details drawer with build record, log and build script. Open builds an unbuilt project
  and loads it into the running Blender.
- **Start Blender** from the webapp (top bar and dashboard): launches the Blender GUI with the
  bridge addon and shows its live state; replaces the placeholder header buttons.
- **8 demo projects** with thumbnails, all building on Blender 4.4 and 5.3.
- **Blender 5.x support.** Smoke-tested against real Blender 5.3.1 and 4.4.0 with
  `scripts/blender_compat_smoke.py`, which runs the actual handler functions headless
  (104 cases on 5.3, 103 on 4.4: animation, lighting, VSE, compositor, rendering, materials, import/export,
  grease pencil, furniture). Failing scripts are saved for a full-traceback rerun.
- `utils/bpy_compat.py`: a prelude prepended to every generated script (all three transports)
  with version shims for VSE strips, effect strips, layered-action F-curves, the 5.x
  node-group compositor, removed render settings (reported as `skipped_settings`), video
  output media type and the EEVEE engine id.
- Blender discovery globs every `Blender Foundation\Blender*` install, newest first,
  instead of a fixed 4.x list.

### Fixed
- Bridge addon: the TCP bridge stopped answering after opening any .blend (non-persistent
  timer), and the GUI bootstrap never loaded the addon (`hasattr` on `bpy.ops` is always true).
  Bridge port moved from 10850 (monitoring-mcp's) to its own registered port 11267.
- Grease Pencil on 5.x: closed strokes had no fill (`fill_id`) and colours came out near
  black (layer lighting on by default).
- Compatibility smoke harness passed cases whose script caught and printed its own error
  (repr escaping hid `'status': 'ERROR'`); it now parses every printed result.
- Desktop app (NSIS): runs its backend on its own port 11269 so it works beside the dev
  stack; explicit CSP (was `null`, which blocks backend requests); bundled backend is looked
  up in `resources/` first; Start Blender works in the installed app (bridge addon bundled).
- `blender_furniture` failed on every call (undeclared loguru import, four handlers that
  did not exist, the rest running bpy in the server against a mock). Rebuilt on
  `blender_side/furniture_build.py`, which runs inside Blender: 29 types across table,
  chair, stool, sofa, bed, cabinet, desk and shelf, 14 styles, 15 materials, and
  `create_room` (walls with door and windows, floor, ceiling). Results report the
  bounding box Blender measured; `dimensions` defaults to the type's real-world size.
- Grease Pencil tools rewritten on the GPv3 API (4.3+, the only one in 5.x); all were dead.
  `interpolate_gp_frames` now really creates in-between frames (it only reported counts).
- VSE handler rewritten on the strip data API (sequencer operators fail headless; 5.x
  renamed `sequences` to `strips`); several scripts did not compile.
- Compositor on 5.x (`compositing_node_group`, no Composite node, glare inputs as sockets,
  removed MixRGB/Math/MapRange node ids mapped to their replacements).
- Material tools: Principled BSDF 4.0 socket names; all seven `create_*_material` tools
  failed before reaching Blender.
- Import/export: `wm.obj/stl/ply_*` operators (legacy ones removed in 4.x); COLLADA, removed
  in 5.0, now fails with a message saying so.
- Rendering: `configure_render_layers` KeyError, `render_preview`/`render_turntable`
  SyntaxError, f-strings that Python 3.11 (Blender 4.4) rejects.
- In-Blender scripts called `logger` (NameError) and emitted lowercase `true`/`false`.

### Changed
- Docs: minimum Blender is 4.2 (was stated as 3.0, which the code never supported).

## [0.11.2] - 2026-12-14

### Security

- **Path traversal in asset archive extraction (CVE-2007-4559 class).** `RepositoryManager._extract_archive()` unpacked `.tar.gz/.tar.bz2/.tar.xz` bundles with `tarfile.extractall()` and no member filter, so a crafted archive could write files outside the extract directory. The tar branch is reachable from `download_and_import_asset` (opengameart, caller-supplied URL). Now uses the PEP 706 `filter="data"`, which refuses `..` members and links leaving the destination; the returned file list mirrors tarfile's stripping of absolute names. Regression tests in `tests/test_asset_archive_extraction.py`. Reported by an outside contributor in PR #9 (since removed from GitHub together with the account); fix re-implemented here.
  Fleet audit: `mcp-central-docs/audits/2026-12-14-tar-path-traversal.md`.

### Added
- **Assfix 2026-10-09 (cold rescore 0/100):** `GET /api/v1/health` route (fleet launcher
  HealthPath was 404), `POST /api/shutdown` orderly-exit endpoint, `docs/ONBOARDING.md`
  + dashboard onboarding CTA (`data-testid="onboarding-cue"`), `docs/TOOLS.md` index,
  `renovate.json`, glama.json live tool list (72 tools), `.cursorrules` Session Context
- **Assfix 2026-10-02 (first full pass, 59/100):** `blender_shutdown` tool (confirm-gated), `GET /api/capabilities` standard endpoint, fixed unbound-variable fallthrough in agentic loop + async `list_tools` handling in CLI

### Changed
- `.gitignore` now covers `reports/` (assfix working snapshots)
- Ruff S110/S112 un-ignored; 14 silent `except: pass` sites now log at debug
- Pydantic v1 `.dict()`/`.schema()` replaced with `.model_dump()`/`.model_json_schema()`
- justfile: dropped dead per-line `Set-Location` no-ops (recipes run at repo root)
- E2E: playwright webServer now starts uvicorn backend + vite frontend (was stdio command)
- `scripts/mcpb-pack.ps1` restored as fleet-shim delegate; vendored `mcpb/pack.ps1` removed
- Manifests bumped to 0.11.1; `mcpb.json` fastmcp pin raised to >=3.4.4,<4
- GitHub Actions re-enabled (was disabled since ~2026-05-31; no runs on recent pushes)

## [0.11.1] - 2026-08-17

### Changed
- **Install docs:** README and INSTALL.md restructured - 2-minute quickstart with download links at top; prerequisites moved below install steps ([#4](https://github.com/sandraschi/blender-mcp/issues/4))
- **Bridge addon:** canonical path is `addon/blender_bridge_addon.py`; bundled in `.mcpb` at `assets/addon/`; attached to GitHub Releases as `blender_bridge_addon.py`; `docs/blender_bridge_addon.py` kept in sync for older links

## [0.11.0] - 2026-07-14

### Added
- TCP socket bridge addon (`docs/blender_bridge_addon.py`) - replaces HTTP poll, bidirectional, Blender Addon Preferences for API keys
- `BLENDER_HOST` / `BLENDER_BRIDGE_HOST` env var support - remote Blender connection
- `backend.rs`: multi-layer `free_port()` (Stop-Process → taskkill → UAC → 240s poll) + stdout/stderr `watch_stream` threads
- `build.ps1`: API_BASE port verification, frozen binary smoke test, ≥5 MB size gate
- SOTA docstring sections (`## Return Format`, `## Examples`) on all 68 MCP tools
- Tool annotations (`_READ_ONLY`/`_MUTATING`/`_DESTRUCTIVE`) on all `@app.tool` decorators
- Prefab UI cards: `show_blender_status_app`, `show_tools_app`, `show_logs_app`
- Chat page: localStorage persistence (100 msg cap), 4 personalities, export/clear buttons
- Skills page (`/skills`) - sidebar listing + markdown viewer
- `.opencode/skills/blender-mcp/SKILL.md` - opencode agent awareness
- `justfile`: `fmt` and `certify` recipes, removed duplicate imports

### Fixed
- CORS: `allow_origin_regex` now unconditional with Tailscale/LAN/CGNAT coverage (was gated on `_blender_tauri`)
- `llms.txt`: now references `llms-full.txt`, cleaned stale FastMCP/version refs
- `glama.json`: added `version` field
- `.gitignore`: added `native/gen/`
- `# type: ignore` without error codes (4 instances) - added specific error codes
- `pyproject.toml`: fixed malformed TOML after `[project.urls]` addition
- Pre-existing Biome lint errors: 29 issues across 11 webapp files (a11y, useExhaustiveDeps, noExplicitAny, etc.)
- `llms-full.txt`: removed `notepadpp_mcp` template artifact (100+ occurrences), updated FastMCP version refs
- All 68 tool docstrings: added SOTA-compliant `## Return Format` + `## Examples` sections
- Session context injection: `.claude-plugin/plugin.json`, `hooks/hooks.json`, `.windsurfrules`, `.github/copilot-instructions.md`
- CI workflow: `.github/workflows/ci.yml` - ruff, tsc, vite build on push/PR + nightly
- `STATUS.md` / `TODO.md` - fleet compliance tracking
- Vite `/api` proxy - routes API calls to backend port 10849
- `color-scheme: dark` - on `body` and `select/input/textarea`

### Fixed
- CSS syntax error - extra `}` on line 60 broke Vite build

### Fixed
- Tauri build: resolved Rust crate conflict (brotli/alloc-no-stdlib)
- Tauri build: fixed PyInstaller path mismatch (hyphen to underscore in src dirs)
- Tauri build: fixed TypeScript errors (unused imports, useRef arg, import.meta.env)
- Tauri CORS: allow_origins includes tauri://localhost for WebView access
- LLM Discovery: Fixed `list_local_models` failing silently (returning empty descriptions `Ollama: `) on empty exception messages (e.g. `ConnectTimeout` / `ConnectError`). It now correctly falls back to showing the exception class name.
- Build Pipeline: Replaced unicode em-dashes `-` with standard ASCII hyphens `-` in `native/build.ps1` to prevent encoding-related PowerShell compiler/parser errors.
- Build Pipeline: Refactored `Copy-Item` in `native/build.ps1` to use distinct variables and explicit parameter bindings, resolving PowerShell null parameter-binding bugs.
- Process locking: Terminated running `blender_mcp_native.exe` processes during installer runs to release file locks on the installation directory and prevent NSIS setup write failures.

### Added
- CUA-NSIS: just cua-nsis-test recipe, smoke script, config
- CUA-NSIS: build.ps1 now copies NSIS installer to dist/
- CUA-NSIS: 11-phase smoke test (install, launch, WebView OCR, diagnostics, uninstall)
- CUA-NSIS: local certification - all 11 phases pass locally (2026-06-14)
- Testing: Added unit tests in [test_llm_discovery.py](file:///D:/Dev/repos/blender-mcp/tests/test_llm_discovery.py) to cover `list_local_models` exception formatting and fallback logic under connection/timeout errors.

# Changelog

All notable changes to **Blender MCP** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.10.0] - 2026-05-28

### Added
- **Phase 5 - Sculpting, telemetry, Docker** (see [docs/ROADMAP.md](docs/ROADMAP.md))
  - **`blender_sculpt`**: enter/exit sculpt, set_brush, dynotopo, symmetrize, mask_clear, remesh_voxel, list_brushes
  - **Prometheus telemetry**: tool call counters/histograms, job gauge, `/metrics` + optional `PROMETHEUS_PORT`
  - **JSON logging** for Loki: `BLENDER_MCP_LOG_FORMAT=json`
  - **Docker**: streamlined `Dockerfile`, `docker-compose.yml` with optional monitoring profile
  - **Docs**: [docs/MONITORING.md](docs/MONITORING.md), [docs/DOCKER.md](docs/DOCKER.md)
  - **Optional dep**: `uv sync --extra monitoring` (`prometheus-client`)
- **Tests**: `tests/test_phase5_tools.py`

### Changed
- **Dockerfile**: HTTP MCP default, Blender 4.2 Linux, GHCR-ready production target
- **CI**: existing `build-docker` job publishes to `ghcr.io/sandraschi/blender-mcp`

## [0.9.1] - 2026-05-28

### Added
- **Phase 4 - Measurement & polish** (see [docs/ROADMAP.md](docs/ROADMAP.md))
  - **`blender_validation`**: `validate_geometry`, `check_manifold` mesh audits (polycount, non-manifold, loose geometry)
  - **`blender_render`**: `set_engine`, `configure_layers`, `setup_post_processing` wired from `rendering_handler`
  - **`blender_batch`**: resize, convert, export batch ops
  - **`blender_addons`**: consolidated enable/disable/install_known/info (canonical addon tool)
  - **`manage_blender_addons`**: compatibility alias delegating to `blender_addons`
  - **`scripts/smoke_test.py`**: headless registration + bpy smoke test
- **Tests**: `tests/test_phase4_tools.py`

### Fixed
- **`blender_geonodes`**: script indentation (textwrap.dedent) for headless execution
- **`set_render_engine`**: invalid f-string referencing undefined `scene` at template build time

## [0.9.0] - 2026-05-28

### Added
- **Phase 3 - Generative & procedural** (see [docs/ROADMAP.md](docs/ROADMAP.md))
  - **`blender_ai_generate`**: Rodin (Hyper3D), Tripo, Hunyuan backends; generate + import into Blender
  - **`blender_geonodes`**: create_group, add_node, connect_nodes, assign_modifier, add_input, list_node_types
  - **`blender_vision_refine`**: capture, review_bundle (multi-angle + scene summary), apply_script refinement loop
  - **`utils/ai_mesh_backends.py`**: async submit/poll/download for external AI mesh APIs
- **Tests**: `tests/test_phase3_tools.py`

## [0.8.1] - 2026-05-28

### Added
- **Phase 2 - Async jobs & mesh editing** (see [docs/ROADMAP.md](docs/ROADMAP.md))
  - **`blender_jobs`**: submit, status, list, cancel for long-running bpy scripts
  - **`blender_mesh` edit ops**: extrude, inset, bevel_modifier, subdivide, merge_vertices, delete_faces, join, separate_loose, triangulate
  - **`handlers/mesh_edit_handler.py`**: edit-mode ops via live session when bridge connected
- **Tests**: `tests/test_phase2_tools.py`

## [0.8.0] - 2026-05-28

### Added
- **Phase 1 - Agent vision & tool surface** (see [docs/ROADMAP.md](docs/ROADMAP.md), [docs/COMPETITIVE_ANALYSIS.md](docs/COMPETITIVE_ANALYSIS.md))
  - **`blender_runtime`**: live Blender session preferred over headless subprocess when bridge is connected
  - **`blender_render`**: `screenshot_viewport` (PNG path + base64), `render_multi_angle` for review loops
  - **`blender_shaders`**: create_material, create_node, connect_nodes, list_node_types
  - **`blender_compositor`**: enable, add_node, connect_nodes, glow
  - **`blender_export`**: export_gltf, export_glb, export_fbx, export_obj, export_stl, export_usd, export_vrm, export_unreal
  - **`blender_api_docs`** tool and **`blender://api/{identifier}`** MCP resource
- **Documentation**: aligned [INSTALL.md](INSTALL.md) + [docs/installation.md](docs/installation.md); competitive analysis and roadmap docs
- **Tests**: `tests/test_phase1_tools.py`

### Fixed
- **`create_shader_node`**: undefined `properties` parameter in generated script (now `node_properties`)

### Changed
- Install docs: corrected `just`/`uv sync` flow; MCPB install options; removed nonexistent Docker image reference

## [0.7.0] - 2026-05-19

### Added
- **Video Sequence Editor (VSE)**: Full Blender built-in video editor exposed as a `blender_vse` portmanteau tool with 20 operations.
  - **Strip Creation**: `add_movie`, `add_sound`, `add_image_sequence`, `add_scene`, `add_color`, `add_text`, `add_effect`
  - **Strip Editing**: `delete_strip`, `cut_strip`, `trim_strip`, `move_strip`, `mute_strip`, `lock_strip`
  - **Properties**: `set_speed`, `set_blend`, `set_transform`
  - **Information**: `list_strips`, `get_timeline_info`
  - **Output**: `render_video` - render VSE timeline to H264/MPEG4 with configurable resolution, FPS, codec, quality
  - **Cleanup**: `clear_vse`
- **VSE Handler** (`handlers/vse_handler.py`): 20 bpy script generators for headless Blender VSE operations
- **VSE Exception** (`BlenderVSEError`): dedicated error type for video editing failures
- **VSE Help**: new "Video Editing" category in the help system
- **VSE Documentation**: `docs/blender/VSE_GUIDE.md` - complete usage guide
- **Webapp - Video Editor Page** (`/video`): new sidebar tab for VSE strip management and rendering

## [0.6.1] - 2026-04-27

### Added
- **Industrial Startup Script**: New root `start.ps1` with `-Headless`, `-BackendOnly`, and `-NoBrowser` support.
- **Port Management**: Automatic port clearing and backend polling for robust dev starts.

## [0.6.0] - 2026-04-24

### Added
- **FastMCP 3.2.0 Parity**: Full integration of native **Prompts** and formalized **Skills**.
- **Native Prompts**: Introduced `optimize-3d-scene` and `agentic-robot-creation` templates for standard 3D workflows.
- **Formalized Skills**: Migrated agentic workflows to the industry-standard **Claude Skills (`SKILL.md`)** format.
- **Enhanced Sampling Logic**: Refined autonomous creation loops within `agentic.py` for more robust multi-step reasoning.

## [0.5.0] - 2026-04-14

### Added
- **Industrial Quality Stack**: Integrated **Biome** (frontend) and **Ruff** (core) for high-performance, Rust-native linting and formatting.
- **Protocol Hardening**: Purged all protocol-breaking `print` and `console.log` statements from main processes to ensury strict JSON-RPC compliance for stdio transport.
- **FastMCP 3.2.0**: Official support and alignment with the latest fleet-wide SOTA standards.
- **Unified Justfile**: Refactored root recipes for single-pass linting and fixing across the entire Python + TypeScript repository.

### Changed
- `pyproject.toml`: Hardened Ruff `T201` checks with surgical `per-file-ignores` for CLI and test runners.
- `webapp/frontend`: Set Biome `noConsoleLog` to `"error"` for automated compliance monitoring.

## [0.4.3] - 2026-04-10

### Added

### Fixed
- `compat.py`: removed `Tool = None` pre-assignment footgun; FastMCP 3.x imports are now direct eager imports that fail loudly with a clear `pip install 'fastmcp>=3.1.1'` message
- `app.py`: version reads from `__version__` dynamically; instructions bumped to FastMCP 3.1.1 with CodeMode noted; health endpoint no longer hardcodes stale date
- `config.py`: fixed mangled docstring; default Blender path now probes a candidate list (4.2/4.3/4.4 Windows, common Linux paths) rather than one hardcoded string
- `decorators.py`: fixed mangled `from ..compat import *` comment leaked into docstring
- `transport.py`: `FastMCP 2.14.4+` references updated to `3.1.1`
- `agentic.py`: `@app.tool()` with parens → `@app.tool` for all three tools (FastMCP 3.x style)
- `construct_tools.py`: added `_model_dump()` pydantic v1/v2 shim; `validation.dict()` → `_model_dump(validation)`; `_gather_construction_context` rewritten using executor (removes broken `get_scene_info` import); `_analyze_reference_object` stub replaced with real executor call; dangling discarded f-string prompt wired properly to `ctx.sample()`
- `repository_tools.py`: imported and used `_model_dump`; `_save_object` documents session-context limitation with `session_required` flag and glTF fallback; `construct_and_save` compound operation added
- `addon_tools.py`: `list_installed` boolean filter logic fixed; deferred `import json` in enable/disable lifted to local aliases

### Removed
- `server_fixed.py`, `server_fixed.bak` - broken old alternate entrypoints
- `server_new.py` - obsolete FastMCP 2.10 stub
- `update_imports.py` - one-shot migration script, no longer needed

### Added
- `tests/conftest.py` - shared fixtures: session event loop, autouse env vars, mock executor factory, mock ctx, temp repo dir with auto-patching
- `__init__.py` version: `0.4.1`

## [0.4.3] - 2026-03-29

### Added

- **`blender_session` MCP tool** (`session_tools.py`): start/stop/status/run_script/demo
  - `start`: launches Blender GUI (`subprocess.Popen`, no `--background`) with optional `.blend` file; prints setup instructions for bridge addon
  - `stop`: terminates the managed process cleanly
  - `status`: checks PID and running state; hints on bridge setup
  - `run_script`: executes Python in running Blender via bridge (`_exec_in_blender_session`)
  - `demo`: runs a named built-in demo through the bridge (4 demos available)
- **Demo scripts** (`data/scripts/demos.json`): 4 complete scene demos
  - `living_room_with_car`: interior living room + sports car + 3-keyframe camera flythrough
  - `driver_training`: bird's-eye overhead track with car at start line
  - `garden`: garden with fence scene + sun/fill lighting + camera
  - `house_interior`: open-front house shell + sofa + bookshelf + lighting
- **Additional scripts**:
  - `data/scripts/houses.json`: `basic_house` - four-wall house with pitched roof, chimney, door, windows, brick + tile materials
  - `data/scripts/nature.json`: `driver_training_layout` - 50×40 tarmac range with kerbs, lane markings, roundabout, cones; `garden_with_fence` - lawn, picket fence with gate, flower beds, path slabs, bench
- **Fixed `status_tools.py`**: rewritten with correct control flow - the original had `if operation == "status": status_parts = []` followed by body code that ran regardless of branch (classic Python fall-through in if/elif chains without returns). All four operations now properly isolated.
- **Tests**: `tests/test_session_tools.py` (15 tests: status/start/stop/run_script/demo/unknown), `tests/test_status_tools.py` (10 tests: json format, text format, no fall-through, system_info, health_check, monitor, unknown)

### Changed

- `data/scripts/` now has 7 categories: `robots`, `furniture`, `rooms`, `vehicles`, `houses`, `nature`, `demos`



### Added

- **Real construction scripts** (`data/scripts/`): JSON files replacing all mock script stubs
  - `robots.json`: `classic_robot` (bipedal, jointed arms/legs, gunmetal + amber eyes), `industrial_robot_arm` (6-axis, yellow paint)
  - `furniture.json`: `modern_chair` (Scandinavian, tapered legs, teal fabric + oak), `coffee_table` (glass top + walnut), `bookshelf` (5-shelf oak)
  - `rooms.json`: `living_room` (floor, walls, sofa, coffee table, floor lamp, area rug, full materials)
  - `vehicles.json`: `sports_car` (body, cabin, spoiler, torus wheels + hubcaps, gloss red + rubber + chrome)
- **Blender Bridge Addon** (`docs/blender_bridge_addon.py`): installable Blender addon that solves the session context limitation
  - Starts background poll thread hitting `GET /api/v1/blender/pending`
  - Executes queued scripts in the live Blender session via `bpy.app.timers` (thread-safe)
  - POSTs results back to `/api/v1/blender/result`
  - Properties panel in Properties > Scene > Blender MCP Bridge
- **Session bridge HTTP endpoints** on the MCP server:
  - `POST /api/v1/blender/exec` - queue a script for the bridge
  - `GET /api/v1/blender/pending` - bridge polls this
  - `POST /api/v1/blender/result` - bridge posts execution result here
- **`_exec_in_blender_session()`** async helper in `app.py`: queues a task, waits up to 30 s for result
- **`_session_tasks`** in-process task queue (no external dependencies)
- **`data/scripts/` path resolution** in `_load_script_collection`: reads from `data/scripts/{category}.json` relative to `app.py`; falls back to empty list - no mock data remains
- **`/tool` endpoint docstring** documents the Script Editor one-liner for calling MCP tools from Blender without the addon

### Fixed

- **`manage_object_construction` - `modify` operation unreachable**: stray `return construct_result` before `elif operation == "modify":` made the entire modify branch dead code
- **`_save_object` session bridge integration**: now tries `_exec_in_blender_session()` first; only falls back to executor + placeholder if bridge not connected; `session_required` flag set correctly based on actual execution path
- **`data/secrets/jwt_secret.txt` exposed**: deleted plaintext secret; `data/secrets/` and `*.bak` added to `.gitignore`

### Changed

- `_load_script_collection` now reads from `data/scripts/{category}.json`; mock inline dict removed entirely
- `_load_specific_script` simplified (no longer needs a separate impl)



### Added

- **Addon Management Tool** (`manage_blender_addons`): Full MCP-exposed addon lifecycle
  - `search` / `info` / `install_known` / `install_url` / `list_installed` / `enable` / `disable`
  - Known-addon registry includes `gaussian_splat`, `3dgs_blender`, `openscatter`, `asset_bridge`, `blender_gis`, `blender_tools_collection`
  - Auto-discovers Blender addons directory on Windows and Linux without environment variable
- **WorldLabs Gaussian Splat import** (`blender_splatting` operation `worldlabs`):
  - Probes running Blender for a 3DGS operator; auto-installs `gaussian_splat` addon from GitHub if missing
  - Falls back through three import operators: `import_scene.gaussian_splat` → `import_mesh.fastgs` → `import_mesh.ply`
  - Returns actionable error with exact fix command if all operators missing
- **Real object repository** (`manage_object_repo`):
  - `save`: exports active Blender object as `.blend` via executor, writes `metadata.json`, updates `~/.blender-mcp/repository/repository_index.json`
  - `load`: appends stored `.blend` into current scene via `bpy.data.libraries.load`, applies position/scale
  - `search`: real index query with query/category/tags/quality filters
  - `list_objects`: returns full index from disk
- **Real object info query** (`_get_object_info`): Blender executor call returning type, vertex count, materials, bone count, dimensions
- **Real construction script execution** (`_execute_construction_script`): fixed broken `execute_blender_script(timeout_seconds=...)` call to correct `execute_script(timeout=...)` signature; appends post-execution object detection
- **Real object backup** (`_create_object_backup`): duplicates object in Blender, hides from viewport/render
- **Real modification script execution** (`_execute_modification_script`): runs via executor, returns actual Blender output
- **Real cross-MCP export** (`export_for_mcp_handoff`):
  - VRChat: opens `.blend`, optionally decimates over 70k poly limit, exports FBX via `bpy.ops.export_scene.fbx`
  - Resonite: opens `.blend`, exports GLB via `bpy.ops.export_scene.gltf`
  - Both write actual files to a temp directory and return real paths
- **Real `_get_asset_from_repository`**: reads `metadata.json` from disk; returns actual polygon count and material list from stored `obj_info`
- **Real `_find_construction_script`**: searches repository index JSON for stored construction script; returns `None` honestly if absent
- **Webapp - Repository page** (`/repository`): browse, search, save, load objects from the repository
- **Webapp - Addon Manager page** (`/addons`): search, install, enable/disable Blender addons; WorldLabs splat workflow guide
- **Updated `mcp.ts`**: added `repositoryList`, `repositorySave`, `repositoryLoad`, `repositorySearch`, `addonManage`, `splatWorldlabs` API helpers

### Fixed

- **`download_tools.py`**: replaced blocking synchronous `requests.get()` with async `httpx.AsyncClient` + streaming - no more event loop blocking on downloads
- **`splatting_handler.py`**: removed top-level `import bpy` that crashed the MCP server process on startup; all handlers now use executor subprocess pattern
- **`construct_tools.py`**: fixed `_execute_construction_script` calling nonexistent `execute_blender_script(timeout_seconds=..., max_memory_mb=...)` - corrected to `get_blender_executor().execute_script(timeout=120)`
- **`repository_tools.py`**: replaced all 9 stub/mock helpers with real implementations
- **`pyproject.toml`**: removed `black`, `flake8`, `isort`, `mypy`, `pytest`, `pytest-cov`, `ruff`, `pre-commit` from runtime dependencies (were incorrectly in `[project.dependencies]`)
- **`pyproject.toml`**: bumped `fastmcp>=3.1.1` (fixes CodeMode BM25 tool discovery broken by `pydantic-monty` 0.0.8)
- **`pyproject.toml`**: removed `[tool.black]` section; ruff `target-version` and mypy `python_version` corrected from `py38` to `py312`; classifiers fixed to match `requires-python = ">=3.12"`
- **`pyproject.toml`**: removed duplicate `ruff>=0.1.6` dev dependency; consolidated to `ruff>=0.14.0`

### Changed

- `blender_splatting` tool now exposes `worldlabs` operation in addition to existing operations
- `splatting_handler.py` rewritten; all operations now return structured dicts via executor rather than calling bpy directly
- Repository engine now writes to `~/.blender-mcp/repository/` with a flat JSON index

---

## [0.3.0] - 2026-01-19

### Added
- **AI Construction System**: `manage_object_construction`, `manage_object_repo`
- FastMCP 2.14.3 sampling integration for conversational 3D creation
- Multi-layer security validation (syntax, security scoring, sandbox execution)
- MCP Resource System: URI-based script collections (`blender://scripts/...`)
- Enhanced CLI with `--list-tools` and `--show-config`
- Portmanteau tool consolidation

### Fixed
- Critical import issues for `Context` and `ScriptValidationResult`
- Logger standardisation (print → logging)
- Cross-platform compatibility (Windows/PowerShell)

---

## [0.2.0] - 2026-01-15

### Added
- 8 Advanced VR tools: `blender_validation`, `blender_splatting`, `blender_materials_baking`,
  `blender_vrm_metadata`, `blender_atlasing`, `blender_shapekeys`, `blender_export_presets`
- Gaussian Splatting support with proxy objects and collision meshes
- VRChat / Resonite / Unity / VRM export pipeline
- PBR conversion and texture atlasing

---

## [0.1.0] - 2025-12-24

### Added
- Initial alpha release
- Basic Blender connectivity and core MCP server implementation
- Development infrastructure (CI/CD, testing, documentation)

---

## Release Process

1. Update version in `src/blender_mcp/__init__.py`
2. Update `CHANGELOG.md`
3. Create pull request - CI/CD handles the rest

### Version Types
- **PATCH** (`0.0.X`): Bug fixes, small improvements
- **MINOR** (`0.X.0`): New features, backwards compatible
- **MAJOR** (`X.0.0`): Breaking changes

---

*This changelog follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).*
