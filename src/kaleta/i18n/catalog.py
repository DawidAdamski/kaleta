# SPDX-License-Identifier: AGPL-3.0-or-later
"""The translation catalog, without the UI: look a key up in a named language.

Kept apart from ``kaleta.i18n.t`` because ``t`` reads the language from the
NiceGUI session, and the service layer must not import NiceGUI (import-linter).
The background reminder job renders messages in each member's saved language
through ``translate``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, cast

LOCALES_DIR = Path(__file__).parent / "locales"
_cache: dict[str, dict[str, Any]] = {}


#: A language code as the locale files are named (``en``, ``pl``, ``pt-BR``).
#: ``lang`` can come from a request (``?lang=``), so it never reaches a path
#: unchecked: anything else is English.
_LANG_CODE = re.compile(r"[a-z]{2}(-[A-Z]{2})?")


def _load(lang: str) -> dict[str, Any]:
    if not _LANG_CODE.fullmatch(lang):
        lang = "en"
    if lang not in _cache:
        path = LOCALES_DIR / f"{lang}.json"
        if not path.exists():
            path = LOCALES_DIR / "en.json"
        with open(path, encoding="utf-8") as f:
            _cache[lang] = cast(dict[str, Any], json.load(f))
    return _cache[lang]


def _resolve(data: dict[str, Any], parts: list[str]) -> str | None:
    node: object = data
    for part in parts:
        if isinstance(node, dict) and part in node:
            node = node[part]
        else:
            return None
    return node if isinstance(node, str) else None


def translate(lang: str, key: str, **kwargs: object) -> str:
    """``t`` for a language given explicitly — where there is no UI session.

    The background reminder job writes e-mails in each member's saved language.
    """
    parts = key.split(".")
    value = _resolve(_load(lang), parts)
    if value is None and lang != "en":
        value = _resolve(_load("en"), parts)
    if value is None:
        return key
    return value.format(**kwargs) if kwargs else value
