# SPDX-License-Identifier: AGPL-3.0-or-later
"""Two replicas' key rings, one Valkey: a bound unlock follows the browser, a lock follows it too.

Each "replica" is a ``KeyRing`` of its own with a ``RedisSharedUnlocks``
attached, as ``install_key_share`` attaches one at start-up. Against the server
at ``KALETA_REDIS_URL`` when that is set (the CI ``valkey`` job and
``./scripts/test_valkey.sh run``); otherwise both rings get clients of one
in-process fakeredis server, which is what two processes pointed at one
Valkey see.

Covers: KAL-ENC-012, KAL-ENC-013, KAL-ENC-014, KAL-ENC-015
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Generator

import fakeredis
import pytest
from redis import Redis
from redis.exceptions import ConnectionError as RedisConnectionError

from kaleta.auth.key_share import RedisSharedUnlocks
from kaleta.crypto import DataKey, KeyRing, generate_dek, tenant_member_ref
from kaleta.crypto.session_share import derive_pepper, new_share

TTL = 3600
NOW = 1_800_000_000.0
PEPPER = derive_pepper("an instance secret for the tests")
TENANT = 41
MEMBER = tenant_member_ref(TENANT, 7)
OTHER_MEMBER = tenant_member_ref(TENANT, 8)


@pytest.fixture
def client() -> Generator[Redis]:
    url = os.environ.get("KALETA_REDIS_URL")
    if url is None:
        yield fakeredis.FakeRedis(server=fakeredis.FakeServer())
        return
    real = Redis.from_url(url)
    yield real
    real.close()


@pytest.fixture
def session_key(client: Redis) -> Generator[str]:
    """A storage id of this test's own; its keys are removed afterwards."""
    key = f"it-{uuid.uuid4().hex}"
    yield key
    for name in client.scan_iter(match=f"kaleta:key*{key}*"):
        client.delete(name)
    client.delete(
        f"kaleta:keyepoch:tenant:{TENANT}",
        f"kaleta:keyepoch:member:{MEMBER}",
        f"kaleta:keyepoch:member:{OTHER_MEMBER}",
    )


def _replica(client: Redis) -> KeyRing:
    ring = KeyRing(lambda: float(TTL), epoch_cache_seconds=0)
    ring.attach_shared(RedisSharedUnlocks(client=client))
    return ring


@pytest.fixture
def replicas(client: Redis) -> tuple[KeyRing, KeyRing]:
    return _replica(client), _replica(client)


def _unlock(ring: KeyRing, session_key: str, member_ref: str = MEMBER) -> DataKey:
    data_key = DataKey(generate_dek(), version=3)
    ring.put(session_key, data_key, member_ref=member_ref, private_key=b"\x01" * 32)
    return data_key


def _bind(ring: KeyRing, session_key: str) -> bytes:
    share = new_share()
    assert ring.bind(session_key, share, PEPPER, ttl_seconds=TTL, now=NOW)
    return share


def test_a_bound_unlock_rebuilds_the_identical_key_on_the_other_replica(
    replicas: tuple[KeyRing, KeyRing], session_key: str
) -> None:
    """Covers: KAL-ENC-012"""
    a, b = replicas
    data_key = _unlock(a, session_key)
    share = _bind(a, session_key)

    assert b.get(session_key) is None
    rebuilt = b.rebuild(session_key, share, PEPPER, ttl_seconds=TTL, now=NOW + 60)
    assert rebuilt is not None
    assert rebuilt.data_key.dek == data_key.dek
    assert rebuilt.data_key.version == data_key.version
    assert rebuilt.member_ref == MEMBER
    assert rebuilt.private_key is None
    assert b.get(session_key) == rebuilt


def test_the_wrong_share_or_another_session_rebuilds_nothing(
    replicas: tuple[KeyRing, KeyRing], session_key: str
) -> None:
    """Covers: KAL-ENC-012"""
    a, b = replicas
    _unlock(a, session_key)
    share = _bind(a, session_key)

    assert b.rebuild(session_key, new_share(), PEPPER, ttl_seconds=TTL, now=NOW) is None
    assert b.rebuild(f"{session_key}-other", share, PEPPER, ttl_seconds=TTL, now=NOW) is None
    assert b.rebuild(session_key, share, PEPPER, ttl_seconds=TTL, now=NOW + TTL) is None


def test_the_valkey_entry_lives_no_longer_than_the_idle_limit(
    replicas: tuple[KeyRing, KeyRing], session_key: str, client: Redis
) -> None:
    """Covers: KAL-ENC-012"""
    a, _ = replicas
    _unlock(a, session_key)
    _bind(a, session_key)
    ttl = client.ttl(f"kaleta:keyshare:{session_key}")
    assert isinstance(ttl, int)
    assert 0 < ttl <= TTL


def test_locking_on_one_replica_denies_the_rebuild_on_the_other(
    replicas: tuple[KeyRing, KeyRing], session_key: str
) -> None:
    """Covers: KAL-ENC-013"""
    a, b = replicas
    _unlock(a, session_key)
    share = _bind(a, session_key)

    a.lock(session_key)
    assert b.rebuild(session_key, share, PEPPER, ttl_seconds=TTL, now=NOW) is None


def test_locking_on_one_replica_drops_the_others_unlock_in_memory(
    replicas: tuple[KeyRing, KeyRing], session_key: str
) -> None:
    """Covers: KAL-ENC-013"""
    a, b = replicas
    _unlock(a, session_key)
    share = _bind(a, session_key)
    assert b.rebuild(session_key, share, PEPPER, ttl_seconds=TTL, now=NOW) is not None

    b.lock(session_key)
    assert a.get(session_key) is None


def test_a_new_unlock_after_a_lock_is_not_held_locked(
    replicas: tuple[KeyRing, KeyRing], session_key: str
) -> None:
    """Covers: KAL-ENC-013"""
    a, b = replicas
    _unlock(a, session_key)
    a.lock(session_key)
    _unlock(b, session_key)
    assert b.get(session_key) is not None


def test_signing_out_everywhere_drops_the_members_unlock_on_every_replica(
    replicas: tuple[KeyRing, KeyRing], session_key: str
) -> None:
    """Covers: KAL-ENC-013"""
    a, b = replicas
    _unlock(a, session_key)
    share = _bind(a, session_key)
    assert b.rebuild(session_key, share, PEPPER, ttl_seconds=TTL, now=NOW) is not None
    other_session = f"{session_key}-member-8"
    _unlock(b, other_session, OTHER_MEMBER)

    a.lock_member(MEMBER)

    assert b.get(session_key) is None
    assert b.rebuild(session_key, share, PEPPER, ttl_seconds=TTL, now=NOW) is None
    assert b.get(other_session) is not None


def test_freezing_a_household_drops_its_unlocks_on_every_replica(
    replicas: tuple[KeyRing, KeyRing], session_key: str
) -> None:
    """Covers: KAL-ENC-014"""
    a, b = replicas
    other_session = f"{session_key}-member-8"
    _unlock(b, session_key)
    _unlock(b, other_session, OTHER_MEMBER)

    a.freeze(TENANT)

    assert b.get(session_key) is None
    assert b.get(other_session) is None


def test_re_keying_a_household_drops_the_old_key_on_other_replicas(
    replicas: tuple[KeyRing, KeyRing], session_key: str
) -> None:
    """Covers: KAL-ENC-014"""
    a, b = replicas
    rekeying_session = f"{session_key}-owner"
    _unlock(a, rekeying_session)
    _unlock(b, session_key)
    share = _bind(b, session_key)

    new_key = DataKey(generate_dek(), version=4)
    a.replace_data_key(TENANT, new_key)

    held = a.get(rekeying_session)
    assert held is not None
    assert held.data_key == new_key
    assert b.get(session_key) is None
    assert a.rebuild(session_key, share, PEPPER, ttl_seconds=TTL, now=NOW) is None


def test_without_a_shared_store_nothing_is_bound_or_rebuilt(session_key: str) -> None:
    """Covers: KAL-ENC-015"""
    alone = KeyRing(lambda: float(TTL), epoch_cache_seconds=0)
    other = KeyRing(lambda: float(TTL), epoch_cache_seconds=0)
    _unlock(alone, session_key)
    share = new_share()

    assert not alone.shares
    assert not alone.bind(session_key, share, PEPPER, ttl_seconds=TTL, now=NOW)
    assert other.rebuild(session_key, share, PEPPER, ttl_seconds=TTL, now=NOW) is None
    assert alone.get(session_key) is not None


class _UnreachableRedis:
    """Every command fails as a Valkey that is down does."""

    def __getattr__(self, name: str) -> object:
        def _fail(*_args: object, **_kwargs: object) -> object:
            raise RedisConnectionError("Valkey is down")

        return _fail


def test_an_unreachable_store_reads_as_locked(session_key: str) -> None:
    """Covers: KAL-ENC-015"""
    ring = KeyRing(lambda: float(TTL), epoch_cache_seconds=0)
    healthy = fakeredis.FakeRedis(server=fakeredis.FakeServer())
    shared = RedisSharedUnlocks(client=healthy)
    ring.attach_shared(shared)
    _unlock(ring, session_key)
    share = _bind(ring, session_key)

    shared._client = _UnreachableRedis()  # type: ignore[assignment]  # simulate an outage
    assert ring.get(session_key) is None
    assert ring.rebuild(session_key, share, PEPPER, ttl_seconds=TTL, now=NOW) is None
