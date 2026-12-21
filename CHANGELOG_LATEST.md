# blender-mcp v0.13.0

Every tool now works in the open Blender window, models from Poly Haven, Sketchfab and Tripo, a scene builder driven by a local language model, and a Claude Desktop extension that starts on a clean machine.

### Install

- **Desktop app (webapp + server):** `blender-mcp-0.13.0-setup.exe`. The installer is unsigned: when Windows SmartScreen warns, choose "More info" and then "Run anyway". It installs for the current user only and needs no admin rights.
- **Claude Desktop only:** `blender-mcp-0.13.0.mcpb` registers the MCP server and does not include the webapp. It needs `uv` (the `install.ps1` one-liner installs it); dependencies are installed on first start. If you installed the 0.12.0 extension, install this one over it: 0.12.0 did not start unless fastmcp was already installed.

Needs Blender 4.2 or newer.

### Highlights

- **Live window for every tool:** while a Blender window with the bridge is open, each tool runs there, one undo step per call. Before, most tools started a fresh headless Blender, so nothing showed and nothing persisted.
- **Find models** (Repository page): search and download from Poly Haven and Sketchfab, with licence and author written next to each download, then import into Blender.
- **Tripo models:** API key setting, credit balance, your generations, generate and import.
- **Build from a prompt:** LM Studio, Ollama or any OpenAI-compatible model plans a scene as real tool calls, checked against each tool's schema, stepped through in Blender with Back, Pause and Review and fix.
- **Hands-on tour:** 12 real tool calls, one at a time in the window.
- **Material Store:** 36 procedural materials with previews rendered by Blender; Apply puts one on the objects selected in the open window. The materials themselves were fixed too: wood, stone, ceramic, leather and several fabrics did not look like their names.
- **Fixes:** many tools that failed on every call (materials, selection, physics, particles, camera target), handlers that reported success whatever happened, and a bridge race where a tool call overlapping the dashboard's status poll could get the wrong result.

See CHANGELOG.md for the full list.
