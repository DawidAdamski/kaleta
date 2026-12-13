#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Show that a change which should not be seen is not seen.

    uv run python scripts/shots_unchanged.py 3f
    uv run python scripts/shots_unchanged.py 2a --max-changed 0.5

For a plan that touches a screen without restyling it. ``restyle_fidelity.py
check`` answers another question, how close a screen is to its artboard, and an
older difference fails it whatever the plan did.

The branch's last commit and the commit it left ``main`` at are checked out in
temporary worktrees, ``restyle_fidelity.py shoot`` photographs both the same
way, and the app's pictures are compared pixel by pixel. Nothing in the working
tree is written, and uncommitted work is refused, because it would not be in
the picture.
"""

from __future__ import annotations

import argparse
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
#: A channel may differ by this much (of 255) before its pixel counts as changed.
TOLERANCE = 8


class ShotsError(Exception):
    """The comparison could not be made; the message says what to do."""


class Comparison:
    """How much of one picture differs from another."""

    @staticmethod
    def changed_percent(before: Path, after: Path) -> float:
        """Percent of pixels that changed; 100 when the size did."""
        with Image.open(before) as raw_before, Image.open(after) as raw_after:
            old, new = raw_before.convert("RGB"), raw_after.convert("RGB")
        if old.size != new.size:
            return 100.0
        red, green, blue = ImageChops.difference(old, new).split()
        largest = ImageChops.lighter(ImageChops.lighter(red, green), blue)
        changed = sum(largest.histogram()[TOLERANCE + 1 :])
        return 100 * changed / (old.width * old.height)


class ShotsUnchanged:
    """Shoot the branch and its base, and compare."""

    def __init__(self, base: str) -> None:
        self._base = base

    def run(self, artboards: list[str], max_changed: float) -> int:
        if self._git("status", "--porcelain", "--", "src", "scripts"):
            raise ShotsError("src/ or scripts/ has uncommitted changes - commit them first")
        base = self._git("merge-base", self._base, "HEAD")
        failed = False
        with tempfile.TemporaryDirectory(prefix="kaleta-shots-") as tmp:
            before = self._shoot(Path(tmp) / "before", base, artboards)
            after = self._shoot(Path(tmp) / "after", "HEAD", artboards)
            for artboard in artboards:
                pictures = sorted((before / artboard).glob("app-*.png"))
                if not pictures:
                    raise ShotsError(f"{artboard}: no pictures were taken")
                for picture in pictures:
                    changed = Comparison.changed_percent(picture, after / artboard / picture.name)
                    over = changed > max_changed
                    failed = failed or over
                    print(
                        f"[{'FAIL' if over else ' OK '}] {artboard} {picture.name}: "
                        f"{changed:.3f}% of pixels changed (at most {max_changed}%)"
                    )
        return 1 if failed else 0

    def _shoot(self, tree: Path, commit: str, artboards: list[str]) -> Path:
        """Photograph ``artboards`` as ``commit`` draws them; return the pictures' folder."""
        self._git("worktree", "add", "--detach", str(tree), commit)
        # The login page prints the version, which git gives each commit its own.
        # A worktree has no .env, so the throwaway app gets a throwaway key.
        env = {
            **os.environ,
            "SETUPTOOLS_SCM_PRETEND_VERSION": "0.0.0",
            "KALETA_SECRET_KEY": secrets.token_urlsafe(48),
        }
        env.pop("VIRTUAL_ENV", None)
        try:
            for artboard in artboards:
                done = subprocess.run(
                    ["uv", "run", "python", "scripts/restyle_fidelity.py", "shoot", artboard],
                    cwd=tree,
                    env=env,
                    capture_output=True,
                    text=True,
                )
                if done.returncode != 0:
                    raise ShotsError(f"shoot {artboard} at {commit} failed:\n{done.stderr}")
            pictures = tree.parent / f"{tree.name}-pictures"
            (tree / ".fidelity").rename(pictures)
            return pictures
        finally:
            self._git("worktree", "remove", "--force", str(tree))

    @staticmethod
    def _git(*args: str) -> str:
        done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
        if done.returncode != 0:
            raise ShotsError(f"git {' '.join(args)} failed: {done.stderr.strip()}")
        return done.stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("artboards", nargs="+", help="artboard ids, as in restyle_fidelity.py")
    parser.add_argument(
        "--max-changed",
        type=float,
        default=0.0,
        metavar="PERCENT",
        help="how much of a picture may change, for a plan that adds something visible",
    )
    parser.add_argument("--base", default="main", help="the branch to compare with")
    args = parser.parse_args()
    try:
        return ShotsUnchanged(args.base).run(args.artboards, args.max_changed)
    except ShotsError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
