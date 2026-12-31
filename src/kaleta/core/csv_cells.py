# SPDX-License-Identifier: AGPL-3.0-or-later
"""A CSV writer whose cells a spreadsheet will not run as formulas.

A spreadsheet that opens a CSV file reads a cell that starts with ``=``,
``+``, ``-`` or ``@`` as a formula, and a leading tab or carriage return can
hide one of those. A description, a name or a tag is typed by a person, or
comes from a bank statement, so it can be ``=HYPERLINK(...)``. Following the
OWASP guidance on CSV injection, such a cell is written with a leading ``'``,
which a spreadsheet shows as text and does not run.

A figure is left as it is: a cell made only of a sign, digits, separators and
an optional per cent sign (``-12.50``, ``+9 240.00``, ``-22%``) holds no name
a formula could call, and a spreadsheet must still read it as a number.

Every CSV file Kaleta writes on the server goes through :class:`SafeCsvWriter`;
the SPA writes its files with the same rule in ``web/src/screens/reports/csv.ts``.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Iterable
from typing import TextIO

__all__ = ["SafeCsvWriter"]

#: What a spreadsheet reads as the start of a formula (OWASP, CSV injection).
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")

#: A sign, digits grouped by spaces (also no-break ones), dots or commas, and a
#: per cent sign at most: a number however it is written, never a formula.
_FIGURE = re.compile(r"[+-]?[0-9][0-9 .,\u00a0\u202f]*%?")


class SafeCsvWriter:
    """``csv.writer`` that writes a formula-looking cell as text."""

    def __init__(self, stream: TextIO) -> None:
        self._writer = csv.writer(stream)

    @staticmethod
    def cell(value: str) -> str:
        """``'=SUM(A1)`` for ``=SUM(A1)``; a figure and plain text stay as they are."""
        if value.startswith(_FORMULA_START) and _FIGURE.fullmatch(value) is None:
            return f"'{value}"
        return value

    def writerow(self, row: Iterable[str]) -> None:
        self._writer.writerow([self.cell(value) for value in row])
