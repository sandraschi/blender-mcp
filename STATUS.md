# blender-mcp - Status

**Version:** 0.12.0 released (2026-12-20) + unreleased work on main
**Updated:** 2026-12-20

## Current state

| Area | State | Verified |
|------|-------|----------|
| Blender support | 4.2+; 4.4.0 and 5.3.1 tested | compat smoke 112/112 (4.4), 113/113 (5.3) |
| MCP client contract | Every tool's result passes a validating client | `scripts/tool_result_probe.py`: 0 of 24 rejected |
| Live window | Tools run in a bridged Blender window when one is open; one undo step per call | Hands-on tour 12/12 in Blender 5.3.1; undo/redo checked |
| Project depot | List, create (also from the live scene), read, update, duplicate, delete to trash, open, rebuild, thumbnail, restore demos | REST and webapp, 2026-12-20 |
| Demos | 8 curated projects | build on 4.4 and 5.3 |
| Webapp | Projects page with Hands-on tour panel | browser check 2026-12-20 |
| Known open | react-router 6 advisory (needs v7); biome pinned 2.5.6 until 5 pages drop inner components; 18 handler functions without a tool route; fastmcp pinned <4 while the fleet floor is now <5 | - |

The compliance table below is from 2026-07-04 (v0.6.0) and has not been re-audited since.

## Fleet Standards Compliance

| Standard | Status | Notes |
|----------|--------|-------|
| `glama.json` | ✅ | |
| `llms.txt` + `llms-full.txt` | ✅ | |
| `justfile` | ✅ | |
| `start.bat` | ✅ | Correct format |
| Tauri NSIS | ✅ | Bundles .env.example |
| Tool annotations | ✅ | |
| zustand/lucide/framer | ✅ | |
| Dashboard API fetch | ✅ | With exponential backoff |
| `data-testid` attributes | ✅ | |
| Session context injection | ✅ | 5 files |
| `color-scheme: dark` CSS | ✅ | New |
| Vite `/api` proxy | ✅ | New |
| CI workflow | ✅ | New |
| `STATUS.md` / `TODO.md` | ✅ | New |
