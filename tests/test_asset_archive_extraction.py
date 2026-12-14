"""Tar extraction in RepositoryManager must stay inside the destination (CVE-2007-4559)."""

import io
import tarfile
from pathlib import Path

import pytest

from blender_mcp.handlers.asset_repository_handler import RepositoryManager


def _tar(path: Path, members: list[tuple[str, bytes]]) -> Path:
    with tarfile.open(path, "w:gz") as tf:
        for name, data in members:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return path


def _manager() -> RepositoryManager:
    # _extract_archive uses no instance state; skip __init__ (it creates a temp dir).
    return RepositoryManager.__new__(RepositoryManager)


def test_normal_tarball_extracts(tmp_path):
    archive = _tar(tmp_path / "ok.tar.gz", [("a.txt", b"a"), ("sub/b.txt", b"b")])
    dest = tmp_path / "dest"
    files = _manager()._extract_archive(str(archive), str(dest))
    assert sorted(Path(f).relative_to(dest).as_posix() for f in files) == ["a.txt", "sub/b.txt"]
    assert all(Path(f).is_file() for f in files)


def test_traversal_member_is_refused(tmp_path):
    archive = _tar(tmp_path / "evil.tar.gz", [("good.txt", b"ok"), ("../escaped.txt", b"pwned")])
    dest = tmp_path / "dest"
    with pytest.raises(Exception, match="Extraction failed"):
        _manager()._extract_archive(str(archive), str(dest))
    assert not (tmp_path / "escaped.txt").exists()


def test_absolute_member_lands_inside_dest(tmp_path):
    archive = _tar(tmp_path / "abs.tar.gz", [("/abs.txt", b"x")])
    dest = tmp_path / "dest"
    files = _manager()._extract_archive(str(archive), str(dest))
    for f in files:
        assert Path(f).is_file()
        assert Path(f).resolve().is_relative_to(dest.resolve())
