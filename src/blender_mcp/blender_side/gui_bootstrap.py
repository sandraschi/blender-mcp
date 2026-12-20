"""Runs at startup of a Blender window launched by the webapp.

Loads the MCP bridge addon from MCP_BRIDGE_ADDON (no install step needed),
registers it and starts the socket bridge once the UI is up, so MCP tools
drive this window instead of throwaway headless runs.
"""

import importlib.util
import os
import sys

import bpy

_MODULE = "blender_mcp_bridge_session"


def _load_addon():
    path = os.environ.get("MCP_BRIDGE_ADDON", "")
    if not path or not os.path.isfile(path):
        print(f"[blender-mcp] bridge addon not found: {path!r}")
        return None
    if hasattr(bpy.types, "MCP_OT_start_bridge") and _MODULE not in sys.modules:
        # The user's own installed copy is registered; use it. (bpy.ops lookups
        # are lazy and always "exist", so check the registered class instead.)
        return "installed"
    spec = importlib.util.spec_from_file_location(_MODULE, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[_MODULE] = mod
    spec.loader.exec_module(mod)
    mod.register()
    return mod


def _start_bridge():
    # An installed copy may carry a saved port preference (older default 10850);
    # the server looks on BLENDER_BRIDGE_PORT, so align it before starting.
    port = int(os.environ.get("BLENDER_BRIDGE_PORT", "0") or 0)
    if port:
        for addon in bpy.context.preferences.addons:
            prefs = getattr(addon, "preferences", None)
            if prefs is not None and hasattr(prefs, "bridge_port"):
                prefs.bridge_port = port
    try:
        bpy.ops.mcp.start_bridge()
        print("[blender-mcp] bridge started on port " + os.environ.get("BLENDER_BRIDGE_PORT", "?"))
    except Exception as e:  # a running bridge reports CANCELLED, not an exception
        print(f"[blender-mcp] bridge start failed: {e}")
    return None


if _load_addon() is not None:
    bpy.app.timers.register(_start_bridge, first_interval=1.0)
