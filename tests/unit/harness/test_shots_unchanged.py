# SPDX-License-Identifier: AGPL-3.0-or-later
"""``shots_unchanged.py`` counts the pixels a branch changed on a screen."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest
from PIL import Image

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "shots_unchanged.py"


@pytest.fixture(scope="module")
def shots() -> ModuleType:
    spec = importlib.util.spec_from_file_location("shots_unchanged", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _picture(path: Path, size: tuple[int, int] = (100, 100)) -> Path:
    Image.new("RGB", size, "white").save(path)
    return path


def test_the_same_picture_has_not_changed(shots: ModuleType, tmp_path: Path) -> None:
    before, after = _picture(tmp_path / "a.png"), _picture(tmp_path / "b.png")
    assert shots.Comparison.changed_percent(before, after) == 0


def test_a_changed_patch_is_counted_by_its_area(shots: ModuleType, tmp_path: Path) -> None:
    before, after = _picture(tmp_path / "a.png"), tmp_path / "b.png"
    picture = Image.new("RGB", (100, 100), "white")
    # One channel only: a change of hue counts as much as one of brightness.
    picture.paste((255, 255, 200), (0, 0, 10, 5))
    picture.save(after)
    assert shots.Comparison.changed_percent(before, after) == 0.5


def test_a_picture_of_another_size_has_changed_wholly(shots: ModuleType, tmp_path: Path) -> None:
    before = _picture(tmp_path / "a.png")
    after = _picture(tmp_path / "b.png", (100, 101))
    assert shots.Comparison.changed_percent(before, after) == 100


def test_the_run_fails_when_more_changed_than_allowed(
    shots: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, patch in (("before", 0), ("after", 10)):
        folder = tmp_path / name / "3f"
        folder.mkdir(parents=True)
        picture = Image.new("RGB", (100, 100), "white")
        picture.paste((0, 0, 0), (0, 0, patch, 10))
        picture.save(folder / "app-1360.png")

    run = shots.ShotsUnchanged("main")
    monkeypatch.setattr(run, "_git", lambda *_args: "")
    monkeypatch.setattr(run, "_shoot", lambda tree, *_args: tmp_path / tree.name)

    assert run.run(["3f"], max_changed=0.0) == 1
    assert run.run(["3f"], max_changed=1.0) == 0
