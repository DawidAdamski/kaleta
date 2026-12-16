# SPDX-License-Identifier: AGPL-3.0-or-later
"""The passphrase path under load: a bounded pool of derivations, and limits on wrong guesses.

After a replica dies, its members unlock again at once; a flood of wrong
passphrases costs the same Argon2id work. The pool bounds the memory and lets
a burst drain several at a time; the limits bound how many guesses one member
or one address may spend.
"""

from __future__ import annotations

import asyncio
import threading
import time

import pytest

from kaleta.auth import unlock as unlock_mod
from kaleta.auth.login_rate_limit import LoginRateLimiter, MemoryStore
from kaleta.auth.unlock import (
    clear_unlock_failures,
    record_unlock_failure,
    unlock_wait_seconds,
)
from kaleta.crypto import tenant_member_ref
from kaleta.services import key_service
from kaleta.services.key_service import DERIVATION_POOL_SIZE

MEMBER = tenant_member_ref(5, 1)
OTHER_MEMBER = tenant_member_ref(5, 2)
CLIENT = "203.0.113.7"
OTHER_CLIENT = "198.51.100.9"


async def test_no_more_than_the_pool_size_of_derivations_run_at_once() -> None:
    active = 0
    peak = 0
    guard = threading.Lock()

    def derivation() -> None:
        nonlocal active, peak
        with guard:
            active += 1
            peak = max(peak, active)
        time.sleep(0.05)
        with guard:
            active -= 1

    await asyncio.gather(
        *(key_service._derive(derivation) for _ in range(3 * DERIVATION_POOL_SIZE))
    )

    assert DERIVATION_POOL_SIZE == 4
    assert peak <= DERIVATION_POOL_SIZE
    # Not one at a time any more: a burst after a failover drains in parallel.
    assert peak > 1


async def test_a_failed_derivation_gives_its_slot_back() -> None:
    def failing() -> None:
        msg = "wrong passphrase"
        raise ValueError(msg)

    for _ in range(DERIVATION_POOL_SIZE + 1):
        with pytest.raises(ValueError, match="wrong passphrase"):
            await key_service._derive(failing)
    assert await key_service._derive(lambda: "free") == "free"


@pytest.fixture
def limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fresh counters for each test, in memory."""
    monkeypatch.setattr(
        unlock_mod,
        "unlock_member_rate_limiter",
        LoginRateLimiter(max_failures=10, store=MemoryStore()),
    )
    monkeypatch.setattr(
        unlock_mod,
        "unlock_ip_rate_limiter",
        LoginRateLimiter(max_failures=30, store=MemoryStore()),
    )


@pytest.mark.usefixtures("limits")
def test_ten_wrong_passphrases_make_the_member_wait() -> None:
    for _ in range(9):
        assert record_unlock_failure(MEMBER, CLIENT) == 0
    assert record_unlock_failure(MEMBER, CLIENT) > 0

    assert unlock_wait_seconds(MEMBER, OTHER_CLIENT) > 0
    assert unlock_wait_seconds(OTHER_MEMBER, OTHER_CLIENT) == 0


@pytest.mark.usefixtures("limits")
def test_thirty_wrong_guesses_from_one_address_make_it_wait_for_every_member() -> None:
    members = [tenant_member_ref(9, n) for n in range(30)]
    for member in members[:-1]:
        assert record_unlock_failure(member, CLIENT) == 0
    assert record_unlock_failure(members[-1], CLIENT) > 0

    assert unlock_wait_seconds(OTHER_MEMBER, CLIENT) > 0
    assert unlock_wait_seconds(OTHER_MEMBER, OTHER_CLIENT) == 0


@pytest.mark.usefixtures("limits")
def test_the_right_passphrase_clears_the_members_count() -> None:
    for _ in range(9):
        record_unlock_failure(MEMBER, CLIENT)
    clear_unlock_failures(MEMBER)
    assert record_unlock_failure(MEMBER, OTHER_CLIENT) == 0
