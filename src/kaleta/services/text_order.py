# SPDX-License-Identifier: AGPL-3.0-or-later
"""Ordering by user text, in Python (``hosted-field-encryption``).

Names and descriptions are ``EncryptedText``: ciphertext with encryption on,
format-prefixed bytes with it off. Either way SQL ``ORDER BY name`` sorts
bytes, not words, so every list ordered by a name is fetched unordered and
sorted here — case-insensitively and by the Polish alphabet, the order a person
expects. ``web/src/components/DataTable.vue`` sorts by the same alphabet.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable
from typing import Protocol


class _Named(Protocol):
    @property
    def name(self) -> str: ...


#: Letters of their own in Polish, each after the one it is written like.
_AFTER = "\uffff"
_POLISH = str.maketrans(
    {letter: base + _AFTER for letter, base in zip("ąćęłńóśż", "acelnosz", strict=True)}
    | {"ź": "z\ufffe"}
)


def text_key(value: str | None) -> tuple[str, str]:
    """The sort key of a piece of user text; ``None`` sorts first.

    Accents of other languages do not count, unless nothing else tells two texts apart.
    """
    if value is None:
        return "", ""
    folded = unicodedata.normalize("NFC", value.casefold())
    letters = unicodedata.normalize("NFD", folded.translate(_POLISH))
    return "".join(c for c in letters if not unicodedata.combining(c)), folded


def by_name[NamedT: _Named](items: Iterable[NamedT]) -> list[NamedT]:
    """``items`` ordered by ``name`` (case-insensitive), stable for equal names."""
    return sorted(items, key=lambda item: text_key(item.name))
