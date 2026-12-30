# SPDX-License-Identifier: AGPL-3.0-or-later
"""Import rules that must survive the port of the import page (wave A).

Covers: KAL-CSV-002, KAL-CSV-003, KAL-CSV-016

Each scenario here is a rule the services own, not a property of the NiceGUI
page, so it is tested below the page: the Vue wizard of wave B reaches the
same services. The statements are written by hand in each test (invented
client, numbers and rows), in the shape of an mBank CSV export.

Also a characterisation of one "Watch out for" item of
``docs/architecture/screens/import.md``: an ambiguous mBank statement number.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.exceptions import ConflictError, ValidationError
from kaleta.models.account import AccountType
from kaleta.models.category import CategoryType
from kaleta.models.import_run import ImportRun
from kaleta.models.transaction import Transaction
from kaleta.schemas.account import AccountCreate
from kaleta.schemas.category import CategoryCreate
from kaleta.schemas.import_rule import ImportRuleCreate
from kaleta.services import AccountService, CategoryService
from kaleta.services.import_pipeline import ImportOptions, ImportPipeline
from kaleta.services.import_rule_service import ImportRuleService
from kaleta.services.import_service import ImportService, ParseQueuedFileResult


def _mbank_csv(*, currency: str, number: str, rows: list[str]) -> str:
    """An mBank export: the header block, then one ``;``-separated line per row."""
    header = [
        "#Numer rachunku",
        number,
        "#Rodzaj rachunku",
        "EKONTO",
        "#Waluta",
        currency,
        "#Klient",
        "Testowy Klient Importu",
        "#Za okres:",
        "2026-03-01;2026-03-31",
        (
            "#Data operacji;#Data księgowania;#Opis operacji;#Tytuł;"
            "#Nadawca/Odbiorca;#Numer rachunku;#Kwota"
        ),
    ]
    return "\n".join([*header, *rows]) + "\n"


THREE_ROWS = [
    "2026-03-02;2026-03-02;Zakup;Piekarnia Testowa;;;-12.40",
    "2026-03-05;2026-03-05;Zakup;Kiosk Testowy;;;-7.99",
    "2026-03-10;2026-03-10;Wpływ;Zwrot Testowy;;;55.00",
]


async def _account(session: AsyncSession, name: str, currency: str = "PLN") -> int:
    account = await AccountService(session).create(
        AccountCreate(name=name, type=AccountType.CHECKING, currency=currency)
    )
    return account.id


async def _categories(session: AsyncSession) -> tuple[int, int]:
    categories = CategoryService(session)
    expense = await categories.create(CategoryCreate(name="Inne", type=CategoryType.EXPENSE))
    income = await categories.create(CategoryCreate(name="Wpływy", type=CategoryType.INCOME))
    return expense.id, income.id


def _parse(session: AsyncSession, content: str, filename: str) -> ParseQueuedFileResult:
    return ImportService(session).parse_queued_file(content, "generic", filename=filename)


async def _count(session: AsyncSession, model: type[Transaction] | type[ImportRun]) -> int:
    return int(await session.scalar(select(func.count()).select_from(model)) or 0)


async def test_second_import_of_the_same_statement_skips_every_row(
    session: AsyncSession,
) -> None:
    """Covers: KAL-CSV-002

    The same mBank file imported again with "Skip duplicates" checked: 0 new
    and 3 skipped. Unchecked, the same rows go in a second time.
    """
    account_id = await _account(session, "mBank Duplikaty")
    expense_id, income_id = await _categories(session)
    content = _mbank_csv(currency="PLN", number="11 1140 2004 0000 3302 0000 0021", rows=THREE_ROWS)
    parsed = _parse(session, content, "duplikaty-2026-03.csv")
    assert (parsed.profile, len(parsed.rows)) == ("mbank", 3)
    pipeline = ImportPipeline(session)

    def options(*, skip_duplicates: bool) -> ImportOptions:
        return ImportOptions(
            filename="duplikaty-2026-03.csv",
            account_id=account_id,
            expense_category_id=expense_id,
            income_category_id=income_id,
            skip_duplicates=skip_duplicates,
        )

    first = await pipeline.apply(await pipeline.build(parsed, options(skip_duplicates=True)))
    assert (first.imported_count, first.skipped_count) == (3, 0)

    again = await pipeline.apply(await pipeline.build(parsed, options(skip_duplicates=True)))
    assert (again.imported_count, again.skipped_count) == (0, 3)
    assert [s.reason for s in again.skipped] == ["duplicate", "duplicate", "duplicate"]
    assert await _count(session, Transaction) == 3

    unchecked = await pipeline.apply(await pipeline.build(parsed, options(skip_duplicates=False)))
    assert (unchecked.imported_count, unchecked.skipped_count) == (3, 0)
    assert await _count(session, Transaction) == 6


async def test_statement_in_another_currency_is_refused_and_imports_nothing(
    session: AsyncSession,
) -> None:
    """Covers: KAL-CSV-003"""
    account_id = await _account(session, "mBank PLN", currency="PLN")
    expense_id, income_id = await _categories(session)
    content = _mbank_csv(currency="EUR", number="22 1140 2004 0000 3302 0000 0032", rows=THREE_ROWS)
    parsed = _parse(session, content, "konto-eur-2026-03.csv")
    assert parsed.metadata is not None
    assert (parsed.profile, parsed.metadata.currency) == ("mbank", "EUR")

    with pytest.raises(ValidationError) as caught:
        await ImportPipeline(session).build(
            parsed,
            ImportOptions(
                filename="konto-eur-2026-03.csv",
                account_id=account_id,
                expense_category_id=expense_id,
                income_category_id=income_id,
            ),
        )

    assert caught.value.message_key == "import.currency_mismatch_block"
    assert caught.value.params == {"file": "EUR", "account": "PLN"}
    assert str(caught.value) == (
        "Import blocked: file currency (EUR) does not match account currency (PLN)."
    )
    assert await _count(session, Transaction) == 0
    assert await _count(session, ImportRun) == 0


async def test_more_specific_filename_pattern_wins_then_the_last_used(
    session: AsyncSession,
) -> None:
    """Covers: KAL-CSV-016"""
    broad_account = await _account(session, "mBank Ogólne")
    narrow_account = await _account(session, "mBank 2025")
    rules = ImportRuleService(session)
    await rules.create(ImportRuleCreate(filename_pattern="mbank-*.csv", account_id=broad_account))
    narrow = await rules.create(
        ImportRuleCreate(filename_pattern="mbank-2025-*.csv", account_id=narrow_account)
    )

    matched = await rules.match("mbank-2025-11.csv")
    assert matched is not None
    assert (matched.filename_pattern, matched.account_id) == ("mbank-2025-*.csv", narrow_account)
    # The upload path takes the rule's account the same way.
    resolution = await ImportPipeline(session).resolve_account(
        filename="mbank-2025-11.csv", profile="generic", metadata=None
    )
    assert (resolution.account_id, resolution.source, resolution.rule_id) == (
        narrow_account,
        "rule",
        narrow.id,
    )

    # A tie: the same leading text before the first wildcard ("mbank-2025-").
    tie = await rules.create(
        ImportRuleCreate(filename_pattern="mbank-2025-?1.csv", account_id=broad_account)
    )
    assert rules.specificity_score("mbank-2025-?1.csv") == rules.specificity_score(
        "mbank-2025-*.csv"
    )
    narrow.last_used_at = datetime(2026, 1, 10, tzinfo=UTC)
    tie.last_used_at = datetime(2026, 1, 10, tzinfo=UTC) + timedelta(days=1)
    await session.commit()
    later = await rules.match("mbank-2025-11.csv")
    assert later is not None
    assert later.filename_pattern == "mbank-2025-?1.csv"

    await rules.touch_last_used(narrow.id)
    touched = await rules.match("mbank-2025-11.csv")
    assert touched is not None
    assert touched.filename_pattern == "mbank-2025-*.csv"


async def test_ambiguous_statement_number_is_a_conflict_on_resolve(
    session: AsyncSession,
) -> None:
    """Characterisation: two own accounts end in the statement's last 10 digits.

    ``resolve_account`` raises ``ConflictError`` rather than picking one; the
    import page calls it on upload, after the file has joined the queue
    (see ``tests/e2e/test_import_watch_out.py``).
    """
    accounts = AccountService(session)
    first = await _account(session, "mBank Pierwsze")
    second = await _account(session, "mBank Drugie")
    await accounts.save_external_number(first, "33 1140 2004 0000 3302 4444 0043")
    await accounts.save_external_number(second, "44 1020 1026 0000 1102 4444 0043")
    content = _mbank_csv(currency="PLN", number="55 1140 2004 0000 3302 4444 0043", rows=THREE_ROWS)
    parsed = _parse(session, content, "niejasny-2026-03.csv")

    with pytest.raises(ConflictError) as caught:
        await ImportPipeline(session).resolve_account(
            filename="niejasny-2026-03.csv", profile=parsed.profile, metadata=parsed.metadata
        )
    assert caught.value.message_key == "errors.account.ambiguous_external_number"
