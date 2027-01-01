# SPDX-License-Identifier: AGPL-3.0-or-later
"""Auth response schemas."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictBool

from kaleta.core.weeks import WeekStartMode
from kaleta.schemas.account import ACCOUNT_GROUP_KEY, AccountGrouping
from kaleta.schemas.ledger_preferences import (
    LedgerGrouping,
    LedgerPageSize,
    LedgerPageSizeInput,
    RowId,
    UpcomingDays,
    UpcomingDaysInput,
)
from kaleta.schemas.settings_preferences import (
    AutoMergeThreshold,
    BudgetMonthStartDay,
    DetectorDays,
    DuplicateDays,
    InterfaceLanguage,
    OfferedCurrency,
    OverdueDays,
    PayeeDistance,
    TransferPairingDays,
    TransferTolerance,
)

__all__ = [
    "BrowserSessionResponse",
    "DisplayPreferencesUpdate",
    "MfaFactor",
    "MfaStatusResponse",
    "StepUpRequest",
]

#: Who holds the second factor: Kaleta (``local``) or the hosted identity provider,
#: which asks for the login password again with every code (``hosted``).
MfaFactor = Literal["local", "hosted"]

AccountGroupKey = Annotated[str, Field(pattern=ACCOUNT_GROUP_KEY)]
MAX_COLLAPSED_GROUPS = 1000


class MfaStatusResponse(BaseModel):
    """Whether the signed-in user has a second factor, and how healthy it is.

    Read-only on purpose: enrolling needs a QR code in front of a person, so
    ``KALETA_MODE=api`` can report the state but never change it.
    """

    enabled: bool = Field(description="True once a code has confirmed the enrolment")
    enabled_at: datetime | None = Field(
        default=None,
        description="When the second factor was confirmed, or null when it is off",
    )
    recovery_codes_remaining: int = Field(
        description="How many one-time recovery codes are still unused"
    )
    reenrolment_required: bool = Field(
        description="A recovery code removed the provider's factor at sign-in, and a new "
        "one has not been set up yet"
    )
    step_up_due: bool = Field(
        description="A sensitive action would ask for a code now: the factor is on and no "
        "code was given in this browser session in the last 10 minutes. Always true "
        "with a bearer token while the factor is on: a token has no session to prove it in"
    )
    factor: MfaFactor = Field(
        description="`local` when Kaleta holds the factor; `hosted` when the identity "
        "provider does, and every code must come with the login password"
    )


class StepUpRequest(BaseModel):
    """A current code, to prove the second factor again for a sensitive action."""

    model_config = ConfigDict(extra="forbid")

    code: SecretStr = Field(
        min_length=1,
        max_length=64,
        description="A current code of the authenticator app; with a `local` factor also "
        "an unused recovery code, which is then spent",
    )
    password: SecretStr | None = Field(
        default=None,
        max_length=1024,
        description="The login password; required when `factor` of `GET /auth/mfa` is `hosted`",
    )


class BrowserSessionResponse(BaseModel):
    """The browser session a page runs in: who it is, how to look, how to write."""

    model_config = ConfigDict(from_attributes=True)

    member_user_id: int = Field(
        description="The signed-in member's user id, unique only within the family"
    )
    username: str = Field(description="The name the member signed in with")
    family_id: int = Field(description="The family this session works in")
    language: str = Field(description="Interface language chosen in this browser, e.g. `en`")
    currency: str = Field(
        description="The currency Settings chose for this browser's totals, e.g. `PLN`; "
        "the reports write their amounts in it"
    )
    dark_mode: bool = Field(description="Whether this browser uses the dark theme")
    sidebar_mini: bool = Field(description="Whether the sidebar is collapsed to icons")
    accounts_group_by: AccountGrouping = Field(description="How the accounts page groups its list")
    accounts_collapsed: list[str] = Field(
        description="The folded groups of the accounts page, as `type:<type>`, "
        "`institution:<id>` or `institution:none`"
    )
    payee_dedupe_max_distance: int = Field(
        description="How far apart look-alike payee names may be, 1 to 5; "
        "for `max_distance` of `GET /payees/look-alikes`"
    )
    housekeeping_duplicate_days: int = Field(
        description="How many days back to look for duplicate transactions; "
        "for `days` of `GET /housekeeping/transactions`"
    )
    payment_calendar_overdue_days: int = Field(
        description="How many days back due planned payments are looked for, 1 to 180; "
        "for `overdue_days` of `GET /payment-calendar/month` and `lookback_days` of "
        "`POST /planned-transactions/{pt_id}/post-due`"
    )
    subscriptions_detector_days: int = Field(
        description="How many days back the subscription detector looks, 1 to 1825; "
        "for `window_days` of `GET /subscriptions/panel` and its candidate actions"
    )
    transactions_page_size: LedgerPageSize = Field(
        description="How many rows a page of the ledger opens with"
    )
    transactions_grouping: LedgerGrouping = Field(description="How the ledger opens grouped")
    transactions_upcoming_days: UpcomingDays = Field(
        description="How many days ahead the ledger shows planned rows; 0 is off"
    )
    week_start_mode: WeekStartMode = Field(
        description="Where a week of the ledger's bands begins: on Monday (ISO), "
        "or in sevens from the 1st of the month"
    )
    default_account_id: int | None = Field(
        description="The account Settings preselects for a new transaction, or null; it may "
        "name an account deleted since, so a new transaction asks "
        "`GET /session/new-transaction`"
    )
    import_skip_duplicates_default: bool = Field(
        description="Whether Skip duplicates starts ticked on a new file of the import page"
    )
    transfer_pairing_days: int = Field(
        description="How many days apart the legs of a suggested transfer may be, 0 to 30"
    )
    transfer_amount_tolerance: Decimal = Field(
        description="How far apart the legs' amounts may be, 0 to 100; for suggesting and "
        "accepting transfer pairs"
    )
    budget_month_start_day: int = Field(
        description="The day of the month a budget month starts on, 1 to 28"
    )
    auto_post_due_on_startup: bool = Field(
        description="Whether due planned transactions are posted when a session starts"
    )
    payee_automerge_enabled: bool = Field(
        description="Whether `POST /payees/merges/scan` merges look-alike payees on its own"
    )
    payee_automerge_threshold: float = Field(
        description="The confidence, 0.80 to 0.99, at which the scan merges on its own"
    )
    demo_banner: bool = Field(
        description="Show the demo instance's notice: the instance resets its data daily "
        "and this session has not closed the notice"
    )
    instance_admin: bool = Field(
        description="Whether the sign-in found this member an instance administrator; a hint "
        "for the navigation, `/admin` itself asks the registry"
    )
    api_docs: bool = Field(description="Whether this instance serves its API docs at `/api-docs`")
    locked: bool = Field(
        description="True while the data passphrase is needed; data routes then answer 423"
    )
    encryption: bool = Field(
        description="Whether this instance encrypts the families' data with a data passphrase"
    )
    household_max_members: int = Field(
        description="How many members a household may have on this instance, the owner and "
        "open invitations included"
    )
    csrf_token: str = Field(
        description="Send as `X-Kaleta-CSRF` with every POST, PUT, PATCH and DELETE"
    )


class DisplayPreferencesUpdate(BaseModel):
    """How this browser shows Kaleta. A field left out, or null, stays as it is,
    except `default_account_id`, which a null forgets."""

    model_config = ConfigDict(extra="forbid")

    dark_mode: StrictBool | None = Field(default=None, description="Use the dark theme")
    sidebar_mini: StrictBool | None = Field(
        default=None, description="Collapse the sidebar to icons"
    )
    demo_banner_dismissed: Literal[True] | None = Field(
        default=None,
        description="Close the demo instance's notice for the rest of this session",
    )
    accounts_group_by: AccountGrouping | None = Field(
        default=None, description="Group the accounts page by type or institution"
    )
    accounts_collapsed: list[AccountGroupKey] | None = Field(
        default=None,
        max_length=MAX_COLLAPSED_GROUPS,
        description="Every folded group of the accounts page: `type:<type>`, "
        "`institution:<id>` or `institution:none`",
    )
    transactions_page_size: LedgerPageSizeInput | None = Field(
        default=None, description="Rows a page of the ledger opens with"
    )
    transactions_grouping: LedgerGrouping | None = Field(
        default=None, description="How the ledger opens grouped"
    )
    transactions_upcoming_days: UpcomingDaysInput | None = Field(
        default=None,
        description="How many days ahead the ledger shows planned rows; 0 is off",
    )
    week_start_mode: WeekStartMode | None = Field(
        default=None, description="Where a week of the ledger's bands begins"
    )
    default_account_id: RowId | None = Field(
        default=None,
        description="An account of the family to preselect for a new transaction; "
        "null forgets it, left out keeps it",
    )
    language: InterfaceLanguage | None = Field(
        default=None, description="Interface language, one of the shipped locales"
    )
    currency: OfferedCurrency | None = Field(
        default=None, description="Default currency, one of those the account form offers"
    )
    budget_month_start_day: BudgetMonthStartDay | None = Field(
        default=None, description="Day of the month a budget month starts on, 1 to 28"
    )
    payee_dedupe_max_distance: PayeeDistance | None = Field(
        default=None, description="How far apart look-alike payee names may be, 1 to 5"
    )
    housekeeping_duplicate_days: DuplicateDays | None = Field(
        default=None, description="Days back to look for duplicate transactions, 30 to 1825"
    )
    subscriptions_detector_days: DetectorDays | None = Field(
        default=None, description="Days back the subscription detector looks, 30 to 1825"
    )
    payment_calendar_overdue_days: OverdueDays | None = Field(
        default=None, description="Days back due planned payments are looked for, 1 to 180"
    )
    auto_post_due_on_startup: StrictBool | None = Field(
        default=None, description="Post due planned transactions when a session starts"
    )
    import_skip_duplicates_default: StrictBool | None = Field(
        default=None, description="Start a new import file with Skip duplicates ticked"
    )
    transfer_pairing_days: TransferPairingDays | None = Field(
        default=None, description="Days apart the legs of a suggested transfer may be, 0 to 30"
    )
    transfer_amount_tolerance: TransferTolerance | None = Field(
        default=None, description="How far apart the legs' amounts may be, 0 to 100"
    )
    payee_automerge_enabled: StrictBool | None = Field(
        default=None, description="Let the merge scan merge look-alike payees on its own"
    )
    payee_automerge_threshold: AutoMergeThreshold | None = Field(
        default=None, description="Confidence for an automatic merge, 0.80 to 0.99"
    )
