# SPDX-License-Identifier: AGPL-3.0-or-later
"""The browser session, as the page running in it sees it."""

from __future__ import annotations

import datetime
import logging

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.api.deps import (
    get_browser_user_id,
    get_current_user_id,
    get_session,
    require_fresh_step_up,
)
from kaleta.auth.ledger_preferences import LedgerPreferenceStore
from kaleta.auth.session import BrowserSession, save_display_preferences, sign_out_request
from kaleta.auth.session_security import SessionSecurity
from kaleta.auth.settings_preferences import SettingsPreferenceStore
from kaleta.auth.step_up import StepUp
from kaleta.auth.unlock import lock_this_session
from kaleta.auth.wizard_preferences import WizardPreferences, WizardPreferenceStore
from kaleta.config import settings
from kaleta.exceptions import UnauthorizedError
from kaleta.schemas.auth import BrowserSessionResponse, DisplayPreferencesUpdate, StepUpRequest
from kaleta.schemas.ledger_preferences import NewTransactionDefaultsResponse, QuickEntrySave
from kaleta.schemas.security import (
    PassphraseChange,
    RecoveryCodeRequest,
    RecoveryCodeResponse,
    SessionKeysResponse,
)
from kaleta.services.auth_service import AuthService
from kaleta.services.ledger_preferences import NewTransactionDefaultsService

log = logging.getLogger(__name__)

router = APIRouter(prefix="/session", tags=["Auth"])


@router.get(
    "",
    response_model=BrowserSessionResponse,
    summary="The signed-in browser session",
    description=(
        "Who is signed in, this browser's display preferences, and the CSRF token its "
        "writes must carry. For cookie sessions only: a bearer token is refused with 401. "
        "While the family is locked it answers with `locked: true` instead of 423."
    ),
)
async def browser_session(
    response: Response,
    _user_id: int = Depends(get_browser_user_id),
    _session: AsyncSession = Depends(get_session),
) -> BrowserSessionResponse:
    # The CSRF token is in the body, so no cache may keep it.
    response.headers["Cache-Control"] = "no-store"
    return BrowserSessionResponse.model_validate(_current())


@router.patch(
    "",
    status_code=204,
    summary="Save how this browser shows Kaleta",
    description=(
        "Dark mode, the collapsed sidebar, the grouping and folded groups of the "
        "accounts page, how the ledger opens, the closed demo notice, and the "
        "preferences of Settings' General and Features tabs (language, currency, budget "
        "month, detector windows, transfer pairing, payee auto-merge), kept with this "
        "browser's session; the same values Settings writes. Nothing is kept when "
        "one field is refused: a `default_account_id` the family does not have answers 404. "
        "Works while the family is locked."
    ),
)
async def save_preferences(
    data: DisplayPreferencesUpdate,
    _user_id: int = Depends(get_browser_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    if data.default_account_id is not None:
        await NewTransactionDefaultsService(session).require_account(
            data.default_account_id, field="default_account_id"
        )
    save_display_preferences(
        dark_mode=data.dark_mode,
        sidebar_mini=data.sidebar_mini,
        accounts_group_by=data.accounts_group_by,
        accounts_collapsed=data.accounts_collapsed,
        demo_banner_dismissed=data.demo_banner_dismissed,
    )
    LedgerPreferenceStore.save(
        transactions_page_size=data.transactions_page_size,
        transactions_grouping=data.transactions_grouping,
        transactions_upcoming_days=data.transactions_upcoming_days,
        week_start_mode=data.week_start_mode,
        default_account_id=data.default_account_id,
        clear_default_account=(
            "default_account_id" in data.model_fields_set and data.default_account_id is None
        ),
    )
    SettingsPreferenceStore.save(
        language=data.language,
        currency=data.currency,
        budget_month_start_day=data.budget_month_start_day,
        payee_dedupe_max_distance=data.payee_dedupe_max_distance,
        housekeeping_duplicate_days=data.housekeeping_duplicate_days,
        subscriptions_detector_days=data.subscriptions_detector_days,
        payment_calendar_overdue_days=data.payment_calendar_overdue_days,
        auto_post_due_on_startup=data.auto_post_due_on_startup,
        import_skip_duplicates_default=data.import_skip_duplicates_default,
        transfer_pairing_days=data.transfer_pairing_days,
        transfer_amount_tolerance=data.transfer_amount_tolerance,
        payee_automerge_enabled=data.payee_automerge_enabled,
        payee_automerge_threshold=data.payee_automerge_threshold,
    )


@router.post(
    "/getting-started/reset",
    status_code=204,
    summary="Show Getting started again",
    description=(
        "Brings back every suggestion of the financial wizard the member dismissed, and "
        "opens its Setup section again in this browser, as Settings' reset does. For "
        "cookie sessions only: a bearer token is refused with 401."
    ),
)
async def reset_getting_started(
    browser_user_id: int = Depends(get_browser_user_id),
    _user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    await WizardPreferences(session, browser_user_id).restore_all()
    WizardPreferenceStore.keep_setup_open(True)


@router.post(
    "/step-up",
    status_code=204,
    summary="Prove the second factor again",
    description=(
        "Takes a current code (with a `local` factor also an unused recovery code) and, "
        "when `factor` of `GET /auth/mfa` is `hosted`, the login password. A right answer "
        "counts as a fresh step-up in this browser session for 10 minutes; the actions "
        "that need one answer 403 `step_up_required` without it. A wrong one answers 422 "
        "`step_up_failed`; after five wrong answers the prompt is locked and answers 429 "
        "`too_many_attempts` with the seconds left, for this member only. A counter that "
        "cannot be reached answers 503 and checks nothing. Two-factor authentication "
        "turned off meanwhile answers 409 `mfa_off`. For cookie sessions only: a bearer "
        "token is refused with 401."
    ),
    responses={
        409: {"description": "Two-factor authentication is off"},
        429: {"description": "Too many wrong answers; try again after `Retry-After` seconds"},
        503: {"description": "Wrong answers cannot be counted right now"},
    },
)
async def step_up(
    data: StepUpRequest,
    browser_user_id: int = Depends(get_browser_user_id),
    _user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    await StepUp(session, browser_user_id).prove(
        code=data.code.get_secret_value(),
        password=data.password.get_secret_value() if data.password is not None else None,
    )


@router.get(
    "/new-transaction",
    response_model=NewTransactionDefaultsResponse,
    summary="Where a new transaction starts",
    description=(
        "The account and date the add form of this browser preselects: the account of "
        "the last save while it exists, else the default account of Settings while it "
        "exists, else the first by name; the date of the last save on the day it was "
        "saved, else today. For cookie sessions only: a bearer token is refused with 401."
    ),
)
async def new_transaction_defaults(
    _browser_user_id: int = Depends(get_browser_user_id),
    _user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> NewTransactionDefaultsResponse:
    return await NewTransactionDefaultsService(session).resolve(
        LedgerPreferenceStore.quick_entry(),
        preferred_id=LedgerPreferenceStore.read().default_account_id,
        today=datetime.date.today(),
    )


@router.put(
    "/new-transaction",
    status_code=204,
    summary="Remember the account and date of a save",
    description=(
        "Send after a transaction was saved from the add form, so that the next one "
        "starts on the same account, and on the same date until midnight on the "
        "server. An account the family does not have answers 404."
    ),
)
async def remember_new_transaction(
    data: QuickEntrySave,
    _browser_user_id: int = Depends(get_browser_user_id),
    _user_id: int = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    await NewTransactionDefaultsService(session).require_account(
        data.account_id, field="account_id"
    )
    LedgerPreferenceStore.remember_quick_entry(data.account_id, data.date)


@router.get(
    "/keys",
    response_model=SessionKeysResponse,
    summary="The data passphrase, as Settings shows it",
    description=(
        "Whether the instance encrypts the family's data, and whether the member's key "
        "can also be opened with a recovery code. For cookie sessions only: a bearer "
        "token is refused with 401."
    ),
)
async def session_keys(
    _browser_user_id: int = Depends(get_browser_user_id),
    _user_id: int = Depends(get_current_user_id),
    _session: AsyncSession = Depends(get_session),
) -> SessionKeysResponse:
    return SessionKeysResponse(
        encryption=settings.encryption_enabled,
        has_recovery=await SessionSecurity.has_recovery(),
    )


@router.post(
    "/passphrase",
    status_code=204,
    summary="Change the data passphrase",
    description=(
        "Takes the current passphrase and the new one; the recovery code stays as it is. "
        "A wrong current passphrase answers `wrong_passphrase`; a new one shorter than "
        "12 characters `passphrase_too_short`; a new one that is the member's login "
        "password `passphrase_is_login_password`. A wrong current passphrase or a reused "
        "password counts on the member's attempt limit: 429 `too_many_attempts` once it "
        "locks. Past a right current passphrase, at most three changes an hour are "
        "checked, successful ones included; the fourth answers 429 too. For cookie "
        "sessions only."
    ),
)
async def change_passphrase(
    data: PassphraseChange,
    _browser_user_id: int = Depends(get_browser_user_id),
    _user_id: int = Depends(get_current_user_id),
    _session: AsyncSession = Depends(get_session),
) -> None:
    await SessionSecurity.change_passphrase(
        data.current_passphrase.get_secret_value(), data.new_passphrase.get_secret_value()
    )


@router.post(
    "/recovery-code",
    response_model=RecoveryCodeResponse,
    summary="Replace the recovery code",
    description=(
        "Takes the data passphrase and answers with a new recovery code, once; the old "
        "code stops working. A wrong passphrase answers `wrong_passphrase` and counts on "
        "the member's attempt limit (429 `too_many_attempts`). For cookie sessions only."
    ),
)
async def new_recovery_code(
    data: RecoveryCodeRequest,
    response: Response,
    _browser_user_id: int = Depends(get_browser_user_id),
    _user_id: int = Depends(get_current_user_id),
    _session: AsyncSession = Depends(get_session),
) -> RecoveryCodeResponse:
    # The code is in the body: no cache may keep it.
    response.headers["Cache-Control"] = "no-store"
    return RecoveryCodeResponse(
        recovery_code=await SessionSecurity.new_recovery_code(data.passphrase.get_secret_value())
    )


@router.post(
    "/lock",
    status_code=204,
    summary="Lock this browser now",
    description=(
        "Forgets the key this browser unlocked: its next page asks for the data "
        "passphrase, and the API answers 423 until then. The session stays signed in. "
        "Locking a locked session changes nothing. For cookie sessions only."
    ),
)
async def lock_now(
    _browser_user_id: int = Depends(get_browser_user_id),
    _session: AsyncSession = Depends(get_session),
) -> None:
    lock_this_session()


@router.post(
    "/sign-out-everywhere",
    status_code=204,
    summary="Sign out every browser",
    description=(
        "Ends every session of the member, this one included, and locks the member's "
        "data on every worker. With two-factor on it needs a code given in the last "
        "minutes (`POST /session/step-up`); without one it answers 403 `step_up_required`. "
        "For cookie sessions only."
    ),
)
async def sign_out_everywhere(
    request: Request,
    user_id: int = Depends(require_fresh_step_up),
    session: AsyncSession = Depends(get_session),
) -> None:
    await SessionSecurity.sign_out_everywhere(request, session, user_id)


@router.delete(
    "",
    status_code=204,
    summary="Sign out",
    description=(
        "Records the sign-out, ends this browser's session, forgets its unlock and "
        "answers with a cookie for a new session id. Works while the family is locked."
    ),
)
async def sign_out(
    request: Request,
    _user_id: int = Depends(get_browser_user_id),
    session: AsyncSession = Depends(get_session),
) -> None:
    try:
        await AuthService(session).record_logout(username=_current().username or None)
    except SQLAlchemyError as exc:
        # A missing record must not keep the member signed in. The type only: the
        # statement in the message holds the username.
        log.error("The sign-out could not be recorded: %s", type(exc).__name__)
    await sign_out_request(request)


def _current() -> BrowserSession:
    current = BrowserSession.current()
    if current is None:
        raise UnauthorizedError("Authentication required")
    return current
