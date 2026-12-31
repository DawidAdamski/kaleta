# SPDX-License-Identifier: AGPL-3.0-or-later
"""The SPA's page as the server hands it out (``kaleta.spa``)."""

from __future__ import annotations

from pathlib import Path

import pytest

from kaleta import spa
from kaleta.pwa import pwa_head

TEMPLATE = (Path(__file__).resolve().parents[2] / "web" / "index.html").read_text(encoding="utf-8")


def test_the_page_says_the_language_and_the_mode() -> None:
    page = spa.shell_html(TEMPLATE, language="pl", dark=True)
    assert '<html lang="pl">' in page
    assert '<body class="body--dark">' in page
    assert '<meta name="theme-color" content="#171613" />' in page


def test_a_light_english_page_is_the_template() -> None:
    assert spa.shell_html(TEMPLATE, language="en", dark=False) == TEMPLATE


def test_only_a_shipped_language_is_written_into_the_page() -> None:
    page = spa.shell_html(TEMPLATE, language='"><script>', dark=False)
    assert '<html lang="en">' in page


def test_the_page_is_installable_like_every_other() -> None:
    """Every tag of ``pwa_head`` is in web/index.html; the script is in main.ts."""
    tags = [line for line in pwa_head(dark=False).splitlines() if line.startswith(("<link", "<m"))]
    assert len(tags) == 8
    for tag in tags:
        assert tag.removesuffix(">") in TEMPLATE


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("/tags", True),
        ("/funds/12", True),
        ("/spa/assets/index-abc.js", True),
        ("/tags/12", False),
        ("/funds", False),
        ("/spa/assetsx", False),
    ],
)
def test_which_paths_belong_to_the_spa(
    path: str, expected: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(spa, "PORTED_PATHS", ("/tags", "/funds/{fund_id}"))
    assert spa.is_spa_path(path) is expected


@pytest.mark.parametrize(
    ("tab", "expected"),
    [
        ("general", "/settings/general"),
        ("", "/settings/general"),
        ("nonsense", "/settings/general"),
        ("security", None),
        ("household", None),
    ],
)
def test_where_an_old_settings_address_goes(
    tab: str, expected: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A ported tab, a bare and an unknown name go to the SPA; the rest stay."""
    monkeypatch.setattr(spa, "SETTINGS_PORTED_TABS", frozenset({"general"}))
    assert spa.settings_tab_path(tab) == expected


def test_every_ported_settings_tab_is_a_tab() -> None:
    assert spa.SETTINGS_PORTED_TABS.issubset(name for name, _icon in spa.SETTINGS_TABS)
