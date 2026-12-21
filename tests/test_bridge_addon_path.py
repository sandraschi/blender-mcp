"""bridge_addon_path() finds the addon in a checkout and in an unpacked .mcpb bundle."""

from pathlib import Path

from blender_mcp.projects import session

REPO = Path(__file__).resolve().parents[1]


def test_checkout_uses_addon_dir(monkeypatch):
    monkeypatch.delenv("MCP_BRIDGE_ADDON", raising=False)
    assert session.bridge_addon_path() == REPO / "addon" / "blender_bridge_addon.py"


def test_mcpb_bundle_uses_assets_addon(monkeypatch, tmp_path):
    """The .mcpb ships assets/addon/ only; before 0.13.0 Start Blender failed there."""
    addon = tmp_path / "assets" / "addon" / "blender_bridge_addon.py"
    addon.parent.mkdir(parents=True)
    addon.write_text("# addon\n", encoding="utf-8")
    monkeypatch.delenv("MCP_BRIDGE_ADDON", raising=False)
    monkeypatch.setattr(session, "_REPO", tmp_path)
    assert session.bridge_addon_path() == addon


def test_bundled_copy_matches_addon_source():
    """mcpb/assets/addon is a copy; a stale one ships old bridge code in the bundle."""
    src = (REPO / "addon" / "blender_bridge_addon.py").read_bytes()
    bundled = (REPO / "mcpb" / "assets" / "addon" / "blender_bridge_addon.py").read_bytes()
    assert bundled == src


def test_docs_copy_matches_addon_source():
    """docs/ keeps a copy for older links (docs/BLENDER_BRIDGE_ADDON.md); it must not drift."""
    src = (REPO / "addon" / "blender_bridge_addon.py").read_bytes()
    assert (REPO / "docs" / "blender_bridge_addon.py").read_bytes() == src
