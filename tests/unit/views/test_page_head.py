# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests for the head every page shares (kaleta.views.page_head)."""

from __future__ import annotations

import pytest

from kaleta.views.page_head import page_head_html


@pytest.mark.parametrize(
    ("stored", "sent"),
    [("pl", "pl"), ("en", "en"), ("xx", "en"), ('"; alert(1); "', "en")],
)
def test_the_language_is_a_shipped_one(stored: str, sent: str) -> None:
    head = page_head_html(stored, dark=False)
    assert head[0] == f'<script>document.documentElement.lang = "{sent}";</script>'


def test_a_light_page_has_no_dark_start() -> None:
    head = page_head_html("en", dark=False)
    assert len(head) == 3
    assert '<meta name="theme-color" content="#F3EFE7">' in head[1]
    assert head[2].startswith("<style>")
    assert not any("nicegui-color-scheme" in part for part in head)


def test_a_dark_page_is_dark_before_the_javascript_runs() -> None:
    head = page_head_html("en", dark=True)
    assert len(head) == 5
    assert '<meta name="theme-color" content="#171613">' in head[1]
    assert 'getElementById("nicegui-color-scheme").setAttribute("content", "dark")' in head[3]
    assert "body:not(.body--light):not(.body--dark){background-color:#171613}" in head[4]
