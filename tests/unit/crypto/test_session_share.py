# SPDX-License-Identifier: AGPL-3.0-or-later
"""A data key wrapped under a browser-held share (``kaleta.crypto.session_share``).

The wrapped key must open with the same share and binding and with nothing
else, must not carry the key or the share in what is stored, and the cookie
that carries the share must be one a script cannot read.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from kaleta.crypto.session_share import (
    PLAIN_COOKIE_NAME,
    SECURE_COOKIE_NAME,
    ShareBinding,
    WrappedKey,
    cookie_attributes,
    cookie_name,
    decode_share,
    derive_pepper,
    encode_share,
    new_share,
    unwrap,
    wrap,
)
from kaleta.exceptions import EncryptionError

DEK = bytes(range(32))
NOW = 1_800_000_000.0
PEPPER = derive_pepper("an instance secret for the tests")
BINDING = ShareBinding(
    tenant_id=7,
    member_ref="tenant:7:user:3",
    session_key="storage-id-a",
    key_version=2,
    expires_at=NOW + 3600,
    tenant_epoch=4,
    member_epoch=1,
)


def test_the_same_share_and_binding_open_the_same_key() -> None:
    share = new_share()
    wrapped = wrap(DEK, share, PEPPER, BINDING)
    assert unwrap(wrapped, share, PEPPER, now=NOW) == DEK


def test_a_stored_entry_round_trips_for_its_session() -> None:
    share = new_share()
    stored = wrap(DEK, share, PEPPER, BINDING).to_json()
    parsed = WrappedKey.from_json(stored, "storage-id-a")
    assert parsed is not None
    assert unwrap(parsed, share, PEPPER, now=NOW) == DEK


def test_a_different_share_does_not_open_it() -> None:
    wrapped = wrap(DEK, new_share(), PEPPER, BINDING)
    with pytest.raises(EncryptionError):
        unwrap(wrapped, new_share(), PEPPER, now=NOW)


def test_a_different_pepper_does_not_open_it() -> None:
    share = new_share()
    wrapped = wrap(DEK, share, PEPPER, BINDING)
    with pytest.raises(EncryptionError):
        unwrap(wrapped, share, derive_pepper("another instance"), now=NOW)


@pytest.mark.parametrize(
    "changed",
    [
        {"tenant_id": 8},
        {"member_ref": "tenant:7:user:4"},
        {"session_key": "storage-id-b"},
        {"key_version": 3},
        {"expires_at": NOW + 7200},
        {"tenant_epoch": 5},
        {"member_epoch": 2},
    ],
    ids=lambda changed: next(iter(changed)),
)
def test_every_bound_field_is_authenticated(changed: dict[str, object]) -> None:
    share = new_share()
    wrapped = wrap(DEK, share, PEPPER, BINDING)
    moved = WrappedKey(replace(BINDING, **changed), wrapped.ciphertext)
    with pytest.raises(EncryptionError):
        unwrap(moved, share, PEPPER, now=NOW)


def test_another_session_cannot_use_a_stored_entry() -> None:
    share = new_share()
    stored = wrap(DEK, share, PEPPER, BINDING).to_json()
    parsed = WrappedKey.from_json(stored, "storage-id-b")
    assert parsed is not None
    with pytest.raises(EncryptionError):
        unwrap(parsed, share, PEPPER, now=NOW)


def test_an_expired_entry_does_not_open() -> None:
    share = new_share()
    wrapped = wrap(DEK, share, PEPPER, BINDING)
    with pytest.raises(EncryptionError):
        unwrap(wrapped, share, PEPPER, now=BINDING.expires_at)


def test_the_stored_entry_holds_neither_the_key_nor_the_share() -> None:
    share = new_share()
    stored = wrap(DEK, share, PEPPER, BINDING).to_json().encode()
    assert DEK not in stored
    assert share not in stored
    assert encode_share(share).encode() not in stored
    assert DEK.hex().encode() not in stored


def test_repr_redacts_the_ciphertext() -> None:
    wrapped = wrap(DEK, new_share(), PEPPER, BINDING)
    assert "redacted" in repr(wrapped)
    assert wrapped.ciphertext.hex() not in repr(wrapped)


def test_the_share_survives_its_cookie_encoding() -> None:
    share = new_share()
    assert decode_share(encode_share(share)) == share


@pytest.mark.parametrize("value", ["", "not base64 at all!", encode_share(b"short")])
def test_a_cookie_that_is_not_a_share_decodes_to_nothing(value: str) -> None:
    assert decode_share(value) is None


def test_a_secure_deployment_uses_the_host_prefixed_cookie() -> None:
    attrs = cookie_attributes(secure=True)
    assert cookie_name(secure=True) == SECURE_COOKIE_NAME == "__Host-kaleta_key"
    assert attrs.secure is True
    assert attrs.httponly is True
    assert attrs.samesite == "strict"
    assert attrs.path == "/"


def test_a_plain_http_run_uses_the_bare_cookie_name() -> None:
    attrs = cookie_attributes(secure=False)
    assert cookie_name(secure=False) == PLAIN_COOKIE_NAME == "kaleta_key"
    assert attrs.secure is False
    assert attrs.httponly is True
    assert attrs.samesite == "strict"
    assert attrs.path == "/"


def test_the_cookie_attributes_name_no_domain() -> None:
    assert not hasattr(cookie_attributes(secure=True), "domain")
