# SPDX-License-Identifier: AGPL-3.0-or-later
"""Shared helpers for settings tab modules."""

from __future__ import annotations

from nicegui import app, ui

from kaleta.i18n import t


def set_user_key(key: str, value: object) -> None:
    """Persist a value to ``app.storage.user`` and toast confirmation."""
    app.storage.user[key] = value
    ui.notify(t("settings.saved"), type="positive")
