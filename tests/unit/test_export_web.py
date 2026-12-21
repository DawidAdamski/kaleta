# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the SPA takes from the Python app is current (scripts/export_web.py)."""

from __future__ import annotations

import importlib.util
import json
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from kaleta.i18n.catalog import LOCALES_DIR

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "export_web.py"


@pytest.fixture(scope="module")
def export_web() -> ModuleType:
    spec = importlib.util.spec_from_file_location("export_web", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_committed_exports_are_current(export_web: ModuleType) -> None:
    """After a change to the theme, the navigation or the ported paths: run the script."""
    stale = [path.name for path in export_web.stale_files()]
    assert stale == [], "Run: uv run python scripts/export_web.py"


def test_a_changed_theme_makes_the_export_stale(
    export_web: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(export_web, "theme_css", lambda: "body{color:red}")
    assert [path.name for path in export_web.stale_files()] == ["theme.css"]


def _keys(catalog: dict[str, Any], prefix: str = "") -> Iterator[str]:
    for key, value in catalog.items():
        if isinstance(value, dict):
            yield from _keys(value, f"{prefix}{key}.")
        else:
            yield f"{prefix}{key}"


def test_every_language_has_every_key() -> None:
    """The SPA loads one language and has no English to fall back on."""
    english = set(_keys(json.loads((LOCALES_DIR / "en.json").read_text(encoding="utf-8"))))
    for path in LOCALES_DIR.glob("*.json"):
        assert set(_keys(json.loads(path.read_text(encoding="utf-8")))) == english, path.name
