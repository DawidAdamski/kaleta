# SPDX-License-Identifier: AGPL-3.0-or-later
"""The screen inventory names every page the app still serves from NiceGUI."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from scripts.screen_inventory import (
    SOURCE,
    PageFinder,
    Row,
    not_served,
    ported_paths,
    problems,
    read_rows,
)

ANCHOR = {"file": "screens/ledger.md", "anchor": "page-tags"}


def test_inventory_matches_the_pages_in_the_code() -> None:
    assert problems(PageFinder(SOURCE).paths(), read_rows()) == []
    assert not_served(ported_paths(), read_rows()) == []


def test_a_page_without_a_row_is_reported() -> None:
    assert problems({"/new": "src/kaleta/views/new.py"}, []) == [
        "/new: page in src/kaleta/views/new.py has no row"
    ]


def test_a_ported_row_whose_old_page_is_still_there_is_reported() -> None:
    row = Row(path="/tags", verdict="port", state="ported", **ANCHOR)
    assert problems({"/tags": "src/kaleta/views/tags.py"}, [row]) == [
        "/tags: marked ported, but the code says otherwise"
    ]


def test_a_row_whose_page_is_gone_is_reported_until_its_state_changes() -> None:
    row = Row(path="/tags", verdict="port", state="nicegui", **ANCHOR)
    assert problems({}, [row]) == ["/tags: marked nicegui, but the code says otherwise"]


def test_the_ported_rows_are_the_paths_of_the_spa() -> None:
    row = Row(path="/tags", verdict="port", state="ported", **ANCHOR)
    assert not_served({"/tags"}, [row]) == []
    assert not_served(set(), [row]) == ["/tags: marked ported, but not in PORTED_PATHS"]
    assert not_served({"/tags"}, []) == ["/tags: served by the SPA, but not marked ported"]
