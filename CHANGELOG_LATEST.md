# blender-mcp v0.12.0

Blender 5.x support, a project depot with 8 demo projects, and a webapp that actually starts Blender.

### Install

- **Desktop app (webapp + server):** `blender-mcp-0.12.0-setup.exe`. The installer is unsigned: when Windows SmartScreen warns, choose "More info" and then "Run anyway". It installs for the current user only and needs no admin rights.
- **Claude Desktop only:** `blender-mcp-0.12.0.mcpb` registers the MCP server and does not include the webapp.

Needs Blender 4.2 or newer. Tested on 4.4.0 and 5.3.1.

### Highlights

- **Projects page:** browse, search and filter the projects. Open one in the running Blender (an unbuilt project is built first), and rebuild, re-render the thumbnail, duplicate or delete it.
- **Start Blender** from the top bar or the dashboard. The webapp shows whether Blender is running and which file it has open.
- **8 demo projects** with thumbnails. All 8 build on Blender 4.4 and 5.3.
- **Blender 5.x:** the VSE, compositor, grease pencil, materials, import/export and rendering tools were reworked for the 5.x API. The compatibility smoke test runs the real handlers headless: 104/104 cases pass on 5.3.1 and 103/103 on 4.4.0. It now also fails when a script swallows its own error.
- **Furniture tools** rebuilt (29 types, 14 styles, rooms with doors and windows), and grease pencil interpolation now really creates the in-between frames.

See CHANGELOG.md for the full list.
