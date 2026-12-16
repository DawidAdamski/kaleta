# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unlocked keys, in this process's memory only.

``KeyRing`` maps a session key (the browser's storage id) to what an unlock
produced: the account's data key and, for the owner, the member's private key
(kept because sealing the data key to a newcomer and re-keying need it).

Nothing here is ever written in the clear: not to ``app.storage.user`` (a
file or Redis), not to a log — ``__repr__`` of every object redacts its bytes.
Alone, a restart or a second replica that did not take the unlock sees every
session locked and asks for the passphrase again.

With a :class:`SharedUnlocks` attached (Valkey, ``session-key-share``), an
unlock can also be *bound*: its data key wrapped under a share only the
member's browser holds (``kaleta.crypto.session_share``), so another replica
can *rebuild* it when that browser comes back with the share. The shared store
also keeps two counters, a tenant's and a member's *epoch*; locking a member
out, freezing or re-keying a household bumps them, and every replica drops an
unlock filed under an older epoch — which is how a lock reaches every pod.

Entries expire after ``ttl_seconds`` (the session TTL), so a session the
browser abandoned does not keep its account's key in memory for ever.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Protocol

from kaleta.config import settings
from kaleta.crypto.keys import (
    KdfParams,
    derive_index_key,
    derive_kek,
    generate_member_keys,
    new_salt,
    open_sealed,
    public_key_of,
    seal,
    unwrap_private_key,
    wrap_private_key,
)
from kaleta.crypto.recovery import normalise_recovery_code
from kaleta.crypto.session_share import ShareBinding, WrappedKey, unwrap, wrap
from kaleta.exceptions import EncryptionError


@dataclass(frozen=True)
class DataKey:
    """An account's data key and the ``key_version`` its ciphertext header carries."""

    dek: bytes = field(repr=False)
    version: int = 1
    index_key: bytes = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if len(self.dek) != 32:
            msg = "A data key is 32 bytes."
            raise EncryptionError(msg)
        if not 0 <= self.version <= 255:
            msg = "A key version fits in one byte."
            raise EncryptionError(msg)
        object.__setattr__(self, "index_key", derive_index_key(self.dek))

    def __repr__(self) -> str:
        return f"DataKey(version={self.version}, dek=<redacted>)"


@dataclass(frozen=True)
class KeyMaterial:
    """One member's stored key block — the ``tenant_members`` key columns.

    Everything here is safe for the operator to hold: the public key, salts,
    KDF parameters and three ciphertexts that only the passphrase, the
    recovery code or the private key can open.
    """

    public_key: bytes
    private_key_wrapped: bytes
    private_key_salt: bytes
    kdf_params: str
    dek_sealed: bytes | None
    recovery_wrapped: bytes | None = None
    recovery_salt: bytes | None = None

    def __repr__(self) -> str:
        return (
            f"KeyMaterial(public_key={self.public_key.hex()[:16]}…, "
            f"recovery={'yes' if self.recovery_wrapped else 'no'}, "
            f"dek_sealed={'yes' if self.dek_sealed else 'no'})"
        )

    @property
    def has_recovery(self) -> bool:
        return self.recovery_wrapped is not None and self.recovery_salt is not None


def create_key_material(
    passphrase: str,
    *,
    dek: bytes | None,
    recovery_code: str | None,
    params: KdfParams | None = None,
) -> tuple[KeyMaterial, bytes]:
    """A new keypair wrapped under ``passphrase`` (and the recovery code), plus its private key.

    ``dek`` is sealed to the new public key when given — the first member of a
    new account. An invited member gets theirs sealed later, by the owner.
    """
    params = params or KdfParams()
    keys = generate_member_keys()
    salt = new_salt()
    wrapped = wrap_private_key(keys.private_key, derive_kek(passphrase, salt, params))
    material = KeyMaterial(
        public_key=keys.public_key,
        private_key_wrapped=wrapped,
        private_key_salt=salt,
        kdf_params=params.to_json(),
        dek_sealed=seal(dek, keys.public_key) if dek is not None else None,
    )
    if recovery_code is not None:
        material = with_recovery_code(material, keys.private_key, recovery_code)
    return material, keys.private_key


def with_recovery_code(material: KeyMaterial, private_key: bytes, code: str) -> KeyMaterial:
    """``material`` with its recovery wrap replaced by one under ``code``."""
    params = KdfParams.from_json(material.kdf_params)
    salt = new_salt()
    kek = derive_kek(normalise_recovery_code(code), salt, params)
    return replace(
        material,
        recovery_wrapped=wrap_private_key(private_key, kek),
        recovery_salt=salt,
    )


def with_passphrase(material: KeyMaterial, private_key: bytes, passphrase: str) -> KeyMaterial:
    """``material`` re-wrapped under a new passphrase; recovery wrap and sealed DEK untouched."""
    params = KdfParams.from_json(material.kdf_params)
    salt = new_salt()
    return replace(
        material,
        private_key_wrapped=wrap_private_key(private_key, derive_kek(passphrase, salt, params)),
        private_key_salt=salt,
    )


def open_private_key(material: KeyMaterial, passphrase: str) -> bytes:
    """The private key ``passphrase`` unwraps — ``EncryptionError`` for a wrong one."""
    params = KdfParams.from_json(material.kdf_params)
    kek = derive_kek(passphrase, material.private_key_salt, params)
    private_key = unwrap_private_key(material.private_key_wrapped, kek)
    _check_pair(private_key, material)
    return private_key


def open_with_recovery(material: KeyMaterial, code: str) -> bytes:
    if material.recovery_wrapped is None or material.recovery_salt is None:
        msg = "No recovery code was set up for this key."
        raise EncryptionError(msg)
    params = KdfParams.from_json(material.kdf_params)
    kek = derive_kek(normalise_recovery_code(code), material.recovery_salt, params)
    try:
        private_key = unwrap_private_key(material.recovery_wrapped, kek)
    except EncryptionError as exc:
        msg = "That recovery code does not open this key."
        raise EncryptionError(msg) from exc
    _check_pair(private_key, material)
    return private_key


def open_data_key(material: KeyMaterial, private_key: bytes, version: int) -> DataKey:
    if material.dek_sealed is None:
        msg = "No data key has been sealed to this member yet."
        raise EncryptionError(msg)
    return DataKey(dek=open_sealed(material.dek_sealed, private_key), version=version)


def _check_pair(private_key: bytes, material: KeyMaterial) -> None:
    if public_key_of(private_key) != material.public_key:
        msg = "The stored keys do not belong together."
        raise EncryptionError(msg)


def tenant_member_ref(tenant_id: int, user_id: int) -> str:
    """The ``member_ref`` of a hosted account's member."""
    return f"tenant:{tenant_id}:user:{user_id}"


def _tenant_of(member_ref: str) -> int | None:
    kind, _, rest = member_ref.partition(":")
    raw, _, _ = rest.partition(":")
    if kind != "tenant" or not raw.isdigit():
        return None
    return int(raw)


log = logging.getLogger(__name__)

#: ``(tenant epoch, member epoch)`` — see the module docstring.
Epochs = tuple[int, int]


class SharedUnlocksUnavailableError(EncryptionError):
    """The shared store could not be reached: a read fails closed (locked)."""


class SharedUnlocks(Protocol):
    """Where bound unlocks and the epochs live, shared by every replica (Valkey)."""

    def save(self, session_key: str, wrapped: WrappedKey, ttl_seconds: int) -> None: ...

    def load(self, session_key: str) -> WrappedKey | None: ...

    def delete(self, session_key: str) -> None: ...

    def epochs(self, tenant_id: int, member_ref: str) -> Epochs: ...

    def bump_tenant(self, tenant_id: int) -> None: ...

    def bump_member(self, member_ref: str) -> None: ...

    def state(self, tenant_id: int, member_ref: str, session_key: str) -> tuple[Epochs, bool]:
        """The epochs, and whether ``session_key`` was locked on some replica — one read."""
        ...

    def mark_locked(self, session_key: str, ttl_seconds: int) -> None: ...

    def clear_locked(self, session_key: str) -> None: ...


@dataclass(frozen=True)
class Unlocked:
    """What one unlocked session holds."""

    data_key: DataKey
    #: ``"tenant:<id>:user:<n>"`` — who unlocked, for
    #: ``lock_member`` and for bearer requests that ride on a member's unlock.
    member_ref: str
    private_key: bytes | None = field(default=None, repr=False)
    expires_at: float = 0.0
    #: The epochs this unlock was filed under, with a shared store attached.
    epochs: Epochs | None = None

    def __repr__(self) -> str:
        return f"Unlocked(member_ref={self.member_ref!r}, data_key=<redacted>)"


class KeyRing:
    def __init__(
        self,
        ttl_seconds: Callable[[], float],
        clock: Callable[[], float] = time.monotonic,
        *,
        epoch_cache_seconds: float = 1.0,
    ) -> None:
        self._ttl = ttl_seconds
        self._clock = clock
        self._entries: dict[str, Unlocked] = {}
        #: Families being re-keyed: their unlocks read as locked meanwhile.
        self._frozen: set[int] = set()
        self._lock = threading.Lock()
        self._shared: SharedUnlocks | None = None
        #: How long a replica trusts the epochs it last read: the most a lock
        #: on another replica takes to reach this one.
        self._epoch_cache_seconds = epoch_cache_seconds
        self._epoch_cache: dict[tuple[int, str], tuple[Epochs, float]] = {}
        self._state_cache: dict[str, tuple[Epochs, bool, float]] = {}

    # ── The shared store ─────────────────────────────────────────────────────

    def attach_shared(self, shared: SharedUnlocks | None) -> None:
        """Share bound unlocks and epochs with the other replicas (``None``: stop)."""
        with self._lock:
            self._shared = shared
            self._epoch_cache.clear()

    @property
    def shares(self) -> bool:
        return self._shared is not None

    def _current_epochs(self, member_ref: str) -> Epochs | None:
        """The shared epochs of ``member_ref``; ``None`` without a store or a tenant."""
        shared = self._shared
        tenant_id = _tenant_of(member_ref)
        if shared is None or tenant_id is None:
            return None
        key = (tenant_id, member_ref)
        now = self._clock()
        cached = self._epoch_cache.get(key)
        if cached is not None and now - cached[1] < self._epoch_cache_seconds:
            return cached[0]
        epochs = shared.epochs(tenant_id, member_ref)
        self._epoch_cache[key] = (epochs, now)
        return epochs

    def _is_stale(self, session_key: str, entry: Unlocked) -> bool:
        """Whether another replica locked, froze or re-keyed since ``entry`` was filed.

        One read of the shared store per session per ``epoch_cache_seconds``.
        Fails closed: an unreachable store reads as stale, so the session asks
        for the passphrase rather than outliving a lock it cannot hear of.
        """
        shared = self._shared
        tenant_id = _tenant_of(entry.member_ref)
        if shared is None or entry.epochs is None or tenant_id is None:
            return False
        now = self._clock()
        cached = self._state_cache.get(session_key)
        try:
            if cached is None or now - cached[2] >= self._epoch_cache_seconds:
                epochs, locked = shared.state(tenant_id, entry.member_ref, session_key)
                cached = (epochs, locked, now)
                self._state_cache[session_key] = cached
        except SharedUnlocksUnavailableError:
            log.warning("Shared key store unreachable: treating the unlock as locked")
            return True
        return cached[1] or cached[0] != entry.epochs

    def _forget_epochs(self, tenant_id: int | None = None) -> None:
        """Drop cached epochs (all, or one tenant's) after a local bump."""
        for key in list(self._epoch_cache):
            if tenant_id is None or key[0] == tenant_id:
                del self._epoch_cache[key]
        self._state_cache.clear()

    def __repr__(self) -> str:
        return f"KeyRing(sessions={self.count()})"

    def unlock(
        self,
        session_key: str,
        material: KeyMaterial,
        passphrase: str,
        *,
        member_ref: str,
        key_version: int,
        keep_private_key: bool = True,
    ) -> Unlocked:
        """Passphrase → KEK → private key → data key, held for ``session_key``."""
        private_key = open_private_key(material, passphrase)
        data_key = open_data_key(material, private_key, key_version)
        return self.put(
            session_key,
            data_key,
            member_ref=member_ref,
            private_key=private_key if keep_private_key else None,
        )

    def put(
        self,
        session_key: str,
        data_key: DataKey,
        *,
        member_ref: str,
        private_key: bytes | None = None,
        epochs: Epochs | None = None,
    ) -> Unlocked:
        ttl = self._ttl()
        expires = self._clock() + ttl if ttl > 0 else float("inf")
        entry = Unlocked(
            data_key=data_key,
            member_ref=member_ref,
            private_key=private_key,
            expires_at=expires,
            epochs=epochs if epochs is not None else self._fresh_epochs(member_ref),
        )
        with self._lock:
            self._entries[session_key] = entry
            self._state_cache.pop(session_key, None)
        if self._shared is not None and entry.epochs is not None:
            # A new unlock of a session that was locked earlier lifts that lock.
            self._shared.clear_locked(session_key)
        return entry

    def _fresh_epochs(self, member_ref: str) -> Epochs | None:
        """Read past the cache: a new unlock is filed under the epochs of now."""
        if self._shared is None:
            return None
        tenant_id = _tenant_of(member_ref)
        if tenant_id is None:
            return None
        self._forget_epochs(tenant_id)
        return self._current_epochs(member_ref)

    def get(self, session_key: str | None) -> Unlocked | None:
        if session_key is None:
            return None
        with self._lock:
            entry = self._entries.get(session_key)
            if entry is None:
                return None
            if entry.expires_at <= self._clock():
                del self._entries[session_key]
                return None
            if self._is_frozen(entry.member_ref):
                return None
            if self._is_stale(session_key, entry):
                del self._entries[session_key]
                return None
            return entry

    def for_member(self, member_ref: str) -> Unlocked | None:
        """Any live unlock of ``member_ref`` — what a bearer request rides on."""
        now = self._clock()
        with self._lock:
            for key, entry in list(self._entries.items()):
                if entry.expires_at <= now:
                    del self._entries[key]
                    continue
                if entry.member_ref == member_ref and not self._is_frozen(member_ref):
                    if self._is_stale(key, entry):
                        del self._entries[key]
                        continue
                    return entry
        return None

    def lock(self, session_key: str | None) -> None:
        """Forget ``session_key``'s unlock here and its bound key everywhere."""
        if session_key is None:
            return
        with self._lock:
            self._entries.pop(session_key, None)
            self._state_cache.pop(session_key, None)
        if self._shared is not None:
            self._shared.delete(session_key)
            # Another replica may hold this session's key in memory already.
            ttl = self._ttl()
            self._shared.mark_locked(session_key, int(ttl) if ttl > 0 else 24 * 3600)

    def lock_member(self, member_ref: str) -> int:
        """Drop every session ``member_ref`` unlocked; return how many here.

        With a shared store the member's epoch moves too, so every other
        replica drops that member's unlocks on its next look.
        """
        with self._lock:
            keys = [k for k, e in self._entries.items() if e.member_ref == member_ref]
            for key in keys:
                del self._entries[key]
            self._forget_epochs(_tenant_of(member_ref))
        if self._shared is not None:
            self._shared.bump_member(member_ref)
        return len(keys)

    # ── Binding and rebuilding (session-key-share) ───────────────────────────

    def bind(
        self,
        session_key: str,
        share: bytes,
        pepper: bytes,
        *,
        ttl_seconds: int,
        now: float,
    ) -> bool:
        """Wrap ``session_key``'s data key under ``share`` into the shared store.

        ``False`` (nothing written) without a store or without a live unlock of
        that session on this replica. ``now`` is wall-clock time: the expiry is
        bound into the wrapped key and checked by whichever replica unwraps it.
        """
        shared = self._shared
        entry = self.get(session_key)
        if shared is None or entry is None or entry.epochs is None:
            return False
        tenant_id = _tenant_of(entry.member_ref)
        if tenant_id is None:
            return False
        binding = ShareBinding(
            tenant_id=tenant_id,
            member_ref=entry.member_ref,
            session_key=session_key,
            key_version=entry.data_key.version,
            expires_at=now + ttl_seconds,
            tenant_epoch=entry.epochs[0],
            member_epoch=entry.epochs[1],
        )
        shared.save(session_key, wrap(entry.data_key.dek, share, pepper, binding), ttl_seconds)
        return True

    def rebuild(
        self,
        session_key: str,
        share: bytes,
        pepper: bytes,
        *,
        ttl_seconds: int,
        now: float,
    ) -> Unlocked | None:
        """``session_key``'s unlock from the shared store and the browser's ``share``.

        ``None`` — locked — for anything short of a bound key whose epochs are
        current, whose household is not being re-keyed here, and which ``share``
        opens. A rebuilt unlock holds no private key (the share wraps only the
        data key); approving and re-keying work from the data key. The entry is
        written back with a fresh expiry, so an active session keeps its bound
        key for the idle limit after its last failover, not after its unlock.
        """
        shared = self._shared
        if shared is None:
            return None
        try:
            wrapped = shared.load(session_key)
            if wrapped is None:
                return None
            b = wrapped.binding
            if self.is_frozen(b.tenant_id):
                return None
            self._forget_epochs(b.tenant_id)
            if self._current_epochs(b.member_ref) != (b.tenant_epoch, b.member_epoch):
                shared.delete(session_key)
                return None
            dek = unwrap(wrapped, share, pepper, now=now)
        except SharedUnlocksUnavailableError:
            log.warning("Shared key store unreachable: the session stays locked")
            return None
        except EncryptionError:
            return None
        data_key = DataKey(dek, version=b.key_version)
        entry = self.put(
            session_key,
            data_key,
            member_ref=b.member_ref,
            epochs=(b.tenant_epoch, b.member_epoch),
        )
        try:
            self.bind(session_key, share, pepper, ttl_seconds=ttl_seconds, now=now)
        except SharedUnlocksUnavailableError:
            log.warning("Shared key store unreachable: the bound key was not refreshed")
        return entry

    # ── Re-keying a household ────────────────────────────────────────────────

    def freeze(self, tenant_id: int) -> None:
        """Every unlock of ``tenant_id`` reads as locked until :meth:`thaw`.

        A page then sends its member to the passphrase prompt, and a request
        that opens a database session meanwhile finds no key to write under —
        so nothing new is written under the key being replaced.
        """
        with self._lock:
            self._frozen.add(tenant_id)
            self._forget_epochs(tenant_id)
        if self._shared is not None:
            # Other replicas do not see this process's freeze: the bumped epoch
            # makes them drop the household's unlocks for the re-key's duration.
            self._shared.bump_tenant(tenant_id)

    def thaw(self, tenant_id: int) -> None:
        with self._lock:
            self._frozen.discard(tenant_id)

    def is_frozen(self, tenant_id: int) -> bool:
        with self._lock:
            return tenant_id in self._frozen

    def replace_data_key(self, tenant_id: int, data_key: DataKey) -> int:
        """Give every live unlock of ``tenant_id`` the household's new key; return how many."""
        if self._shared is not None:
            # An unlock another replica filed under the old key is stale now.
            self._shared.bump_tenant(tenant_id)
        replaced = 0
        with self._lock:
            self._forget_epochs(tenant_id)
            for key, entry in list(self._entries.items()):
                if _tenant_of(entry.member_ref) == tenant_id:
                    epochs = (
                        self._current_epochs(entry.member_ref) if entry.epochs is not None else None
                    )
                    self._entries[key] = replace(entry, data_key=data_key, epochs=epochs)
                    replaced += 1
        return replaced

    def _is_frozen(self, member_ref: str) -> bool:
        """Under ``self._lock``."""
        return bool(self._frozen) and _tenant_of(member_ref) in self._frozen

    def move(self, old_key: str, new_key: str) -> None:
        """Carry an unlock across a session-id rotation."""
        with self._lock:
            entry = self._entries.pop(old_key, None)
            if entry is not None:
                self._entries[new_key] = entry

    def count(self) -> int:
        now = self._clock()
        with self._lock:
            return sum(1 for e in self._entries.values() if e.expires_at > now)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._frozen.clear()
            self._epoch_cache.clear()
            self._state_cache.clear()


def _session_ttl_seconds() -> float:
    return float(settings.session_ttl_hours) * 3600.0


#: The process's key ring.
key_ring = KeyRing(_session_ttl_seconds)
