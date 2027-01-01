# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests for MfaService.

Covers: KAL-AUTH-013, KAL-AUTH-014, KAL-AUTH-015, KAL-AUTH-035
"""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime, timedelta

import pyotp
import pytest
import pytest_asyncio
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from kaleta.db import types as types_mod
from kaleta.db.types import FORMAT_AES_GCM
from kaleta.exceptions import ConflictError, EncryptionError, ValidationError
from kaleta.models.audit_log import AuditLog
from kaleta.models.user import User
from kaleta.models.user_mfa import UserMfa
from kaleta.services.auth_service import AuthService
from kaleta.services.mfa_service import (
    RECOVERY_CODE_COUNT,
    RECOVERY_CODE_LENGTH,
    STEP_UP_WINDOW_MINUTES,
    TOTP_INTERVAL,
    MfaService,
    normalise_code,
)
from tests.conftest import SUITE_EMAIL, SUITE_PASSWORD, family_table

#: The suite owner's login password: ``disable`` checks it in the registry.
PASSWORD = SUITE_PASSWORD


@pytest.fixture
def user(suite_owner: User) -> User:
    return suite_owner


@pytest.fixture
def mfa(session: AsyncSession) -> MfaService:
    return MfaService(session)


def code_for(secret: str, *, offset_steps: int = 0) -> str:
    """The code an authenticator app would show ``offset_steps`` steps from now."""
    totp = pyotp.TOTP(secret, interval=TOTP_INTERVAL)
    return str(totp.at(int(time.time()) + offset_steps * TOTP_INTERVAL))


async def enrol(mfa: MfaService, user_id: int) -> tuple[str, list[str]]:
    enrolment = await mfa.begin_enrolment(user_id)
    codes = await mfa.confirm_enrolment(user_id, code_for(enrolment.secret))
    return enrolment.secret, codes


def stale_snapshot(row: UserMfa) -> UserMfa:
    """A detached copy of ``row`` as it stands right now.

    The race every test below describes is two tabs holding the same row
    from before either of them wrote. Two sessions is the obvious way to
    stage that and the wrong one here: under postgres the fixture hands
    every session a savepoint on one shared connection, and two live
    sessions cannot release savepoints out of order — the suite fails with
    ``savepoint "sa_savepoint_6" does not exist`` rather than with anything
    about two-factor authentication. It is not even a faithful race, since
    one connection cannot run two transactions at once.

    What actually decides these races is the conditional UPDATE's ``WHERE``,
    and what it compares against is the values read *before* the write. That
    is what this object holds. Handing it to a write is the loser's half of
    the race, exactly as a second session's stale read would be.

    What it does not stage is lock ordering or isolation between real
    connections; those are the database's to get right, not this module's.
    """
    return UserMfa(
        id=row.id,
        user_id=row.user_id,
        kind=row.kind,
        totp_secret=row.totp_secret,
        enabled_at=row.enabled_at,
        last_used_counter=row.last_used_counter,
        recovery_codes_hash=row.recovery_codes_hash,
    )


def reading_stale(service: MfaService, row: UserMfa) -> None:
    """Make ``service`` read ``row`` instead of what is in the database.

    The public methods look the row up themselves, so this is how a caller
    that started before the winner's write is staged against them: if one of
    them ever went back to a read-then-write, the stale read would sail
    straight through and the test would catch it.
    """

    async def _stale(_user_id: int) -> UserMfa:
        return row

    service._row = _stale  # type: ignore[method-assign]


class TestEnrolment:
    @pytest.mark.asyncio
    async def test_begin_returns_a_secret_a_uri_and_a_qr(self, mfa: MfaService, user) -> None:
        enrolment = await mfa.begin_enrolment(user.id)
        assert enrolment.secret
        assert enrolment.uri.startswith("otpauth://totp/")
        assert "issuer=Kaleta" in enrolment.uri
        assert enrolment.qr_svg.startswith("<svg")

    @pytest.mark.asyncio
    async def test_beginning_enrolment_does_not_enable_anything(
        self, mfa: MfaService, user
    ) -> None:
        await mfa.begin_enrolment(user.id)
        assert await mfa.is_enabled(user.id) is False
        status = await mfa.status(user.id)
        assert status.enabled is False
        assert status.enabled_at is None

    @pytest.mark.asyncio
    async def test_a_wrong_code_does_not_confirm(self, mfa: MfaService, user) -> None:
        await mfa.begin_enrolment(user.id)
        with pytest.raises(ValidationError):
            await mfa.confirm_enrolment(user.id, "000000")
        assert await mfa.is_enabled(user.id) is False

    @pytest.mark.asyncio
    async def test_confirming_enables_and_hands_over_recovery_codes(
        self, mfa: MfaService, user
    ) -> None:
        """Covers: KAL-AUTH-013"""
        # The scenario's literal ten, pinned rather than read off the service:
        # issuing three codes must fail here, not agree with itself.
        assert RECOVERY_CODE_COUNT == 10, "KAL-AUTH-013 says ten codes"
        _secret, codes = await enrol(mfa, user.id)
        assert len(codes) == 10
        assert {len(code) for code in codes} == {RECOVERY_CODE_LENGTH}
        assert len(set(codes)) == 10
        assert await mfa.is_enabled(user.id) is True
        status = await mfa.status(user.id)
        assert status.enabled_at is not None
        assert status.recovery_codes_remaining == 10

    @pytest.mark.asyncio
    async def test_restarting_enrolment_replaces_the_unconfirmed_secret(
        self, mfa: MfaService, user
    ) -> None:
        first = await mfa.begin_enrolment(user.id)
        second = await mfa.begin_enrolment(user.id)
        assert second.secret != first.secret
        with pytest.raises(ValidationError):
            await mfa.confirm_enrolment(user.id, code_for(first.secret))

    @pytest.mark.asyncio
    async def test_cannot_enrol_twice(self, mfa: MfaService, user) -> None:
        await enrol(mfa, user.id)
        with pytest.raises(ConflictError):
            await mfa.begin_enrolment(user.id)

    @pytest.mark.asyncio
    async def test_the_secret_is_not_stored_in_the_clear(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        secret, _codes = await enrol(mfa, user.id)
        # Raw SQL on purpose: reading through the ORM would hand back the
        # decrypted string and prove nothing about what is on disk.
        raw = await session.execute(text(f"SELECT totp_secret FROM {family_table('user_mfa')}"))
        stored = bytes(raw.scalar_one())
        assert secret.encode() not in stored
        assert stored[0] == FORMAT_AES_GCM


class TestVerification:
    @pytest.mark.asyncio
    async def test_the_current_code_is_accepted(self, mfa: MfaService, user) -> None:
        """Covers: KAL-AUTH-014"""
        secret, _codes = await enrol(mfa, user.id)
        # Enrolment consumed this step, so verify against the next one.
        assert await mfa.verify_code(user.id, code_for(secret, offset_steps=1)) is True

    @pytest.mark.asyncio
    async def test_a_code_one_step_behind_is_accepted_for_clock_drift(
        self, mfa: MfaService, user
    ) -> None:
        enrolment = await mfa.begin_enrolment(user.id)
        # Confirm with a code from two steps ahead so the drift window below
        # still lands above the consumed counter.
        await mfa.confirm_enrolment(user.id, code_for(enrolment.secret, offset_steps=-1))
        assert await mfa.verify_code(user.id, code_for(enrolment.secret)) is True

    @pytest.mark.asyncio
    async def test_a_code_far_outside_the_window_is_rejected(self, mfa: MfaService, user) -> None:
        secret, _codes = await enrol(mfa, user.id)
        assert await mfa.verify_code(user.id, code_for(secret, offset_steps=10)) is False

    @pytest.mark.asyncio
    async def test_the_same_code_cannot_be_used_twice(self, mfa: MfaService, user) -> None:
        """Covers: KAL-AUTH-014"""
        secret, _codes = await enrol(mfa, user.id)
        code = code_for(secret, offset_steps=1)
        assert await mfa.verify_code(user.id, code) is True
        assert await mfa.verify_code(user.id, code) is False

    @pytest.mark.asyncio
    async def test_nonsense_is_rejected_without_touching_the_counter(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        secret, _codes = await enrol(mfa, user.id)
        assert await mfa.verify_code(user.id, "not-a-code") is False
        assert await mfa.verify_code(user.id, code_for(secret, offset_steps=1)) is True

    @pytest.mark.asyncio
    async def test_an_unconfirmed_enrolment_never_verifies(self, mfa: MfaService, user) -> None:
        enrolment = await mfa.begin_enrolment(user.id)
        assert await mfa.verify_code(user.id, code_for(enrolment.secret)) is False

    @pytest.mark.asyncio
    async def test_a_user_without_mfa_never_verifies(self, mfa: MfaService, user) -> None:
        assert await mfa.verify_code(user.id, "123456") is False


class TestStepUpChallenge:
    """`verify_challenge` takes either kind of code, in one prompt."""

    @pytest.mark.asyncio
    async def test_a_totp_code_is_accepted(self, mfa: MfaService, user) -> None:
        secret, _codes = await enrol(mfa, user.id)
        assert await mfa.verify_challenge(user.id, code_for(secret, offset_steps=1)) is True

    @pytest.mark.asyncio
    async def test_a_totp_code_is_still_single_use(self, mfa: MfaService, user) -> None:
        secret, _codes = await enrol(mfa, user.id)
        code = code_for(secret, offset_steps=1)
        assert await mfa.verify_challenge(user.id, code) is True
        assert await mfa.verify_challenge(user.id, code) is False

    @pytest.mark.asyncio
    async def test_a_recovery_code_is_accepted_and_spent(self, mfa: MfaService, user) -> None:
        _secret, codes = await enrol(mfa, user.id)
        assert await mfa.verify_challenge(user.id, codes[0]) is True
        assert await mfa.verify_challenge(user.id, codes[0]) is False
        status = await mfa.status(user.id)
        assert status.recovery_codes_remaining == RECOVERY_CODE_COUNT - 1

    @pytest.mark.asyncio
    async def test_a_wrong_code_is_one_audit_row_not_two(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        """It is checked against both kinds, but it was one wrong answer."""
        await enrol(mfa, user.id)
        assert await mfa.verify_challenge(user.id, "000000") is False
        rows = (
            (
                await session.execute(
                    select(AuditLog).where(AuditLog.operation == "AUTH").order_by(AuditLog.id)
                )
            )
            .scalars()
            .all()
        )
        events = [json.loads(row.new_data or "{}")["event"] for row in rows]
        assert events.count("mfa_step_up_failure") == 1
        assert "mfa_failure" not in events

    @pytest.mark.asyncio
    async def test_a_user_without_mfa_never_passes(self, mfa: MfaService, user) -> None:
        assert await mfa.verify_challenge(user.id, "123456") is False


class TestTheAuditTrail:
    """Every refused code leaves a row saying which prompt refused it, and
    every change to the factor itself leaves one too — the ORM audit listener
    skips ``user_mfa``, so this service is the only thing that can."""

    async def _auth_events(self, session: AsyncSession) -> list[dict[str, object]]:
        # Ordered explicitly: several of these assertions are about the
        # sequence, and a SELECT without ORDER BY is free to hand rows back
        # in any order — postgres does, once the table has seen enough
        # traffic for the heap layout to stop matching insertion order.
        rows = (
            (
                await session.execute(
                    select(AuditLog).where(AuditLog.operation == "AUTH").order_by(AuditLog.id)
                )
            )
            .scalars()
            .all()
        )
        return [json.loads(row.new_data or "{}") for row in rows]

    @pytest.mark.asyncio
    async def test_a_wrong_code_at_the_login_prompt(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        await enrol(mfa, user.id)
        assert await mfa.verify_code(user.id, "000000") is False
        events = await self._auth_events(session)
        assert {"event": "mfa_failure", "username": SUITE_EMAIL, "success": False} in events

    @pytest.mark.asyncio
    async def test_a_wrong_recovery_code_at_the_login_prompt(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        await enrol(mfa, user.id)
        assert await mfa.consume_recovery_code(user.id, "ZZZZZZZZZZ") is False
        events = await self._auth_events(session)
        assert [e["event"] for e in events].count("mfa_failure") == 1

    @pytest.mark.asyncio
    async def test_a_wrong_code_during_enrolment(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        await mfa.begin_enrolment(user.id)
        with pytest.raises(ValidationError):
            await mfa.confirm_enrolment(user.id, "000000")
        assert "mfa_enrol_failure" in [e["event"] for e in await self._auth_events(session)]

    @pytest.mark.asyncio
    async def test_a_wrong_answer_in_the_turn_off_dialog(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        await enrol(mfa, user.id)
        with pytest.raises(ValidationError):
            await mfa.disable(user.id, password="wrong-password", code="000000")
        assert "mfa_disable_failure" in [e["event"] for e in await self._auth_events(session)]

    @pytest.mark.asyncio
    async def test_a_right_code_leaves_no_failure_behind(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        secret, _codes = await enrol(mfa, user.id)
        assert await mfa.verify_code(user.id, code_for(secret, offset_steps=1)) is True
        events = await self._auth_events(session)
        assert [e for e in events if not e["success"]] == []
        assert {"event": "mfa_verified", "username": SUITE_EMAIL, "success": True} in events

    @pytest.mark.asyncio
    async def test_a_step_up_says_which_prompt_was_satisfied(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        """A step-up unlocks minting a token that outlives the session, and a
        recovery code spent here is crossed off for good — neither should look
        in the log like an ordinary sign-in, or like nothing at all."""
        _secret, codes = await enrol(mfa, user.id)
        assert await mfa.verify_challenge(user.id, codes[0]) is True

        events = [e for e in await self._auth_events(session) if e["success"]]
        assert [e["event"] for e in events] == ["mfa_enabled", "mfa_step_up"]

    @pytest.mark.asyncio
    async def test_the_whole_life_of_a_factor_is_on_the_record(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        """``user_mfa`` is skipped by the ORM audit listener, so if the service
        does not write these rows nothing else will, and turning the factor off
        — the step a thief at a signed-in browser needs — leaves no trace."""
        # One code per step, and the drift window is one step wide: the
        # recovery code is what gets a second sign-in out of this test without
        # sleeping thirty seconds for a counter the enrolment has not spent.
        secret, codes = await enrol(mfa, user.id)
        assert await mfa.consume_recovery_code(user.id, codes[0]) is True
        # A reissue inside the step-up window raises no dialog, so if this
        # did not write its own row the whole act — ten codes invalidated,
        # ten handed over — would be missing from the log.
        await mfa.regenerate_recovery_codes(user.id, mfa_verified_at=datetime.now(UTC))
        await mfa.disable(user.id, password=PASSWORD, code=code_for(secret, offset_steps=1))

        events = [e for e in await self._auth_events(session) if e["success"]]
        assert [e["event"] for e in events] == [
            "mfa_enabled",
            "mfa_verified",
            "mfa_recovery_reissued",
            "mfa_disabled",
        ]
        assert {e["username"] for e in events} == {user.username}


class TestRecoveryCodes:
    @pytest.mark.asyncio
    async def test_a_recovery_code_works_once(self, mfa: MfaService, user) -> None:
        """Covers: KAL-AUTH-015"""
        _secret, codes = await enrol(mfa, user.id)
        assert await mfa.consume_recovery_code(user.id, codes[0]) is True
        assert await mfa.consume_recovery_code(user.id, codes[0]) is False
        status = await mfa.status(user.id)
        assert status.recovery_codes_remaining == RECOVERY_CODE_COUNT - 1

    @pytest.mark.asyncio
    async def test_spacing_and_case_do_not_matter(self, mfa: MfaService, user) -> None:
        _secret, codes = await enrol(mfa, user.id)
        typed = f" {codes[0][:5].lower()}-{codes[0][5:].lower()} "
        assert await mfa.consume_recovery_code(user.id, typed) is True

    @pytest.mark.parametrize(
        "typed",
        [
            # `str.isdigit()` and `str.isalnum()` are both True for these, and
            # `secrets.compare_digest` raises `TypeError` on a non-ASCII str —
            # so before the normaliser dropped them, typing one at the code
            # prompt was a 500, not a refusal.
            "\u0663\u0663\u0663\u0663\u0663\u0663",  # Arabic-Indic digits
            "\u00b2\u00b2\u00b2\u00b2\u00b2\u00b2",  # superscript twos
            "\uff11\uff12\uff13\uff14\uff15\uff16",  # fullwidth digits
            "123456\u0663",
        ],
    )
    @pytest.mark.asyncio
    async def test_a_code_that_is_not_ascii_is_refused_not_raised(
        self, mfa: MfaService, user, typed: str
    ) -> None:
        await enrol(mfa, user.id)
        assert await mfa.verify_code(user.id, typed) is False
        assert await mfa.verify_challenge(user.id, typed) is False
        assert await mfa.consume_recovery_code(user.id, typed) is False

    @pytest.mark.asyncio
    async def test_the_stored_list_holds_hashes_not_codes(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        _secret, codes = await enrol(mfa, user.id)
        row = (await session.execute(select(UserMfa))).scalar_one()
        stored = json.loads(row.recovery_codes_hash)
        assert len(stored) == RECOVERY_CODE_COUNT
        assert all(item.startswith("$argon2") for item in stored)
        assert not any(code in row.recovery_codes_hash for code in codes)

    @pytest.mark.asyncio
    async def test_regenerating_invalidates_the_old_set(self, mfa: MfaService, user) -> None:
        _secret, codes = await enrol(mfa, user.id)
        fresh = await mfa.regenerate_recovery_codes(user.id, mfa_verified_at=datetime.now(UTC))
        assert set(fresh).isdisjoint(codes)
        assert await mfa.consume_recovery_code(user.id, codes[0]) is False
        assert await mfa.consume_recovery_code(user.id, fresh[0]) is True

    @pytest.mark.asyncio
    async def test_recovery_codes_need_mfa_to_be_on(self, mfa: MfaService, user) -> None:
        with pytest.raises(ValidationError):
            await mfa.regenerate_recovery_codes(user.id, mfa_verified_at=datetime.now(UTC))

    @pytest.mark.asyncio
    async def test_reissuing_needs_a_fresh_code(self, mfa: MfaService, user) -> None:
        """Ten fresh codes are ten fresh ways past the factor."""
        _secret, codes = await enrol(mfa, user.id)
        with pytest.raises(ValidationError):
            await mfa.regenerate_recovery_codes(user.id)
        stale = datetime.now(UTC) - timedelta(minutes=STEP_UP_WINDOW_MINUTES + 1)
        with pytest.raises(ValidationError):
            await mfa.regenerate_recovery_codes(user.id, mfa_verified_at=stale)
        # Nothing was reissued, so the codes handed out at enrolment still work.
        assert await mfa.consume_recovery_code(user.id, codes[0]) is True


class TestDisable:
    @pytest.mark.asyncio
    async def test_a_wrong_password_spends_nothing(self, mfa: MfaService, user) -> None:
        """Both halves are weighed, but a failed attempt must not cost a code.

        The check runs the recovery-code comparison whatever the password was
        — that is what stops the timing from betraying the password — so the
        code it matched has to survive the refusal.
        """
        _secret, codes = await enrol(mfa, user.id)
        with pytest.raises(ValidationError):
            await mfa.disable(user.id, password="wrong-password", code=codes[0])
        status = await mfa.status(user.id)
        assert status.recovery_codes_remaining == RECOVERY_CODE_COUNT
        assert await mfa.consume_recovery_code(user.id, codes[0]) is True

    @pytest.mark.asyncio
    async def test_the_same_sentence_for_either_half(self, mfa: MfaService, user) -> None:
        """Telling them apart would make this dialog a password oracle."""
        secret, _codes = await enrol(mfa, user.id)
        with pytest.raises(ValidationError) as wrong_password:
            await mfa.disable(
                user.id,
                password="wrong-password",
                code=code_for(secret, offset_steps=1),
            )
        with pytest.raises(ValidationError) as wrong_code:
            await mfa.disable(user.id, password=PASSWORD, code="000000")
        assert wrong_password.value.message == wrong_code.value.message

    @pytest.mark.asyncio
    async def test_disabling_what_is_not_on_is_a_conflict_not_a_bad_credential(
        self, mfa: MfaService, user
    ) -> None:
        """A stale dialog is not a wrong guess, and must not count as one."""
        with pytest.raises(ConflictError):
            await mfa.disable(user.id, password=PASSWORD, code="000000")

    @pytest.mark.asyncio
    async def test_disable_needs_the_password(self, mfa: MfaService, user) -> None:
        secret, _codes = await enrol(mfa, user.id)
        with pytest.raises(ValidationError):
            await mfa.disable(
                user.id,
                password="wrong-password",
                code=code_for(secret, offset_steps=1),
            )
        assert await mfa.is_enabled(user.id) is True

    @pytest.mark.asyncio
    async def test_disable_needs_a_code(self, mfa: MfaService, user) -> None:
        await enrol(mfa, user.id)
        with pytest.raises(ValidationError):
            await mfa.disable(user.id, password=PASSWORD, code="000000")
        assert await mfa.is_enabled(user.id) is True

    @pytest.mark.asyncio
    async def test_password_and_code_turn_it_off(self, mfa: MfaService, user) -> None:
        secret, _codes = await enrol(mfa, user.id)
        await mfa.disable(user.id, password=PASSWORD, code=code_for(secret, offset_steps=1))
        assert await mfa.is_enabled(user.id) is False

    @pytest.mark.asyncio
    async def test_a_recovery_code_also_turns_it_off(self, mfa: MfaService, user) -> None:
        _secret, codes = await enrol(mfa, user.id)
        await mfa.disable(user.id, password=PASSWORD, code=codes[3])
        assert await mfa.is_enabled(user.id) is False

    @pytest.mark.asyncio
    async def test_disable_all_clears_every_enrolment(self, mfa: MfaService, user) -> None:
        await enrol(mfa, user.id)
        assert await mfa.disable_all() == 1
        assert await mfa.is_enabled(user.id) is False

    @pytest.mark.asyncio
    async def test_disable_all_leaves_a_trace(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        """It is the one removal nobody had to prove anything to make."""
        await enrol(mfa, user.id)
        await mfa.disable_all()
        rows = (
            (
                await session.execute(
                    select(AuditLog).where(AuditLog.operation == "AUTH").order_by(AuditLog.id)
                )
            )
            .scalars()
            .all()
        )
        events = [json.loads(row.new_data or "{}") for row in rows]
        assert {"event": "mfa_disabled_cli", "username": SUITE_EMAIL, "success": True} in events

    @pytest.mark.asyncio
    async def test_disable_all_on_an_empty_table_is_quiet(
        self, mfa: MfaService, session: AsyncSession
    ) -> None:
        assert await mfa.disable_all() == 0
        rows = (await session.execute(select(AuditLog).order_by(AuditLog.id))).scalars().all()
        assert rows == []


@pytest_asyncio.fixture
async def abandoned_enrolment(mfa: MfaService, session: AsyncSession, user) -> int:
    """An unconfirmed enrolment, written while the key still worked."""
    user_id = int(user.id)
    await mfa.begin_enrolment(user_id)
    session.expunge_all()
    return user_id


@pytest_asyncio.fixture
async def enrolled_user_id(mfa: MfaService, session: AsyncSession, user) -> int:
    """A confirmed enrolment, written while the key still worked.

    The id is taken before anything is detached: once the identity map is
    cleared, reading it back would be IO in a place that cannot do IO.
    """
    user_id = int(user.id)
    await enrol(mfa, user_id)
    session.expunge_all()
    return user_id


class TestAfterAKeyRotation:
    """What still has to work when no secret in the table can be decrypted.

    `SECURITY.md` points a locked-out self-hoster at
    `kaleta --reset-password --disable-mfa`. If any of this decrypted the
    secret to do its job, that door would be shut too.
    """

    @pytest.fixture
    def rotated(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(types_mod, "_key_source", lambda: b"a-different-key-" + b"x" * 16)

    @pytest.mark.asyncio
    async def test_reading_the_secret_really_does_fail(
        self, mfa: MfaService, enrolled_user_id: int, rotated: None
    ) -> None:
        with pytest.raises(EncryptionError):
            await mfa.verify_code(enrolled_user_id, "000000")

    @pytest.mark.asyncio
    async def test_an_abandoned_enrolment_does_not_block_a_new_one(
        self, mfa: MfaService, abandoned_enrolment: int, rotated: None
    ) -> None:
        """A QR left in a closed tab must not become a permanent blockage.

        There is no enabled factor in this case, so nothing points the owner
        at the CLI — the Set up button simply has to keep working.
        """
        enrolment = await mfa.begin_enrolment(abandoned_enrolment)
        assert enrolment.secret

    @pytest.mark.asyncio
    async def test_the_login_still_knows_the_factor_is_on(
        self, mfa: MfaService, enrolled_user_id: int, rotated: None
    ) -> None:
        """Otherwise the password step itself would fail, for everybody."""
        assert await mfa.is_enabled(enrolled_user_id) is True

    @pytest.mark.asyncio
    async def test_the_settings_card_still_renders(
        self, mfa: MfaService, enrolled_user_id: int, rotated: None
    ) -> None:
        status = await mfa.status(enrolled_user_id)
        assert status.enabled is True
        assert status.recovery_codes_remaining == RECOVERY_CODE_COUNT

    @pytest.mark.asyncio
    async def test_the_escape_hatch_still_opens(
        self, mfa: MfaService, enrolled_user_id: int, rotated: None
    ) -> None:
        assert await mfa.disable_all() == 1
        assert await mfa.is_enabled(enrolled_user_id) is False

    @pytest.mark.asyncio
    async def test_an_enabled_factor_still_refuses_a_second_enrolment(
        self, mfa: MfaService, enrolled_user_id: int, rotated: None
    ) -> None:
        """The refusal is about state, and must not need the secret to say so."""
        with pytest.raises(ConflictError):
            await mfa.begin_enrolment(enrolled_user_id)


class TestNormaliseCode:
    def test_spaces_dashes_and_case_are_stripped(self) -> None:
        assert normalise_code(" abc-de 123 ") == "ABCDE123"


class TestConcurrentSubmits:
    """Two callers holding one code. The database decides, not a read-then-write.

    Staged with a stale snapshot rather than a second session — see
    `stale_snapshot` for why two sessions is both unfaithful and, under
    postgres, unworkable.
    """

    @pytest.mark.asyncio
    async def test_one_totp_step_cannot_be_claimed_twice(self, mfa: MfaService, user) -> None:
        secret, _codes = await enrol(mfa, user.id)
        code = code_for(secret, offset_steps=1)

        row = await mfa._row(user.id)
        assert row is not None
        loser = stale_snapshot(row)

        counter = mfa._matching_counter(row, code)
        assert counter is not None
        assert mfa._matching_counter(loser, code) == counter

        assert await mfa._claim_counter(row, counter) is True
        assert await mfa._claim_counter(loser, counter) is False

    @pytest.mark.asyncio
    async def test_one_recovery_code_cannot_be_spent_twice(self, mfa: MfaService, user) -> None:
        _secret, codes = await enrol(mfa, user.id)

        row = await mfa._row(user.id)
        assert row is not None
        loser = stale_snapshot(row)

        index = mfa._find_recovery_code(row, codes[0])
        assert index is not None
        assert mfa._find_recovery_code(loser, codes[0]) == index

        assert await mfa._remove_recovery_code(row, index) is True
        assert await mfa._remove_recovery_code(loser, index) is False

        status = await mfa.status(user.id)
        assert status.recovery_codes_remaining == RECOVERY_CODE_COUNT - 1

    # The two above pin the conditional UPDATE by driving it directly. The two
    # below ask the same question of the public methods, so that moving the
    # claim back inside them as a read-then-write would be caught here even
    # though the primitives above still passed.

    @pytest.mark.asyncio
    async def test_the_login_prompt_itself_admits_one_of_two(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        secret, _codes = await enrol(mfa, user.id)
        code = code_for(secret, offset_steps=1)

        row = await mfa._row(user.id)
        assert row is not None
        loser = MfaService(session)
        reading_stale(loser, stale_snapshot(row))

        assert await mfa.verify_code(user.id, code) is True
        assert await loser.verify_code(user.id, code) is False

    @pytest.mark.asyncio
    async def test_the_recovery_field_itself_admits_one_of_two(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        _secret, codes = await enrol(mfa, user.id)

        row = await mfa._row(user.id)
        assert row is not None
        loser = MfaService(session)
        reading_stale(loser, stale_snapshot(row))

        assert await mfa.consume_recovery_code(user.id, codes[0]) is True
        assert await loser.consume_recovery_code(user.id, codes[0]) is False

        status = await mfa.status(user.id)
        assert status.recovery_codes_remaining == RECOVERY_CODE_COUNT - 1

    @pytest.mark.asyncio
    async def test_two_tabs_cannot_both_turn_it_off(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        """The loser gets the module's conflict, not a `StaleDataError` out of
        the unit of work that the dialog has no arm for."""
        secret, _codes = await enrol(mfa, user.id)
        code = code_for(secret, offset_steps=1)

        # The loser reads the row before the winner deletes it, which is the
        # only shape in which the conditional DELETE is the thing doing the
        # work rather than the `_row() is None` guard above it.
        row = await mfa._row(user.id)
        assert row is not None
        loser = MfaService(session)
        reading_stale(loser, stale_snapshot(row))

        await mfa.disable(user.id, password=PASSWORD, code=code)
        with pytest.raises(ConflictError):
            await loser.disable(user.id, password=PASSWORD, code=code)

        assert await mfa.is_enabled(user.id) is False


class TestAnAbandonedSetup:
    """A secret committed before the QR was shown, and then walked away from."""

    @pytest.mark.asyncio
    async def test_the_pending_row_goes(self, mfa: MfaService, session: AsyncSession, user) -> None:
        await mfa.begin_enrolment(user.id)
        assert await mfa.abandon_enrolment(user.id) is True
        assert (await session.execute(select(UserMfa))).scalars().all() == []

    @pytest.mark.asyncio
    async def test_a_confirmed_factor_does_not(self, mfa: MfaService, user) -> None:
        """A confirmation landing between the cancel and the cleanup wins."""
        await enrol(mfa, user.id)
        assert await mfa.abandon_enrolment(user.id) is False
        assert await mfa.is_enabled(user.id) is True

    @pytest.mark.asyncio
    async def test_nothing_to_abandon_is_not_an_error(self, mfa: MfaService, user) -> None:
        assert await mfa.abandon_enrolment(user.id) is False

    @pytest.mark.asyncio
    async def test_the_cli_no_longer_counts_it(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        """`--disable-mfa` reports factors that were on, not rows it deleted —
        and the audit trail agrees with the count about what a factor is."""
        await mfa.begin_enrolment(user.id)
        assert await mfa.disable_all() == 0
        assert await mfa.is_enabled(user.id) is False
        events = (
            (
                await session.execute(
                    select(AuditLog).where(AuditLog.operation == "AUTH").order_by(AuditLog.id)
                )
            )
            .scalars()
            .all()
        )
        assert [json.loads(e.new_data or "{}")["event"] for e in events] == []

    @pytest.mark.asyncio
    async def test_a_confirmed_one_is_counted_and_recorded(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        await enrol(mfa, user.id)
        assert await mfa.disable_all() == 1
        events = (
            (
                await session.execute(
                    select(AuditLog).where(AuditLog.operation == "AUTH").order_by(AuditLog.id)
                )
            )
            .scalars()
            .all()
        )
        assert "mfa_disabled_cli" in [json.loads(e.new_data or "{}")["event"] for e in events]


class TestConfirmingIsAClaim:
    """Two tabs confirming one pending enrolment. Only one set of codes is real."""

    @pytest.mark.asyncio
    async def test_the_second_confirmation_loses(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        enrolment = await mfa.begin_enrolment(user.id)
        code = code_for(enrolment.secret)

        row = await mfa._row(user.id)
        assert row is not None
        loser = MfaService(session)
        reading_stale(loser, stale_snapshot(row))

        codes = await mfa.confirm_enrolment(user.id, code)
        with pytest.raises(ConflictError):
            await loser.confirm_enrolment(user.id, code)

        # The codes the winning tab showed its user are the ones that work.
        assert await mfa.consume_recovery_code(user.id, codes[0]) is True


class TestReissuingIsAClaimToo:
    @pytest.mark.asyncio
    async def test_the_second_reissue_loses(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        """Both tabs would otherwise show ten codes and only one set would work."""
        await enrol(mfa, user.id)
        fresh = datetime.now(UTC)

        # The loser read the set before the winner replaced it — the race.
        row = await mfa._row(user.id)
        assert row is not None
        loser = MfaService(session)
        reading_stale(loser, stale_snapshot(row))

        codes = await mfa.regenerate_recovery_codes(user.id, mfa_verified_at=fresh)
        with pytest.raises(ConflictError):
            await loser.regenerate_recovery_codes(user.id, mfa_verified_at=fresh)

        assert await mfa.consume_recovery_code(user.id, codes[0]) is True

    @pytest.mark.asyncio
    async def test_a_new_secret_cannot_gut_a_confirmed_factor(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        """Set up racing a confirm would leave the factor on, with no way in."""
        enrolment = await mfa.begin_enrolment(user.id)
        code = code_for(enrolment.secret)

        # The loser read the row while it was still unconfirmed.
        row = await mfa._row(user.id)
        assert row is not None and row.enabled_at is None
        loser = MfaService(session)
        reading_stale(loser, stale_snapshot(row))

        codes = await mfa.confirm_enrolment(user.id, code)
        with pytest.raises(ConflictError):
            await loser.begin_enrolment(user.id)

        assert await mfa.is_enabled(user.id) is True
        assert await mfa.consume_recovery_code(user.id, codes[0]) is True


class TestCredentialChangesRevokeSessions:
    """Every change to the second factor signs the account's other browsers out.

    Covers: KAL-AUTH-035
    """

    @staticmethod
    async def watermark(session: AsyncSession, user_id: int) -> datetime | None:
        return await AuthService(session).sessions_valid_from(user_id)

    @pytest.mark.asyncio
    async def test_confirming_an_enrolment_revokes(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        before = datetime.now(UTC)
        await enrol(mfa, user.id)
        stamp = await self.watermark(session, user.id)
        assert stamp is not None and stamp >= before

    @pytest.mark.asyncio
    async def test_a_wrong_enrolment_code_does_not(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        await mfa.begin_enrolment(user.id)
        with pytest.raises(ValidationError):
            await mfa.confirm_enrolment(user.id, "000000")
        assert await self.watermark(session, user.id) is None

    @pytest.mark.asyncio
    async def test_reissuing_recovery_codes_revokes(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        await enrol(mfa, user.id)
        before = datetime.now(UTC)
        await mfa.regenerate_recovery_codes(user.id, mfa_verified_at=datetime.now(UTC))
        stamp = await self.watermark(session, user.id)
        assert stamp is not None and stamp >= before

    @pytest.mark.asyncio
    async def test_disabling_revokes(self, mfa: MfaService, session: AsyncSession, user) -> None:
        secret, _codes = await enrol(mfa, user.id)
        before = datetime.now(UTC)
        await mfa.disable(user.id, password=PASSWORD, code=code_for(secret, offset_steps=1))
        stamp = await self.watermark(session, user.id)
        assert stamp is not None and stamp >= before

    @pytest.mark.asyncio
    async def test_a_refused_disable_does_not(
        self, mfa: MfaService, session: AsyncSession, user
    ) -> None:
        _secret, codes = await enrol(mfa, user.id)
        enrolled = await self.watermark(session, user.id)
        with pytest.raises(ValidationError):
            await mfa.disable(user.id, password="wrong-password", code=codes[0])
        assert await self.watermark(session, user.id) == enrolled

    @pytest.mark.asyncio
    async def test_disable_all_revokes(self, mfa: MfaService, session: AsyncSession, user) -> None:
        await enrol(mfa, user.id)
        before = datetime.now(UTC)
        assert await mfa.disable_all() == 1
        stamp = await self.watermark(session, user.id)
        assert stamp is not None and stamp >= before


class TestArgon2RunsOffTheEventLoop:
    """The deliberately slow argon2 work no longer blocks the single event loop.

    The behaviour of these three methods is pinned by the suites above; these
    tests pin only that each routes its argon2 through ``asyncio.to_thread`` —
    so the one-process app keeps serving while it runs — and that the hashes
    the worker produces still verify.
    """

    @pytest.fixture
    def thread_spy(self, monkeypatch: pytest.MonkeyPatch) -> list[str]:
        """Record which callables are dispatched to a worker thread, still
        running them for real so results are unchanged."""
        import asyncio

        from kaleta.services import mfa_service as mfa_module

        real_to_thread = asyncio.to_thread
        seen: list[str] = []

        async def _spy(func: object, /, *args: object, **kwargs: object) -> object:
            seen.append(getattr(func, "__name__", repr(func)))
            return await real_to_thread(func, *args, **kwargs)  # type: ignore[arg-type]

        monkeypatch.setattr(mfa_module.asyncio, "to_thread", _spy)
        return seen

    @pytest.mark.asyncio
    async def test_confirm_enrolment_hashes_off_the_loop(
        self, mfa: MfaService, user, thread_spy: list[str]
    ) -> None:
        enrolment = await mfa.begin_enrolment(user.id)
        codes = await mfa.confirm_enrolment(user.id, code_for(enrolment.secret))
        assert "_hash_recovery_codes" in thread_spy
        # The codes the worker produced are the ones that work.
        assert await mfa.consume_recovery_code(user.id, codes[0]) is True

    @pytest.mark.asyncio
    async def test_regenerate_hashes_off_the_loop(
        self, mfa: MfaService, user, thread_spy: list[str]
    ) -> None:
        await enrol(mfa, user.id)
        thread_spy.clear()
        fresh = await mfa.regenerate_recovery_codes(user.id, mfa_verified_at=datetime.now(UTC))
        assert thread_spy.count("_hash_recovery_codes") == 1
        assert await mfa.consume_recovery_code(user.id, fresh[0]) is True

    @pytest.mark.asyncio
    async def test_disable_verifies_the_recovery_code_off_the_loop(
        self, mfa: MfaService, user, thread_spy: list[str]
    ) -> None:
        _secret, codes = await enrol(mfa, user.id)
        thread_spy.clear()
        await mfa.disable(user.id, password=PASSWORD, code=codes[2])
        assert "_match_recovery_hash" in thread_spy
        assert await mfa.is_enabled(user.id) is False

    @pytest.mark.asyncio
    async def test_a_step_up_spends_a_recovery_code_off_the_loop(
        self, mfa: MfaService, user, thread_spy: list[str]
    ) -> None:
        """``verify_challenge`` (``POST /session/step-up``) searches the codes in a worker."""
        _secret, codes = await enrol(mfa, user.id)
        thread_spy.clear()
        assert await mfa.verify_challenge(user.id, codes[4]) is True
        assert "_match_recovery_hash" in thread_spy

    @pytest.mark.asyncio
    async def test_a_mismatch_in_the_worker_is_still_the_same_typed_error(
        self, mfa: MfaService, user, thread_spy: list[str]
    ) -> None:
        """argon2 verify raises on mismatch; ``_verify_hash`` swallows it inside
        the worker exactly as before, so ``disable`` still answers with the one
        ``ValidationError`` and never a raw argon2 exception off the awaiter."""
        await enrol(mfa, user.id)
        thread_spy.clear()
        with pytest.raises(ValidationError):
            await mfa.disable(user.id, password=PASSWORD, code="ZZZZZZZZZZ")
        assert "_match_recovery_hash" in thread_spy
        assert await mfa.is_enabled(user.id) is True
