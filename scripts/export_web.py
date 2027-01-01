#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Hand the SPA what the Python app owns: theme, navigation, ported paths, API document.

The frontend copies nothing by hand. This script writes ``theme.css`` and
``shared.ts`` into ``web/src/generated/``, which are committed so that the
container's Node stage needs no Python; ``tests/unit/test_export_web.py`` fails
when they are out of date. With ``--openapi`` it also writes the OpenAPI
document the TypeScript client is generated from (``npm run generate``).
Translations are not here: the build reads ``en.json`` and ``pl.json`` itself.

    uv run python scripts/export_web.py            # write
    uv run python scripts/export_web.py --check    # exit 1 when out of date
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

# Importing the app needs settings, and debug mode has a default for each.
os.environ.setdefault("KALETA_DEBUG", "true")

from kaleta.api.docs import build_api_spec
from kaleta.i18n import available_languages
from kaleta.schemas.account import DEFAULT_ACCOUNT_CURRENCY, OFFERED_CURRENCIES
from kaleta.schemas.data import CLEAR_CONFIRMATION
from kaleta.schemas.institution import DEFAULT_INSTITUTION_COLOR, InstitutionType
from kaleta.schemas.ledger_preferences import (
    LEDGER_GROUPINGS,
    LEDGER_PAGE_SIZES,
    UPCOMING_DAYS_CHOICES,
)
from kaleta.schemas.security import MAX_TOKEN_LABEL_LENGTH
from kaleta.schemas.tag import DEFAULT_TAG_COLOR, DEFAULT_TAG_ICON
from kaleta.services.account_service import STALE_ACTIVITY_DAYS
from kaleta.services.backup_service import MAX_RESTORE_BYTES
from kaleta.services.institution_service import LOGO_FORMATS, LOGO_MIME_BY_SUFFIX, MAX_LOGO_BYTES
from kaleta.services.key_service import PASSPHRASE_MIN_LENGTH
from kaleta.services.payee_merge_service import (
    AUTO_MERGE_THRESHOLD_MAX,
    AUTO_MERGE_THRESHOLD_MIN,
)
from kaleta.spa import PORTED_PATHS, SETTINGS_PORTED_TABS, SETTINGS_TABS
from kaleta.views.layout import (
    _DEFAULT_COLLAPSED,
    _NAV_EXACT,
    NAV_GROUPS,
    NAV_PINNED,
    TAB_BAR_ENTRIES,
)
from kaleta.views.theme import QUASAR_BRAND, theme_css

ROOT = Path(__file__).resolve().parents[1]
GENERATED = ROOT / "web" / "src" / "generated"
_NOTICE = "Written by scripts/export_web.py from src/kaleta. Do not edit."


def _entries(items: list[tuple[str, str, str]]) -> list[dict[str, str]]:
    return [{"icon": icon, "path": path, "labelKey": key} for icon, path, key in items]


def _const(name: str, value: object) -> str:
    return f"export const {name} = {json.dumps(value, indent=2)} as const;\n"


def shared_ts() -> str:
    """The values the shell shares with ``views/layout.py`` and ``views/theme.py``."""
    brand = {name.replace("_", "-"): colour for name, colour in QUASAR_BRAND.items()}
    groups = [
        {
            "labelKey": key,
            "collapsed": key in _DEFAULT_COLLAPSED,
            "items": _entries(items),
        }
        for key, items in NAV_GROUPS
    ]
    tabs = [{"icon": icon, "path": path, "labelKey": key} for icon, path, key in TAB_BAR_ENTRIES]
    return "\n".join(
        (
            f"// SPDX-License-Identifier: AGPL-3.0-or-later\n// {_NOTICE}\n",
            _const("brand", brand),
            _const("navPinned", _entries(NAV_PINNED)),
            _const("navGroups", groups),
            _const("navExact", sorted(_NAV_EXACT)),
            _const("tabBar", tabs),
            _const("portedPaths", list(PORTED_PATHS)),
            _const(
                "settingsTabs",
                [
                    {
                        "name": name,
                        "icon": icon,
                        "labelKey": f"settings.tab_{name}",
                        "ported": name in SETTINGS_PORTED_TABS,
                    }
                    for name, icon in SETTINGS_TABS
                ],
            ),
            _const(
                "accountCurrencies",
                {"default": DEFAULT_ACCOUNT_CURRENCY, "offered": OFFERED_CURRENCIES},
            ),
            _const(
                "languages",
                [{"code": code, "name": name} for code, name in available_languages().items()],
            ),
            _const(
                "preferenceChoices",
                {
                    "pageSizes": list(LEDGER_PAGE_SIZES),
                    "groupings": list(LEDGER_GROUPINGS),
                    "upcomingDays": list(UPCOMING_DAYS_CHOICES),
                    "autoMergeThreshold": {
                        "min": AUTO_MERGE_THRESHOLD_MIN,
                        "max": AUTO_MERGE_THRESHOLD_MAX,
                    },
                },
            ),
            _const("tagDefaults", {"color": DEFAULT_TAG_COLOR, "icon": DEFAULT_TAG_ICON}),
            _const("accountStaleDays", STALE_ACTIVITY_DAYS),
            _const("institutionTypes", [kind.value for kind in InstitutionType]),
            _const(
                "institutionDefaults",
                {"color": DEFAULT_INSTITUTION_COLOR, "type": InstitutionType.BANK.value},
            ),
            _const(
                "logoFile",
                {
                    "suffixes": list(LOGO_MIME_BY_SUFFIX),
                    "formats": LOGO_FORMATS,
                    "maxBytes": MAX_LOGO_BYTES,
                },
            ),
            _const(
                "backupFile",
                {"suffixes": [".zip"], "formats": "ZIP", "maxBytes": MAX_RESTORE_BYTES},
            ),
            _const("clearConfirmation", CLEAR_CONFIRMATION),
            _const("passphraseMinLength", PASSPHRASE_MIN_LENGTH),
            _const("apiTokenLabelMaxLength", MAX_TOKEN_LABEL_LENGTH),
        )
    )


def generated_files() -> dict[Path, str]:
    """Every committed export, by path."""
    return {
        GENERATED / "theme.css": f"/* {_NOTICE} */\n{theme_css()}",
        GENERATED / "shared.ts": shared_ts(),
    }


def stale_files() -> list[Path]:
    """The committed exports that no longer match the app."""
    return [
        path
        for path, content in generated_files().items()
        if not path.is_file() or path.read_text(encoding="utf-8") != content
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="write nothing; fail when stale")
    parser.add_argument("--openapi", type=Path, help="also write the OpenAPI document here")
    args = parser.parse_args()

    if args.openapi is not None:
        args.openapi.parent.mkdir(parents=True, exist_ok=True)
        args.openapi.write_text(json.dumps(build_api_spec(), indent=2), encoding="utf-8")
    if args.check:
        stale = stale_files()
        for path in stale:
            print(f"Out of date: {path.relative_to(ROOT)}", file=sys.stderr)
        if stale:
            print("Run: uv run python scripts/export_web.py", file=sys.stderr)
        return 1 if stale else 0
    for path, content in generated_files().items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
