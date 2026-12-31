# SPDX-License-Identifier: AGPL-3.0-or-later
"""The import of one parsed bank statement: build a plan, then apply it once.

The import page used to glue these steps together itself; the REST API may
not import views, so it had nothing to call. ``ImportPipeline`` is that glue
as a service:

- :meth:`ImportPipeline.build` — resolve the account, check readiness, turn the
  parsed rows into transactions (payees and own-account transfers for mBank),
  mark duplicates and apply the categorisation rules. It writes **nothing**:
  payees that do not exist yet are only named.
- :meth:`ImportPipeline.apply` — create those payees, the rows, the import run
  and the statement's account number, then commit **once**. Any failure rolls
  all of it back.

Parsing (``ImportService.parse_queued_file``) stays a step of its own: the page
parses on upload and re-parses as the mapping changes, long before an import.
"""

from __future__ import annotations

import datetime
import hashlib
import hmac
import logging
import zlib
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.config import settings
from kaleta.db.tenant_context import current_tenant
from kaleta.exceptions import (
    ConflictError,
    NotFoundError,
    PayloadTooLargeError,
    ValidationError,
)
from kaleta.models.import_run import ImportRun
from kaleta.models.payee import Payee
from kaleta.models.transaction import TransactionType
from kaleta.schemas.transaction import TransactionCreate
from kaleta.services.account_service import AccountService
from kaleta.services.import_profiles import (
    ACCEPTED_EXTENSIONS,
    GENERIC_PROFILE,
    MBANK_PROFILE,
    has_accepted_extension,
)
from kaleta.services.import_rule_service import ImportRuleService
from kaleta.services.import_service import (
    ColumnMapping,
    FileReadiness,
    ImportReadinessCheck,
    ImportService,
    MBankFileMetadata,
    ParsedRowPreview,
    ParseQueuedFileResult,
    QueueSettingsSnapshot,
    RowTypeCounts,
    build_known_account_digits,
    count_row_types,
    currency_mismatch_warning,
    decode_upload,
    default_remember_mapping,
    inherit_queue_settings,
    preview_parsed_rows,
    validate_import_readiness,
)
from kaleta.services.payee_service import PayeeService
from kaleta.services.planned_transaction_service import PlannedTransactionService
from kaleta.services.subscription_service import SubscriptionService
from kaleta.services.transaction_service import (
    DEFAULT_TRANSFER_PAIRING_DAYS,
    TransactionService,
)

if TYPE_CHECKING:
    from kaleta.models.import_rule import ImportRule

logger = logging.getLogger(__name__)

#: English text of the readiness keys ``validate_import_readiness`` returns.
#: The page shows the translated key; the text is what a log or an API reads.
_READINESS_MESSAGES = {
    "import.select_account_hint": "Select a target account.",
    "import.select_expense_cat_hint": "Select a default expense category.",
    "import.select_income_cat_hint": "Select a default income category.",
    "import.currency_mismatch_block": (
        "Import blocked: file currency ({file}) does not match account currency ({account})."
    ),
}

#: Why a parsed row was not imported.
SKIP_DUPLICATE = "duplicate"

#: Mapping fields that make a saved filename rule's mapping worth applying
#: (``ImportPipeline.usable_rule_mapping``).
_MAPPING_FIELDS = ("date", "amount", "description", "payee", "debit", "credit")

#: Domain separation for the file digest: the app secret is used for other
#: things, and a digest keyed with it directly would share that key.
_FILE_HMAC_CONTEXT = b"kaleta/import-run/file-hmac/v1"

AccountSource = Literal["explicit", "rule", "number"]


def upload_exceeds_limit(size_bytes: int, cap_bytes: int | None = None) -> bool:
    """Whether an upload of ``size_bytes`` is over ``settings.max_upload_bytes``."""
    cap = settings.max_upload_bytes if cap_bytes is None else cap_bytes
    return size_bytes > cap


@dataclass(frozen=True, slots=True)
class ImportOptions:
    """What the caller decides about one file; the rest comes from the file."""

    filename: str
    #: The target account. ``None`` resolves it: filename rule, then mBank number.
    account_id: int | None = None
    expense_category_id: int | None = None
    income_category_id: int | None = None
    skip_duplicates: bool = True
    #: Widens the returned transfer-review window (the user's pairing setting).
    pairing_days: int = DEFAULT_TRANSFER_PAIRING_DAYS


@dataclass(frozen=True, slots=True)
class AccountResolution:
    """Which account a file goes to, and why."""

    account_id: int | None
    source: AccountSource | None
    rule_id: int | None = None
    #: The account the statement's own number points to, whatever won. The page
    #: uses it to tell an automatic match from a rule (``default_remember_mapping``).
    number_account_id: int | None = None


@dataclass(frozen=True, slots=True)
class PlannedRow:
    """One transaction to create; ``new_payee`` names a payee ``apply`` must create."""

    create: TransactionCreate
    new_payee: str | None = None
    #: The parsed row it came from (0-based), for a caller that reports per row.
    row_index: int = -1


@dataclass(frozen=True, slots=True)
class SkippedRow:
    """A parsed row that is not imported, and why (``SKIP_DUPLICATE``)."""

    create: TransactionCreate
    reason: str
    row_index: int = -1


@dataclass(frozen=True, slots=True)
class ImportPlan:
    """Everything ``apply`` writes, computed by ``build``. No ORM objects."""

    account_id: int
    filename: str
    profile: str
    rows: list[PlannedRow]
    skipped: list[SkippedRow]
    #: Payees to create, in first-seen order, each once.
    new_payee_names: list[str]
    #: The statement's own account number, saved on the account (mBank).
    account_number_digits: str | None
    resolution: AccountResolution
    #: Every parsed row's span, widened by the pairing window.
    transfer_window: tuple[datetime.date, datetime.date] | None


@dataclass(frozen=True, slots=True)
class ImportOutcome:
    """What ``apply`` stored. (``ImportResult`` is taken: the parser's result.)"""

    imported_count: int
    skipped: list[SkippedRow]
    import_run_id: int
    transfer_window: tuple[datetime.date, datetime.date] | None
    created_payee_count: int = 0
    account_id: int = 0
    saved_account_number: str | None = field(default=None)
    #: How many rows were skipped. Equals ``len(skipped)`` except on a replay
    #: (``replayed``), which has the stored count but not the rows themselves.
    skipped_count: int = 0
    #: A repeat of an earlier request with the same ``Idempotency-Key``.
    replayed: bool = False
    #: Imported rows that settled a planned occurrence.
    planned_matched_count: int = 0
    #: Imported rows that matched a subscription's expected charge.
    subscription_charge_count: int = 0


@dataclass(frozen=True, slots=True)
class PreviewRow:
    """One parsed row as an import would store it — or skip it."""

    row_index: int
    date: datetime.date
    amount: Decimal
    type: TransactionType
    description: str
    category_id: int | None
    payee_name: str | None
    duplicate: bool


@dataclass(frozen=True, slots=True)
class RuleSettings:
    """What a matched filename rule fills in on a new file."""

    rule_id: int
    pattern: str
    #: The rule's account, or ``None`` when that account no longer exists.
    account_id: int | None
    #: The rule's mapping, or ``None`` when it sets none of the main columns.
    column_mapping: ColumnMapping | None


@dataclass(frozen=True, slots=True)
class NewQueuedFile:
    """An upload joining the import queue, before anything is filled in."""

    file_id: str
    filename: str
    content: str
    raw: bytes = b""
    #: The format chosen on the Format step; a generic one still detects.
    profile: str = GENERIC_PROFILE
    #: The user's default for Skip duplicates.
    skip_duplicates: bool = True


@dataclass(frozen=True, slots=True)
class PreparedFile:
    """A new file's settings, filled in order, and its first parse.

    ``settings`` holds what the rule, the inherited values and the bulk account
    chose before the parse; the profile, metadata and mapping the parse found
    are on ``parsed``.
    """

    settings: QueueSettingsSnapshot
    filename_pattern: str
    #: The mapping the importer filled in itself (rule or inheritance), for
    #: the mapping step's "auto" marks; ``None`` when neither gave one.
    auto_mapping: ColumnMapping | None
    matched_rule_id: int | None
    matched_rule_pattern: str | None
    from_bulk_default: bool
    rule_applied: bool
    inherited: bool
    bulk_applied: bool
    parsed: ParseQueuedFileResult


@dataclass(frozen=True, slots=True)
class StatementMatch:
    """A parsed mBank file's account after its statement number was looked up."""

    target_account_id: int | None
    #: The number points to the very account the file goes to.
    auto_matched: bool
    #: Where "Remember this mapping" starts (``default_remember_mapping``).
    remember_mapping: bool


@dataclass(frozen=True, slots=True)
class RememberRule:
    """The filename rule to save after an import ("Remember this mapping")."""

    filename_pattern: str | None
    column_mapping: ColumnMapping | None
    delimiter: str | None = None


@dataclass(frozen=True, slots=True)
class FileImportResult:
    """One file imported, and what became of its filename rule."""

    outcome: ImportOutcome
    #: The rule saved by "Remember this mapping", when it was saved.
    saved_rule_id: int | None = None
    saved_rule_pattern: str | None = None
    #: Why saving or touching the rule failed; the import itself stands.
    rule_error: str | None = None


#: How a parse status reads as the status of a queued file.
_FILE_STATUS = {"ok": "ready", "needs_mapping": "needs_mapping", "failed": "failed"}

#: How many parsed rows the parse answer previews.
PREVIEW_ROWS = 20


@dataclass(frozen=True, slots=True)
class UploadParse:
    """What the import page sends with one file to be parsed (``inspect_upload``)."""

    filename: str
    profile: str = GENERIC_PROFILE
    #: The account the page has chosen, or ``None``.
    account_id: int | None = None
    expense_category_id: int | None = None
    income_category_id: int | None = None
    #: The page's mapping; ``None`` detects (or takes the rule's on a new file).
    mapping: ColumnMapping | None = None
    #: The upload itself: the filename rule and the statement number fill in.
    #: A re-parse takes the settings sent as they are.
    new_file: bool = True


@dataclass(frozen=True, slots=True)
class InspectedUpload:
    """One file parsed and judged for the import page; nothing written."""

    parsed: ParseQueuedFileResult
    encoding: str
    rule: RuleSettings | None
    filename_pattern: str
    account_id: int | None
    #: The mapping the importer chose itself on this parse (rule or detection).
    auto_mapping: ColumnMapping | None
    statement_match: StatementMatch | None
    #: More than one account carries the statement's number: none was chosen.
    number_ambiguous: bool
    remember_mapping: bool
    readiness: FileReadiness
    currency_warning: bool
    preview: list[ParsedRowPreview]
    counts: RowTypeCounts


class ImportPipeline:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── account resolution ───────────────────────────────────────────────────

    async def resolve_account(
        self,
        *,
        filename: str,
        profile: str,
        metadata: MBankFileMetadata | None,
        account_id: int | None = None,
    ) -> AccountResolution:
        """Explicit account, else the filename rule's, else the mBank number's.

        An explicit account is taken as given, with no lookups. Otherwise the
        statement number is looked up for every mBank file — even when a rule
        wins — so ``number_account_id`` can say whether both agree. An
        ambiguous number raises ``ConflictError`` (``find_by_external_number``).
        """
        if account_id is not None:
            return AccountResolution(account_id=account_id, source="explicit")
        number_account_id = await self._number_match(profile, metadata)
        rule = await ImportRuleService(self.session).match(filename)
        if rule is not None and rule.account_id is not None:
            return AccountResolution(
                account_id=rule.account_id,
                source="rule",
                rule_id=rule.id,
                number_account_id=number_account_id,
            )
        if number_account_id is not None:
            return AccountResolution(
                account_id=number_account_id,
                source="number",
                number_account_id=number_account_id,
            )
        return AccountResolution(account_id=None, source=None)

    async def _number_match(self, profile: str, metadata: MBankFileMetadata | None) -> int | None:
        if profile != MBANK_PROFILE or metadata is None or not metadata.account_number_digits:
            return None
        digits = metadata.account_number_digits
        matched = await AccountService(self.session).find_by_external_number(digits[-10:])
        return matched.id if matched is not None else None

    # ── one new file of the import page's queue ─────────────────────────────

    @staticmethod
    def usable_rule_mapping(saved: Mapping[str, object] | None) -> ColumnMapping | None:
        """A rule's saved mapping, when it sets at least one main column."""
        if not saved:
            return None
        mapping = ColumnMapping.from_dict(dict(saved))
        if any(getattr(mapping, name) is not None for name in _MAPPING_FIELDS):
            return mapping
        return None

    @classmethod
    def rule_settings(cls, rule: ImportRule, account_ids: Collection[int]) -> RuleSettings:
        """Apply a matched rule: its account if it still exists, its usable mapping."""
        return RuleSettings(
            rule_id=rule.id,
            pattern=rule.filename_pattern,
            account_id=rule.account_id if rule.account_id in account_ids else None,
            column_mapping=cls.usable_rule_mapping(rule.column_mapping),
        )

    async def _account_ids(self, account_ids: Collection[int] | None) -> Collection[int]:
        if account_ids is not None:
            return account_ids
        return {account.id for account in await AccountService(self.session).list()}

    async def prepare_file(
        self,
        new: NewQueuedFile,
        *,
        priors: Sequence[QueueSettingsSnapshot],
        bulk_account_id: int | None,
        account_ids: Collection[int] | None = None,
    ) -> PreparedFile:
        """Fill a new file's settings in order, then parse it once.

        The order is the import page's: the filename rule; then values
        inherited from ``priors`` (earlier files of the queue, or the last
        run's), never over what the rule set; then the bulk account; then the
        parse. Inheritance runs before the parse, while the file has no
        metadata, so its mBank and Wise branches cannot fire here.

        ``account_ids`` are the accounts the caller offers (default: all);
        a rule's or the bulk account outside them is not used. The statement
        number comes after, in :meth:`match_statement_account`.
        """
        ids = await self._account_ids(account_ids)
        settings = QueueSettingsSnapshot(
            file_id=new.file_id, profile=new.profile, skip_duplicates=new.skip_duplicates
        )
        pattern = ImportRuleService.suggest_filename_pattern(new.filename)
        auto_mapping: ColumnMapping | None = None
        rule_id: int | None = None
        rule_pattern: str | None = None

        rule = await ImportRuleService(self.session).match(new.filename)
        if rule is not None:
            applied = self.rule_settings(rule, ids)
            rule_id, rule_pattern, pattern = applied.rule_id, applied.pattern, applied.pattern
            settings.target_account_id = applied.account_id
            if applied.column_mapping is not None:
                settings.column_mapping = auto_mapping = applied.column_mapping

        own_account, own_mapping = settings.target_account_id, settings.column_mapping
        inherited = inherit_queue_settings(settings, list(priors))
        if inherited:
            if own_account is not None:
                settings.target_account_id = own_account
            if own_mapping is not None:
                settings.column_mapping = own_mapping
            if settings.column_mapping is not None:
                # Inherited, not typed: it carries the marks a detection would.
                auto_mapping = settings.column_mapping

        bulk_applied = (
            bulk_account_id is not None
            and bulk_account_id in ids
            and ImportService.bulk_account_may_change(
                status="pending",
                matched_rule_id=rule_id,
                target_account_id=settings.target_account_id,
                from_bulk_default=False,
            )
        )
        if bulk_applied:
            settings.target_account_id = bulk_account_id

        parsed = ImportService(self.session).parse_queued_file(
            new.content,
            settings.profile,
            mapping=settings.column_mapping,
            filename=new.filename,
            raw=new.raw,
        )
        return PreparedFile(
            settings=settings,
            filename_pattern=pattern,
            auto_mapping=auto_mapping,
            matched_rule_id=rule_id,
            matched_rule_pattern=rule_pattern,
            from_bulk_default=bulk_applied,
            rule_applied=rule is not None,
            inherited=inherited,
            bulk_applied=bulk_applied,
            parsed=parsed,
        )

    async def match_statement_account(
        self,
        *,
        filename: str,
        parsed: ParseQueuedFileResult,
        target_account_id: int | None,
        account_ids: Collection[int] | None = None,
    ) -> StatementMatch | None:
        """Point a parsed mBank file at the account its statement number names.

        ``None`` for a file that did not parse or is not mBank: nothing to do.
        A filename rule wins over the number (:meth:`resolve_account`); the
        number fills in only when no rule's account did. "Remember this
        mapping" starts unticked when the number finds the chosen account.
        An ambiguous number raises ``ConflictError``.
        """
        if not parsed.ok or parsed.profile != MBANK_PROFILE:
            return None
        target = target_account_id
        auto = False
        if parsed.metadata is not None:
            resolution = await self.resolve_account(
                filename=filename, profile=parsed.profile, metadata=parsed.metadata
            )
            ids = await self._account_ids(account_ids)
            if resolution.source == "number" and resolution.account_id in ids:
                target = resolution.account_id
            number_id = resolution.number_account_id
            auto = number_id is not None and number_id == target
        return StatementMatch(
            target_account_id=target,
            auto_matched=auto,
            remember_mapping=default_remember_mapping(auto),
        )

    # ── build: read-only ─────────────────────────────────────────────────────

    async def build(self, parsed: ParseQueuedFileResult, options: ImportOptions) -> ImportPlan:
        """Steps 2–6 of an import, writing nothing; raises what the page shows.

        Readiness (account, both default categories, the file's currency) is
        checked as ``validate_import_readiness`` does and raised as a
        ``ValidationError`` carrying the same i18n key and params.
        """
        resolution = await self.resolve_account(
            filename=options.filename,
            profile=parsed.profile,
            metadata=parsed.metadata,
            account_id=options.account_id,
        )
        accounts = AccountService(self.session)
        account = (
            await accounts.get(resolution.account_id) if resolution.account_id is not None else None
        )
        error_key, error_params = validate_import_readiness(
            ImportReadinessCheck(
                target_account_id=account.id if account is not None else None,
                expense_cat_id=options.expense_category_id,
                income_cat_id=options.income_category_id,
                profile=parsed.profile,
                metadata=parsed.metadata,
                account_currency=account.currency if account is not None else None,
            )
        )
        if error_key is not None:
            raise ValidationError(
                _READINESS_MESSAGES.get(error_key, error_key).format(**error_params),
                message_key=error_key,
                params=error_params,
            )
        if (
            account is None
            or options.expense_category_id is None
            or options.income_category_id is None
        ):  # readiness above already refused each of these
            raise ValidationError(_READINESS_MESSAGES["import.select_account_hint"])

        imports = ImportService(self.session)
        account_number = (
            parsed.metadata.account_number_digits
            if parsed.metadata is not None and parsed.metadata.account_number_digits
            else None
        )
        if parsed.profile == MBANK_PROFILE:
            # Read on every build: an earlier file in the same batch, or
            # Settings, may have stored a number since the caller looked.
            known = build_known_account_digits(
                a.external_account_number for a in await accounts.list()
            )
            drafts = await imports.draft_creates_with_payees(
                parsed.rows,
                account_id=account.id,
                default_expense_category_id=options.expense_category_id,
                default_income_category_id=options.income_category_id,
                known_account_digits=known,
                target_account_digits=account_number or account.external_account_number,
            )
        else:
            drafts = [
                (create, None)
                for create in imports.to_transaction_creates(
                    parsed.rows,
                    account_id=account.id,
                    default_expense_category_id=options.expense_category_id,
                    default_income_category_id=options.income_category_id,
                )
            ]

        kept: list[tuple[int, TransactionCreate, str | None]] = []
        skipped: list[SkippedRow] = []
        # One draft per parsed row, in order, so the position is the row index.
        for index, (create, new_payee) in enumerate(drafts):
            if options.skip_duplicates and await imports.find_duplicate(
                account_id=create.account_id,
                date=create.date,
                amount=create.amount,
                description=create.description,
            ):
                skipped.append(SkippedRow(create=create, reason=SKIP_DUPLICATE, row_index=index))
            else:
                kept.append((index, create, new_payee))

        categorised = await imports.apply_categorisation_rules(
            [create for _, create, _ in kept],
            new_payee_names=[new_payee for _, _, new_payee in kept],
        )
        rows = [
            PlannedRow(create=create, new_payee=new_payee, row_index=index)
            for create, (index, _, new_payee) in zip(categorised, kept, strict=True)
        ]
        new_payee_names = list(dict.fromkeys(r.new_payee for r in rows if r.new_payee))
        return ImportPlan(
            account_id=account.id,
            filename=options.filename,
            profile=parsed.profile,
            rows=rows,
            skipped=skipped,
            new_payee_names=new_payee_names,
            account_number_digits=account_number if parsed.profile == MBANK_PROFILE else None,
            resolution=resolution,
            transfer_window=ImportService.transfer_review_window(
                (row.date for row in parsed.rows), max_days_apart=options.pairing_days
            ),
        )

    # ── apply: one transaction ───────────────────────────────────────────────

    async def apply(
        self,
        plan: ImportPlan,
        *,
        idempotency_key: str | None = None,
        file_hmac: str | None = None,
    ) -> ImportOutcome:
        """Write the plan and commit once; on any error roll everything back.

        ``idempotency_key`` and ``file_hmac`` are stored on the import run, so
        a repeated API request is replayed and the same file is recognised.
        """
        try:
            payees = PayeeService(self.session)
            payee_ids: dict[str, int] = {}
            for name in plan.new_payee_names:
                payee_ids[name] = (await payees.match_or_create_from_name(name)).id
            creates = [
                row.create.model_copy(update={"payee_id": payee_ids[row.new_payee]})
                if row.new_payee is not None
                else row.create
                for row in plan.rows
            ]
            dates = [c.date for c in creates]
            run = ImportService(self.session).record_import_run(
                account_id=plan.account_id,
                filename=plan.filename,
                profile=plan.profile,
                imported_count=len(creates),
                skipped_count=len(plan.skipped),
                row_date_min=min(dates) if dates else None,
                row_date_max=max(dates) if dates else None,
            )
            run.idempotency_key = idempotency_key
            run.file_hmac = file_hmac
            rows = TransactionService(self.session).stage_bulk(creates)
            count = len(rows)
            # After categorisation, before the one commit: imported payments
            # settle the planned occurrences they pay and move the
            # subscriptions they charge on (plan payment-calendar-accuracy).
            matched_planned = await PlannedTransactionService(self.session).match_imported(rows)
            matched_charges = await SubscriptionService(self.session).advance_on_charges(rows)
            if plan.account_number_digits:
                await AccountService(self.session).save_external_number(
                    plan.account_id, plan.account_number_digits, commit=False
                )
            await self.session.flush()
            run_id = run.id
            await self.session.commit()
        except BaseException:
            await self.session.rollback()
            raise
        return ImportOutcome(
            imported_count=count,
            skipped=plan.skipped,
            import_run_id=run_id,
            transfer_window=plan.transfer_window,
            created_payee_count=len(payee_ids),
            account_id=plan.account_id,
            saved_account_number=plan.account_number_digits,
            skipped_count=len(plan.skipped),
            planned_matched_count=matched_planned,
            subscription_charge_count=matched_charges,
        )

    async def import_file(
        self,
        parsed: ParseQueuedFileResult,
        options: ImportOptions,
        *,
        matched_rule_id: int | None = None,
        remember: RememberRule | None = None,
    ) -> FileImportResult:
        """Import one queued file into the account its owner chose.

        The account is required: without one the import is refused, rather
        than picked by a rule or the statement number behind the user's back.
        Build and apply commit once; then the remembered rule is saved
        (``remember``) and the file's rule, saved or matched, has its
        ``last_used_at`` touched. A failure there only comes back as
        ``rule_error``: the rows are already in.
        """
        if options.account_id is None:
            raise ValidationError(
                _READINESS_MESSAGES["import.select_account_hint"],
                message_key="import.select_account_hint",
            )
        outcome = await self.apply(await self.build(parsed, options))
        return await self._finish_rules(
            outcome, filename=options.filename, matched_rule_id=matched_rule_id, remember=remember
        )

    async def _finish_rules(
        self,
        outcome: ImportOutcome,
        *,
        filename: str,
        matched_rule_id: int | None,
        remember: RememberRule | None,
    ) -> FileImportResult:
        """Save the remembered rule, then touch the file's rule; never undo the import."""
        rules = ImportRuleService(self.session)
        saved_id: int | None = None
        saved_pattern: str | None = None
        try:
            if remember is not None:
                rule = await rules.upsert_from_import(
                    filename=filename,
                    filename_pattern=remember.filename_pattern or None,
                    account_id=outcome.account_id,
                    column_mapping=(
                        remember.column_mapping.to_dict()
                        if remember.column_mapping is not None
                        else {}
                    ),
                    delimiter=remember.delimiter,
                )
                saved_id, saved_pattern = rule.id, rule.filename_pattern
            rule_id = saved_id if saved_id is not None else matched_rule_id
            if rule_id is not None:
                await rules.touch_last_used(rule_id)
        except Exception as exc:  # any failure: the import stands, the page warns
            await self.session.rollback()
            # The type only: the text may quote a pattern with account digits.
            logger.warning("Saving the import rule failed: %s", type(exc).__name__)
            return FileImportResult(
                outcome=outcome,
                saved_rule_id=saved_id,
                saved_rule_pattern=saved_pattern,
                rule_error=str(exc),
            )
        return FileImportResult(
            outcome=outcome, saved_rule_id=saved_id, saved_rule_pattern=saved_pattern
        )

    # ── one uploaded file, as the REST API receives it ───────────────────────

    async def parse_upload(
        self,
        raw: bytes,
        filename: str,
        *,
        profile: str = GENERIC_PROFILE,
        mapping: ColumnMapping | None = None,
    ) -> ParseQueuedFileResult:
        """Decode and parse an uploaded statement, as the import page would.

        ``profile`` is the format chosen; ``generic`` detects a bank's export
        from the content. A generic CSV is parsed with ``mapping`` when one is
        given, else with the mapping of the filename rule that matches, if it
        saved one; without either the columns are guessed from the headers. A
        file that still needs a mapping, or that yields no rows, is a
        ``ValidationError`` — for a CSV the message lists the headers found.
        """
        content, _ = decode_upload(raw)
        if mapping is None:
            rule = await ImportRuleService(self.session).match(filename)
            mapping = self.usable_rule_mapping(rule.column_mapping) if rule is not None else None
        parsed = ImportService(self.session).parse_queued_file(
            content, profile, mapping=mapping, filename=filename, raw=raw
        )
        if parsed.ok and parsed.rows:
            return parsed
        if parsed.needs_mapping and parsed.inspection is not None:
            headers = parsed.inspection.headers
            raise ValidationError(
                "The CSV columns could not be mapped and no saved mapping matches "
                f"{filename!r}. Detected headers: {', '.join(headers) or '(none)'}. "
                "Save a mapping for this filename on the import page first.",
                code="import_needs_mapping",
                params={"headers": headers},
            )
        detail = "; ".join(parsed.errors[:3]) if parsed.errors else "no rows"
        raise ValidationError(
            f"The file could not be read as a bank statement ({detail}).",
            code="import_unreadable",
            message_key=parsed.error_key,
            params=parsed.error_params,
        )

    @staticmethod
    def file_digest(raw: bytes) -> str:
        """A keyed HMAC-SHA256 of the file, hex: same file, same digest.

        Keyed with the app secret (domain-separated), so the digest stored on
        the import run says nothing about the statement to someone without it.
        """
        key = hmac.new(settings.secret_key.encode(), _FILE_HMAC_CONTEXT, hashlib.sha256).digest()
        return hmac.new(key, raw, hashlib.sha256).hexdigest()

    async def run_for_idempotency_key(self, key: str) -> ImportRun | None:
        result = await self.session.execute(
            select(ImportRun).where(ImportRun.idempotency_key == key).order_by(ImportRun.id)
        )
        return result.scalars().first()

    async def run_for_file(self, account_id: int, digest: str) -> ImportRun | None:
        result = await self.session.execute(
            select(ImportRun)
            .where(ImportRun.account_id == account_id, ImportRun.file_hmac == digest)
            .order_by(ImportRun.id)
        )
        return result.scalars().first()

    async def lock_account(self, account_id: int) -> None:
        """Hold a transaction-scoped advisory lock on (family, account).

        Two imports into one account then run one after the other, so both
        cannot pass the duplicate check before either has written. ``apply``'s
        commit (or a rollback) releases it.
        """
        ctx = current_tenant()
        family = ctx.schema if ctx is not None else "public"
        family_key = zlib.crc32(family.encode()) & 0x7FFFFFFF
        await self.session.execute(select(func.pg_advisory_xact_lock(family_key, account_id)))

    @staticmethod
    def check_row_cap(parsed: ParseQueuedFileResult, max_rows: int | None = None) -> None:
        cap = settings.api_import_max_rows if max_rows is None else max_rows
        if len(parsed.rows) > cap:
            raise PayloadTooLargeError(
                f"The file has {len(parsed.rows)} rows; one request may import at most {cap}.",
                message_key="import.too_many_rows",
                params={"count": len(parsed.rows), "limit": cap},
            )

    @staticmethod
    def check_upload_name(filename: str) -> None:
        """Refuse a file whose name says it is none of the formats the import reads."""
        if not has_accepted_extension(filename):
            accepted = ", ".join(ACCEPTED_EXTENSIONS)
            raise ValidationError(
                f"Only {accepted} files can be imported.",
                code="unsupported_file_type",
                message_key="import.unsupported_file_type",
                params={"extensions": accepted},
            )

    async def require_account(self, account_id: int | None) -> None:
        """A named account must be the family's own: anything else is not found."""
        if account_id is None:
            return
        if await AccountService(self.session).get(account_id) is None:
            raise NotFoundError(
                f"Account {account_id} not found.",
                message_key="errors.account.not_found",
            )

    async def preview_upload(
        self,
        raw: bytes,
        options: ImportOptions,
        *,
        profile: str = GENERIC_PROFILE,
        mapping: ColumnMapping | None = None,
    ) -> ImportPlan:
        """Parse and build, writing nothing (``dry_run``)."""
        parsed = await self.parse_upload(raw, options.filename, profile=profile, mapping=mapping)
        self.check_row_cap(parsed)
        return await self.build(parsed, options)

    async def inspect_upload(self, raw: bytes, request: UploadParse) -> InspectedUpload:
        """Parse one file for the import page and say what it needs; write nothing.

        On a new file the order is the page's: the filename rule's account and
        usable mapping win over what was sent (the page sends values it
        inherited from earlier files, or the bulk account); then the parse;
        then an mBank statement's number may name the account. An ambiguous
        number is reported, not raised: the file still parsed. A re-parse
        (``new_file=False``) takes the settings sent as they are.
        """
        await self.require_account(request.account_id)
        content, encoding = decode_upload(raw)
        accounts = await AccountService(self.session).list()
        ids = {account.id for account in accounts}
        account_id = request.account_id
        mapping = request.mapping
        auto_mapping: ColumnMapping | None = None
        pattern = ImportRuleService.suggest_filename_pattern(request.filename)
        rule_settings: RuleSettings | None = None
        if request.new_file:
            rule = await ImportRuleService(self.session).match(request.filename)
            if rule is not None:
                rule_settings = self.rule_settings(rule, ids)
                pattern = rule_settings.pattern
                account_id = rule_settings.account_id
                if rule_settings.column_mapping is not None:
                    mapping = auto_mapping = rule_settings.column_mapping

        parsed = ImportService(self.session).parse_queued_file(
            content, request.profile, mapping=mapping, filename=request.filename, raw=raw
        )
        if mapping is None:
            auto_mapping = parsed.detected_mapping

        match: StatementMatch | None = None
        ambiguous = False
        if request.new_file:
            try:
                match = await self.match_statement_account(
                    filename=request.filename,
                    parsed=parsed,
                    target_account_id=account_id,
                    account_ids=ids,
                )
            except ConflictError:
                ambiguous = True
            if match is not None:
                account_id = match.target_account_id

        account = next((a for a in accounts if a.id == account_id), None)
        account_currency = account.currency if account is not None else None
        readiness = ImportService.file_readiness(
            _FILE_STATUS[parsed.status.value],
            ImportReadinessCheck(
                target_account_id=account_id,
                expense_cat_id=request.expense_category_id,
                income_cat_id=request.income_category_id,
                profile=parsed.profile,
                metadata=parsed.metadata,
                account_currency=account_currency,
            ),
        )
        numbers = BatchAccountNumbers({a.id: a.external_account_number for a in accounts})
        known = numbers.known_digits()
        target_digits = numbers.target_digits(parsed.metadata, account_id)
        return InspectedUpload(
            parsed=parsed,
            encoding=encoding,
            rule=rule_settings,
            filename_pattern=pattern,
            account_id=account_id,
            auto_mapping=auto_mapping,
            statement_match=match,
            number_ambiguous=ambiguous,
            remember_mapping=(
                match.remember_mapping if match is not None else default_remember_mapping(False)
            ),
            readiness=readiness,
            currency_warning=(
                parsed.metadata is not None
                and currency_mismatch_warning(
                    file_currency=parsed.metadata.currency,
                    account_currency=account_currency or "",
                )
            ),
            preview=preview_parsed_rows(
                parsed.rows,
                known,
                profile=parsed.profile,
                target_digits=target_digits,
                limit=PREVIEW_ROWS,
            ),
            counts=count_row_types(
                parsed.rows, known, profile=parsed.profile, target_digits=target_digits
            ),
        )

    async def import_upload(
        self,
        raw: bytes,
        options: ImportOptions,
        *,
        idempotency_key: str | None = None,
        allow_reimport: bool = False,
        profile: str = GENERIC_PROFILE,
        mapping: ColumnMapping | None = None,
        remember: RememberRule | None = None,
    ) -> FileImportResult:
        """Parse, build and apply one uploaded file, under the account's lock.

        A repeated ``idempotency_key`` replays the run it created. The same
        file again for the same account is a ``ConflictError`` naming the
        earlier run, unless ``allow_reimport``. After the import, ``remember``
        saves a filename rule (upsert by pattern), and the rule the file's name
        matches, or the one just saved, has its ``last_used_at`` touched.
        """
        try:
            if idempotency_key is not None:
                earlier = await self.run_for_idempotency_key(idempotency_key)
                if earlier is not None:
                    return FileImportResult(outcome=self._replay(earlier, options.pairing_days))
            parsed = await self.parse_upload(
                raw, options.filename, profile=profile, mapping=mapping
            )
            self.check_row_cap(parsed)
            resolution = await self.resolve_account(
                filename=options.filename,
                profile=parsed.profile,
                metadata=parsed.metadata,
                account_id=options.account_id,
            )
            digest = self.file_digest(raw)
            if resolution.account_id is not None:
                await self.lock_account(resolution.account_id)
                if idempotency_key is not None:
                    # A twin request may have finished while this one waited.
                    earlier = await self.run_for_idempotency_key(idempotency_key)
                    if earlier is not None:
                        return FileImportResult(outcome=self._replay(earlier, options.pairing_days))
                if not allow_reimport:
                    same_file = await self.run_for_file(resolution.account_id, digest)
                    if same_file is not None:
                        raise ConflictError(
                            f"This file was already imported into this account "
                            f"(import run {same_file.id}). Pass allow_reimport=true "
                            "to import it again.",
                            code="duplicate_file",
                            message_key="import.duplicate_file",
                            params={"import_run_id": same_file.id},
                        )
            plan = await self.build(parsed, options)
            rule = await ImportRuleService(self.session).match(options.filename)
            matched_rule_id = rule.id if rule is not None else None
        except BaseException:
            await self.session.rollback()
            raise
        if remember is not None:
            # What the parse used, as the page remembered it: the columns and
            # the delimiter it read the file with.
            remember = RememberRule(
                filename_pattern=remember.filename_pattern,
                column_mapping=remember.column_mapping or parsed.column_mapping,
                delimiter=remember.delimiter
                or (parsed.inspection.delimiter if parsed.inspection is not None else None),
            )
        outcome = await self.apply(plan, idempotency_key=idempotency_key, file_hmac=digest)
        return await self._finish_rules(
            outcome, filename=options.filename, matched_rule_id=matched_rule_id, remember=remember
        )

    @staticmethod
    def _replay(run: ImportRun, pairing_days: int) -> ImportOutcome:
        dates = [d for d in (run.row_date_min, run.row_date_max) if d is not None]
        return ImportOutcome(
            imported_count=run.imported_count,
            skipped=[],
            import_run_id=run.id,
            transfer_window=ImportService.transfer_review_window(
                dates, max_days_apart=pairing_days
            ),
            account_id=run.account_id,
            skipped_count=run.skipped_count,
            replayed=True,
        )

    async def preview_rows(self, plan: ImportPlan) -> list[PreviewRow]:
        """Every parsed row of ``plan``, kept or skipped, in file order."""
        payee_ids = {r.create.payee_id for r in plan.rows if r.create.payee_id is not None}
        payee_ids |= {s.create.payee_id for s in plan.skipped if s.create.payee_id is not None}
        names: dict[int, str] = {}
        if payee_ids:
            result = await self.session.execute(select(Payee).where(Payee.id.in_(payee_ids)))
            names = {p.id: p.name for p in result.scalars()}

        def _row(create: TransactionCreate, index: int, new: str | None, dup: bool) -> PreviewRow:
            payee = new if new is not None else names.get(create.payee_id or -1)
            return PreviewRow(
                row_index=index,
                date=create.date,
                amount=create.amount,
                type=create.type,
                description=create.description,
                category_id=create.category_id,
                payee_name=payee,
                duplicate=dup,
            )

        rows = [_row(r.create, r.row_index, r.new_payee, False) for r in plan.rows]
        rows += [_row(s.create, s.row_index, None, True) for s in plan.skipped]
        return sorted(rows, key=lambda r: r.row_index)


class BatchAccountNumbers:
    """The own accounts' stored numbers, as a batch of imports learns them.

    The preview of an mBank file marks a row whose counterparty is one of
    these as an own-account transfer. An mBank import saves the statement's
    number on its account, and files later in the same batch must see it
    (KAL-CSV-039), so each outcome is learnt as it comes in.
    """

    def __init__(self, numbers: Mapping[int, str | None]) -> None:
        self._numbers: dict[int, str | None] = dict(numbers)

    def learn(self, outcome: ImportOutcome) -> None:
        """Keep the number an import saved on its account."""
        if outcome.saved_account_number:
            self._numbers[outcome.account_id] = outcome.saved_account_number

    def known_digits(self) -> set[str]:
        """Every own account's number that can identify it."""
        return build_known_account_digits(self._numbers.values())

    def target_digits(
        self, metadata: MBankFileMetadata | None, target_account_id: int | None
    ) -> str | None:
        """The number of the account a file goes into: the statement's own, else stored."""
        if metadata is not None and metadata.account_number_digits:
            return metadata.account_number_digits
        if target_account_id is None:
            return None
        return self._numbers.get(target_account_id)
