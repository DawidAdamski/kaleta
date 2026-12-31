# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bodies of ``/api/v1/imports`` (plans ``import-api-endpoint``, ``spa-import-wave-b``)."""

from __future__ import annotations

import datetime
import enum
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field

from kaleta.models.transaction import TransactionType


class ParseStatus(enum.StrEnum):
    """What parsing an uploaded file came to (plan ``spa-import-wave-a``).

    ``ok``: rows were read and the file can go on to its settings.
    ``needs_mapping``: a CSV whose columns are not all known, or that gave no
    row with the columns it has; the user maps them. ``failed``: anything
    else, such as a QIF or MT940 with no entry; mapping cannot help.
    """

    OK = "ok"
    NEEDS_MAPPING = "needs_mapping"
    FAILED = "failed"


class TransferWindow(BaseModel):
    """The span of the file's rows, widened by the transfer pairing window."""

    date_from: datetime.date
    date_to: datetime.date


class ImportRowPreview(BaseModel):
    """One parsed row as the import would store it."""

    row_index: int = Field(description="0-based position of the row in the file")
    date: datetime.date
    amount: Decimal
    type: TransactionType
    description: str = Field(description="The importer's final description")
    category_id: int | None
    payee_name: str | None
    duplicate: bool = Field(description="True when the import would skip it as a duplicate")


class ImportDryRunResponse(BaseModel):
    account_id: int
    profile: str
    rows: list[ImportRowPreview]
    new_payee_names: list[str] = Field(description="Payees the import would create")
    transfer_window: TransferWindow | None


class ImportSkippedRow(BaseModel):
    row_index: int
    reason: str
    date: datetime.date
    amount: Decimal = Field(description="Unsigned, as stored; ``type`` says the direction")
    type: TransactionType
    description: str = Field(description="The importer's final description")


class ImportResponse(BaseModel):
    import_run_id: int
    account_id: int
    imported_count: int
    skipped_count: int
    skipped: list[ImportSkippedRow] = Field(
        description="Rows not imported, and why. Empty on a replay, which reports only the count."
    )
    transfer_window: TransferWindow | None
    replayed: bool = Field(
        default=False,
        description="True when this repeats an earlier request with the same Idempotency-Key",
    )
    saved_rule_id: int | None = Field(
        default=None, description="The filename rule `remember=true` saved, when it was saved"
    )
    saved_rule_pattern: str | None = None
    rule_error: str | None = Field(
        default=None,
        description="Why saving or touching the filename rule failed; the import itself stands",
    )


# ── The import page (plan ``spa-import-wave-b``) ─────────────────────────────


class ImportProfile(enum.StrEnum):
    """A statement format; ``generic`` detects a bank's own export by its content."""

    GENERIC = "generic"
    MBANK = "mbank"
    WISE = "wise"


class ImportRowKind(enum.StrEnum):
    """How the preview counts a parsed row; only an mBank file has transfers."""

    EXPENSE = "expense"
    INCOME = "income"
    TRANSFER = "transfer"


class ImportFileStage(enum.StrEnum):
    """The step a queued file is waiting on; the page draws it as its wizard step."""

    UPLOAD = "upload"
    MAPPING = "mapping"
    SETTINGS = "settings"
    PREVIEW = "preview"
    CONFIRM = "confirm"


#: A 0-based column of the file, or none.
ColumnIndex = Annotated[int | None, Field(ge=0)]


class ImportColumnMapping(BaseModel):
    """Which column of a generic CSV holds what (0-based), and how values are written.

    As query parameters, a mapping counts as sent when it names at least one
    column; empty format fields mean "detect".
    """

    date: ColumnIndex = Field(default=None, description="The date column")
    amount: ColumnIndex = Field(default=None, description="The signed amount column")
    description: ColumnIndex = Field(default=None, description="The description column")
    notes: ColumnIndex = Field(default=None, description="A long note column; never detected")
    payee: ColumnIndex = Field(default=None, description="The payee column")
    counterparty_account: ColumnIndex = Field(
        default=None, description="The counterparty's account number column"
    )
    debit: ColumnIndex = Field(
        default=None, description="Money out, when amounts come in two columns"
    )
    credit: ColumnIndex = Field(
        default=None, description="Money in, when amounts come in two columns"
    )
    date_format: str = Field(default="", max_length=32, description="e.g. `%d.%m.%Y`")
    decimal_separator: str = Field(default="", max_length=1)
    thousands_separator: str = Field(default="", max_length=1)
    amounts_negative_for_expenses: bool = True

    def names_a_column(self) -> bool:
        """Whether this mapping says where anything is; one that does not is not sent."""
        return any(
            value is not None
            for value in (
                self.date,
                self.amount,
                self.description,
                self.notes,
                self.payee,
                self.counterparty_account,
                self.debit,
                self.credit,
            )
        )


class ImportCsvInspection(BaseModel):
    """A CSV's structure, for the mapping step."""

    delimiter: str
    headers: list[str]
    sample_rows: list[list[str]] = Field(description="The first data rows, as read")
    total_rows: int = Field(description="Data rows in the whole file")


class ImportStatementMetadata(BaseModel):
    """What a bank's export says about itself (mBank, Wise)."""

    client_name: str
    account_type: str
    currency: str
    account_number: str = Field(description="As the bank writes it; empty when it names none")
    date_from: datetime.date | None
    date_to: datetime.date | None


class ImportRowError(BaseModel):
    """One record that could not be read; the file imports without it."""

    line: int = Field(description="The file line the record ends on")
    message_key: str
    params: dict[str, str]
    message: str = Field(description="The same in English")


class ImportParsedRowPreview(BaseModel):
    """One parsed row, before any account or category is applied."""

    row_index: int = Field(description="0-based position of the row in the file")
    date: datetime.date
    amount: Decimal = Field(description="Signed: negative leaves the account")
    description: str
    kind: ImportRowKind


class ImportRowCounts(BaseModel):
    """The parsed rows by kind, all of them."""

    expense: int
    income: int
    transfer: int


class ImportMatchedRule(BaseModel):
    """The saved filename rule that matched the file's name."""

    id: int
    filename_pattern: str
    account_id: int | None = Field(description="The rule's account; null when it is gone")
    column_mapping: ImportColumnMapping | None = Field(
        description="The rule's mapping; null when it names none of the main columns"
    )


class ImportStatementMatch(BaseModel):
    """What the statement's own account number found (mBank)."""

    auto_matched: bool = Field(description="The number names the very account the file goes to")
    ambiguous: bool = Field(
        description="More than one account carries the number, so none was chosen"
    )


class ImportFileReadiness(BaseModel):
    """Where the file waits, and why its settings still refuse an import."""

    stage: ImportFileStage
    reason_key: str | None = Field(description="i18n key of what is missing; null when ready")
    reason_params: dict[str, str]


class ImportParseResponse(BaseModel):
    """One uploaded file, parsed and judged; nothing was written or kept."""

    filename: str
    profile: ImportProfile = Field(description="The format the parse used (detection included)")
    status: ParseStatus
    encoding: str = Field(description="The text encoding the file decoded with, e.g. `UTF-8`")
    error_key: str | None = Field(description="i18n key of why the file did not parse")
    error_params: dict[str, str]
    file_errors: list[str] = Field(description="Errors that block the whole file, in English")
    row_errors: list[ImportRowError]
    has_mapping_step: bool = Field(description="Only a generic file has its columns mapped")
    inspection: ImportCsvInspection | None
    column_mapping: ImportColumnMapping | None = Field(description="The mapping the parse used")
    detected_mapping: ImportColumnMapping | None = Field(
        description="What header detection found, whatever mapping was sent"
    )
    auto_mapping: ImportColumnMapping | None = Field(
        description="The mapping the importer chose itself on this parse: the rule's when it "
        "was applied, the detected one when none was sent; null when the sent one was used"
    )
    metadata: ImportStatementMetadata | None
    row_count: int
    preview: list[ImportParsedRowPreview] = Field(description="The first rows of the file")
    counts: ImportRowCounts
    rule: ImportMatchedRule | None = Field(
        description="The filename rule that matched; only on a new file (`new_file=true`)"
    )
    filename_pattern: str = Field(
        description="The pattern Remember would save: the rule's, else a suggestion; "
        "empty when no safe pattern can be suggested"
    )
    account_id: int | None = Field(
        description="The account the file goes to: the one sent, or on a new file the "
        "rule's, else the statement number's"
    )
    statement_match: ImportStatementMatch | None = Field(
        description="Only for a parsed mBank file on a new file"
    )
    remember_mapping: bool = Field(description="Where Remember this mapping starts")
    readiness: ImportFileReadiness
    currency_warning: bool = Field(
        description="The statement's currency differs from the account's"
    )


class ImportRunResponse(BaseModel):
    """One import, as the history lists it."""

    id: int
    created_at: datetime.datetime
    filename: str
    profile: str
    account_id: int
    account_name: str
    imported_count: int
    skipped_count: int


class ImportProfileResponse(BaseModel):
    """One selectable statement format."""

    key: ImportProfile
    label_key: str = Field(description="i18n key of its name")
    icon: str = Field(description="Material icon name")
    enabled: bool
    has_mapping_step: bool
    has_metadata: bool = Field(description="Its exports describe the account they come from")


class ImportLimitsResponse(BaseModel):
    """The formats and the limits an upload is checked against on the server."""

    profiles: list[ImportProfileResponse]
    accepted_extensions: list[str] = Field(description="Lower-case, with the dot: `.csv`")
    max_upload_bytes: int
    max_rows: int = Field(description="Most rows one import may carry")
    max_files: int = Field(description="Most files one queue of the page may hold")
