# SPDX-License-Identifier: AGPL-3.0-or-later
"""A CSV writer whose cells a spreadsheet will not run as formulas.

A spreadsheet that opens a CSV file reads a cell that starts with ``=``,
``+``, ``-`` or ``@`` (or their full-width forms ``＝ ＋ － ＠``) as a
formula. A description, a name or a tag is typed by a person, or comes from
a bank statement, so it can be ``=HYPERLINK(...)``. Following the OWASP
guidance on CSV injection, such a text is written with a leading ``'``,
which a spreadsheet shows as text and does not run.

The check is made at the start of the cell *and after every* ``;``, tab,
carriage return and line feed inside it. A spreadsheet set to a Polish
locale splits a comma-separated file on ``;``, so ``2026;=1+1`` (two tags
joined) arrives as two cells, the second a formula. Quoting does not help
there: a ``;``-splitting reader honours a quote only at the start of a
field, so ``a,"x;=1"`` gives a field ``=1"`` mid-line, and a quoted
``"=1+1"`` is still run. So each such segment is neutralised on its own:
``2026;'=1+1``. The whole cell is checked as well, since a reader that
splits on commas sees it as one: ``-1\\n&HYPERLINK(A1)`` starts with a
figure segment but is written ``'-1\\n&HYPERLINK(A1)``. Leading spaces
and quotes of a segment are looked past, as some readers trim them
before deciding.

A figure is left as it is: a segment made only of a sign, digits,
separators and an optional per cent sign (``-12.50``, ``+9 240.00``,
``-22%``) holds no name a formula could call, and a spreadsheet must still
read it as a number.

Every CSV file Kaleta writes on the server goes through :class:`SafeCsvWriter`;
the SPA writes its files with the same rule in ``web/src/screens/reports/csv.ts``.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Iterable
from typing import TextIO

__all__ = ["SafeCsvWriter"]

#: What a reader may split a cell on: ``;`` (a Polish-locale spreadsheet),
#: tab, carriage return and line feed. Captured, so ``re.split`` keeps them.
_SEPARATOR = re.compile(r"([;\t\r\n])")

#: A segment's leading spaces and quotes, which some readers trim.
_LEAD = ' "'

#: What a spreadsheet reads as the start of a formula (OWASP, CSV injection).
_FORMULA_START = ("=", "+", "-", "@", "＝", "＋", "－", "＠")

#: A sign, digits grouped by spaces (also no-break ones), dots or commas, and a
#: per cent sign at most: a number however it is written, never a formula.
_FIGURE = re.compile(r"[+-]?[0-9][0-9 .,\u00a0\u202f]*%?")


class SafeCsvWriter:
    """``csv.writer`` that writes a formula-looking cell as text."""

    def __init__(self, stream: TextIO) -> None:
        self._writer = csv.writer(stream)

    @staticmethod
    def _runs(text: str) -> bool:
        """Whether a reader would run ``text``: a formula start, past spaces and quotes."""
        rest = text.lstrip(_LEAD)
        return rest.startswith(_FORMULA_START) and _FIGURE.fullmatch(rest) is None

    @classmethod
    def cell(cls, value: str) -> str:
        """``'=SUM(A1)`` for ``=SUM(A1)``, ``2026;'=1+1`` for ``2026;=1+1``.

        A figure and plain text stay as they are.
        """
        parts = _SEPARATOR.split(value)
        # The separators sit at the odd places of the split. Each segment is a cell
        # to a reader that splits on its separator; the whole value is one to a
        # reader that splits on commas, so ``-1\n&A1`` needs its ``'`` though
        # ``-1`` alone is a figure.
        return "".join(
            f"'{part}"
            if i % 2 == 0 and (cls._runs(part) or (i == 0 and cls._runs(value)))
            else part
            for i, part in enumerate(parts)
        )

    def writerow(self, row: Iterable[str]) -> None:
        self._writer.writerow([self.cell(value) for value in row])
