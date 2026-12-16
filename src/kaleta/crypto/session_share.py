# SPDX-License-Identifier: AGPL-3.0-or-later
"""A session's data key, wrapped under a share only the member's browser holds.

The session-key-share design (``docs/plans/session-key-share.md``): when a
member unlocks, the server makes a random *share*, sends it to the browser in a
cookie, and keeps only the data key wrapped under a key derived from that
share. Any replica that receives the cookie can unwrap the data key; without
the cookie nobody can — the operator holds the pepper, never the share.

Bytes in, bytes out, like the rest of this package: where the wrapped key is
kept (Valkey) and how the cookie reaches the browser are the caller's business.
"""

from __future__ import annotations

import base64
import binascii
import json
import secrets
from dataclasses import dataclass, field
from typing import Literal

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from kaleta.exceptions import EncryptionError

SHARE_BYTES = 32
_NONCE_BYTES = 12
_FORMAT = 1
_WRAP_INFO = b"kaleta/session-share/wrap/v1"
_PEPPER_INFO = b"kaleta/session-share/pepper/v1"

#: The cookie's name. ``__Host-`` makes the browser refuse it unless it is
#: ``Secure``, has ``Path=/`` and no ``Domain`` — so it is used exactly when the
#: session cookie is ``Secure`` too; a plain-http development run gets the bare name.
SECURE_COOKIE_NAME = "__Host-kaleta_key"
PLAIN_COOKIE_NAME = "kaleta_key"


def cookie_name(*, secure: bool) -> str:
    return SECURE_COOKIE_NAME if secure else PLAIN_COOKIE_NAME


@dataclass(frozen=True)
class CookieAttributes:
    """How the share cookie is set: HttpOnly, SameSite=Strict, ``Path=/``, no ``Domain``.

    A session cookie (no ``Max-Age``): the browser drops it when it closes, and
    the wrapped key it opens expires in Valkey with the session's idle limit.
    """

    secure: bool
    httponly: bool = True
    samesite: Literal["strict"] = "strict"
    path: str = "/"


def cookie_attributes(*, secure: bool) -> CookieAttributes:
    return CookieAttributes(secure=secure)


def new_share() -> bytes:
    return secrets.token_bytes(SHARE_BYTES)


def encode_share(share: bytes) -> str:
    return base64.urlsafe_b64encode(share).decode("ascii").rstrip("=")


def decode_share(value: str) -> bytes | None:
    """The share a cookie carries, or ``None`` when it is not one."""
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except (binascii.Error, ValueError):
        return None
    return raw if len(raw) == SHARE_BYTES else None


def derive_pepper(secret_key: str) -> bytes:
    """A pepper for the wrapping key, from the instance's ``KALETA_SECRET_KEY``.

    It helps only when the wrapped keys and the cookies leak without the app's
    secret (a Valkey dump next to an ingress log); the operator holds it, so it
    adds nothing against the operator — the share is what keeps them out.
    """
    return HKDF(algorithm=SHA256(), length=32, salt=None, info=_PEPPER_INFO).derive(
        secret_key.encode("utf-8")
    )


@dataclass(frozen=True)
class ShareBinding:
    """What a wrapped key is bound to: every field is authenticated, none is secret."""

    tenant_id: int
    member_ref: str
    session_key: str
    key_version: int
    expires_at: float
    tenant_epoch: int
    member_epoch: int

    def aad(self) -> bytes:
        return json.dumps(
            {
                "f": _FORMAT,
                "t": self.tenant_id,
                "m": self.member_ref,
                "s": self.session_key,
                "v": self.key_version,
                "x": round(self.expires_at, 3),
                "te": self.tenant_epoch,
                "me": self.member_epoch,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")


@dataclass(frozen=True)
class WrappedKey:
    """A data key under a share: the binding in the clear, the key sealed."""

    binding: ShareBinding
    ciphertext: bytes = field(repr=False)

    def __repr__(self) -> str:
        return (
            f"WrappedKey(member_ref={self.binding.member_ref!r}, "
            f"version={self.binding.key_version}, ciphertext=<redacted>)"
        )

    def to_json(self) -> str:
        b = self.binding
        return json.dumps(
            {
                "f": _FORMAT,
                "t": b.tenant_id,
                "m": b.member_ref,
                "v": b.key_version,
                "x": b.expires_at,
                "te": b.tenant_epoch,
                "me": b.member_epoch,
                "c": base64.b64encode(self.ciphertext).decode("ascii"),
            },
            separators=(",", ":"),
        )

    @classmethod
    def from_json(cls, raw: str | bytes, session_key: str) -> WrappedKey | None:
        """Parse a stored entry for ``session_key``; ``None`` when it is not one."""
        try:
            data = json.loads(raw)
            if data.get("f") != _FORMAT:
                return None
            binding = ShareBinding(
                tenant_id=int(data["t"]),
                member_ref=str(data["m"]),
                session_key=session_key,
                key_version=int(data["v"]),
                expires_at=float(data["x"]),
                tenant_epoch=int(data["te"]),
                member_epoch=int(data["me"]),
            )
            return cls(binding, base64.b64decode(data["c"], validate=True))
        except (ValueError, KeyError, TypeError, binascii.Error):
            return None


def _wrapping_key(share: bytes, pepper: bytes) -> bytes:
    if len(share) != SHARE_BYTES:
        msg = "A session share is 32 bytes."
        raise EncryptionError(msg)
    return HKDF(algorithm=SHA256(), length=32, salt=pepper, info=_WRAP_INFO).derive(share)


def wrap(dek: bytes, share: bytes, pepper: bytes, binding: ShareBinding) -> WrappedKey:
    nonce = secrets.token_bytes(_NONCE_BYTES)
    sealed = AESGCM(_wrapping_key(share, pepper)).encrypt(nonce, dek, binding.aad())
    return WrappedKey(binding, nonce + sealed)


def unwrap(wrapped: WrappedKey, share: bytes, pepper: bytes, *, now: float) -> bytes:
    """The data key, or :class:`EncryptionError` for a wrong share, binding or an expired one."""
    if wrapped.binding.expires_at <= now:
        msg = "This session's key share has expired."
        raise EncryptionError(msg)
    nonce, sealed = wrapped.ciphertext[:_NONCE_BYTES], wrapped.ciphertext[_NONCE_BYTES:]
    try:
        return AESGCM(_wrapping_key(share, pepper)).decrypt(nonce, sealed, wrapped.binding.aad())
    except InvalidTag as exc:
        msg = "This key share does not open the session's data key."
        raise EncryptionError(msg) from exc
