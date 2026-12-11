# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import contextlib
import json

from kaleta.i18n.catalog import LOCALES_DIR, translate


def t(key: str, **kwargs: object) -> str:
    """Return translated string for key (dot-separated). Falls back to English, then key."""
    try:
        from nicegui import app

        lang: str = app.storage.user.get("language", "en")
    except Exception:
        lang = "en"
    return translate(lang, key, **kwargs)


def plural_key(prefix: str, count: int) -> str:
    """``prefix`` plus the plural suffix ``count`` needs: one, few or many.

    English has two forms and Polish three, so the widest rule wins and a
    two-form language simply gives ``few`` and ``many`` the same wording. The
    Polish rule: 1 is ``one``; a count ending in 2-4 is ``few``, except the
    teens 12-14; everything else, 0 included, is ``many``.

    Keys are named ``<prefix>_one`` / ``_few`` / ``_many``.
    """
    if count == 1:
        return f"{prefix}_one"
    if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
        return f"{prefix}_few"
    return f"{prefix}_many"


def available_languages() -> dict[str, str]:
    """Return {code: native_name} for all locale files found."""
    result: dict[str, str] = {}
    for path in sorted(LOCALES_DIR.glob("*.json")):
        with contextlib.suppress(OSError, json.JSONDecodeError):
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            result[path.stem] = data.get("_language_name", path.stem)
    return result
