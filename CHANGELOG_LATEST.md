# blender-mcp v0.11.2

Security patch release.

### Security

- **Path traversal in asset archive extraction (CVE-2007-4559 class).** `RepositoryManager._extract_archive()` unpacked `.tar.gz/.tar.bz2/.tar.xz` bundles with `tarfile.extractall()` and no member filter, so a crafted archive could write files outside the extract directory. The tar branch is reachable from `download_and_import_asset` (opengameart, caller-supplied URL). Now uses the PEP 706 `filter="data"`, which refuses `..` members and links leaving the destination; the returned file list mirrors tarfile's stripping of absolute names. Regression tests in `tests/test_asset_archive_extraction.py`. Reported by an outside contributor in PR #9 (since removed from GitHub together with the account); fix re-implemented here.

Upgrade recommended for anyone who unpacks archives from untrusted sources through this server.
