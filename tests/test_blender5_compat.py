"""Blender 5.x compatibility: executable discovery and the bpy compat prelude."""

from pathlib import Path

from blender_mcp import config


def _make_install(root: Path, name: str, with_exe: bool = True) -> Path:
    folder = root / "Blender Foundation" / name
    folder.mkdir(parents=True)
    exe = folder / "blender.exe"
    if with_exe:
        exe.write_text("")
    return exe


def test_discovery_prefers_newest_and_skips_empty_folders(tmp_path, monkeypatch):
    old = _make_install(tmp_path, "Blender 4.4")
    new = _make_install(tmp_path, "Blender 5.3")
    _make_install(tmp_path, "Blender 4.10")
    _make_install(tmp_path, "Blender 4.3", with_exe=False)
    for var in ("ProgramFiles", "ProgramW6432", "LOCALAPPDATA"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("ProgramFiles", str(tmp_path))
    monkeypatch.setattr(config.shutil, "which", lambda _name: None)

    found = config.find_blender_candidates()

    assert found[0] == str(new)
    assert found[1].endswith("Blender 4.10\\blender.exe") or found[1].endswith("Blender 4.10/blender.exe")
    assert found[2] == str(old)
    assert not any("4.3" in p for p in found)


def test_compat_prelude_is_prepended_once_and_compiles():
    from blender_mcp.utils.bpy_compat import PRELUDE_MARKER, with_compat

    once = with_compat("print('x')")
    assert once.count(PRELUDE_MARKER) == 1
    assert with_compat(once) == once
    compile(once, "<prelude>", "exec")
    for helper in ("_mcp_strips", "_mcp_strips_all", "_mcp_fcurves", "_mcp_comp_tree", "_mcp_comp_output"):
        assert f"def {helper}(" in once


def test_discovery_returns_empty_when_nothing_installed(tmp_path, monkeypatch):
    for var in ("ProgramFiles", "ProgramW6432", "LOCALAPPDATA"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(config.shutil, "which", lambda _name: None)
    monkeypatch.setattr(config, "_UNIX_BLENDER_CANDIDATES", [])
    assert config.find_blender_candidates() == []
