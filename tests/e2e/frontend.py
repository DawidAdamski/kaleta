# SPDX-License-Identifier: AGPL-3.0-or-later
"""The SPA's build for the e2e apps, made from ``web/`` when it is not current."""

from __future__ import annotations

import fcntl
import hashlib
import subprocess
from pathlib import Path

from kaleta.i18n.catalog import LOCALES_DIR
from kaleta.spa import BUILD_DIR

WEB = Path(__file__).resolve().parents[2] / "web"
#: In the build itself: Vite empties the folder first, so a build that somebody
#: made in between, from other sources, has no stamp.
_STAMP = BUILD_DIR / ".e2e-sources"
_LOCK = WEB / ".cache" / "e2e-build.lock"


def _sources_digest() -> str:
    """A digest of everything the build reads."""
    files = [
        WEB / "index.html",
        WEB / "package-lock.json",
        WEB / "vite.config.ts",
        *(path for path in (WEB / "src").rglob("*") if path.is_file()),
        *LOCALES_DIR.glob("*.json"),
    ]
    digest = hashlib.sha256()
    for path in sorted(files):
        digest.update(str(path).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def ensure_frontend() -> Path:
    """Build the frontend unless it is current, once for all xdist workers. Needs Node."""
    _LOCK.parent.mkdir(exist_ok=True)
    with _LOCK.open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        digest = _sources_digest()
        if not _STAMP.is_file() or _STAMP.read_text() != digest:
            if not (WEB / "node_modules").is_dir():
                subprocess.run(["npm", "ci"], cwd=WEB, check=True)
            subprocess.run(["npm", "run", "build"], cwd=WEB, check=True)
            _STAMP.write_text(digest)
    return BUILD_DIR
