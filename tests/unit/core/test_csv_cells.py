# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which cells the safe CSV writer writes as text (KAL-SEC-007)."""

from __future__ import annotations

import io

import pytest

from kaleta.core.csv_cells import SafeCsvWriter


@pytest.mark.parametrize(
    ("value", "written"),
    [
        ("=SUM(A1:A9)", "'=SUM(A1:A9)"),
        ("+cmd|' /C calc'!A0", "'+cmd|' /C calc'!A0"),
        ("-2+3", "'-2+3"),
        ("@SUM(1)", "'@SUM(1)"),
        ("\t=1+1", "\t'=1+1"),
        ("\r=1+1", "\r'=1+1"),
        ("\n=1+1", "\n'=1+1"),
        ("＝1+1", "'＝1+1"),
        ("＋1+1", "'＋1+1"),
        ("－1+1", "'－1+1"),
        ("＠SUM(1)", "'＠SUM(1)"),
        ("2026;=1+1", "2026;'=1+1"),
        ("x;=HYPERLINK(1)", "x;'=HYPERLINK(1)"),
        ("x; =1+1", "x;' =1+1"),
        ('x;"=1+1"', 'x;\'"=1+1"'),
        ("a\tb\n@c;-d", "a\tb\n'@c;'-d"),
        ("-1\n&HYPERLINK(A1)", "'-1\n&HYPERLINK(A1)"),
        ("-1\t&HYPERLINK(A1)", "'-1\t&HYPERLINK(A1)"),
        ("+1\r\n*SUM(A1:A9)", "'+1\r\n*SUM(A1:A9)"),
        ("-1;&HYPERLINK(A1)", "'-1;&HYPERLINK(A1)"),
        ("-1;=1+1", "'-1;'=1+1"),
        ("-", "'-"),
    ],
)
def test_a_formula_cell_is_written_as_text(value: str, written: str) -> None:
    assert SafeCsvWriter.cell(value) == written


@pytest.mark.parametrize(
    "value",
    [
        "-12.50",
        "+9 240.00",
        "-1,234.50",
        "-22%",
        "12.50",
        "LIDL WARSZAWA",
        "a=b",
        "",
        "x;-12.50",
        "\tLIDL",
        "a;b;c",
    ],
)
def test_a_figure_or_plain_text_stays_as_it_is(value: str) -> None:
    assert SafeCsvWriter.cell(value) == value


def test_a_row_is_quoted_as_the_csv_module_quotes_it() -> None:
    buf = io.StringIO()
    SafeCsvWriter(buf).writerow(['=HYPERLINK("x")', "-12.50", "1,5"])
    assert buf.getvalue() == '"\'=HYPERLINK(""x"")",-12.50,"1,5"\r\n'
