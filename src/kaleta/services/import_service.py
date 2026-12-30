# SPDX-License-Identifier: AGPL-3.0-or-later
"""CSV import and internal transfer detection service."""

from __future__ import annotations

import contextlib
import csv
import datetime
import importlib.util
import io
import re
import warnings
import zipfile
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from kaleta.db.types import ACCOUNT_SUFFIX_DIGITS, account_number_matches, digits_only
from kaleta.exceptions import ImportError_
from kaleta.models.import_run import ImportRun
from kaleta.models.payee import Payee
from kaleta.models.transaction import Transaction, TransactionType, TransferDirection
from kaleta.schemas.imports import ImportFileStage as ImportFileStage  # re-exported for callers
from kaleta.schemas.imports import ImportRowKind, ParseStatus
from kaleta.schemas.transaction import TransactionCreate
from kaleta.services.import_profiles import (
    GENERIC_PROFILE,
    MBANK_PROFILE,
    WISE_PROFILE,
    detect_bank_profile,
    is_mbank_content,
    is_wise_content,
    is_wise_mt940_content,
    is_wise_qif_content,
    parse_wise_filename,
)
from kaleta.services.rule_service import RuleService
from kaleta.services.transaction_service import (
    DEFAULT_TRANSFER_AMOUNT_TOLERANCE,
    DEFAULT_TRANSFER_PAIRING_DAYS,
    TransactionService,
    TransferPairSuggestion,
)

# ── File decoding ────────────────────────────────────────────────────────────


#: Display names for the encodings :func:`decode_upload` tries, in order.
_ENCODING_NAMES: dict[str, str] = {
    "utf-8-sig": "UTF-8",
    "utf-8": "UTF-8",
    "cp1250": "CP1250",
    "iso-8859-2": "ISO-8859-2",
}


def decode_upload(raw: bytes) -> tuple[str, str]:
    """Decode uploaded CSV bytes, and say which encoding worked.

    The mapping step names the encoding in its caption, and a file that only
    decoded as CP1250 must not be captioned "UTF-8".
    """
    for enc, name in _ENCODING_NAMES.items():
        try:
            return raw.decode(enc), name
        except UnicodeDecodeError:
            continue
    # Unreachable in practice: ISO-8859-2 maps every byte, so the loop always
    # returns. Kept so the function has no way to raise, and labelled UTF-8
    # because a file that got here has no encoding worth naming.
    return raw.decode("utf-8", errors="replace"), "UTF-8"


def auto_decode(raw: bytes) -> str:
    """Decode uploaded CSV bytes, trying common Polish/EU encodings first."""
    return decode_upload(raw)[0]


def row_error_prefix(line_no: int) -> str:
    """How a parse error's English text names the line it happened on."""
    return f"Row {line_no}:"


#: The key of a row error whose cause names no key of its own.
ROW_UNREADABLE_KEY = "import.row_unreadable"


@dataclass(frozen=True)
class RowError:
    """One CSV record that could not be read, and why.

    ``line`` is the file line the record ends on, ``message_key`` and
    ``params`` say why in a form a client can translate, and ``message`` is
    the English text that also stands in ``errors``. A client tells a row's
    error from one that blocks the whole file by the list it comes in, not by
    reading ``Row N:`` out of the text.
    """

    line: int
    message_key: str
    params: dict[str, object] = field(default_factory=dict)
    message: str = ""


def build_known_account_digits(external_numbers: Iterable[str | None]) -> set[str]:
    """The own accounts' stored numbers, as digits, that can identify an account.

    Full numbers and older 10-digit tails alike; anything shorter than
    ``ACCOUNT_SUFFIX_DIGITS`` could not tell two accounts apart and is dropped.
    """
    known = (digits_only(num) for num in external_numbers if num)
    return {digits for digits in known if len(digits) >= ACCOUNT_SUFFIX_DIGITS}


def is_counterparty_transfer(
    row: ParsedRow, known_digits: set[str], *, target_digits: str | None = None
) -> bool:
    """Return True when a row's counterparty is one of the user's own accounts.

    The counterparty is compared with each stored number by
    ``account_number_matches``. A row whose counterparty is the account being
    imported into (*target_digits*) is not a transfer between own accounts.
    """
    counterparty = counterparty_account_raw(row.raw)
    if target_digits and account_number_matches(target_digits, counterparty):
        return False
    return any(account_number_matches(stored, counterparty) for stored in known_digits)


def classify_row_preview_type(
    row: ParsedRow,
    known_digits: set[str],
    *,
    profile: str,
    target_digits: str | None = None,
) -> str:
    """Classify a parsed row for import preview (transfer / income / expense).

    Only the mBank commit path stores transfers, so only an mBank file's
    preview shows them; every other profile is shown as it will be stored.
    """
    if profile == MBANK_PROFILE and is_counterparty_transfer(
        row, known_digits, target_digits=target_digits
    ):
        return "transfer"
    return "income" if row.amount >= 0 else "expense"


@dataclass
class RowTypeCounts:
    expense: int = 0
    income: int = 0
    transfer: int = 0


def count_row_types(
    rows: list[ParsedRow],
    known_digits: set[str],
    *,
    profile: str,
    target_digits: str | None = None,
) -> RowTypeCounts:
    """Count preview row types for stats chips."""
    counts = RowTypeCounts()
    for row in rows:
        row_type = classify_row_preview_type(
            row, known_digits, profile=profile, target_digits=target_digits
        )
        if row_type == "transfer":
            counts.transfer += 1
        elif row_type == "income":
            counts.income += 1
        else:
            counts.expense += 1
    return counts


@dataclass(frozen=True, slots=True)
class ParsedRowPreview:
    """One parsed row as the preview shows it: signed, before any account."""

    row_index: int
    date: datetime.date
    amount: Decimal
    description: str
    kind: ImportRowKind


def preview_parsed_rows(
    rows: list[ParsedRow],
    known_digits: set[str],
    *,
    profile: str,
    target_digits: str | None = None,
    limit: int = 20,
) -> list[ParsedRowPreview]:
    """The first ``limit`` rows of a parse, each with its preview kind."""
    return [
        ParsedRowPreview(
            row_index=index,
            date=row.date,
            amount=row.amount,
            description=row.description,
            kind=ImportRowKind(
                classify_row_preview_type(
                    row, known_digits, profile=profile, target_digits=target_digits
                )
            ),
        )
        for index, row in enumerate(rows[:limit])
    ]


def build_preview_table_rows(
    rows: list[ParsedRow],
    known_digits: set[str],
    *,
    profile: str,
    target_digits: str | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Build ``ui.table`` row dicts for the import preview."""
    preview: list[dict[str, Any]] = []
    for i, row in enumerate(rows[:limit]):
        row_type = classify_row_preview_type(
            row, known_digits, profile=profile, target_digits=target_digits
        )
        amount_text = f"{'+' if row.amount >= 0 else ''}{row.amount:,.2f}"
        preview.append(
            {
                "idx": i,
                "date": str(row.date),
                "amount": amount_text,
                "description": row.description[:70],
                "type": row_type,
            }
        )
    return preview


# ── Column mapping ────────────────────────────────────────────────────────────


def _optional_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    return int(value)


@dataclass
class ColumnMapping:
    """Explicit CSV column indices and format options for the generic parser.

    Indices are 0-based header positions. ``None`` means unmapped.
    Empty format strings mean auto-detect. JSON-serialisable for the
    mapping-memory follow-up plan.
    """

    date: int | None = None
    amount: int | None = None
    description: int | None = None
    # Optional long-form note column; never auto-detected, so imports leave
    # ``Transaction.notes`` NULL unless the user points a column at it.
    notes: int | None = None
    payee: int | None = None
    counterparty_account: int | None = None
    debit: int | None = None
    credit: int | None = None
    date_format: str = ""
    decimal_separator: str = ""
    thousands_separator: str = ""
    amounts_negative_for_expenses: bool = True

    def is_complete(self) -> bool:
        """Required fields for a Ready import: date, description, amount mode."""
        has_amount = self.amount is not None or (self.debit is not None or self.credit is not None)
        return self.date is not None and self.description is not None and has_amount

    def validation_errors(self) -> list[str]:
        """Human-readable gaps that block import."""
        errors: list[str] = []
        if self.date is None:
            errors.append("Date column is required.")
        if self.description is None:
            errors.append("Description column is required.")
        if self.amount is None and self.debit is None and self.credit is None:
            errors.append("Amount column (or debit/credit columns) is required.")
        return errors

    def to_dict(self) -> dict[str, Any]:
        """JSON-friendly keyed dict for ImportRule persistence."""
        return {
            "date": self.date,
            "amount": self.amount,
            "description": self.description,
            "notes": self.notes,
            "payee": self.payee,
            "counterparty_account": self.counterparty_account,
            "debit": self.debit,
            "credit": self.credit,
            "date_format": self.date_format,
            "decimal_separator": self.decimal_separator,
            "thousands_separator": self.thousands_separator,
            "amounts_negative_for_expenses": self.amounts_negative_for_expenses,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ColumnMapping:
        """Rebuild from a keyed dict (ImportRule.column_mapping)."""
        if not data:
            return cls()
        return cls(
            date=_optional_int(data.get("date")),
            amount=_optional_int(data.get("amount")),
            description=_optional_int(data.get("description")),
            notes=_optional_int(data.get("notes")),
            payee=_optional_int(data.get("payee")),
            counterparty_account=_optional_int(data.get("counterparty_account")),
            debit=_optional_int(data.get("debit")),
            credit=_optional_int(data.get("credit")),
            date_format=str(data.get("date_format") or ""),
            decimal_separator=str(data.get("decimal_separator") or ""),
            thousands_separator=str(data.get("thousands_separator") or ""),
            amounts_negative_for_expenses=bool(data.get("amounts_negative_for_expenses", True)),
        )


@dataclass
class CsvInspection:
    """Raw CSV structure for the mapping step UI."""

    delimiter: str
    headers: list[str]
    sample_rows: list[list[str]] = field(default_factory=list)
    detected_mapping: ColumnMapping = field(default_factory=ColumnMapping)
    #: Data rows in the whole file, not just the sampled ones — the mapping
    #: step's caption says how big the file is, and a sample size is not that.
    total_rows: int = 0


@dataclass
class ParseQueuedFileResult:
    profile: str
    rows: list[ParsedRow] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    #: Line numbers behind ``errors``, for the mapping step's warning strip.
    error_rows: list[int] = field(default_factory=list)
    #: The errors tied to one record, structured; see :class:`RowError`.
    row_errors: list[RowError] = field(default_factory=list)
    metadata: MBankFileMetadata | None = None
    ok: bool = False
    needs_mapping: bool = False
    error_key: str | None = None
    error_params: dict[str, Any] = field(default_factory=dict)
    inspection: CsvInspection | None = None
    #: The mapping the parse used: the caller's, or the detected one.
    column_mapping: ColumnMapping | None = None
    #: What header detection found, whatever mapping the caller sent. A
    #: picker is marked auto while it holds this column (``None`` for a bank
    #: profile, which has no mapping step).
    detected_mapping: ColumnMapping | None = None

    @property
    def status(self) -> ParseStatus:
        """``ok`` when rows were read, ``needs_mapping`` when mapping can help, else ``failed``."""
        if self.ok:
            return ParseStatus.OK
        if self.needs_mapping:
            return ParseStatus.NEEDS_MAPPING
        return ParseStatus.FAILED

    @property
    def file_errors(self) -> list[str]:
        """The errors not tied to one record: the ones that block the file.

        The rest are in ``row_errors``, and are secondary: the file imports
        without those rows.
        """
        tied = {error.message for error in self.row_errors}
        return [message for message in self.errors if message not in tied]


@dataclass
class QueueSettingsSnapshot:
    file_id: str
    profile: str
    metadata: MBankFileMetadata | None = None
    target_account_id: int | None = None
    expense_cat_id: int | None = None
    income_cat_id: int | None = None
    skip_duplicates: bool = True
    column_mapping: ColumnMapping | None = None


#: The ``ColumnMapping`` fields that name a column, and so can be marked auto.
MAPPED_COLUMN_FIELDS: tuple[str, ...] = (
    "date",
    "amount",
    "description",
    "notes",
    "payee",
    "counterparty_account",
    "debit",
    "credit",
)


def auto_detected_fields(
    detected: ColumnMapping | None, current: ColumnMapping | None
) -> frozenset[str]:
    """Which columns are still the ones the importer filled in by itself.

    ``detected`` is what the importer chose without the user: header
    detection (``ParseQueuedFileResult.detected_mapping``), a saved import
    rule, or another file in the queue. A field is auto exactly while
    ``current`` still names that column; set it by hand and it stops being so.
    """
    if detected is None or current is None:
        return frozenset()
    return frozenset(
        name
        for name in MAPPED_COLUMN_FIELDS
        if getattr(detected, name) is not None and getattr(detected, name) == getattr(current, name)
    )


def default_remember_mapping(auto_matched: bool) -> bool:
    """Whether "Remember this mapping" starts ticked for a newly queued file.

    Off when the account was matched by the statement's own number: that
    match already finds the account next time, and a saved filename rule
    could only ever be less precise.
    """
    return not auto_matched


def inherit_queue_settings(
    current: QueueSettingsSnapshot,
    queue: list[QueueSettingsSnapshot],
) -> bool:
    """Copy settings from a prior queued file when profiles or accounts match."""
    if (
        current.profile == MBANK_PROFILE
        and current.metadata
        and current.metadata.account_number_digits
    ):
        for prior in reversed(queue):
            if prior.file_id == current.file_id:
                continue
            if (
                prior.profile == MBANK_PROFILE
                and prior.metadata
                and prior.metadata.account_number_digits == current.metadata.account_number_digits
                and prior.target_account_id is not None
            ):
                current.target_account_id = prior.target_account_id
                current.expense_cat_id = prior.expense_cat_id
                current.income_cat_id = prior.income_cat_id
                current.skip_duplicates = prior.skip_duplicates
                return True

    if current.profile == WISE_PROFILE and current.metadata and current.metadata.currency:
        for prior in reversed(queue):
            if prior.file_id == current.file_id:
                continue
            if (
                prior.profile == WISE_PROFILE
                and prior.metadata
                and prior.metadata.currency == current.metadata.currency
                and prior.target_account_id is not None
            ):
                current.target_account_id = prior.target_account_id
                current.expense_cat_id = prior.expense_cat_id
                current.income_cat_id = prior.income_cat_id
                current.skip_duplicates = prior.skip_duplicates
                return True

    for prior in reversed(queue):
        if prior.file_id == current.file_id:
            continue
        if prior.profile == current.profile and (
            prior.expense_cat_id or prior.income_cat_id or prior.column_mapping is not None
        ):
            if current.expense_cat_id is None:
                current.expense_cat_id = prior.expense_cat_id
            if current.income_cat_id is None:
                current.income_cat_id = prior.income_cat_id
            current.skip_duplicates = prior.skip_duplicates
            if current.column_mapping is None and prior.column_mapping is not None:
                current.column_mapping = prior.column_mapping
            return True
    return False


@dataclass
class ImportReadinessCheck:
    target_account_id: int | None
    expense_cat_id: int | None
    income_cat_id: int | None
    profile: str
    metadata: MBankFileMetadata | None
    account_currency: str | None


def validate_import_readiness(
    check: ImportReadinessCheck,
) -> tuple[str | None, dict[str, Any]]:
    """Return ``(i18n_key, params)`` when import must be blocked, else ``(None, {})``."""
    if check.target_account_id is None:
        return "import.select_account_hint", {}
    if check.expense_cat_id is None:
        return "import.select_expense_cat_hint", {}
    if check.income_cat_id is None:
        return "import.select_income_cat_hint", {}
    if (
        check.profile in (MBANK_PROFILE, WISE_PROFILE)
        and check.metadata
        and check.metadata.currency
    ):
        file_currency = check.metadata.currency.upper()
        account_currency = (check.account_currency or "").upper()
        if account_currency and file_currency != account_currency:
            return (
                "import.currency_mismatch_block",
                {"file": check.metadata.currency, "account": check.account_currency},
            )
    return None, {}


def currency_mismatch_warning(
    *,
    file_currency: str,
    account_currency: str,
) -> bool:
    """Return True when mBank file currency differs from the target account.

    Mirrors ``validate_import_readiness``: an unknown (falsy) file or account
    currency is not a mismatch, so no warning is shown.
    """
    return (
        bool(file_currency)
        and bool(account_currency)
        and file_currency.upper() != account_currency.upper()
    )


# ── One file of the import queue ─────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class FileReadiness:
    """Where a queued file waits, and why its settings still refuse an import.

    ``reason_key`` is the readiness check's i18n key whatever the stage, as the
    settings step shows it; ``None`` when the settings are complete.
    """

    stage: ImportFileStage
    reason_key: str | None = None
    reason_params: dict[str, Any] = field(default_factory=dict)


#: Statuses of a queued file the bulk account may no longer change.
_BULK_LOCKED_STATUSES = frozenset({"done", "failed", "importing"})


# ── mBank preprocessor ───────────────────────────────────────────────────────


@dataclass
class MBankFileMetadata:
    client_name: str
    account_type: str
    currency: str
    account_number: str  # raw, e.g. "55 1140 2004 0000 3302 7888 6836"
    account_number_digits: str  # digits only, e.g. "55114020040000330278886836"
    date_from: datetime.date | None
    date_to: datetime.date | None


class MBankPreprocessor:
    """Parses and normalises mBank CSV export files.

    mBank files start with ~20–30 lines of metadata before the actual data table.
    This class extracts that metadata and strips the header so the generic
    ``ImportService.parse_csv`` can handle the rest.
    """

    @staticmethod
    def _value_after_key(lines: list[str], key: str) -> str:
        """Return the first non-empty value that follows a line starting with *key*."""
        for i, line in enumerate(lines):
            if line.strip().startswith(key):
                for j in range(i + 1, min(i + 5, len(lines))):
                    val = lines[j].strip().rstrip(";").strip()
                    if val:
                        return val
        return ""

    @staticmethod
    def extract_metadata(content: str) -> MBankFileMetadata:
        lines = content.splitlines()

        def get(key: str) -> str:
            return MBankPreprocessor._value_after_key(lines, key)

        account_number_raw = get("#Numer rachunku")
        digits = re.sub(r"\D", "", account_number_raw)

        date_from: datetime.date | None = None
        date_to: datetime.date | None = None
        period_raw = get("#Za okres:")
        if period_raw:
            parts = [p.strip() for p in period_raw.split(";") if p.strip()]
            try:
                if len(parts) >= 2:
                    date_from = datetime.date.fromisoformat(parts[0])
                    date_to = datetime.date.fromisoformat(parts[1])
                elif len(parts) == 1:
                    date_from = datetime.date.fromisoformat(parts[0])
            except ValueError:
                pass

        return MBankFileMetadata(
            client_name=get("#Klient"),
            account_type=get("#Rodzaj rachunku"),
            currency=get("#Waluta"),
            account_number=account_number_raw,
            account_number_digits=digits,
            date_from=date_from,
            date_to=date_to,
        )

    @staticmethod
    def extract_data_section(content: str) -> str | None:
        """Return the data CSV (header + rows) stripped of the mBank metadata block."""
        lines = content.splitlines()
        for i, line in enumerate(lines):
            if "#Data" in line and "#Kwota" in line:
                clean_header = ";".join(col.lstrip("#").strip() for col in line.split(";"))
                data_lines = [clean_header]
                for body_line in lines[i + 1 :]:
                    stripped = body_line.strip()
                    if not stripped or stripped.startswith("Niniejszy dokument"):
                        break
                    data_lines.append(stripped)
                return "\n".join(data_lines)
        return None

    @staticmethod
    def is_mbank_file(content: str) -> bool:
        """Quick heuristic — check if the file looks like an mBank export."""
        return is_mbank_content(content)


class WisePreprocessor:
    """Parses Wise (TransferWise) CSV statement exports.

    Wise files are plain CSV with a fixed header row starting with
    ``TransferWise ID``. Metadata (currency, period) is derived from rows.
    """

    _HEADER_MARKER = "TransferWise ID"

    @staticmethod
    def is_wise_file(content: str) -> bool:
        return WisePreprocessor._HEADER_MARKER in content[:512] or is_wise_content(content)

    @staticmethod
    def extract_metadata(content: str) -> MBankFileMetadata:
        reader = csv.DictReader(io.StringIO(content))
        currency = ""
        holder = ""
        dates: list[datetime.date] = []
        for row in reader:
            if not currency:
                currency = (row.get("Currency") or "").strip()
            if not holder:
                holder = (row.get("Card Holder Full Name") or "").strip()
            date_raw = (row.get("Date") or "").strip()
            if date_raw:
                try:
                    dates.append(_parse_date(date_raw))
                except ImportError_:
                    continue
        date_from = min(dates) if dates else None
        date_to = max(dates) if dates else None
        return MBankFileMetadata(
            client_name=holder,
            account_type="Wise",
            currency=currency,
            account_number="",
            account_number_digits="",
            date_from=date_from,
            date_to=date_to,
        )


def _build_wise_description(raw: dict[str, str]) -> str:
    """Prefer merchant/payee over Wise's verbose Polish card descriptions."""
    merchant = (raw.get("Merchant") or "").strip()
    if merchant:
        return merchant
    payee = (raw.get("Payee Name") or "").strip()
    if payee:
        return payee
    return (raw.get("Description") or "").strip()


def _apply_wise_descriptions(rows: list[ParsedRow]) -> list[ParsedRow]:
    updated: list[ParsedRow] = []
    for row in rows:
        description = _build_wise_description(row.raw)
        if description and description != row.description:
            updated.append(
                ParsedRow(
                    date=row.date,
                    amount=row.amount,
                    description=description,
                    raw=row.raw,
                    notes=row.notes,
                )
            )
        else:
            updated.append(row)
    return updated


# ── Wise QIF preprocessor ────────────────────────────────────────────────────

_QIF_RECORD_END = "^"


@dataclass
class QifRecord:
    """One ``^``-terminated QIF record, fields keyed by their leading letter."""

    date: str = ""
    amount: str = ""
    payee: str = ""
    reference: str = ""
    memo: str = ""

    def is_empty(self) -> bool:
        return not (self.date or self.amount or self.payee or self.reference or self.memo)

    def as_raw(self) -> dict[str, str]:
        """Row dict mirroring the CSV path's ``ParsedRow.raw`` shape."""
        raw = {
            "date": self.date,
            "amount": self.amount,
            "payee": self.payee,
            "reference": self.reference,
            "memo": self.memo,
        }
        return {key: value for key, value in raw.items() if value}


def iter_qif_records(content: str) -> Iterable[QifRecord]:
    """Split QIF *content* into records, ignoring ``!Type:`` header lines."""
    record = QifRecord()
    for line in content.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("!"):
            continue
        if stripped == _QIF_RECORD_END:
            if not record.is_empty():
                yield record
            record = QifRecord()
            continue
        field_letter, value = stripped[0], stripped[1:].strip()
        if field_letter == "D":
            record.date = value
        elif field_letter == "T":
            record.amount = value
        elif field_letter == "P":
            record.payee = value
        elif field_letter == "N":
            record.reference = value
        elif field_letter == "M":
            record.memo = value
        # Other QIF letters (C cleared, L category, A address) are not used.
    if not record.is_empty():
        yield record


class WiseQifPreprocessor:
    """Parses Wise QIF statement exports.

    Wise offers QIF alongside CSV for the same statement, but the QIF carries
    far less: ``D`` date (US ``MM/DD/YYYY``), ``T`` amount, ``P`` payee,
    ``N`` Wise transaction id and ``M`` memo, separated by ``^``. QIF is not
    CSV, so this path bypasses ``parse_csv`` entirely instead of routing
    through a mapping.

    Two fields the CSV has are simply absent, as the real export confirms
    (``tests/e2e/fixtures/import/wise/jpy-travel-sample.qif``):

    * **No currency.** Nothing in the file body names it — Wise puts it in the
      download name, which :meth:`extract_metadata` reads instead.
    * **No per-transaction memo.** ``M`` holds the card holder and last four
      (``Jan Kowalski 1234``), identical on every card row, or a copy of the
      payee on top-ups. It describes the card, not the transaction, so it is
      never persisted as notes.
    """

    _DATE_FORMAT = "%m/%d/%Y"

    @staticmethod
    def is_wise_qif(content: str) -> bool:
        """Quick heuristic — check if the file looks like a Wise QIF export."""
        return is_wise_qif_content(content)

    @staticmethod
    def parse(content: str) -> ImportResult:
        """Parse QIF records into ``ParsedRow`` objects (positive = income)."""
        result = ImportResult()
        for index, record in enumerate(iter_qif_records(content), start=1):
            if not record.date or not record.amount:
                result.skipped += 1
                continue
            try:
                date = _parse_date(record.date, WiseQifPreprocessor._DATE_FORMAT)
                amount = _parse_amount(
                    record.amount,
                    decimal_separator=".",
                    thousands_separator=",",
                )
            except ImportError_ as exc:
                result.errors.append(f"QIF record {index}: {exc}")
                continue
            # Payee only: ``M`` is the card identity, so falling back to it
            # would put the holder's name in the ledger. An empty description
            # is the lesser evil, and the real export always fills ``P``.
            result.rows.append(
                ParsedRow(
                    date=date,
                    amount=amount,
                    description=record.payee,
                    raw=record.as_raw(),
                )
            )
        return result

    @staticmethod
    def extract_metadata(content: str, *, filename: str = "") -> MBankFileMetadata:
        """Derive the Wise metadata banner fields from the QIF records.

        The period comes from the records. **The currency cannot** — the
        format names none — so it is read from *filename*, where Wise puts it
        (``statement_<id>_JPY_<from>_<to>.qif``). That is what lets
        ``validate_import_readiness`` fire its currency-mismatch block on a
        QIF import, as it already does on the CSV path.

        The period stays record-derived even when the name carries one: the
        name holds the *requested* range, so an April–June statement whose
        first transaction is 17 April must banner 17 April, not 1 April.

        A renamed or otherwise unrecognised *filename* leaves the currency
        empty, which is inert for readiness — unknown must not block.
        """
        dates: list[datetime.date] = []
        for record in iter_qif_records(content):
            if record.date:
                with contextlib.suppress(ImportError_):
                    dates.append(_parse_date(record.date, WiseQifPreprocessor._DATE_FORMAT))
        from_name = parse_wise_filename(filename)
        return MBankFileMetadata(
            client_name="",
            account_type="Wise",
            currency=from_name.currency if from_name else "",
            account_number="",
            account_number_digits="",
            date_from=min(dates) if dates else None,
            date_to=max(dates) if dates else None,
        )


# ── Wise MT940 preprocessor ──────────────────────────────────────────────────

#: A SWIFT field line: ``:<tag>:<value>``. Anything else is a continuation of
#: the field above it (``:61:``'s supplementary details, ``:86:``'s narrative).
_MT940_FIELD = re.compile(r"^:(?P<tag>\d{2}[A-Z]?):(?P<value>.*)$")

#: ``:61:`` statement line — value date, optional entry date (``MMDD``), the
#: debit/credit mark with its optional funds code, the amount (SWIFT writes
#: the decimal separator as a comma), the four-character transaction type id
#: and the customer reference. Reversal marks (``RC`` / ``RD``) are
#: deliberately *not* matched: no fixture proves how Wise writes them, and a
#: line read with the wrong sign is worse than one reported as unparseable.
_MT940_STATEMENT_LINE = re.compile(
    r"^(?P<value_date>\d{6})(?:\d{4})?"
    r"(?P<mark>[DC])(?P<funds_code>[A-Z])?"
    r"(?P<amount>\d[\d,]*)"
    r"(?P<type_code>[A-Z][A-Z0-9]{3})"
    r"(?P<reference>.*)$"
)

#: ``:60F:`` / ``:62F:`` balance — mark, date, currency, amount. The currency
#: an MT940 states here is the one thing the QIF export never had.
_MT940_BALANCE = re.compile(
    r"^(?P<mark>[DC])(?P<date>\d{6})(?P<currency>[A-Z]{3})(?P<amount>\d[\d,]*)$"
)

#: Balance tags in the order they are consulted for the file's currency:
#: opening first, then closing, then their intermediate (paged) forms.
_MT940_BALANCE_TAGS: tuple[str, ...] = ("60F", "62F", "60M", "62M")

_MT940_DATE_FORMAT = "%y%m%d"

#: SWIFT's "the customer gave no reference" placeholder. It names nothing, so
#: it must never be offered as a description.
_MT940_NO_REFERENCE = "NONREF"


@dataclass
class Mt940Entry:
    """One ``:61:`` statement line with the two fields that hang off it.

    *details* is the second line of ``:61:`` (SWIFT's supplementary details),
    where Wise writes the transaction id that its CSV and QIF exports carry as
    ``TransferWise ID`` / ``N``. *narrative* is the ``:86:`` field.
    """

    statement_line: str = ""
    details: str = ""
    narrative: str = ""


def iter_mt940_fields(content: str) -> Iterable[tuple[str, list[str]]]:
    """Split MT940 *content* into ``(tag, lines)`` pairs.

    ``lines[0]`` is the text after the tag; the rest are its continuation
    lines, in order. Lines before the first tag (a SWIFT envelope block, a
    trailing ``-``) belong to no field and are dropped.
    """
    tag: str | None = None
    lines: list[str] = []
    for raw_line in content.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        match = _MT940_FIELD.match(stripped)
        if match is None:
            if tag is not None:
                lines.append(stripped)
            continue
        if tag is not None:
            yield tag, lines
        tag = match["tag"]
        lines = [match["value"].strip()]
    if tag is not None:
        yield tag, lines


def iter_mt940_entries(content: str) -> Iterable[Mt940Entry]:
    """Yield one :class:`Mt940Entry` per ``:61:`` field, in file order.

    An entry closes on the next field that is neither its own ``:61:`` nor the
    ``:86:`` that describes it, so the closing balance flushes the last one
    and a statement-level ``:86:`` cannot attach itself to it.
    """
    entry: Mt940Entry | None = None
    for tag, lines in iter_mt940_fields(content):
        if tag == "61":
            if entry is not None:
                yield entry
            entry = Mt940Entry(
                statement_line=lines[0],
                details=" ".join(lines[1:]).strip(),
            )
        elif tag == "86":
            if entry is not None:
                entry.narrative = " ".join(lines).strip()
        else:
            if entry is not None:
                yield entry
            entry = None
    if entry is not None:
        yield entry


@dataclass(frozen=True, slots=True)
class Mt940StatementLine:
    """The parsed fields of a ``:61:`` line. ``amount`` carries its sign."""

    value_date: datetime.date
    amount: Decimal
    type_code: str
    reference: str


def parse_mt940_statement_line(line: str) -> Mt940StatementLine:
    """Parse one ``:61:`` line, raising :class:`ImportError_` when it is not one."""
    match = _MT940_STATEMENT_LINE.match(line.strip())
    if match is None:
        raise ImportError_(f"Cannot parse MT940 statement line: {line.strip()!r}")
    amount = _parse_amount(match["amount"], decimal_separator=",")
    return Mt940StatementLine(
        value_date=_parse_date(match["value_date"], _MT940_DATE_FORMAT),
        amount=-amount if match["mark"] == "D" else amount,
        type_code=match["type_code"],
        reference=match["reference"].split("//")[0].strip(),
    )


@dataclass(frozen=True, slots=True)
class Mt940Balance:
    """A ``:60F:`` / ``:62F:`` balance — only its currency is used today."""

    currency: str
    amount: Decimal


def parse_mt940_balance(value: str) -> Mt940Balance | None:
    """Parse a balance field, returning ``None`` when it is not one."""
    match = _MT940_BALANCE.match(value.strip())
    if match is None:
        return None
    try:
        amount = _parse_amount(match["amount"], decimal_separator=",")
    except ImportError_:
        return None
    return Mt940Balance(
        currency=match["currency"].upper(),
        amount=-amount if match["mark"] == "D" else amount,
    )


class WiseMt940Preprocessor:
    """Parses Wise MT940 statement exports.

    MT940 is the SWIFT statement format Wise offers beside CSV and QIF, and
    the one accounting tools already batch-import. It is neither CSV nor QIF,
    so this path bypasses ``parse_csv`` and the column mapping entirely.

    What it carries, against the other two Wise exports
    (``tests/e2e/fixtures/import/wise/jpy-travel-sample.mt940``):

    * **The currency, in the file itself** (``:60F:``/``:62F:``). The QIF had
      it only in the download name; an MT940 needs no name read at all, so the
      currency-mismatch guard works on a renamed upload too.
    * **No merchant names.** Where the CSV has ``Japanpost Bank(245950)
      GIFU``, MT940 offers only the Wise transaction id on ``:61:``'s second
      line (``CARD-3802617048``). That id is the description — accounting-
      minimal, as the plan's open question settled.
    * **An exchange rate on top-ups**, as ``:86:/EXCH/43,5034/``. It is kept
      in the row's ``raw`` beside the other fields, never as a description:
      a rate does not say what was bought.
    """

    @staticmethod
    def is_wise_mt940(content: str) -> bool:
        """Quick heuristic — check if the file looks like a Wise MT940 export."""
        return is_wise_mt940_content(content)

    @staticmethod
    def _description(entry: Mt940Entry, statement_line: Mt940StatementLine) -> str:
        """The best name this format has for a movement.

        Wise fills ``:61:``'s second line on every entry of the real export.
        The customer reference is the documented fallback, and ``NONREF`` —
        SWIFT for "none given" — names nothing, so it is not one.
        """
        if entry.details:
            return entry.details
        if statement_line.reference and statement_line.reference != _MT940_NO_REFERENCE:
            return statement_line.reference
        return ""

    @staticmethod
    def parse(content: str) -> ImportResult:
        """Parse ``:61:`` entries into ``ParsedRow`` objects (positive = income)."""
        result = ImportResult()
        for index, entry in enumerate(iter_mt940_entries(content), start=1):
            try:
                statement_line = parse_mt940_statement_line(entry.statement_line)
            except ImportError_ as exc:
                # ``error_rows`` stays empty on purpose: it holds *file line
                # numbers* for the mapping step's warning strip, and that step
                # only ever renders for the generic profile. An entry index is
                # not a line number, and naming one here would put a number
                # nothing reads next to a message that already says which
                # entry failed.
                result.errors.append(f"MT940 entry {index}: {exc}")
                continue
            raw = {
                "date": entry.statement_line[:6],
                "amount": str(statement_line.amount),
                "reference": entry.details,
                "type_code": statement_line.type_code,
                "narrative": entry.narrative,
            }
            result.rows.append(
                ParsedRow(
                    date=statement_line.value_date,
                    amount=statement_line.amount,
                    description=WiseMt940Preprocessor._description(entry, statement_line),
                    raw={key: value for key, value in raw.items() if value},
                )
            )
        return result

    @staticmethod
    def extract_metadata(content: str) -> MBankFileMetadata:
        """Derive the Wise metadata banner fields from the MT940 fields.

        Unlike the QIF path this reads no filename: ``:60F:``/``:62F:`` state
        the currency, and ``:25:`` the account. The period still comes from
        the entries rather than any header, so a statement requested for a
        quarter banners the days its movements actually span.
        """
        currency = ""
        account_number = ""
        for tag, lines in iter_mt940_fields(content):
            if tag == "25" and not account_number:
                # Some dialects suffix the account with ``/<currency>``; the
                # account is the part before it.
                account_number = lines[0].split("/")[0].strip()
            elif tag in _MT940_BALANCE_TAGS and not currency:
                balance = parse_mt940_balance(lines[0])
                if balance is not None:
                    currency = balance.currency
        dates: list[datetime.date] = []
        for entry in iter_mt940_entries(content):
            with contextlib.suppress(ImportError_):
                dates.append(parse_mt940_statement_line(entry.statement_line).value_date)
        return MBankFileMetadata(
            client_name="",
            account_type="Wise",
            currency=currency,
            account_number=account_number,
            account_number_digits=digits_only(account_number),
            date_from=min(dates) if dates else None,
            date_to=max(dates) if dates else None,
        )


# ── Wise XLSX preprocessor ───────────────────────────────────────────────────

#: Every XLSX is a ZIP; the magic bytes settle "is this even a workbook"
#: before anything is unpacked.
_XLSX_MAGIC = b"PK\x03\x04"

#: The Wise sheet's own column names. Its first header is a bare ``ID`` — not
#: the CSV's ``TransferWise ID`` — so the dialect is recognised by the columns
#: only Wise writes, the same way the QIF and MT940 arms key off their own
#: distinctive fields.
_WISE_XLSX_MARKERS: tuple[str, ...] = (
    "Transaction Details Type",
    "Running Balance",
    "Exchange To Amount",
)

#: Header → the ``raw`` key the Wise description helper already reads, so an
#: XLSX row and a CSV row name their merchant the same way.
_WISE_XLSX_COLUMNS: tuple[str, ...] = (
    "ID",
    "Date",
    "Amount",
    "Currency",
    "Description",
    "Merchant",
    "Payee Name",
    "Card Holder Full Name",
)


def is_wise_xlsx_bytes(raw: bytes) -> bool:
    """Heuristic: *raw* is a Wise XLSX statement export.

    Takes bytes, not text: a workbook is a ZIP, and decoding one as a string
    yields nothing a content heuristic could read. That is also why this is
    not a :class:`BankProfileSpec` ``detect`` callable — those are typed for
    the text path — and is called explicitly instead.
    """
    if not raw.startswith(_XLSX_MAGIC):
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            names = archive.namelist()
            if "xl/workbook.xml" not in names:
                return False
            # A header can live in the shared string table or inline in the
            # sheet — writers differ, and openpyxl emits no string table at
            # all for a small workbook — so both are searched.
            parts = [
                name
                for name in names
                if name == "xl/sharedStrings.xml" or name.startswith("xl/worksheets/")
            ]
            text = "".join(archive.read(name).decode("utf-8", errors="replace") for name in parts)
    except (zipfile.BadZipFile, KeyError, OSError):
        return False
    return all(marker in text for marker in _WISE_XLSX_MARKERS)


def _xlsx_cell_text(value: Any) -> str:
    """Render a cell as the string the CSV path would have held."""
    if value is None:
        return ""
    if isinstance(value, datetime.datetime):
        return value.date().isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat()
    # ``str`` on purpose for the numeric cells openpyxl hands back as floats:
    # since 3.1 ``repr`` is the shortest string that round-trips, so
    # ``Decimal(str(44.2099))`` is exactly ``44.2099``. Passing the float to
    # ``Decimal`` directly is what would corrupt it — that yields
    # ``44.20989999999999753…``, the binary value. Do not "simplify" this.
    return str(value).strip()


class WiseXlsxPreprocessor:
    """Parses Wise XLSX statement exports.

    The fourth shape Wise offers for one statement, and the only binary one,
    so this path takes the upload's bytes rather than its decoded text.

    Against the CSV of the same statement
    (``tests/e2e/fixtures/import/wise/jpy-travel-sample.xlsx``):

    * **The columns are not in the CSV's order** and the first one is named
      ``ID``, not ``TransferWise ID``. Columns are therefore matched by
      header name, never by position.
    * **Descriptions are English** (``Card transaction of 50,220 JPY issued
      by …``) where the CSV's are Polish. Neither reaches the ledger: the
      merchant column wins, exactly as on the CSV path.
    * **Dates are Excel serials**, which openpyxl resolves to ``datetime``
      against the workbook's own epoch — the one job worth a dependency.

    ``openpyxl`` ships in the ``import-xlsx`` extra, so a base install has no
    XLSX support. The parse path says so plainly instead of raising
    ``ImportError``.
    """

    _SHEET_HEADER_ROW = 1

    @staticmethod
    def is_wise_xlsx(raw: bytes) -> bool:
        """Quick heuristic — check if the bytes look like a Wise XLSX export."""
        return is_wise_xlsx_bytes(raw)

    @staticmethod
    def is_available() -> bool:
        """Whether the ``import-xlsx`` extra is installed."""
        return importlib.util.find_spec("openpyxl") is not None

    @staticmethod
    def read_records(raw: bytes) -> list[dict[str, str]]:
        """Read the sheet into CSV-shaped dicts keyed by header name.

        Public because opening the workbook means decompressing a ZIP and
        parsing its XML: a caller that needs both the rows and the metadata
        reads once and hands the records to both, rather than paying for the
        load twice (see :meth:`ImportService._parse_wise_xlsx`).
        """
        import openpyxl

        with warnings.catch_warnings():
            # Wise writes no default style; openpyxl warns and supplies one.
            warnings.simplefilter("ignore", UserWarning)
            # Not ``read_only``: Wise declares ``<dimension ref="A1"/>``, and a
            # read-only sheet trusts that declaration and yields one cell. The
            # normal loader scans the rows that are actually there.
            workbook = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
        try:
            sheet = workbook.worksheets[0]
            rows = sheet.iter_rows(values_only=True)
            try:
                header_row = next(rows)
            except StopIteration:
                return []
            headers = [_xlsx_cell_text(cell) for cell in header_row]
            out: list[dict[str, str]] = []
            for row in rows:
                record = {
                    header: _xlsx_cell_text(value)
                    for header, value in zip(headers, row, strict=False)
                    if header
                }
                if any(record.values()):
                    out.append(record)
            return out
        finally:
            workbook.close()

    @staticmethod
    def parse(raw: bytes) -> ImportResult:
        """Parse a workbook's rows into ``ParsedRow`` objects."""
        return WiseXlsxPreprocessor.parse_records(WiseXlsxPreprocessor.read_records(raw))

    @staticmethod
    def parse_records(records: list[dict[str, str]]) -> ImportResult:
        """Turn already-read sheet records into ``ParsedRow`` objects.

        Positive amounts are income, as everywhere else in the importer.
        """
        result = ImportResult()
        for index, record in enumerate(records, start=1):
            date_raw = record.get("Date", "")
            amount_raw = record.get("Amount", "")
            if not date_raw or not amount_raw:
                result.skipped += 1
                continue
            try:
                date = _parse_date(date_raw)
                amount = _parse_amount(amount_raw, decimal_separator=".")
            except ImportError_ as exc:
                result.errors.append(f"XLSX row {index}: {exc}")
                continue
            raw_row = {key: record.get(key, "") for key in _WISE_XLSX_COLUMNS}
            result.rows.append(
                ParsedRow(
                    date=date,
                    amount=amount,
                    description=_build_wise_description(raw_row),
                    raw={key: value for key, value in raw_row.items() if value},
                )
            )
        return result

    @staticmethod
    def extract_metadata(raw: bytes) -> MBankFileMetadata:
        """Derive the Wise metadata banner fields from a workbook."""
        return WiseXlsxPreprocessor.metadata_from_records(WiseXlsxPreprocessor.read_records(raw))

    @staticmethod
    def metadata_from_records(records: list[dict[str, str]]) -> MBankFileMetadata:
        """Derive the metadata banner fields from already-read sheet records.

        Like the CSV path and unlike the QIF's, no filename is read: the
        ``Currency`` column states the currency, and the rows state the
        period they actually cover.
        """
        currency = ""
        holder = ""
        dates: list[datetime.date] = []
        for record in records:
            if not currency:
                currency = record.get("Currency", "")
            if not holder:
                holder = record.get("Card Holder Full Name", "")
            date_raw = record.get("Date", "")
            if date_raw:
                with contextlib.suppress(ImportError_):
                    dates.append(_parse_date(date_raw))
        return MBankFileMetadata(
            client_name=holder,
            account_type="Wise",
            currency=currency,
            account_number="",
            account_number_digits="",
            date_from=min(dates) if dates else None,
            date_to=max(dates) if dates else None,
        )


def _build_mbank_description(raw: dict[str, str]) -> str:
    """Build a human-readable description from mBank CSV row fields.

    Priority:
    1. ``Nadawca/Odbiorca — Tytuł``  (transfer with a known counterparty)
    2. ``Nadawca/Odbiorca``          (counterparty only, no title)
    3. ``Tytuł``                     (card purchase — payee name is in the title)
    4. ``Opis operacji``             (fallback — generic operation type only)
    """

    def _clean(val: str) -> str:
        text = re.sub(r"\s{2,}", " ", val).strip()
        # mBank appends " DATA TRANSAKCJI: YYYY-MM-DD" to card-purchase titles;
        # the date is already stored separately so we strip it here.
        return re.sub(r"\s+DATA TRANSAKCJI:\s*\d{4}-\d{2}-\d{2}$", "", text).strip()

    opis = _clean(raw.get("Opis operacji", ""))
    tytul = _clean(raw.get("Tytuł", ""))
    payee = _clean(raw.get("Nadawca/Odbiorca", ""))

    if payee and tytul:
        return f"{payee} — {tytul}"
    if payee:
        return payee
    if tytul:
        return tytul
    return opis


def _apply_mbank_descriptions(rows: list[ParsedRow]) -> list[ParsedRow]:
    """Give every mBank row its final description at parse time.

    The raw ``Opis operacji`` (``ZAKUP PRZY UŻYCIU KARTY``) says nothing about
    the merchant; the preview, the duplicate check and the commit all read
    ``row.description``, so it carries ``_build_mbank_description`` from the
    start, as the Wise branch does with ``_apply_wise_descriptions``.
    """
    return [replace(row, description=_build_mbank_description(row.raw)) for row in rows]


# ── Date format auto-detection ───────────────────────────────────────────────

_DATE_FORMATS = [
    "%Y-%m-%d",  # ISO: 2024-03-15
    "%d.%m.%Y",  # PL / EU: 15.03.2024
    "%d/%m/%Y",  # 15/03/2024
    "%m/%d/%Y",  # US: 03/15/2024
    "%d-%m-%Y",  # 15-03-2024
    "%Y%m%d",  # compact: 20240315
]


def _parse_date(value: str, fmt: str = "") -> datetime.date:
    value = value.strip()
    formats = [fmt] if fmt else _DATE_FORMATS
    for candidate in formats:
        try:
            return datetime.datetime.strptime(value, candidate).date()
        except ValueError:
            continue
    raise ImportError_(
        f"Cannot parse date: {value!r}",
        message_key="import.row_bad_date",
        params={"value": value},
    )


def _parse_amount(
    value: str,
    *,
    decimal_separator: str = "",
    thousands_separator: str = "",
) -> Decimal:
    """Parse amount string, handling Polish/EU number formats."""
    cleaned = value.strip().replace("\xa0", "")
    # Remove currency symbols
    cleaned = re.sub(r"[A-Z]{3}$", "", cleaned).strip()
    if thousands_separator:
        cleaned = cleaned.replace(thousands_separator, "")
    else:
        cleaned = cleaned.replace(" ", "")

    if decimal_separator == ",":
        if thousands_separator != ".":
            cleaned = cleaned.replace(".", "")
        cleaned = cleaned.replace(",", ".")
    elif decimal_separator == ".":
        if thousands_separator != ",":
            cleaned = cleaned.replace(",", "")
    else:
        # Auto: PL format 1 234,56 or EU 1.234,56 → 1234.56
        if "," in cleaned and "." not in cleaned:
            cleaned = cleaned.replace(",", ".")
        elif "," in cleaned and "." in cleaned:
            cleaned = cleaned.replace(".", "").replace(",", ".")

    try:
        return Decimal(cleaned)
    except InvalidOperation as exc:
        raise ImportError_(
            f"Cannot parse amount: {value!r}",
            message_key="import.row_bad_amount",
            params={"value": value},
        ) from exc


# ── Column name aliases ──────────────────────────────────────────────────────

_DATE_ALIASES = {
    "date",
    "data",
    "data księgowania",
    "data ksiegowania",
    "data transakcji",
    "data operacji",
    "transaction date",
}
_AMOUNT_ALIASES = {"amount", "kwota", "wartość", "value", "transaction amount", "kwota operacji"}
_DESC_ALIASES = {"description", "opis", "tytuł", "title", "tytul", "opis operacji", "details"}
_PAYEE_ALIASES = {"payee", "odbiorca", "nadawca", "merchant", "counterparty"}
_COUNTERPARTY_ALIASES = {
    "counterparty account",
    "numer rachunku",
    "numer konta",
    "account number",
    "iban",
}


def counterparty_account_raw(raw: dict[str, str]) -> str:
    """Return counterparty account from mBank or generic CSV row fields."""
    return (
        raw.get("Numer rachunku", "").strip()
        or raw.get("Numer konta", "").strip()
        or raw.get("counterparty_account", "").strip()
    )


_DEBIT_ALIASES = {"debit", "wydatki", "obciążenie", "wypłata", "money out"}
_CREDIT_ALIASES = {"credit", "przychody", "uznanie", "wpłata", "money in"}


def _norm(name: str) -> str:
    return name.strip().lower()


def _detect_column(headers: list[str], aliases: set[str]) -> int | None:
    for i, h in enumerate(headers):
        if _norm(h) in aliases:
            return i
    return None


def detect_column_mapping(headers: list[str]) -> ColumnMapping:
    """Guess a ``ColumnMapping`` from header aliases (may be incomplete)."""
    return ColumnMapping(
        date=_detect_column(headers, _DATE_ALIASES),
        amount=_detect_column(headers, _AMOUNT_ALIASES),
        description=_detect_column(headers, _DESC_ALIASES),
        payee=_detect_column(headers, _PAYEE_ALIASES),
        counterparty_account=_detect_column(headers, _COUNTERPARTY_ALIASES),
        debit=_detect_column(headers, _DEBIT_ALIASES),
        credit=_detect_column(headers, _CREDIT_ALIASES),
    )


def detect_delimiter(content: str) -> str:
    """Pick the most frequent delimiter among comma, semicolon, and tab."""
    sample = content[:2048]
    counts = {d: sample.count(d) for d in (",", ";", "\t")}
    return max(counts, key=lambda d: counts[d])


def inspect_csv(
    content: str,
    *,
    delimiter: str = "",
    sample_limit: int = 10,
) -> CsvInspection:
    """Inspect CSV structure for the mapping step (headers + sample rows).

    Reads the whole file: ``total_rows`` is the caption's figure and a sample
    size is not it. The sample itself still stops at ``sample_limit``, but the
    pass no longer does, and this runs on every re-parse — each picker change
    on a generic file. Fine at the sizes a personal ledger imports.
    """
    delim = delimiter or detect_delimiter(content)
    reader = csv.reader(io.StringIO(content), delimiter=delim)
    try:
        headers = next(reader)
    except StopIteration:
        return CsvInspection(delimiter=delim, headers=[], detected_mapping=ColumnMapping())

    headers = [h.strip() for h in headers]
    sample_rows: list[list[str]] = []
    total_rows = 0
    for row in reader:
        # ``csv.reader`` yields a blank line as an empty row; ``DictReader``,
        # which does the actual parsing, skips it. Counting it here would put
        # a bigger number in the caption than the file has records — bank
        # exports routinely end with a blank line. The test is ``not row``,
        # exactly what ``DictReader`` uses: a delimiter-only line like ``;;;``
        # is a record to both of them, empty fields and all.
        if not row:
            continue
        total_rows += 1
        if len(sample_rows) < sample_limit:
            sample_rows.append(list(row))
    return CsvInspection(
        delimiter=delim,
        headers=headers,
        sample_rows=sample_rows,
        detected_mapping=detect_column_mapping(headers),
        total_rows=total_rows,
    )


# ── Result types ─────────────────────────────────────────────────────────────


@dataclass
class ParsedRow:
    date: datetime.date
    amount: Decimal  # positive = income, negative = expense
    description: str
    raw: dict[str, str]
    notes: str = ""


@dataclass
class ImportResult:
    rows: list[ParsedRow] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    #: Line numbers of rows that could not be parsed. The messages in
    #: ``errors`` carry them too, but as prose; the mapping step needs them as
    #: numbers to say "3 rows could not be parsed: 17, 42, 88".
    error_rows: list[int] = field(default_factory=list)
    #: The same failures, structured: one per entry of ``error_rows``.
    row_errors: list[RowError] = field(default_factory=list)
    skipped: int = 0


# ── CSV parser ───────────────────────────────────────────────────────────────


def mapping_problems(headers: list[str], mapping: ColumnMapping, *, explicit: bool) -> list[str]:
    """Why *mapping* cannot read a file with *headers*; empty when it can.

    An explicit mapping (the user's, a rule's) must name a date, a
    description and an amount mode. The alias guess is looser: the
    description is optional, and only the first gap is reported.
    """
    missing = [
        f"Column {index + 1} is not in this file. Headers: {headers}"
        for index in _mapped_columns(mapping)
        if index >= len(headers)
    ]
    if missing:
        return missing
    if explicit:
        return mapping.validation_errors()
    if mapping.date is None:
        return [f"Cannot find a date column. Headers: {headers}"]
    if mapping.amount is None and mapping.debit is None and mapping.credit is None:
        return [f"Cannot find an amount/debit/credit column. Headers: {headers}"]
    return []


def _mapped_columns(mapping: ColumnMapping) -> list[int]:
    """The column indices *mapping* reads, in field order."""
    columns = (
        mapping.date,
        mapping.amount,
        mapping.description,
        mapping.notes,
        mapping.payee,
        mapping.counterparty_account,
        mapping.debit,
        mapping.credit,
    )
    return [index for index in columns if index is not None]


class CsvRecordReader:
    """Reads one CSV record into a :class:`ParsedRow` through a column mapping.

    The mapping's column indices become header names once, here, so each
    record is a set of dictionary lookups.
    """

    def __init__(self, headers: list[str], mapping: ColumnMapping) -> None:
        self._mapping = mapping
        self._date_key = self._key(headers, mapping.date)
        self._amount_key = self._key(headers, mapping.amount)
        self._desc_key = self._key(headers, mapping.description)
        self._notes_key = self._key(headers, mapping.notes)
        self._payee_key = self._key(headers, mapping.payee)
        self._counterparty_key = self._key(headers, mapping.counterparty_account)
        self._debit_key = self._key(headers, mapping.debit)
        self._credit_key = self._key(headers, mapping.credit)

    @staticmethod
    def _key(headers: list[str], index: int | None) -> str | None:
        return headers[index] if index is not None else None

    def read(self, row: dict[str, str | None]) -> ParsedRow | None:
        """The record as a row, or ``None`` when its amount cell is empty.

        Raises :class:`ImportError_` for a date or amount it cannot read.
        """
        date = _parse_date(self._text(row, self._date_key), self._mapping.date_format)
        amount = self._amount(row)
        if amount is None:
            return None

        description = self._text(row, self._desc_key)
        notes = self._text(row, self._notes_key)
        payee = self._text(row, self._payee_key)
        counterparty = self._text(row, self._counterparty_key)
        raw = {name: value or "" for name, value in row.items()}
        if payee:
            raw["payee"] = payee
            if not description:
                description = payee
        if counterparty:
            raw["counterparty_account"] = counterparty
        return ParsedRow(date=date, amount=amount, description=description, raw=raw, notes=notes)

    @staticmethod
    def _text(row: dict[str, str | None], key: str | None) -> str:
        # DictReader gives None for the fields a short record lacks.
        return (row.get(key) or "").strip() if key else ""

    def _amount(self, row: dict[str, str | None]) -> Decimal | None:
        """Signed amount (positive = income); ``None`` for an empty amount cell."""
        if self._amount_key:
            raw_amount = self._text(row, self._amount_key)
            if not raw_amount:
                return None
            amount = self._decimal(raw_amount)
            return amount if self._mapping.amounts_negative_for_expenses else -amount
        # Separate debit/credit columns
        raw_debit = self._text(row, self._debit_key)
        raw_credit = self._text(row, self._credit_key)
        debit = self._decimal(raw_debit) if raw_debit else Decimal("0")
        credit = self._decimal(raw_credit) if raw_credit else Decimal("0")
        return credit - debit

    def _decimal(self, value: str) -> Decimal:
        return _parse_amount(
            value,
            decimal_separator=self._mapping.decimal_separator,
            thousands_separator=self._mapping.thousands_separator,
        )


class ImportService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def parse_queued_file(
        self,
        content: str,
        profile: str,
        *,
        mapping: ColumnMapping | None = None,
        filename: str = "",
        raw: bytes = b"",
    ) -> ParseQueuedFileResult:
        """Parse queued CSV content, auto-detecting a bank profile when generic.

        Bank-specific branches are registered in ``import_profiles.BANK_PROFILES``.
        Add a new ``elif resolved_profile == …`` arm only when a real fixture and
        preprocessor exist (see ``tests/e2e/fixtures/import/README.md``).

        When *mapping* is provided (generic path), it overrides alias detection.
        Failed mBank parses fall back to generic + mapping instead of a dead end.

        *filename* is the name of the upload. Content always wins; the name is
        consulted only for what the format cannot express — today that is the
        Wise QIF's currency. Callers that have no name may omit it.

        *raw* is the upload's undecoded bytes, which only a binary format
        needs. XLSX is a ZIP, so *content* holds nothing readable for it and
        the bytes are the only thing that can identify or parse one. Callers
        with text-only formats may omit it.

        A workbook in *raw* **outranks *profile***: no other branch could do
        anything with ZIP bytes, so an XLSX uploaded under, say, the mBank
        profile is still read as the Wise workbook it is rather than failing
        as unreadable text.
        """
        if raw and WiseXlsxPreprocessor.is_wise_xlsx(raw):
            # Decided on the bytes before any text heuristic runs: a workbook
            # decoded as a string is noise, and could match nothing anyway.
            return self._parse_wise_xlsx(raw)

        resolved_profile = profile
        if profile == GENERIC_PROFILE:
            detected = detect_bank_profile(content)
            if detected is not None:
                resolved_profile = detected

        if resolved_profile == MBANK_PROFILE:
            if not MBankPreprocessor.is_mbank_file(content):
                # Fall back to generic + mapping (plan open Q2).
                return self._parse_generic_with_mapping(
                    content,
                    mapping=mapping,
                    profile=GENERIC_PROFILE,
                )
            data_section = MBankPreprocessor.extract_data_section(content)
            if data_section is None:
                return self._parse_generic_with_mapping(
                    content,
                    mapping=mapping,
                    profile=GENERIC_PROFILE,
                )
            metadata = MBankPreprocessor.extract_metadata(content)
            result = self.parse_csv(data_section, delimiter=";")
            if not result.rows:
                return self._parse_generic_with_mapping(
                    content,
                    mapping=mapping,
                    profile=GENERIC_PROFILE,
                )
            return ParseQueuedFileResult(
                profile=resolved_profile,
                rows=_apply_mbank_descriptions(result.rows),
                errors=result.errors,
                error_rows=result.error_rows,
                row_errors=result.row_errors,
                metadata=metadata,
                ok=True,
            )

        if resolved_profile == WISE_PROFILE:
            if WiseMt940Preprocessor.is_wise_mt940(content):
                return self._parse_wise_mt940(content)
            if WiseQifPreprocessor.is_wise_qif(content):
                return self._parse_wise_qif(content, filename=filename)
            if not WisePreprocessor.is_wise_file(content):
                return self._parse_generic_with_mapping(
                    content,
                    mapping=mapping,
                    profile=GENERIC_PROFILE,
                )
            metadata = WisePreprocessor.extract_metadata(content)
            result = self.parse_csv(content, delimiter=",")
            if not result.rows:
                return self._parse_generic_with_mapping(
                    content,
                    mapping=mapping,
                    profile=GENERIC_PROFILE,
                )
            rows = _apply_wise_descriptions(result.rows)
            return ParseQueuedFileResult(
                profile=resolved_profile,
                rows=rows,
                errors=result.errors,
                error_rows=result.error_rows,
                row_errors=result.row_errors,
                metadata=metadata,
                ok=True,
            )

        # Future bank profiles: branch here (one bank per PR, fixture-backed).

        return self._parse_generic_with_mapping(
            content,
            mapping=mapping,
            profile=resolved_profile,
        )

    def _parse_wise_xlsx(self, raw: bytes) -> ParseQueuedFileResult:
        """Parse a Wise XLSX upload.

        No generic fallback, as on the other two non-CSV Wise branches: a
        workbook cannot be handed to the column-mapping step, which reads
        text. When the ``import-xlsx`` extra is absent the upload fails with
        a message naming it, rather than an ``ImportError`` traceback.
        """
        if not WiseXlsxPreprocessor.is_available():
            return ParseQueuedFileResult(
                profile=WISE_PROFILE,
                error_key="import.xlsx_extra_missing",
            )
        # One workbook load for both the rows and the banner: opening it means
        # decompressing a ZIP and parsing its XML, which is not worth doing twice.
        records = WiseXlsxPreprocessor.read_records(raw)
        result = WiseXlsxPreprocessor.parse_records(records)
        if not result.rows:
            return ParseQueuedFileResult(
                profile=WISE_PROFILE,
                errors=result.errors,
                error_rows=result.error_rows,
                row_errors=result.row_errors,
                error_key="import.xlsx_no_rows",
                error_params={"skipped": result.skipped},
            )
        return ParseQueuedFileResult(
            profile=WISE_PROFILE,
            rows=result.rows,
            errors=result.errors,
            error_rows=result.error_rows,
            row_errors=result.row_errors,
            metadata=WiseXlsxPreprocessor.metadata_from_records(records),
            ok=True,
        )

    def _parse_wise_mt940(self, content: str) -> ParseQueuedFileResult:
        """Parse a Wise MT940 upload.

        As on the QIF branch there is no generic fallback: an MT940 that
        yields no entry is not CSV, and handing it to the column-mapping step
        would only show the user a garbled table.

        No *filename* is taken. MT940 states its own currency in the balance
        fields, so unlike the QIF this path never has to read a download name
        to make the currency-mismatch guard work.
        """
        result = WiseMt940Preprocessor.parse(content)
        if not result.rows:
            return ParseQueuedFileResult(
                profile=WISE_PROFILE,
                errors=result.errors,
                error_rows=result.error_rows,
                row_errors=result.row_errors,
                error_key="import.mt940_no_rows",
                error_params={"skipped": result.skipped},
            )
        return ParseQueuedFileResult(
            profile=WISE_PROFILE,
            rows=result.rows,
            errors=result.errors,
            error_rows=result.error_rows,
            row_errors=result.row_errors,
            metadata=WiseMt940Preprocessor.extract_metadata(content),
            ok=True,
        )

    def _parse_wise_qif(self, content: str, *, filename: str = "") -> ParseQueuedFileResult:
        """Parse a Wise QIF upload.

        Unlike the CSV branches there is no generic fallback: a QIF that fails
        to yield rows is not CSV, so handing it to the column-mapping step
        would only show the user a garbled table.

        *filename* carries the only currency this format has — see
        :meth:`WiseQifPreprocessor.extract_metadata`.
        """
        result = WiseQifPreprocessor.parse(content)
        if not result.rows:
            return ParseQueuedFileResult(
                profile=WISE_PROFILE,
                errors=result.errors,
                error_rows=result.error_rows,
                row_errors=result.row_errors,
                error_key="import.qif_no_rows",
                error_params={"skipped": result.skipped},
            )
        return ParseQueuedFileResult(
            profile=WISE_PROFILE,
            rows=result.rows,
            errors=result.errors,
            error_rows=result.error_rows,
            row_errors=result.row_errors,
            metadata=WiseQifPreprocessor.extract_metadata(content, filename=filename),
            ok=True,
        )

    def _parse_generic_with_mapping(
        self,
        content: str,
        *,
        mapping: ColumnMapping | None,
        profile: str,
    ) -> ParseQueuedFileResult:
        inspection = inspect_csv(content)
        effective = mapping if mapping is not None else inspection.detected_mapping
        mapping_errors = effective.validation_errors()
        if mapping_errors:
            return ParseQueuedFileResult(
                profile=profile,
                errors=mapping_errors,
                needs_mapping=True,
                inspection=inspection,
                column_mapping=effective,
                detected_mapping=inspection.detected_mapping,
            )

        result = self.parse_csv(
            content,
            delimiter=inspection.delimiter,
            mapping=effective,
        )
        if not result.rows:
            return ParseQueuedFileResult(
                profile=profile,
                rows=result.rows,
                errors=result.errors or mapping_errors,
                error_rows=result.error_rows,
                row_errors=result.row_errors,
                needs_mapping=True,
                error_key="import.no_rows" if not result.errors else None,
                error_params={"skipped": result.skipped} if not result.errors else {},
                inspection=inspection,
                column_mapping=effective,
                detected_mapping=inspection.detected_mapping,
            )
        return ParseQueuedFileResult(
            profile=profile,
            rows=result.rows,
            errors=result.errors,
            error_rows=result.error_rows,
            row_errors=result.row_errors,
            ok=True,
            inspection=inspection,
            column_mapping=effective,
            detected_mapping=inspection.detected_mapping,
        )

    def parse_csv(
        self,
        content: str,
        *,
        delimiter: str = "",
        mapping: ColumnMapping | None = None,
    ) -> ImportResult:
        """Parse CSV content into ParsedRow objects.

        Supports:
        - Single amount column (negative = expense by default)
        - Separate debit / credit columns
        - Explicit ``ColumnMapping`` (falls back to header-alias detection)
        - Auto-detects delimiter (comma, semicolon, tab)

        Three steps: read the header, check the mapping against it, then read
        each record with :class:`CsvRecordReader`. A record that fails is a
        row error and the parse goes on; a header or mapping problem stops it.
        """
        result = ImportResult()

        delim = delimiter or detect_delimiter(content)
        reader = csv.DictReader(io.StringIO(content), delimiter=delim)
        if not reader.fieldnames:
            result.errors.append("CSV has no headers.")
            return result

        headers = list(reader.fieldnames)
        effective = mapping if mapping is not None else detect_column_mapping(headers)
        problems = mapping_problems(headers, effective, explicit=mapping is not None)
        if problems:
            result.errors.extend(problems)
            return result

        record_reader = CsvRecordReader(headers, effective)
        for row in reader:
            # The physical line the record ends on, not its ordinal: a
            # quoted field with a newline inside makes the two disagree,
            # and the warning strip presents these as line numbers.
            line_no = reader.line_num
            try:
                parsed = record_reader.read(row)
            except (ImportError_, KeyError) as exc:
                message = f"{row_error_prefix(line_no)} {exc}"
                result.errors.append(message)
                result.error_rows.append(line_no)
                result.row_errors.append(self._row_error(line_no, exc, message))
                continue
            if parsed is None:
                result.skipped += 1
                continue
            result.rows.append(parsed)

        return result

    @staticmethod
    def _row_error(line_no: int, exc: Exception, message: str) -> RowError:
        if isinstance(exc, ImportError_) and exc.message_key:
            return RowError(line_no, exc.message_key, dict(exc.params or {}), message)
        return RowError(line_no, ROW_UNREADABLE_KEY, {}, message)

    def to_transaction_creates(
        self,
        rows: list[ParsedRow],
        account_id: int,
        default_expense_category_id: int | None = None,
        default_income_category_id: int | None = None,
    ) -> list[TransactionCreate]:
        """Convert ParsedRows to TransactionCreate schemas (generic CSV)."""
        creates: list[TransactionCreate] = []
        for row in rows:
            tx_type = TransactionType.INCOME if row.amount >= 0 else TransactionType.EXPENSE
            cat_id = (
                default_income_category_id
                if tx_type == TransactionType.INCOME
                else default_expense_category_id
            )
            creates.append(
                TransactionCreate(
                    account_id=account_id,
                    category_id=cat_id,
                    amount=abs(row.amount),
                    type=tx_type,
                    date=row.date,
                    description=row.description,
                    notes=row.notes,
                )
            )
        return creates

    async def apply_categorisation_rules(
        self,
        creates: list[TransactionCreate],
        *,
        new_payee_names: list[str | None] | None = None,
    ) -> list[TransactionCreate]:
        """Override category_id from matching active rules (import-time only).

        Internal transfers are skipped. Manual edits after import are never
        overwritten because rules are not re-applied outside this path.

        ``new_payee_names`` (aligned with ``creates``) names the payee of a row
        whose payee does not exist yet — the import pipeline's ``build`` writes
        nothing, so such a row has no ``payee_id`` to look the name up by.
        """
        if not creates:
            return creates

        rules = await RuleService(self.session).list(active_only=True)
        if not rules:
            return creates

        payee_ids = {c.payee_id for c in creates if c.payee_id is not None}
        payee_names: dict[int, str] = {}
        if payee_ids:
            result = await self.session.execute(select(Payee).where(Payee.id.in_(payee_ids)))
            payee_names = {p.id: p.name for p in result.scalars()}

        updated: list[TransactionCreate] = []
        for index, create in enumerate(creates):
            if create.is_internal_transfer or create.type == TransactionType.TRANSFER:
                updated.append(create)
                continue
            payee_name = payee_names.get(create.payee_id) if create.payee_id else None
            if payee_name is None and new_payee_names is not None:
                payee_name = new_payee_names[index]
            matched_category_id: int | None = None
            for rule in rules:
                if RuleService.matches(
                    rule.pattern,
                    payee_name=payee_name,
                    description=create.description,
                    match_mode=rule.match_mode,
                ):
                    matched_category_id = rule.category_id
                    break
            if matched_category_id is not None and matched_category_id != create.category_id:
                updated.append(create.model_copy(update={"category_id": matched_category_id}))
            else:
                updated.append(create)
        return updated

    async def to_transaction_creates_with_payees(
        self,
        rows: list[ParsedRow],
        account_id: int,
        default_expense_category_id: int | None = None,
        default_income_category_id: int | None = None,
        known_account_digits: set[str] | None = None,
        target_account_digits: str | None = None,
    ) -> list[TransactionCreate]:
        """mBank-aware creates, payees resolved and created as needed.

        :meth:`draft_creates_with_payees` followed by creating the payees it
        did not find. Does NOT commit — the caller owns the transaction boundary.
        """
        from kaleta.services.payee_service import PayeeService

        drafts = await self.draft_creates_with_payees(
            rows,
            account_id=account_id,
            default_expense_category_id=default_expense_category_id,
            default_income_category_id=default_income_category_id,
            known_account_digits=known_account_digits,
            target_account_digits=target_account_digits,
        )
        payee_svc = PayeeService(self.session)
        creates: list[TransactionCreate] = []
        for create, new_payee in drafts:
            if new_payee is not None:
                payee = await payee_svc.match_or_create_from_name(new_payee)
                create = create.model_copy(update={"payee_id": payee.id})
            creates.append(create)
        return creates

    async def draft_creates_with_payees(
        self,
        rows: list[ParsedRow],
        account_id: int,
        default_expense_category_id: int | None = None,
        default_income_category_id: int | None = None,
        known_account_digits: set[str] | None = None,
        target_account_digits: str | None = None,
    ) -> list[tuple[TransactionCreate, str | None]]:
        """mBank-aware: one ``(create, new_payee_name)`` per row, writing nothing.

        A row whose payee already exists carries its ``payee_id``; a row whose
        payee would be new carries ``payee_id=None`` and the cleaned name as
        ``new_payee_name``, for the caller to create when it writes.

        A transaction is marked as TRANSFER only when the counterparty account
        number (``Numer rachunku`` column) matches one of the user's own accounts
        (identified by their stored ``external_account_number`` digits, see
        ``account_number_matches``) and is not the account being imported into
        (*target_account_digits*).
        """
        from kaleta.services.payee_service import PayeeService

        payee_svc = PayeeService(self.session)
        known = known_account_digits or set()
        drafts: list[tuple[TransactionCreate, str | None]] = []

        for row in rows:
            description = row.description  # built at parse time (_apply_mbank_descriptions)
            payee_raw = row.raw.get("Nadawca/Odbiorca", "").strip()
            payee_id: int | None = None
            new_payee: str | None = None
            if payee_raw:
                payee = await payee_svc.match_from_name(payee_raw)
                if payee is not None:
                    payee_id = payee.id
                else:
                    new_payee = PayeeService.clean_name(payee_raw)

            # Transfer only when the counterparty account is one of ours
            if is_counterparty_transfer(row, known, target_digits=target_account_digits):
                create = TransactionCreate(
                    account_id=account_id,
                    category_id=None,
                    payee_id=payee_id,
                    amount=abs(row.amount),
                    type=TransactionType.TRANSFER,
                    # The statement's sign is the only record of which way
                    # the money went; ``amount`` drops it.
                    transfer_direction=(
                        TransferDirection.OUT if row.amount < 0 else TransferDirection.IN
                    ),
                    date=row.date,
                    description=description,
                    is_internal_transfer=True,
                )
            else:
                tx_type = TransactionType.INCOME if row.amount >= 0 else TransactionType.EXPENSE
                cat_id = (
                    default_income_category_id
                    if tx_type == TransactionType.INCOME
                    else default_expense_category_id
                )
                create = TransactionCreate(
                    account_id=account_id,
                    category_id=cat_id,
                    payee_id=payee_id,
                    amount=abs(row.amount),
                    type=tx_type,
                    date=row.date,
                    description=description,
                )
            drafts.append((create, new_payee))
        return drafts

    # ── Duplicate detection ───────────────────────────────────────────────────

    async def find_duplicate(
        self,
        account_id: int,
        date: datetime.date,
        amount: Decimal,
        description: str,
    ) -> bool:
        """Return True if a transaction with the same (account, date, amount, description) exists."""  # noqa: E501
        # The description is ciphertext, so SQL narrows on the plain columns
        # and the description is compared here.
        stmt = select(Transaction.description).where(
            Transaction.account_id == account_id,
            Transaction.date == date,
            Transaction.amount == amount,
        )
        result = await self.session.execute(stmt)
        return any(found == description for found in result.scalars())

    async def filter_duplicates(
        self, creates: list[TransactionCreate]
    ) -> tuple[list[TransactionCreate], list[TransactionCreate]]:
        """Remove creates that already exist in the database.

        Returns ``(unique_creates, skipped_creates)``. A create is skipped when
        the same (account, date, amount, description) already exists.
        """
        unique: list[TransactionCreate] = []
        skipped: list[TransactionCreate] = []
        for create in creates:
            is_dupe = await self.find_duplicate(
                account_id=create.account_id,
                date=create.date,
                amount=create.amount,
                description=create.description,
            )
            if is_dupe:
                skipped.append(create)
            else:
                unique.append(create)
        return unique, skipped

    # ── Internal Transfer Detection ───────────────────────────────────────────

    async def suggest_transfer_pairs(
        self,
        *,
        max_days_apart: int = DEFAULT_TRANSFER_PAIRING_DAYS,
        amount_tolerance: Decimal = DEFAULT_TRANSFER_AMOUNT_TOLERANCE,
        date_from: datetime.date | None = None,
        date_to: datetime.date | None = None,
    ) -> list[TransferPairSuggestion]:
        """Delegate: see ``TransactionService.suggest_transfer_pairs``."""
        return await TransactionService(self.session).suggest_transfer_pairs(
            max_days_apart=max_days_apart,
            amount_tolerance=amount_tolerance,
            date_from=date_from,
            date_to=date_to,
        )

    async def accept_transfer_pair(
        self,
        outgoing_id: int,
        incoming_id: int,
        *,
        amount_tolerance: Decimal = DEFAULT_TRANSFER_AMOUNT_TOLERANCE,
    ) -> None:
        """Delegate: see ``TransactionService.accept_transfer_pair``."""
        await TransactionService(self.session).accept_transfer_pair(
            outgoing_id, incoming_id, amount_tolerance=amount_tolerance
        )

    async def dismiss_transfer_pair(self, outgoing_id: int, incoming_id: int) -> None:
        """Delegate: see ``TransactionService.dismiss_transfer_pair``."""
        await TransactionService(self.session).dismiss_transfer_pair(outgoing_id, incoming_id)

    @staticmethod
    def transfer_review_window(
        imported_dates: Iterable[datetime.date], *, max_days_apart: int
    ) -> tuple[datetime.date, datetime.date] | None:
        """The span of an import's rows, widened by the pairing window.

        A transfer's other leg can sit a few days either side of the file, on
        an account imported earlier; years of older history cannot, and
        offering it would bury the pairs this import actually made. ``None``
        when nothing was imported.
        """
        days = list(imported_dates)
        if not days:
            return None
        margin = datetime.timedelta(days=max_days_apart)
        return min(days) - margin, max(days) + margin

    @staticmethod
    def merge_transfer_windows(
        windows: Iterable[tuple[datetime.date, datetime.date] | None],
    ) -> tuple[datetime.date, datetime.date] | None:
        """The review window of a run of several files: the span of their own.

        Each window is one imported file's (``ImportOutcome.transfer_window``):
        every parsed row, duplicates skipped included, widened by the pairing
        days. A file with no rows has none, and a run where no file has one
        has no review. ``None`` then.
        """
        present = [window for window in windows if window is not None]
        if not present:
            return None
        return min(start for start, _ in present), max(end for _, end in present)

    # ── One file of the import queue ─────────────────────────────────────────

    @staticmethod
    def has_mapping_step(profile: str) -> bool:
        """Only a generic file has its columns mapped by hand; a bank profile maps its own."""
        return profile == GENERIC_PROFILE

    @staticmethod
    def file_readiness(status: str, check: ImportReadinessCheck) -> FileReadiness:
        """The step a queued file waits on, from its status and its settings.

        A ready file waits on its settings until the readiness check passes
        (account, both default categories, a currency the account agrees
        with), then on its preview. A failed or not yet parsed file stands on
        the upload, a file that needs its columns on the mapping.
        """
        reason_key, reason_params = validate_import_readiness(check)
        if status == "done":
            stage = ImportFileStage.CONFIRM
        elif status == "importing":
            stage = ImportFileStage.PREVIEW
        elif status == "needs_mapping":
            stage = ImportFileStage.MAPPING
        elif status == "ready":
            stage = ImportFileStage.PREVIEW if reason_key is None else ImportFileStage.SETTINGS
        else:
            stage = ImportFileStage.UPLOAD
        return FileReadiness(stage=stage, reason_key=reason_key, reason_params=reason_params)

    @staticmethod
    def bulk_account_may_change(
        *,
        status: str,
        matched_rule_id: int | None,
        target_account_id: int | None,
        from_bulk_default: bool,
    ) -> bool:
        """Whether the queue's bulk account may set this file's account.

        Only a file without a filename rule, whose account is unset or was set
        by an earlier bulk choice, and that is not done, failed or importing.
        """
        if matched_rule_id is not None or status in _BULK_LOCKED_STATUSES:
            return False
        return target_account_id is None or from_bulk_default

    async def detect_and_link_transfers(
        self,
        *,
        max_days_apart: int = DEFAULT_TRANSFER_PAIRING_DAYS,
        amount_tolerance: Decimal = DEFAULT_TRANSFER_AMOUNT_TOLERANCE,
        date_from: datetime.date | None = None,
        date_to: datetime.date | None = None,
    ) -> int:
        """Accept every current transfer suggestion at once.

        The import review's "accept all": the same pairs
        :meth:`suggest_transfer_pairs` would show, dismissed ones excluded,
        each made one transfer. Returns the number of pairs linked.

        Each pair commits on its own, as a single accept does: if one fails
        (say a row was linked elsewhere since the suggestions were read), the
        error propagates and the pairs before it stay linked.
        """
        suggestions = await self.suggest_transfer_pairs(
            max_days_apart=max_days_apart,
            amount_tolerance=amount_tolerance,
            date_from=date_from,
            date_to=date_to,
        )
        for suggestion in suggestions:
            await self.accept_transfer_pair(
                suggestion.outgoing_id,
                suggestion.incoming_id,
                amount_tolerance=amount_tolerance,
            )
        return len(suggestions)

    def record_import_run(
        self,
        *,
        account_id: int,
        filename: str,
        profile: str,
        imported_count: int,
        skipped_count: int,
        row_date_min: datetime.date | None,
        row_date_max: datetime.date | None,
    ) -> ImportRun:
        """Stage an ``ImportRun`` on the session (caller owns the commit)."""
        run = ImportRun(
            account_id=account_id,
            filename=filename,
            profile=profile,
            imported_count=imported_count,
            skipped_count=skipped_count,
            row_date_min=row_date_min,
            row_date_max=row_date_max,
        )
        self.session.add(run)
        return run

    async def list_recent_runs(self, *, limit: int = 20) -> list[ImportRun]:
        """Return the most recent import runs (newest first)."""
        result = await self.session.execute(
            select(ImportRun)
            .options(selectinload(ImportRun.account))
            .order_by(ImportRun.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())
