# SPDX-License-Identifier: AGPL-3.0-or-later
"""The parse result's status, row errors and detected mapping.

Plan ``spa-import-wave-a``, lane W1. Three rules the inventory
(``docs/architecture/screens/import.md``) listed under "Rules to move out of
the view" now live on ``ParseQueuedFileResult`` and in ``import_service``:

- "A parse result maps to a file status": ``ParseQueuedFileResult.status``.
- "A column is marked auto while its picker still holds the column the
  importer, a rule or another file filled in" (KAL-CSV-025):
  ``ParseQueuedFileResult.detected_mapping`` and ``auto_detected_fields``.
- "Parse errors tied to a listed row are secondary, others block":
  ``ParseQueuedFileResult.row_errors`` and ``file_errors``.
"""

from __future__ import annotations

from kaleta.schemas.imports import ParseStatus
from kaleta.services.import_service import (
    ColumnMapping,
    ImportService,
    RowError,
    auto_detected_fields,
)


def _svc() -> ImportService:
    """ImportService without a DB session — parsing needs none."""
    return ImportService.__new__(ImportService)


class TestParseResultMapsToAFileStatus:
    """Rule: a parse result maps to a file status (ok, needs_mapping, failed)."""

    def test_rows_read_is_ok(self) -> None:
        result = _svc().parse_queued_file(
            "date,amount,description\n2026-03-01,-1.00,A\n", "generic"
        )

        assert result.status is ParseStatus.OK
        assert result.status == "ok"

    def test_unknown_columns_need_mapping(self) -> None:
        result = _svc().parse_queued_file("when,sum,what\n2026-03-01,-1.00,A\n", "generic")

        assert result.status is ParseStatus.NEEDS_MAPPING
        assert result.status == "needs_mapping"

    def test_a_csv_with_no_rows_needs_mapping(self) -> None:
        result = _svc().parse_queued_file("date,amount,description\n", "generic")

        assert result.status is ParseStatus.NEEDS_MAPPING

    def test_a_qif_with_no_rows_failed(self) -> None:
        result = _svc().parse_queued_file("!Type:Bank\nNCARD-1\n^\n", "wise")

        assert result.status is ParseStatus.FAILED
        assert result.status == "failed"
        assert result.error_key == "import.qif_no_rows"

    def test_an_mbank_statement_is_ok(self) -> None:
        content = (
            "#Waluta;\nPLN;\n#Numer rachunku;\n11 2222 3333 4444 5555 6666 7777;\n\n"
            "#Data księgowania;#Opis operacji;#Kwota;\n"
            "2026-03-02;ZAKUP;-12,50;\n"
        )

        assert _svc().parse_queued_file(content, "mbank").status is ParseStatus.OK


class TestRowErrorsAreSecondary:
    """Rule: parse errors tied to a listed row are secondary, others block."""

    def test_a_bad_amount_and_a_bad_date_are_row_errors_with_keys(self) -> None:
        result = _svc().parse_queued_file(
            "date,amount,description\n2026-03-01,abc,A\n31.02.2026,-2.00,B\n2026-03-03,-3.00,C\n",
            "generic",
        )

        assert result.row_errors == [
            RowError(
                line=2,
                message_key="import.row_bad_amount",
                params={"value": "abc"},
                message="Row 2: Cannot parse amount: 'abc'",
            ),
            RowError(
                line=3,
                message_key="import.row_bad_date",
                params={"value": "31.02.2026"},
                message="Row 3: Cannot parse date: '31.02.2026'",
            ),
        ]
        assert result.file_errors == []
        # The English text and the line numbers are still there, as before.
        assert result.errors == [
            "Row 2: Cannot parse amount: 'abc'",
            "Row 3: Cannot parse date: '31.02.2026'",
        ]
        assert result.error_rows == [2, 3]

    def test_a_missing_column_blocks_and_ties_to_no_row(self) -> None:
        result = _svc().parse_queued_file(
            "date,amount,description\n2026-03-01,-1.00,A\n",
            "generic",
            mapping=ColumnMapping(date=0, amount=1),
        )

        assert result.row_errors == []
        assert result.file_errors == ["Description column is required."]

    def test_a_qif_record_error_blocks_and_ties_to_no_row(self) -> None:
        # A QIF record number is not a file line: today the message stays
        # prominent, and it does so now because it is not a row error.
        result = _svc().parse_queued_file(
            "!Type:Bank\nD2026-13-45\nT-1.00\nPCafe\nNCARD-1\n^\n", "wise"
        )

        assert result.row_errors == []
        assert result.file_errors == result.errors
        assert len(result.file_errors) == 1
        assert result.file_errors[0].startswith("QIF record 1: Cannot parse date:")

    def test_a_debit_column_error_has_the_amount_key(self) -> None:
        result = _svc().parse_csv("date,debit,credit,description\n2026-03-01,x,,A\n")

        assert result.row_errors == [
            RowError(
                line=2,
                message_key="import.row_bad_amount",
                params={"value": "x"},
                message="Row 2: Cannot parse amount: 'x'",
            )
        ]


class TestDetectedMappingBesideTheCurrentOne:
    """Rule: a column is marked auto while it holds what the importer filled in."""

    def test_no_mapping_sent_detected_and_current_are_the_same(self) -> None:
        result = _svc().parse_queued_file(
            "date,amount,description\n2026-03-01,-1.00,A\n", "generic"
        )

        assert result.detected_mapping == ColumnMapping(date=0, amount=1, description=2)
        assert result.column_mapping == ColumnMapping(date=0, amount=1, description=2)
        assert auto_detected_fields(result.detected_mapping, result.column_mapping) == frozenset(
            {"date", "amount", "description"}
        )

    def test_a_mapping_sent_leaves_the_detected_one_as_it_was(self) -> None:
        result = _svc().parse_queued_file(
            "date,amount,description,memo\n2026-03-01,-1.00,A,B\n",
            "generic",
            mapping=ColumnMapping(date=0, amount=1, description=3),
        )

        assert result.detected_mapping == ColumnMapping(date=0, amount=1, description=2)
        assert result.column_mapping == ColumnMapping(date=0, amount=1, description=3)
        assert auto_detected_fields(result.detected_mapping, result.column_mapping) == frozenset(
            {"date", "amount"}
        )

    def test_a_file_needing_mapping_still_reports_what_was_detected(self) -> None:
        result = _svc().parse_queued_file("data,sum,what\n2026-03-01,-1.00,A\n", "generic")

        assert result.status is ParseStatus.NEEDS_MAPPING
        assert result.detected_mapping == ColumnMapping(date=0)

    def test_a_bank_profile_has_no_detected_mapping(self) -> None:
        content = (
            "#Waluta;\nPLN;\n#Numer rachunku;\n11 2222 3333 4444 5555 6666 7777;\n\n"
            "#Data księgowania;#Opis operacji;#Kwota;\n"
            "2026-03-02;ZAKUP;-12,50;\n"
        )

        assert _svc().parse_queued_file(content, "mbank").detected_mapping is None


class TestAutoDetectedFields:
    """Covers: KAL-CSV-025 — changing a filled-in field by hand takes its mark away."""

    def test_a_field_holding_the_guess_is_auto(self) -> None:
        detected = ColumnMapping(date=0, amount=1, description=2)

        assert auto_detected_fields(detected, detected) == frozenset(
            {"date", "amount", "description"}
        )

    def test_a_field_changed_by_hand_is_not(self) -> None:
        detected = ColumnMapping(date=0, amount=1, description=2)
        current = ColumnMapping(date=0, amount=1, description=5)

        assert auto_detected_fields(detected, current) == frozenset({"date", "amount"})

    def test_a_field_the_importer_never_guessed_is_not_auto(self) -> None:
        # Detection leaves payee alone; the user picking column 3 for it is a
        # choice, not a guess to take credit for.
        detected = ColumnMapping(date=0)
        current = ColumnMapping(date=0, payee=3)

        assert auto_detected_fields(detected, current) == frozenset({"date"})

    def test_nothing_inspected_means_nothing_to_mark(self) -> None:
        assert auto_detected_fields(None, ColumnMapping(date=0)) == frozenset()
        assert auto_detected_fields(ColumnMapping(date=0), None) == frozenset()

    def test_an_unmapped_field_is_never_auto(self) -> None:
        assert auto_detected_fields(ColumnMapping(), ColumnMapping()) == frozenset()
