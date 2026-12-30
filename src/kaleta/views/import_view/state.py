# SPDX-License-Identifier: AGPL-3.0-or-later
"""Per-file queue state for the import wizard."""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field
from typing import Any

from kaleta.schemas.transaction import TransactionCreate
from kaleta.services.import_service import (
    ColumnMapping,
    CsvInspection,
    FileReadiness,
    ImportFileStage,
    ImportReadinessCheck,
    ImportService,
    MBankFileMetadata,
    ParsedRow,
    QueueSettingsSnapshot,
    RowError,
)


@dataclass
class QueuedFile:
    id: str
    filename: str
    content: str
    #: The upload's undecoded bytes. Only a binary format needs them — XLSX is
    #: a ZIP, so ``content`` holds nothing readable for one — and every text
    #: format ignores them.
    raw: bytes = b""
    #: The encoding the upload decoded as, named in the mapping caption.
    encoding: str = "UTF-8"
    profile: str = "generic"
    parsed_rows: list[ParsedRow] = field(default_factory=list)
    #: Parse errors that block the file; the ones tied to a row are ``row_errors``.
    parse_errors: list[str] = field(default_factory=list)
    metadata: MBankFileMetadata | None = None
    column_mapping: ColumnMapping | None = None
    #: The mapping the importer filled in by itself — header detection, a
    #: saved rule, or another queued file — never the user's own edits. The
    #: "auto" marks are what is left of it in the pickers.
    auto_mapping: ColumnMapping | None = None
    inspection: CsvInspection | None = None
    target_account_id: int | None = None
    expense_cat_id: int | None = None
    income_cat_id: int | None = None
    skip_duplicates: bool = True
    status: str = "pending"
    status_msg: str = ""
    imported_count: int = 0
    skipped_dupes: int = 0
    skipped_rows: list[TransactionCreate] = field(default_factory=list)
    matched_rule_id: int | None = None
    matched_rule_pattern: str | None = None
    remember_mapping: bool = True
    filename_pattern: str = ""
    from_bulk_default: bool = False
    #: Records that could not be parsed, for the mapping step's warning.
    row_errors: list[RowError] = field(default_factory=list)
    #: The transfer review window of the file's import, once it is done.
    transfer_window: tuple[datetime.date, datetime.date] | None = None


TERMINAL_STATUSES = frozenset({"done", "failed"})

#: The six steps the progress line draws, in order. 1-based, because the line
#: numbers them for the reader.
STEP_FORMAT = 1
STEP_UPLOAD = 2
STEP_MAPPING = 3
STEP_SETTINGS = 4
STEP_PREVIEW = 5
STEP_CONFIRM = 6

#: The wizard step each stage of a file's readiness is drawn as.
_STAGE_STEPS: dict[ImportFileStage, int] = {
    ImportFileStage.UPLOAD: STEP_UPLOAD,
    ImportFileStage.MAPPING: STEP_MAPPING,
    ImportFileStage.SETTINGS: STEP_SETTINGS,
    ImportFileStage.PREVIEW: STEP_PREVIEW,
    ImportFileStage.CONFIRM: STEP_CONFIRM,
}


def current_step(active: QueuedFile | None, *, account_currency: str | None = None) -> int:
    """Which of the six steps the *work* is on.

    The conditions are the ones each section uses to decide whether it
    applies to this file, in one place — so the progress line cannot
    disagree with the page under it. Since `restyle-import-wizard` the page
    shows one step at a time and this is its ceiling: the reader may stand
    anywhere up to here (see ``views.import_view.wizard``), and the shell
    puts them here whenever the page, rather than the reader, is choosing.

    A bank profile (mbank, pko, wise) never shows the mapping card, and its
    node still reads as done once the file is parsed. That is not a lie: the
    columns *were* mapped — by the profile rather than by hand — so the step
    is behind the user, which is what a done node means.

    The stage itself is the service's (``ImportService.file_readiness``):
    done is Confirm; importing is Preview, so the line does not drop back to
    upload while a bulk import repaints; a file that needs its columns is on
    Mapping; a failed one shows no card past the upload; a ready file is on
    Settings until the Import button would stop refusing, then on Preview.
    """
    if active is None:
        return STEP_UPLOAD
    return _STAGE_STEPS[_readiness(active, account_currency).stage]


def settings_are_complete(file: QueuedFile, *, account_currency: str | None = None) -> bool:
    """Everything the settings step asks for, chosen.

    Asked of ``validate_import_readiness`` rather than copied from it: the
    settings node is ticked exactly when the Import button would stop
    refusing, so a rule added to the service later cannot leave the line
    claiming a step the page below it is still asking for.

    That includes a currency mismatch, which is a settings problem after
    all — the account it disagrees with is chosen on this very card. The
    caller passes the chosen account's currency; without one there is
    nothing to disagree with.
    """
    return settings_block_reason(file, account_currency=account_currency) is None


def settings_block_reason(
    file: QueuedFile, *, account_currency: str | None = None
) -> tuple[str, dict[str, Any]] | None:
    """What the settings step is still missing, as ``(i18n key, params)``.

    ``None`` when nothing is. This is the message the footer puts beside a
    refusing ``Continue``: "Choose an account", not the file's last piece of
    news ("Loaded 2 rows."), which answers a question nobody asked.
    """
    readiness = _readiness(file, account_currency)
    if readiness.reason_key is None:
        return None
    return readiness.reason_key, readiness.reason_params


def _readiness(file: QueuedFile, account_currency: str | None) -> FileReadiness:
    return ImportService.file_readiness(
        file.status,
        ImportReadinessCheck(
            target_account_id=file.target_account_id,
            expense_cat_id=file.expense_cat_id,
            income_cat_id=file.income_cat_id,
            profile=file.profile,
            metadata=file.metadata,
            account_currency=account_currency,
        ),
    )


def queue_is_terminal(queue: list[QueuedFile]) -> bool:
    """True when the queue holds files and every one of them has finished.

    A fully ``done``/``failed`` queue is a completed import session. The next
    upload starts a fresh one rather than piling onto rows that can no longer
    be imported. An empty queue is not terminal — there is nothing to clear.
    """
    return bool(queue) and all(f.status in TERMINAL_STATUSES for f in queue)


def leave_guard_active(queue: list[QueuedFile], *, importing: bool) -> bool:
    """True while leaving the page would throw away work the reader still needs.

    The queue lives only in the page's memory (it is deliberately not
    persisted: with Redis/Valkey it would hold plain-text statement rows), so
    any full navigation away from ``/import`` drops it. That matters while a
    file is still waiting to be imported or a run is going; an empty queue or
    one where every file has finished holds nothing left to lose.
    """
    return importing or (bool(queue) and not queue_is_terminal(queue))


def settings_snapshot(file: QueuedFile) -> QueueSettingsSnapshot:
    """Convert queue file state into a service-layer settings snapshot."""
    return QueueSettingsSnapshot(
        file_id=file.id,
        profile=file.profile,
        metadata=file.metadata,
        target_account_id=file.target_account_id,
        expense_cat_id=file.expense_cat_id,
        income_cat_id=file.income_cat_id,
        skip_duplicates=file.skip_duplicates,
        column_mapping=file.column_mapping,
    )


def apply_settings_snapshot(file: QueuedFile, snapshot: QueueSettingsSnapshot) -> None:
    """Copy inherited settings from a service snapshot back onto the file."""
    file.target_account_id = snapshot.target_account_id
    file.expense_cat_id = snapshot.expense_cat_id
    file.income_cat_id = snapshot.income_cat_id
    file.skip_duplicates = snapshot.skip_duplicates
    if snapshot.column_mapping is not None:
        file.column_mapping = snapshot.column_mapping
        # Inherited, not typed: it carries the marks a fresh detection would.
        file.auto_mapping = snapshot.column_mapping


def import_button_label(ready_count: int) -> str:
    """Count-aware label for the queue import button."""
    from kaleta.i18n import t

    if ready_count <= 0:
        return t("import.import_btn_zero")
    if ready_count == 1:
        return t("import.import_btn_one")
    return t("import.import_btn_many", count=ready_count)
