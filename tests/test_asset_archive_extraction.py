"""Extraction of a downloaded asset bundle must stay inside its destination.

The `.tar.gz` branch of `_extract_archive` is reached through
`download_and_import_asset(repository="opengameart", {"url": ...})`, which
downloads a caller-supplied URL. CPython's `tarfile` writes each member where
its name points until Python 3.14 changes the default, so a bundle holding
`../escaped.txt` lands beside the extract directory - a file write anywhere the
process can reach, driven by whoever supplied the URL.
"""

from __future__ import annotations

import io
import tarfile
from pathlib import Path

import pytest

from blender_mcp.handlers.asset_repository_handler import RepositoryManager


def _tar_with(dirpath, *names: str):
    """Build a .tar.gz holding a benign member first, then *names*."""
    archive = dirpath / "asset.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        benign = tarfile.TarInfo("model/ok.txt")
        benign.size = 1
        tar.addfile(benign, io.BytesIO(b"x"))
        for name in names:
            member = tarfile.TarInfo(name)
            member.size = 1
            tar.addfile(member, io.BytesIO(b"x"))
    return archive


def test_extract_archive_writes_a_normal_tarball(tmp_path):
    archive = tmp_path / "model.tar.gz"
    payload = tmp_path / "model.obj"
    payload.write_text("v 0 0 0\n")
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(payload, arcname="model/model.obj")

    dest = tmp_path / "assets"
    written = RepositoryManager()._extract_archive(str(archive), str(dest))

    assert written == [str(dest / "model" / "model.obj")]
    assert (dest / "model" / "model.obj").read_text() == "v 0 0 0\n"


def test_extract_archive_refuses_a_member_that_walks_out(tmp_path):
    dest = tmp_path / "assets"
    dest.mkdir()
    archive = _tar_with(tmp_path, "../escaped.txt")

    with pytest.raises(Exception, match=r"^Extraction failed: .*outside the destination"):
        RepositoryManager()._extract_archive(str(archive), str(dest))

    assert not (tmp_path / "escaped.txt").exists()


def test_absolute_member_lands_inside_the_destination(tmp_path):
    dest = tmp_path / "assets"
    dest.mkdir()
    archive = _tar_with(tmp_path, "/abs.txt")

    written = RepositoryManager()._extract_archive(str(archive), str(dest))

    for path in written:
        assert Path(path).exists(), path
        assert Path(path).is_relative_to(dest), path