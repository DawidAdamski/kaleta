# SPDX-License-Identifier: AGPL-3.0-or-later
"""The unlock page refuses guessing: what it says, and when it stops trying.

Drives the unlock page's own gatekeeping (``_wait_message`` before an attempt,
``_count_failure`` after a wrong one) against the limiters of
``kaleta.auth.unlock``, each test with fresh in-memory counters.

Covers: KAL-ENC-016
"""

from __future__ import annotations

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from kaleta.auth import unlock as unlock_mod
from kaleta.auth.login_rate_limit import LoginRateLimiter, MemoryStore
from kaleta.crypto import tenant_member_ref
from kaleta.i18n import t
from kaleta.views import unlock as unlock_view

MEMBER = tenant_member_ref(12, 1)
OTHER_MEMBER = tenant_member_ref(12, 2)
CLIENT = "203.0.113.20"
OTHER_CLIENT = "198.51.100.30"
WAIT_PREFIX = "Too many wrong attempts. Try again in "


@pytest.fixture(autouse=True)
def _fresh_limits(monkeypatch: pytest.MonkeyPatch) -> None:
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


def test_the_tenth_wrong_passphrase_makes_the_member_wait() -> None:
    """Covers: KAL-ENC-016"""
    for _ in range(9):
        assert unlock_view._count_failure(MEMBER, CLIENT) is None
        assert unlock_view._wait_message(MEMBER, CLIENT) is None
    said = unlock_view._count_failure(MEMBER, CLIENT)
    assert said is not None
    assert said.startswith(WAIT_PREFIX)
    assert said.endswith(" seconds.")
    # The next attempt is refused before it runs, with the same sentence.
    waiting = unlock_view._wait_message(MEMBER, CLIENT)
    assert waiting is not None
    assert waiting.startswith(WAIT_PREFIX)


def test_another_member_from_another_address_is_not_held_up() -> None:
    """Covers: KAL-ENC-016"""
    for _ in range(10):
        unlock_view._count_failure(MEMBER, CLIENT)
    assert unlock_view._wait_message(OTHER_MEMBER, OTHER_CLIENT) is None


def test_thirty_wrong_attempts_from_one_address_hold_every_member_there() -> None:
    """Covers: KAL-ENC-016"""
    for n in range(30):
        unlock_view._count_failure(tenant_member_ref(13, n), CLIENT)
    said = unlock_view._wait_message(OTHER_MEMBER, CLIENT)
    assert said is not None
    assert said.startswith(WAIT_PREFIX)


def test_an_unreachable_counter_tries_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Covers: KAL-ENC-016"""

    class _Down(MemoryStore):
        def locked_until(self, key: str) -> float:
            raise RedisConnectionError("Valkey is down")

    monkeypatch.setattr(
        unlock_mod,
        "unlock_member_rate_limiter",
        LoginRateLimiter(max_failures=10, store=_Down()),
    )
    assert unlock_view._wait_message(MEMBER, CLIENT) == t("common.rate_limit_unavailable")
