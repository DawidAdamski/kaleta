# SPDX-License-Identifier: AGPL-3.0-or-later
"""The import queue's rules, moved out of the import page (plan spa-import-wave-a, W2).

Each class names one rule of "Rules to move out of the view" in
``docs/architecture/screens/import.md`` and pins what the page did with it.
"""

from __future__ import annotations

import dataclasses
import datetime
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ValidationError
from kaleta.models.account import AccountType
from kaleta.models.category import CategoryType
from kaleta.models.import_rule import ImportRule
from kaleta.models.transaction import Transaction, TransactionType
from kaleta.schemas.account import AccountCreate, AccountOrder
from kaleta.schemas.category import CategoryCreate
from kaleta.schemas.import_rule import ImportRuleCreate
from kaleta.schemas.transaction import TransactionCreate
from kaleta.services import AccountService, CategoryService, TransactionService
from kaleta.services.import_pipeline import (
    BatchAccountNumbers,
    ImportOptions,
    ImportOutcome,
    ImportPipeline,
    NewQueuedFile,
    RememberRule,
)
from kaleta.services.import_rule_service import ImportRuleService
from kaleta.services.import_service import (
    ColumnMapping,
    ImportFileStage,
    ImportReadinessCheck,
    ImportService,
    MBankFileMetadata,
    QueueSettingsSnapshot,
)

STATEMENT_NUMBER = "55114020040000330299996836"

MBANK_CSV = (
    "#Klient;\n"
    "Jan Kowalski;\n"
    "#Rodzaj rachunku;\n"
    "MKONTO INTENSIVE;\n"
    "#Waluta;\n"
    "PLN;\n"
    "#Numer rachunku;\n"
    "55 1140 2004 0000 3302 9999 6836 ;\n"
    "\n"
    "#Data księgowania;#Data operacji;#Opis operacji;#Tytuł;#Nadawca/Odbiorca;"
    "#Numer konta;#Kwota;#Saldo po operacji;\n"
    "2026-10-12;2026-10-10;ZAKUP PRZY UŻYCIU KARTY;"
    '"PIEKARNIA POD LIPAMI  DATA TRANSAKCJI: 2026-10-10";"  ";\'\';'
    "-12,50;1 000,00;\n"
)

#: Headers no detection recognises: only a mapping makes it parse.
ODD_CSV = "kiedy;ile;co\n2026-03-02;-19.99;Kino Luna\n2026-03-05;-7.50;Kawiarnia Ziarno\n"
#: Headers the generic detection maps by itself.
PLAIN_CSV = "date,amount,description\n2026-03-02,-19.99,Kino Luna\n"

ODD_MAPPING = ColumnMapping(date=0, amount=1, description=2)


def _check(**changes: Any) -> ImportReadinessCheck:
    base = ImportReadinessCheck(
        target_account_id=7,
        expense_cat_id=3,
        income_cat_id=4,
        profile="generic",
        metadata=None,
        account_currency="PLN",
    )
    return dataclasses.replace(base, **changes)


def _meta(digits: str = STATEMENT_NUMBER, currency: str = "PLN") -> MBankFileMetadata:
    return MBankFileMetadata(
        client_name="Jan Kowalski",
        account_type="MKONTO INTENSIVE",
        currency=currency,
        account_number=digits,
        account_number_digits=digits,
        date_from=None,
        date_to=None,
    )


class _Env:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def make(self) -> _Env:
        accounts = AccountService(self.session)
        self.mkonto = (
            await accounts.create(AccountCreate(name="mKonto", type=AccountType.CHECKING))
        ).id
        self.savings = (
            await accounts.create(AccountCreate(name="Oszczędności", type=AccountType.SAVINGS))
        ).id
        categories = CategoryService(self.session)
        self.spend = (
            await categories.create(CategoryCreate(name="Inne", type=CategoryType.EXPENSE))
        ).id
        self.earn = (
            await categories.create(CategoryCreate(name="Wpływy", type=CategoryType.INCOME))
        ).id
        return self

    def prior(self, **changes: Any) -> QueueSettingsSnapshot:
        base = QueueSettingsSnapshot(file_id="earlier", profile="generic")
        return dataclasses.replace(base, **changes)


@pytest.fixture
async def env(session: AsyncSession) -> _Env:
    return await _Env(session).make()


# ── the file's readiness and the reason it waits ─────────────────────────────


class TestFileReadiness:
    @pytest.mark.parametrize(
        ("status", "stage"),
        [
            ("pending", ImportFileStage.UPLOAD),
            ("failed", ImportFileStage.UPLOAD),
            ("needs_mapping", ImportFileStage.MAPPING),
            ("ready", ImportFileStage.PREVIEW),
            ("importing", ImportFileStage.PREVIEW),
            ("done", ImportFileStage.CONFIRM),
        ],
    )
    def test_the_stage_follows_the_status(self, status: str, stage: ImportFileStage) -> None:
        assert ImportService.file_readiness(status, _check()).stage is stage

    def test_a_ready_file_without_an_account_waits_on_its_settings(self) -> None:
        readiness = ImportService.file_readiness("ready", _check(target_account_id=None))
        assert readiness.stage is ImportFileStage.SETTINGS
        assert readiness.reason_key == "import.select_account_hint"

    def test_a_ready_file_without_an_income_category_waits_on_its_settings(self) -> None:
        readiness = ImportService.file_readiness("ready", _check(income_cat_id=None))
        assert (readiness.stage, readiness.reason_key) == (
            ImportFileStage.SETTINGS,
            "import.select_income_cat_hint",
        )

    def test_a_currency_the_account_disagrees_with_holds_the_settings(self) -> None:
        readiness = ImportService.file_readiness(
            "ready", _check(profile="mbank", metadata=_meta(currency="EUR"))
        )
        assert readiness.stage is ImportFileStage.SETTINGS
        assert readiness.reason_key == "import.currency_mismatch_block"
        assert readiness.reason_params == {"file": "EUR", "account": "PLN"}

    def test_the_reason_is_given_whatever_the_stage(self) -> None:
        readiness = ImportService.file_readiness("needs_mapping", _check(expense_cat_id=None))
        assert (readiness.stage, readiness.reason_key) == (
            ImportFileStage.MAPPING,
            "import.select_expense_cat_hint",
        )

    def test_complete_settings_have_no_reason(self) -> None:
        readiness = ImportService.file_readiness("ready", _check())
        assert (readiness.reason_key, readiness.reason_params) == (None, {})

    @pytest.mark.parametrize(
        ("profile", "has_step"),
        [("generic", True), ("mbank", False), ("pko", False), ("wise", False)],
    )
    def test_only_a_generic_file_has_a_mapping_step(self, profile: str, has_step: bool) -> None:
        assert ImportService.has_mapping_step(profile) is has_step


# ── which files the bulk account may change ──────────────────────────────────


class TestBulkAccountMayChange:
    @pytest.mark.parametrize(
        ("status", "rule", "account", "from_bulk", "expected"),
        [
            ("ready", None, None, False, True),
            ("needs_mapping", None, None, False, True),
            ("pending", None, None, False, True),
            ("ready", None, 5, True, True),
            ("ready", None, 5, False, False),
            ("ready", 9, None, False, False),
            ("ready", 9, 5, True, False),
            ("done", None, None, False, False),
            ("failed", None, None, False, False),
            ("importing", None, 5, True, False),
        ],
    )
    def test_bulk_account_may_change(
        self, status: str, rule: int | None, account: int | None, from_bulk: bool, expected: bool
    ) -> None:
        assert (
            ImportService.bulk_account_may_change(
                status=status,
                matched_rule_id=rule,
                target_account_id=account,
                from_bulk_default=from_bulk,
            )
            is expected
        )


# ── the transfer review window over several files ────────────────────────────


class TestMergeTransferWindows:
    def test_the_window_spans_every_files_window(self) -> None:
        windows = [
            (datetime.date(2026, 3, 1), datetime.date(2026, 3, 31)),
            None,
            (datetime.date(2026, 2, 25), datetime.date(2026, 3, 10)),
            (datetime.date(2026, 3, 20), datetime.date(2026, 4, 4)),
        ]
        assert ImportService.merge_transfer_windows(windows) == (
            datetime.date(2026, 2, 25),
            datetime.date(2026, 4, 4),
        )

    def test_no_window_means_no_review(self) -> None:
        assert ImportService.merge_transfer_windows([None, None]) is None
        assert ImportService.merge_transfer_windows([]) is None

    def test_a_files_window_spans_all_its_parsed_rows_widened(self) -> None:
        # One file: what ``build`` puts on the outcome, duplicates included.
        window = ImportService.transfer_review_window(
            [datetime.date(2026, 3, 5), datetime.date(2026, 3, 2)], max_days_apart=3
        )
        assert window == (datetime.date(2026, 2, 27), datetime.date(2026, 3, 8))


# ── applying a matched rule ──────────────────────────────────────────────────


class TestApplyingAMatchedRule:
    @pytest.mark.parametrize(
        ("saved", "usable"),
        [
            ({}, False),
            (None, False),
            ({"date_format": "%d.%m.%Y", "decimal_separator": ","}, False),
            ({"payee": 3}, True),
            ({"debit": 4}, True),
            ({"date": 0, "amount": 1, "description": 2}, True),
            ({"notes": 5, "counterparty_account": 6}, False),
        ],
    )
    def test_a_mapping_counts_with_one_main_column(
        self, saved: dict[str, object] | None, usable: bool
    ) -> None:
        assert (ImportPipeline.usable_rule_mapping(saved) is not None) is usable

    async def test_the_rules_account_only_while_it_exists(
        self, env: _Env, session: AsyncSession
    ) -> None:
        rule = await ImportRuleService(session).create(
            ImportRuleCreate(
                filename_pattern="kino_*.csv",
                account_id=env.mkonto,
                column_mapping={"date": 0, "amount": 1, "description": 2},
            )
        )
        offered = ImportPipeline.rule_settings(rule, {env.mkonto, env.savings})
        assert offered.account_id == env.mkonto
        assert offered.pattern == "kino_*.csv"
        assert offered.column_mapping == ODD_MAPPING
        gone = ImportPipeline.rule_settings(rule, {env.savings})
        assert gone.account_id is None


# ── the order of filling a new file's settings ───────────────────────────────


class TestPrepareFile:
    async def test_a_rule_fills_account_mapping_and_pattern_before_the_parse(
        self, env: _Env, session: AsyncSession
    ) -> None:
        await ImportRuleService(session).create(
            ImportRuleCreate(
                filename_pattern="kino_*.csv",
                account_id=env.savings,
                column_mapping={"date": 0, "amount": 1, "description": 2},
            )
        )
        prepared = await ImportPipeline(session).prepare_file(
            NewQueuedFile(file_id="f1", filename="kino_2026-03.csv", content=ODD_CSV),
            priors=[],
            bulk_account_id=env.mkonto,
        )
        assert prepared.rule_applied is True
        assert prepared.matched_rule_pattern == "kino_*.csv"
        assert prepared.filename_pattern == "kino_*.csv"
        assert prepared.settings.target_account_id == env.savings
        assert prepared.settings.column_mapping == ODD_MAPPING
        assert prepared.auto_mapping == ODD_MAPPING
        # A rule's file never takes the bulk account.
        assert (prepared.bulk_applied, prepared.from_bulk_default) == (False, False)
        # The parse ran with the rule's mapping: headers alone would not map.
        assert prepared.parsed.ok is True
        assert [row.description for row in prepared.parsed.rows] == [
            "Kino Luna",
            "Kawiarnia Ziarno",
        ]

    async def test_without_a_rule_the_pattern_is_the_suggestion(
        self, env: _Env, session: AsyncSession
    ) -> None:
        prepared = await ImportPipeline(session).prepare_file(
            NewQueuedFile(file_id="f1", filename="kino_2026-03.csv", content=PLAIN_CSV),
            priors=[],
            bulk_account_id=None,
        )
        assert prepared.rule_applied is False
        assert prepared.filename_pattern == "kino_*.csv"
        assert prepared.matched_rule_id is None
        assert prepared.settings.target_account_id is None
        assert prepared.auto_mapping is None

    async def test_inherited_values_never_replace_the_rules(
        self, env: _Env, session: AsyncSession
    ) -> None:
        await ImportRuleService(session).create(
            ImportRuleCreate(
                filename_pattern="kino_*.csv",
                account_id=env.savings,
                column_mapping={"date": 0, "amount": 1, "description": 2},
            )
        )
        prior = env.prior(
            target_account_id=env.mkonto,
            expense_cat_id=env.spend,
            income_cat_id=env.earn,
            skip_duplicates=False,
            column_mapping=ColumnMapping(date=2, amount=1, description=0),
        )
        prepared = await ImportPipeline(session).prepare_file(
            NewQueuedFile(file_id="f2", filename="kino_2026-04.csv", content=ODD_CSV),
            priors=[prior],
            bulk_account_id=None,
        )
        assert prepared.inherited is True
        assert prepared.settings.target_account_id == env.savings
        assert prepared.settings.column_mapping == ODD_MAPPING
        assert (prepared.settings.expense_cat_id, prepared.settings.income_cat_id) == (
            env.spend,
            env.earn,
        )
        assert prepared.settings.skip_duplicates is False

    async def test_an_inherited_mapping_is_the_importers_own_and_parses(
        self, env: _Env, session: AsyncSession
    ) -> None:
        prior = env.prior(column_mapping=ODD_MAPPING, expense_cat_id=env.spend)
        prepared = await ImportPipeline(session).prepare_file(
            NewQueuedFile(file_id="f2", filename="wyciag.csv", content=ODD_CSV),
            priors=[prior],
            bulk_account_id=None,
        )
        assert prepared.inherited is True
        assert prepared.settings.column_mapping == ODD_MAPPING
        assert prepared.auto_mapping == ODD_MAPPING
        assert prepared.settings.expense_cat_id == env.spend
        assert prepared.settings.income_cat_id is None
        assert prepared.parsed.ok is True

    async def test_inheritance_runs_before_the_first_parse(
        self, env: _Env, session: AsyncSession
    ) -> None:
        # An earlier mBank file of the same account number had an account. The
        # new file has no metadata yet when it inherits, so the number branch
        # cannot fire and the account is not carried over.
        prior = env.prior(
            profile="mbank",
            metadata=_meta(),
            target_account_id=env.mkonto,
            expense_cat_id=env.spend,
            income_cat_id=env.earn,
        )
        prepared = await ImportPipeline(session).prepare_file(
            NewQueuedFile(file_id="f2", filename="wyciag.csv", content=MBANK_CSV, profile="mbank"),
            priors=[prior],
            bulk_account_id=None,
        )
        assert prepared.parsed.ok is True
        assert prepared.parsed.metadata is not None
        assert prepared.parsed.metadata.account_number_digits == STATEMENT_NUMBER
        assert prepared.settings.target_account_id is None
        # The profile branch still fires: categories come over, the account does not.
        assert prepared.inherited is True
        assert (prepared.settings.expense_cat_id, prepared.settings.income_cat_id) == (
            env.spend,
            env.earn,
        )

    async def test_the_bulk_account_fills_a_file_with_no_account(
        self, env: _Env, session: AsyncSession
    ) -> None:
        prepared = await ImportPipeline(session).prepare_file(
            NewQueuedFile(file_id="f1", filename="wyciag.csv", content=PLAIN_CSV),
            priors=[],
            bulk_account_id=env.savings,
        )
        assert prepared.settings.target_account_id == env.savings
        assert (prepared.bulk_applied, prepared.from_bulk_default) == (True, True)

    async def test_a_bulk_account_not_offered_is_not_used(
        self, env: _Env, session: AsyncSession
    ) -> None:
        prepared = await ImportPipeline(session).prepare_file(
            NewQueuedFile(file_id="f1", filename="wyciag.csv", content=PLAIN_CSV),
            priors=[],
            bulk_account_id=env.savings,
            account_ids={env.mkonto},
        )
        assert prepared.settings.target_account_id is None
        assert prepared.bulk_applied is False

    async def test_a_new_file_starts_on_the_chosen_format_and_skip_default(
        self, env: _Env, session: AsyncSession
    ) -> None:
        prepared = await ImportPipeline(session).prepare_file(
            NewQueuedFile(
                file_id="f1",
                filename="wyciag.csv",
                content=MBANK_CSV,
                profile="mbank",
                skip_duplicates=False,
            ),
            priors=[],
            bulk_account_id=None,
        )
        assert prepared.settings.profile == "mbank"
        assert prepared.settings.skip_duplicates is False
        assert prepared.parsed.profile == "mbank"


# ── the statement number, after the parse ────────────────────────────────────


class TestMatchStatementAccount:
    async def test_the_number_finds_the_account_and_remember_starts_unticked(
        self, env: _Env, session: AsyncSession
    ) -> None:
        await AccountService(session).save_external_number(env.savings, STATEMENT_NUMBER)
        parsed = ImportService(session).parse_queued_file(MBANK_CSV, "mbank")
        match = await ImportPipeline(session).match_statement_account(
            filename="wyciag.csv", parsed=parsed, target_account_id=None
        )
        assert match is not None
        assert match.target_account_id == env.savings
        assert (match.auto_matched, match.remember_mapping) == (True, False)

    async def test_the_number_replaces_a_bulk_account(
        self, env: _Env, session: AsyncSession
    ) -> None:
        await AccountService(session).save_external_number(env.savings, STATEMENT_NUMBER)
        parsed = ImportService(session).parse_queued_file(MBANK_CSV, "mbank")
        match = await ImportPipeline(session).match_statement_account(
            filename="wyciag.csv", parsed=parsed, target_account_id=env.mkonto
        )
        assert match is not None
        assert match.target_account_id == env.savings
        assert match.auto_matched is True

    async def test_a_rule_wins_over_the_number(self, env: _Env, session: AsyncSession) -> None:
        await AccountService(session).save_external_number(env.savings, STATEMENT_NUMBER)
        await ImportRuleService(session).create(
            ImportRuleCreate(filename_pattern="wyciag_*.csv", account_id=env.mkonto)
        )
        parsed = ImportService(session).parse_queued_file(MBANK_CSV, "mbank")
        match = await ImportPipeline(session).match_statement_account(
            filename="wyciag_10.csv", parsed=parsed, target_account_id=env.mkonto
        )
        assert match is not None
        assert match.target_account_id == env.mkonto
        assert (match.auto_matched, match.remember_mapping) == (False, True)

    async def test_a_rule_and_number_that_agree_untick_remember(
        self, env: _Env, session: AsyncSession
    ) -> None:
        await AccountService(session).save_external_number(env.mkonto, STATEMENT_NUMBER)
        await ImportRuleService(session).create(
            ImportRuleCreate(filename_pattern="wyciag_*.csv", account_id=env.mkonto)
        )
        parsed = ImportService(session).parse_queued_file(MBANK_CSV, "mbank")
        match = await ImportPipeline(session).match_statement_account(
            filename="wyciag_10.csv", parsed=parsed, target_account_id=env.mkonto
        )
        assert match is not None
        assert (match.target_account_id, match.auto_matched) == (env.mkonto, True)
        assert match.remember_mapping is False

    async def test_an_unknown_number_changes_nothing(
        self, env: _Env, session: AsyncSession
    ) -> None:
        parsed = ImportService(session).parse_queued_file(MBANK_CSV, "mbank")
        match = await ImportPipeline(session).match_statement_account(
            filename="wyciag.csv", parsed=parsed, target_account_id=None
        )
        assert match is not None
        assert (match.target_account_id, match.auto_matched, match.remember_mapping) == (
            None,
            False,
            True,
        )

    async def test_a_number_account_not_offered_is_not_used(
        self, env: _Env, session: AsyncSession
    ) -> None:
        await AccountService(session).save_external_number(env.savings, STATEMENT_NUMBER)
        parsed = ImportService(session).parse_queued_file(MBANK_CSV, "mbank")
        match = await ImportPipeline(session).match_statement_account(
            filename="wyciag.csv",
            parsed=parsed,
            target_account_id=None,
            account_ids={env.mkonto},
        )
        assert match is not None
        assert (match.target_account_id, match.auto_matched) == (None, False)

    async def test_a_file_that_is_not_a_parsed_mbank_statement_is_left_alone(
        self, env: _Env, session: AsyncSession
    ) -> None:
        pipeline = ImportPipeline(session)
        generic = ImportService(session).parse_queued_file(PLAIN_CSV, "generic")
        unmapped = ImportService(session).parse_queued_file(ODD_CSV, "generic")
        for parsed in (generic, unmapped):
            assert (
                await pipeline.match_statement_account(
                    filename="wyciag.csv", parsed=parsed, target_account_id=env.mkonto
                )
                is None
            )


# ── importing one file, its remembered rule and last_used_at ─────────────────


class TestImportFile:
    def _options(self, env: _Env, **changes: Any) -> ImportOptions:
        base = ImportOptions(
            filename="kino_2026-03.csv",
            account_id=env.mkonto,
            expense_category_id=env.spend,
            income_category_id=env.earn,
        )
        return dataclasses.replace(base, **changes)

    async def _transactions(self, session: AsyncSession) -> int:
        return int(await session.scalar(select(func.count()).select_from(Transaction)) or 0)

    async def test_without_an_account_the_import_is_refused(
        self, env: _Env, session: AsyncSession
    ) -> None:
        # A rule for the file exists, yet the import does not fall back to it.
        await ImportRuleService(session).create(
            ImportRuleCreate(filename_pattern="kino_*.csv", account_id=env.savings)
        )
        parsed = ImportService(session).parse_queued_file(PLAIN_CSV, "generic")
        with pytest.raises(ValidationError) as caught:
            await ImportPipeline(session).import_file(parsed, self._options(env, account_id=None))
        assert caught.value.message_key == "import.select_account_hint"
        assert caught.value.message == "Select a target account."
        assert await self._transactions(session) == 0

    async def test_remember_saves_the_rule_and_touches_it(
        self, env: _Env, session: AsyncSession
    ) -> None:
        parsed = ImportService(session).parse_queued_file(PLAIN_CSV, "generic")
        result = await ImportPipeline(session).import_file(
            parsed,
            self._options(env),
            remember=RememberRule(
                filename_pattern="kino_*.csv",
                column_mapping=ColumnMapping(date=0, amount=1, description=2),
                delimiter=",",
            ),
        )
        assert result.outcome.imported_count == 1
        assert result.saved_rule_pattern == "kino_*.csv"
        assert result.rule_error is None
        rule = await session.get(ImportRule, result.saved_rule_id)
        assert rule is not None
        assert rule.account_id == env.mkonto
        assert rule.delimiter == ","
        assert rule.column_mapping["description"] == 2
        assert rule.last_used_at is not None

    async def test_an_empty_pattern_falls_back_to_the_suggestion(
        self, env: _Env, session: AsyncSession
    ) -> None:
        parsed = ImportService(session).parse_queued_file(PLAIN_CSV, "generic")
        result = await ImportPipeline(session).import_file(
            parsed,
            self._options(env),
            remember=RememberRule(filename_pattern="", column_mapping=None),
        )
        assert result.saved_rule_pattern == "kino_*.csv"

    async def test_a_matched_rule_is_touched_without_remember(
        self, env: _Env, session: AsyncSession
    ) -> None:
        rule = await ImportRuleService(session).create(
            ImportRuleCreate(filename_pattern="kino_*.csv", account_id=env.mkonto)
        )
        rule_id = rule.id
        last_used = select(ImportRule.last_used_at).where(ImportRule.id == rule_id)
        assert await session.scalar(last_used) is None
        parsed = ImportService(session).parse_queued_file(PLAIN_CSV, "generic")
        result = await ImportPipeline(session).import_file(
            parsed, self._options(env), matched_rule_id=rule_id
        )
        assert (result.saved_rule_id, result.rule_error) == (None, None)
        assert await session.scalar(last_used) is not None

    async def test_a_rule_that_cannot_be_saved_only_warns(
        self, env: _Env, session: AsyncSession
    ) -> None:
        parsed = ImportService(session).parse_queued_file(PLAIN_CSV, "generic")
        result = await ImportPipeline(session).import_file(
            parsed,
            self._options(env),
            remember=RememberRule(filename_pattern="*.csv", column_mapping=None),
        )
        assert result.rule_error == "Import rule filename pattern would match every file."
        assert result.saved_rule_id is None
        assert result.outcome.imported_count == 1
        assert await self._transactions(session) == 1


# ── the own-account digits of a batch ────────────────────────────────────────


class TestBatchAccountNumbers:
    def _outcome(self, account_id: int, number: str | None) -> ImportOutcome:
        return ImportOutcome(
            imported_count=1,
            skipped=[],
            import_run_id=1,
            transfer_window=None,
            account_id=account_id,
            saved_account_number=number,
        )

    def test_short_numbers_cannot_identify_an_account(self) -> None:
        numbers = BatchAccountNumbers({1: "1234", 2: None, 3: "12 3456 7890"})
        assert numbers.known_digits() == {"1234567890"}

    def test_a_batch_learns_the_number_an_import_saved(self) -> None:
        numbers = BatchAccountNumbers({1: None, 2: "61109010140000071219812874"})
        numbers.learn(self._outcome(1, STATEMENT_NUMBER))
        numbers.learn(self._outcome(2, None))
        assert numbers.known_digits() == {STATEMENT_NUMBER, "61109010140000071219812874"}
        assert numbers.target_digits(None, 1) == STATEMENT_NUMBER

    def test_the_statements_own_number_comes_first(self) -> None:
        numbers = BatchAccountNumbers({1: "61109010140000071219812874"})
        assert numbers.target_digits(_meta(), 1) == STATEMENT_NUMBER
        assert numbers.target_digits(_meta(digits=""), 1) == "61109010140000071219812874"
        assert numbers.target_digits(None, None) is None
        assert numbers.target_digits(None, 2) is None


# ── accounts sorted by activity ──────────────────────────────────────────────


class TestAccountsByActivity:
    async def test_no_activity_first_then_oldest_then_name(self, session: AsyncSession) -> None:
        accounts = AccountService(session)
        ids: dict[str, int] = {}
        for name in ("Wakacje", "bieżące", "Auto", "Dom", "Emerytura"):
            ids[name] = (await accounts.create(AccountCreate(name=name))).id
        fees = await CategoryService(session).create(
            CategoryCreate(name="Opłaty", type=CategoryType.EXPENSE)
        )
        transactions = TransactionService(session)
        for name, day in (
            ("Wakacje", datetime.date(2026, 5, 1)),
            ("Dom", datetime.date(2026, 2, 1)),
            ("Auto", datetime.date(2026, 5, 1)),
        ):
            await transactions.create(
                TransactionCreate(
                    account_id=ids[name],
                    category_id=fees.id,
                    amount=Decimal("10.00"),
                    type=TransactionType.EXPENSE,
                    date=day,
                    description="Opłata",
                )
            )
        rows = await accounts.list_with_activity(AccountOrder.ACTIVITY)
        assert [row.name for row in rows] == ["bieżące", "Emerytura", "Dom", "Auto", "Wakacje"]
