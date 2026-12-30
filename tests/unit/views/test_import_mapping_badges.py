# SPDX-License-Identifier: AGPL-3.0-or-later
"""How the mapping step (artboard 2d) names columns and counts rows.

The "auto" mark's rule (KAL-CSV-025) and the prominence of parse messages
moved to the service with plan ``spa-import-wave-a``; their tests are in
``tests/unit/services/test_import_parse_result.py``.
"""

from __future__ import annotations

from kaleta.views.import_view.mapping_section import (
    SAMPLE_CELL_CHARS,
    _col_options,
    column_label,
    row_count_label,
    truncate_cell,
)


class TestTruncateCell:
    def test_a_short_value_is_left_alone(self) -> None:
        assert truncate_cell("  Biedronka  ") == "Biedronka"

    def test_a_long_value_is_cut_with_an_ellipsis(self) -> None:
        value = "A" * 60
        cut = truncate_cell(value)

        assert len(cut) == SAMPLE_CELL_CHARS
        assert cut.endswith("…")


class TestRowCountLabel:
    """What the caption actually prints, in the app's number format."""

    def test_english_singular_and_plural(self) -> None:
        assert row_count_label(1) == "1 row"
        assert row_count_label(2) == "2 rows"

    def test_the_thousands_separator_is_the_app_s(self) -> None:
        # A space, like every other grouped figure on a restyled screen.
        assert row_count_label(1245) == "1 245 rows"


class TestColumnLabel:
    """The sample table and the pickers name the same column the same way."""

    def test_a_named_column_is_numbered_and_named(self) -> None:
        assert column_label(0, " Data ") == "1: Data"

    def test_a_blank_header_still_gets_a_name(self) -> None:
        # The case the two used to disagree on: the sample said "3", the
        # picker said "3: Column 3".
        assert column_label(2, "   ") == "3: Column 3"

    def test_the_picker_and_the_sample_agree_on_a_blank_header(self) -> None:
        headers = ["date", "amount", "  "]
        options = _col_options(headers)

        assert [options[i] for i in range(len(headers))] == [
            column_label(i, h) for i, h in enumerate(headers)
        ]
