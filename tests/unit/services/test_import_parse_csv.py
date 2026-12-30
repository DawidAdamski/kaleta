# SPDX-License-Identifier: AGPL-3.0-or-later
"""Characterisation of ``ImportService.parse_csv`` and the queued-file parse.

Plan ``spa-import-wave-a``, lane W1: these tests pin what the parser answers
today, before it is split into small steps, so the split can prove it changed
nothing. Every expected value is a literal; every file is invented here.
"""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest

from kaleta.services.import_service import (
    ColumnMapping,
    ImportResult,
    ImportService,
    ParsedRow,
)


def _svc() -> ImportService:
    """ImportService without a DB session — parsing needs none."""
    return ImportService.__new__(ImportService)


def _rows(result: ImportResult) -> list[tuple[datetime.date, Decimal, str, str]]:
    return [(r.date, r.amount, r.description, r.notes) for r in result.rows]


# ── CSV with and without a header ────────────────────────────────────────────


class TestHeader:
    def test_csv_with_header_parses_every_record(self) -> None:
        result = _svc().parse_csv(
            "date,amount,description\n2026-03-01,-12.50,Bakery\n2026-03-02,2000.00,Salary\n"
        )

        assert _rows(result) == [
            (datetime.date(2026, 3, 1), Decimal("-12.50"), "Bakery", ""),
            (datetime.date(2026, 3, 2), Decimal("2000.00"), "Salary", ""),
        ]
        assert result.rows[0].raw == {
            "date": "2026-03-01",
            "amount": "-12.50",
            "description": "Bakery",
        }
        assert result.errors == []
        assert result.error_rows == []
        assert result.skipped == 0

    def test_csv_without_header_finds_no_date_column(self) -> None:
        result = _svc().parse_csv("2026-03-01,-12.50,Bakery\n2026-03-02,-3.00,Kiosk\n")

        assert result.rows == []
        assert result.errors == [
            "Cannot find a date column. Headers: ['2026-03-01', '-12.50', 'Bakery']"
        ]
        assert result.error_rows == []

    def test_csv_without_header_and_a_mapping_loses_its_first_record(self) -> None:
        # Today: the first line is always read as the header, so a file with
        # no header loses its first record even with every column mapped (chore).
        result = _svc().parse_csv(
            "2026-03-01,-12.50,Bakery\n2026-03-02,-3.00,Kiosk\n",
            mapping=ColumnMapping(date=0, amount=1, description=2),
        )

        assert _rows(result) == [(datetime.date(2026, 3, 2), Decimal("-3.00"), "Kiosk", "")]
        assert result.rows[0].raw == {
            "2026-03-01": "2026-03-02",
            "-12.50": "-3.00",
            "Bakery": "Kiosk",
        }
        assert result.errors == []

    def test_header_only_file_has_no_rows_and_no_errors(self) -> None:
        result = _svc().parse_csv("date,amount,description\n")

        assert result.rows == []
        assert result.errors == []
        assert result.skipped == 0


# ── Delimiters ───────────────────────────────────────────────────────────────


class TestDelimiter:
    @pytest.mark.parametrize(
        "content",
        [
            "date,amount,description\n2026-03-01,-12.50,Bakery\n",
            "date;amount;description\n2026-03-01;-12.50;Bakery\n",
            "date\tamount\tdescription\n2026-03-01\t-12.50\tBakery\n",
        ],
        ids=["comma", "semicolon", "tab"],
    )
    def test_each_delimiter_is_detected(self, content: str) -> None:
        result = _svc().parse_csv(content)

        assert _rows(result) == [(datetime.date(2026, 3, 1), Decimal("-12.50"), "Bakery", "")]
        assert result.errors == []

    def test_explicit_delimiter_wins_over_detection(self) -> None:
        # More commas than semicolons, so detection alone would pick the comma.
        result = _svc().parse_csv(
            "date;amount;description\n2026-03-01;-1,50;Bread, rolls, buns\n",
            delimiter=";",
        )

        assert _rows(result) == [
            (datetime.date(2026, 3, 1), Decimal("-1.50"), "Bread, rolls, buns", "")
        ]

    def test_unknown_delimiter_leaves_one_column(self) -> None:
        result = _svc().parse_csv("date|amount|description\n2026-03-01|-1.00|A\n")

        assert result.rows == []
        assert result.errors == ["Cannot find a date column. Headers: ['date|amount|description']"]


# ── Bad values ───────────────────────────────────────────────────────────────


class TestBadValues:
    def test_bad_date_and_bad_amount_are_row_errors(self) -> None:
        result = _svc().parse_csv(
            "date,amount,description\n"
            "31.02.2026,-1.00,A\n"
            "2026-03-01,abc,B\n"
            "2026-03-02,,C\n"
            "2026-03-03,-4.00,D\n"
        )

        assert _rows(result) == [(datetime.date(2026, 3, 3), Decimal("-4.00"), "D", "")]
        assert result.errors == [
            "Row 2: Cannot parse date: '31.02.2026'",
            "Row 3: Cannot parse amount: 'abc'",
        ]
        assert result.error_rows == [2, 3]
        assert result.skipped == 1

    def test_bad_date_is_an_error_even_when_the_amount_is_empty(self) -> None:
        result = _svc().parse_csv("date,amount,description\nnope,,A\n")

        assert result.errors == ["Row 2: Cannot parse date: 'nope'"]
        assert result.error_rows == [2]
        assert result.skipped == 0

    def test_bad_debit_is_a_row_error(self) -> None:
        result = _svc().parse_csv("date,debit,credit,description\n2026-03-01,x,,A\n")

        assert result.rows == []
        assert result.errors == ["Row 2: Cannot parse amount: 'x'"]
        assert result.error_rows == [2]

    def test_line_number_follows_a_quoted_newline(self) -> None:
        result = _svc().parse_csv(
            'date,amount,description\n2026-03-01,-1.00,"two\nlines"\n2026-03-02,bad,B\n'
        )

        assert result.errors == ["Row 4: Cannot parse amount: 'bad'"]
        assert result.error_rows == [4]

    def test_date_format_override_rejects_other_formats(self) -> None:
        result = _svc().parse_csv(
            "date,amount,description\n2026-03-01,-1.00,A\n",
            mapping=ColumnMapping(date=0, amount=1, description=2, date_format="%d.%m.%Y"),
        )

        assert result.errors == ["Row 2: Cannot parse date: '2026-03-01'"]

    def test_short_record_reads_its_missing_fields_as_empty(self) -> None:
        # DictReader gives None for the fields a short record lacks; they read
        # as empty cells, so the record keeps its date and amount.
        result = _svc().parse_csv("date,amount,description\n2026-03-01,-4.20\n")

        assert result.errors == []
        assert _rows(result) == [(datetime.date(2026, 3, 1), Decimal("-4.20"), "", "")]

    def test_short_record_without_an_amount_is_skipped(self) -> None:
        result = _svc().parse_csv("date,amount,description\n2026-03-01\n")

        assert result.errors == []
        assert result.rows == []
        assert result.skipped == 1


# ── Amount modes ─────────────────────────────────────────────────────────────


class TestAmounts:
    def test_debit_and_credit_columns(self) -> None:
        result = _svc().parse_csv(
            "Date,Debit,Credit,Description\n2026-03-01,200.00,,Rent\n2026-03-02,,1 500,50,Pay\n"
        )

        # The second record's credit holds a comma, so it splits into a
        # fourth field: the description column gets "50" and "Pay" is extra.
        assert _rows(result) == [
            (datetime.date(2026, 3, 1), Decimal("-200.00"), "Rent", ""),
            (datetime.date(2026, 3, 2), Decimal("1500"), "50", ""),
        ]

    def test_positive_expenses_flip_the_sign(self) -> None:
        result = _svc().parse_csv(
            "date,amount,description\n2026-03-01,12.50,Bakery\n",
            mapping=ColumnMapping(
                date=0, amount=1, description=2, amounts_negative_for_expenses=False
            ),
        )

        assert _rows(result) == [(datetime.date(2026, 3, 1), Decimal("-12.50"), "Bakery", "")]

    def test_explicit_separators(self) -> None:
        result = _svc().parse_csv(
            "date;amount;description\n2026-03-01;-1.234,56;A\n",
            mapping=ColumnMapping(
                date=0,
                amount=1,
                description=2,
                decimal_separator=",",
                thousands_separator=".",
            ),
        )

        assert _rows(result) == [(datetime.date(2026, 3, 1), Decimal("-1234.56"), "A", "")]


# ── Optional columns ─────────────────────────────────────────────────────────


class TestOptionalColumns:
    def test_payee_fills_an_empty_description_and_counterparty_is_copied(self) -> None:
        result = _svc().parse_csv("date,amount,payee,iban\n2026-03-01,-1.00,Shop,PL00 1111\n")

        [row] = result.rows
        assert row.description == "Shop"
        assert row.raw == {
            "date": "2026-03-01",
            "amount": "-1.00",
            "payee": "Shop",
            "iban": "PL00 1111",
            "counterparty_account": "PL00 1111",
        }

    def test_notes_come_only_from_a_mapped_column(self) -> None:
        result = _svc().parse_csv(
            "date,amount,description,memo\n2026-03-01,-1.00,A, long note \n",
            mapping=ColumnMapping(date=0, amount=1, description=2, notes=3),
        )

        assert _rows(result) == [(datetime.date(2026, 3, 1), Decimal("-1.00"), "A", "long note")]

    def test_no_description_column_on_the_alias_path_is_allowed(self) -> None:
        result = _svc().parse_csv("date,amount\n2026-03-01,-1.00\n")

        assert _rows(result) == [(datetime.date(2026, 3, 1), Decimal("-1.00"), "", "")]
        assert result.errors == []


# ── Missing columns and empty file ───────────────────────────────────────────


class TestMissingColumns:
    def test_empty_file_has_no_headers(self) -> None:
        result = _svc().parse_csv("")

        assert result.rows == []
        assert result.errors == ["CSV has no headers."]

    def test_no_date_column(self) -> None:
        result = _svc().parse_csv("amount,description\n-1.00,A\n")

        assert result.errors == ["Cannot find a date column. Headers: ['amount', 'description']"]

    def test_no_amount_column(self) -> None:
        result = _svc().parse_csv("date,description\n2026-03-01,A\n")

        assert result.errors == [
            "Cannot find an amount/debit/credit column. Headers: ['date', 'description']"
        ]

    def test_incomplete_mapping_lists_every_gap(self) -> None:
        result = _svc().parse_csv(
            "date,amount,description\n2026-03-01,-1.00,A\n",
            mapping=ColumnMapping(),
        )

        assert result.rows == []
        assert result.errors == [
            "Date column is required.",
            "Description column is required.",
            "Amount column (or debit/credit columns) is required.",
        ]

    def test_mapping_past_the_last_column_asks_for_the_mapping(self) -> None:
        # A rule saved for a wider file names a column this file does not have.
        result = _svc().parse_csv(
            "date,amount,description\n2026-03-01,-1.00,A\n",
            mapping=ColumnMapping(date=0, amount=5, description=2),
        )

        assert result.rows == []
        assert result.errors == [
            "Column 6 is not in this file. Headers: ['date', 'amount', 'description']"
        ]


# ── Bank CSV exports through the queued parse ────────────────────────────────

_MBANK = (
    "#Klient;\n"
    "ANNA TESTOWA;\n"
    "#Rodzaj rachunku;\n"
    "EKONTO;\n"
    "#Waluta;\n"
    "PLN;\n"
    "#Numer rachunku;\n"
    "11 2222 3333 4444 5555 6666 7777;\n"
    "\n"
    "#Data księgowania;#Data operacji;#Opis operacji;#Tytuł;#Nadawca/Odbiorca;"
    "#Numer konta;#Kwota;#Saldo po operacji;\n"
    "2026-03-02;2026-03-01;ZAKUP PRZY UŻYCIU KARTY;"
    '"PIEKARNIA POD LIPA/TORUN  DATA TRANSAKCJI: 2026-03-01";"  ";\'\';'
    "-12,50;987,50;\n"
    "2026-03-03;2026-03-03;PRZELEW PRZYCHODZĄCY;"
    '"Zwrot";"JAN PRZYKLADOWY";\'99 8888 7777 6666 5555 4444 3333\';'
    "40,00;1 027,50;\n"
    '2026-03-04;2026-03-04;PRZELEW;"Bad";"X";\'\';zle;0,00;\n'
)

_WISE = (
    '"TransferWise ID",Date,Amount,Currency,Description,"Payee Name",Merchant\n'
    "CARD-1,01-03-2026,-9.99,EUR,Card transaction,,Corner Cafe\n"
    "TRANSFER-2,02-03-2026,150.00,EUR,Received money,Jan Przykladowy,\n"
    "TRANSFER-3,03-03-2026,-5.00,EUR,Fee,,\n"
)


class TestBankExports:
    def test_mbank_csv(self) -> None:
        result = _svc().parse_queued_file(_MBANK, "mbank")

        assert result.ok is True
        assert result.needs_mapping is False
        assert result.profile == "mbank"
        assert [(r.date, r.amount, r.description) for r in result.rows] == [
            (datetime.date(2026, 3, 2), Decimal("-12.50"), "PIEKARNIA POD LIPA/TORUN"),
            (datetime.date(2026, 3, 3), Decimal("40.00"), "JAN PRZYKLADOWY — Zwrot"),
        ]
        # Line numbers count from the data section's header, not the file.
        assert result.errors == ["Row 4: Cannot parse amount: 'zle'"]
        assert result.error_rows == [4]
        assert result.metadata is not None
        assert result.metadata.currency == "PLN"
        assert result.metadata.account_number_digits == "11222233334444555566667777"
        assert result.inspection is None
        assert result.column_mapping is None

    def test_generic_profile_promotes_mbank(self) -> None:
        result = _svc().parse_queued_file(_MBANK, "generic")

        assert result.profile == "mbank"
        assert result.ok is True

    def test_wise_csv(self) -> None:
        result = _svc().parse_queued_file(_WISE, "wise")

        assert result.ok is True
        assert result.profile == "wise"
        assert [(r.date, r.amount, r.description) for r in result.rows] == [
            (datetime.date(2026, 3, 1), Decimal("-9.99"), "Corner Cafe"),
            (datetime.date(2026, 3, 2), Decimal("150.00"), "Jan Przykladowy"),
            (datetime.date(2026, 3, 3), Decimal("-5.00"), "Fee"),
        ]
        assert result.errors == []
        assert result.metadata is not None
        assert result.metadata.currency == "EUR"
        assert result.metadata.date_from == datetime.date(2026, 3, 1)
        assert result.metadata.date_to == datetime.date(2026, 3, 3)

    def test_mbank_profile_on_a_plain_csv_falls_back_to_generic(self) -> None:
        result = _svc().parse_queued_file("date,amount,description\n2026-03-01,-1.00,A\n", "mbank")

        assert result.profile == "generic"
        assert result.ok is True
        assert result.column_mapping == ColumnMapping(date=0, amount=1, description=2)


# ── The queued parse's three outcomes ────────────────────────────────────────


class TestQueuedOutcome:
    def test_generic_ok(self) -> None:
        result = _svc().parse_queued_file(
            "date,amount,description\n2026-03-01,-1.00,A\n", "generic"
        )

        assert (result.ok, result.needs_mapping, result.error_key) == (True, False, None)
        assert result.rows == [
            ParsedRow(
                date=datetime.date(2026, 3, 1),
                amount=Decimal("-1.00"),
                description="A",
                raw={"date": "2026-03-01", "amount": "-1.00", "description": "A"},
            )
        ]

    def test_unknown_headers_need_mapping(self) -> None:
        result = _svc().parse_queued_file("when,sum,what\n2026-03-01,-1.00,A\n", "generic")

        assert (result.ok, result.needs_mapping, result.error_key) == (False, True, None)
        assert result.errors == [
            "Date column is required.",
            "Description column is required.",
            "Amount column (or debit/credit columns) is required.",
        ]
        assert result.column_mapping == ColumnMapping()
        assert result.inspection is not None
        assert result.inspection.headers == ["when", "sum", "what"]

    def test_every_row_bad_needs_mapping_with_the_row_errors(self) -> None:
        result = _svc().parse_queued_file(
            "date,amount,description\n2026-03-01,x,A\n2026-03-02,y,B\n", "generic"
        )

        assert (result.ok, result.needs_mapping, result.error_key) == (False, True, None)
        assert result.errors == [
            "Row 2: Cannot parse amount: 'x'",
            "Row 3: Cannot parse amount: 'y'",
        ]
        assert result.error_rows == [2, 3]

    def test_header_only_needs_mapping_with_no_rows_key(self) -> None:
        result = _svc().parse_queued_file("date,amount,description\n", "generic")

        assert (result.ok, result.needs_mapping) == (False, True)
        assert result.error_key == "import.no_rows"
        assert result.error_params == {"skipped": 0}

    def test_empty_file_needs_mapping(self) -> None:
        result = _svc().parse_queued_file("", "generic")

        assert (result.ok, result.needs_mapping) == (False, True)
        assert result.inspection is not None
        assert result.inspection.headers == []

    def test_wise_qif_with_no_rows_fails(self) -> None:
        result = _svc().parse_queued_file("!Type:Bank\nNCARD-1\n^\n", "wise")

        assert (result.ok, result.needs_mapping) == (False, False)
        assert result.error_key == "import.qif_no_rows"
