# BUILD_LOG.md — blender-mcp NSIS Build Records

## Build 2026-12-21 (v0.13.0)

**Status:** Built and smoke-tested. `dist/blender-mcp-0.13.0-setup.exe` (43.3 MB, sha256
`7a606c1fcea0`), `dist/blender-mcp-0.13.0.mcpb` (2.5 MB, sha256 `3b251bdfa986`). Releases
the work on main since 0.12.0 plus the `.mcpb` dependency fix (BUG-110), the Material Store
and the bridge handoff fix (BUG-111).

Third build of the day. The first (35.9 MB, `a7f44f6b0bf8`) passed CUA but was not shipped:
the bundle could not find the bridge addon (fixed in d246831), and the Material Store was
still a mock with materials that did not look like their names (9013d6f, 22ff8be). A
second build was stopped mid-run for the same reason.

### Pre-build audit
No change to `native/`, the spec, `run_server.py` or `build.ps1` since 0.12.0 except the
version, so the 0.12.0 A-J audit below still holds.

### Failures and fixes
1. `build.ps1` copies every `native\target\release\bundle\nsis\*.exe` into `dist\`, so
   the old `Blender MCP_0.1.0` and `_0.12.0` installers came back; renamed the 0.13.0 one
   to the contract name and moved the rest out.
2. First CUA run: 11/12, `pywinauto` not in the venv (a `uv sync` removes it: it is not a
   declared dependency), so every GUI phase was skipped. Installed pywinauto, pillow and
   pytesseract into the venv with `uv pip` only: declaring them as dev dependencies makes
   PyInstaller pick up Pillow (handbrake-mcp 1.2.1 grew 7 MB that way). Second run 12/12.

### Verification
- Frozen backend smoke passed.
- **Open:** the installer is 7.4 MB larger than the first build (43.3 vs 35.9 MB). The CUA
  tools (pywinauto, pillow, pytesseract) were in the venv this time and PyInstaller bundled
  them. Harmless but dead weight: add `PIL`, `pywinauto`, `pytesseract`, `comtypes` to the
  spec's excludes (same open item as handbrake-mcp 1.2.1).
- `.mcpb`: pack step 10b (clean unpack, no repo venv): `STDIO OK blender-mcp 0.13.0, 72 tools`.
- CUA v18 on the shipped installer: 12/12, clean uninstall.
- Material Store checked in the browser against Blender 5.3.1: Apply put Marble on the
  cube (node tree read back from the window), a second Apply reused it, Gold replaced it.
- ruff, format, pytest (251 passed, 1 skip), tsc, biome clean.

## Build 2026-12-20 (v0.12.0) - released

**Status:** Shipped. Release v0.12.0, tag at 94b2840 (artifacts built from 7dd785a;
the only later change is one README line, in neither artifact). Release gate passed
against the published release.

### Pre-build audit (TAURI_PRODUCTION_PITFALLS A-J) - gaps fixed
- Operator backend ran on the dev port 10849: now 11269 (WEBAPP_PORTS
  blender-mcp-native), baked into the frontend via `VITE_API_BASE`; build.ps1 checks
  backend.rs, CSP and the built bundle agree.
- `csp: null` (blocks webview fetches): explicit CSP with `connect-src` 11269.
- Bundled backend resolved bare-name first: now `resources/` first (section 13 row 19).
- main.rs appended every event-loop tick to `C:\Temp\blender-events.log`: removed;
  backend killed on `ExitRequested` as well as `Exit`.
- Frozen backend could not find the bridge addon (Start Blender broken in the installed
  app): spec ships `addon/`, session.py looks in `_MEIPASS` first.
- `run_server.py`: `_datetime` and `mcp.types` eager imports.
- `.gitignore` `lib/` hid `webapp/frontend/src/lib/api.ts` (never committed; clean
  clones could not build the webapp).
- CUA smoke v13 -> v18; `/api/v1/request-log` added for the backend-receipt proof.

### Failures during the build and their fixes
1. Rebuild failed: `PermissionError` removing `dist\blender-mcp-backend.exe`. The frozen
   smoke test's `$testProc.Kill()` killed only the onefile bootloader; the child kept
   the exe open (and squatted port 11999). Fixed: `taskkill /F /T`. Same line in 40 other
   fleet build.ps1 files (BUG-104).
2. CUA phase 3 "Backend not reachable", installed app exited -1 after ~2 s with no log.
   `free_port()` name-killed `blender_mcp_native`, the app's own process (pitfalls
   section 16 #8; the June build escaped it only because its binary was named
   `blender-mcp-native`). Fixed: kill stale backends only.
3. CUA install phase `WinError 2`: relative installer path with spaces; pass an
   absolute path.
4. mcpb pack pollution check failed on a `.bak` left in `mcpb/`; removed.

### Cert Pipeline Status
| Gate | Status |
|------|--------|
| ruff / format / pytest / tsc / biome / cargo check | pass |
| Frontend build (code-split, 11269 baked in) | pass |
| PyInstaller backend (31.6 MB) + frozen smoke | pass |
| NSIS build (33.6 MB) | pass |
| mcpb pack (2.5 MB, import isolation, AST, pollution, launch) | pass |
| CUA smoke v18 on the shipped installer | 12/12, 23 pages, 160 backend requests, sha256 b8f242ba2fc4 |
| check-release-gate.ps1 (published) | pass |

## Build 2026-06-25 (v0.10.0)

**Status:** Pending

### Changes
- **CRITICAL FIX: Tool registration:** `app.py` now calls `register_tools(app)` from `blender_mcp.tools` after `discover_tools()`, registering all ~60 tools with FastMCP (previously only `scene_tools` was registered).
- **CRITICAL FIX: .env → .env.example:** `tauri.conf.json` bundle.resources now references `.env.example` instead of `.env`. `build.ps1` bundles `.env.example` from repo root. Created `.env.example` with configurable env vars (no secrets).
- Dashboard: exponential backoff health polling ([1,2,4,8,16]s instead of fixed 10s)
- Dashboard: `data-testid` attributes on all KPIs (`kpi-server`, `kpi-tools`, `kpi-blender`, `kpi-ollama`), `backend-dot`, and `dashboard` container
- Dashboard: dynamic tool count from `/api/v1/health` and `/api/v1/diagnostics` (was hardcoded "50+")
- Dashboard: replaced "Pages" KPI with "Ollama" KPI (fleet pattern)
- Backend: `/api/v1/health` now returns `uptime_seconds` and `tool_count`
- Backend: `/api/v1/diagnostics` already returns `tool_count` (pre-existing)
- `hooks.nsh`: added `NSIS_HOOK_POSTINSTALL` for MCP client registration
- `glama.json`: FastMCP framework version 2.14.3+ → 3.4.2
- `llms.txt`: version 0.5.0 → 0.10.0
- `api/mcp.ts`: added `getDiagnostics()` function for `/api/v1/diagnostics`
- Created `.env.example` at repo root

### Cert Pipeline Status
| Gate | Status |
|------|--------|
| TypeScript lint | — |
| Frontend build | — |
| PyInstaller backend | — |
| Frozen binary smoke test | — |
| Size gate (>= 5 MB) | — |
| NSIS build | — |
| CUA-NSIS smoke test | — |
