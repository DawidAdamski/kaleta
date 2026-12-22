# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which sources a fidelity report is stamped against once a screen moves to the SPA.

Plan ``spa-fidelity-sources``: an artboard whose route is in
``kaleta.spa.PORTED_PATHS`` is hashed, critiqued and prepared from its SPA
side; a ported route the harness has no SPA sources for stops with a
``FidelityError`` that names the artboard.
"""

from __future__ import annotations

import os
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from kaleta import spa


def _artboard(fidelity: ModuleType, **extra: object) -> Any:
    return fidelity.Artboard(
        "9z",
        "Test screen",
        "/fidelity-test-screen",
        ("src/kaleta/views/fidelity_test",),
        prepare="nicegui_hook",
        **extra,
    )


def _port(monkeypatch: pytest.MonkeyPatch, route: str) -> None:
    monkeypatch.setattr(spa, "PORTED_PATHS", (*spa.PORTED_PATHS, route))


def test_an_unported_route_keeps_its_view_sources(fidelity: ModuleType) -> None:
    artboard = _artboard(fidelity, spa_sources=("web/src/screens/test",), spa_prepare="spa_hook")

    assert artboard.is_ported() is False
    assert artboard.all_sources() == (*fidelity.SHELL_SOURCES, "src/kaleta/views/fidelity_test")
    assert artboard.active_prepare() == "nicegui_hook"


def test_a_ported_route_selects_its_spa_sources(
    fidelity: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    artboard = _artboard(fidelity, spa_sources=("web/src/screens/test",), spa_prepare="spa_hook")
    _port(monkeypatch, "/fidelity-test-screen")

    assert artboard.is_ported() is True
    assert artboard.all_sources() == (
        "web/src/shell",
        "web/src/style.css",
        "web/src/screens/test",
    )
    assert artboard.active_prepare() == "spa_hook"


def test_a_ported_route_without_spa_sources_names_the_artboard(
    fidelity: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    artboard = _artboard(fidelity)
    _port(monkeypatch, "/fidelity-test-screen")

    with pytest.raises(fidelity.FidelityError, match=r"^9z: .*SPA sources"):
        artboard.all_sources()
    with pytest.raises(fidelity.FidelityError, match=r"^9z: "):
        artboard.active_prepare()


def test_transactions_names_its_spa_side(fidelity: ModuleType) -> None:
    ledger = fidelity.BY_ID["2a"]

    assert ledger.spa_sources == ("web/src/screens/transactions", "web/src/components")
    assert ledger.spa_prepare == "ledger_spa"
    assert callable(getattr(fidelity.Shooter, "_prepare_ledger_spa", None))


def _spa_tree(root: Path) -> Path:
    (root / "web/src/shell").mkdir(parents=True)
    (root / "web/src/shell/AppShell.vue").write_text("<template>shell</template>\n")
    (root / "web/src/style.css").write_text("body{}\n")
    screen = root / "web/src/screens/test"
    screen.mkdir(parents=True)
    (screen / "TestScreen.vue").write_text("<template>one</template>\n")
    (screen / "store.ts").write_text("export const a = 1\n")
    (screen / "notes.md").write_text("not a source\n")
    return screen


def test_source_hash_follows_a_vue_file_under_an_spa_source(
    fidelity: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    screen = _spa_tree(tmp_path)
    monkeypatch.setattr(fidelity, "ROOT", tmp_path)
    _port(monkeypatch, "/fidelity-test-screen")
    report = fidelity.Report(
        _artboard(fidelity, spa_sources=("web/src/screens/test",), spa_prepare="spa_hook"),
        report_dir=tmp_path / "reports",
    )

    before = report.source_hash()
    files = {p.relative_to(tmp_path).as_posix() for p in report.source_files()}
    (screen / "notes.md").write_text("still not a source\n")
    unchanged = report.source_hash()
    (screen / "TestScreen.vue").write_text("<template>two</template>\n")
    after = report.source_hash()

    assert files == {
        "web/src/shell/AppShell.vue",
        "web/src/style.css",
        "web/src/screens/test/TestScreen.vue",
        "web/src/screens/test/store.ts",
    }
    assert unchanged == before
    assert after != before


def test_the_frontend_is_rebuilt_only_when_a_source_is_newer(
    fidelity: ModuleType, tmp_path: Path
) -> None:
    _spa_tree(tmp_path)
    index = tmp_path / "web_dist/index.html"
    build = fidelity.FrontendBuild(web_dir=tmp_path / "web", index=index)

    assert build.is_stale() is True  # no build at all

    index.parent.mkdir()
    index.write_text("<!DOCTYPE html>\n")
    os.utime(index, (2_000_000_000, 2_000_000_000))
    assert build.is_stale() is False

    newer = tmp_path / "web/src/screens/test/TestScreen.vue"
    os.utime(newer, (2_000_000_100, 2_000_000_100))
    assert build.is_stale() is True


def test_a_newer_vite_config_also_makes_the_build_stale(
    fidelity: ModuleType, tmp_path: Path
) -> None:
    _spa_tree(tmp_path)
    for path in (tmp_path / "web").rglob("*"):
        if path.is_file():
            os.utime(path, (1_900_000_000, 1_900_000_000))
    index = tmp_path / "web_dist/index.html"
    index.parent.mkdir()
    index.write_text("<!DOCTYPE html>\n")
    os.utime(index, (2_000_000_000, 2_000_000_000))
    build = fidelity.FrontendBuild(web_dir=tmp_path / "web", index=index)
    assert build.is_stale() is False

    config = tmp_path / "web/vite.config.ts"
    config.write_text("export default {}\n")
    os.utime(config, (2_000_000_100, 2_000_000_100))
    assert build.is_stale() is True
