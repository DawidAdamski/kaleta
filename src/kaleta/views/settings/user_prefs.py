# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read persisted user preferences from ``app.storage.user`` with defaults."""

from __future__ import annotations

from nicegui import app

from kaleta.views.settings.constants import DEFAULT_EVENTS_ENABLED

__all__ = ["get_events_enabled"]


def get_events_enabled() -> bool:
    raw = app.storage.user.get("events_enabled", DEFAULT_EVENTS_ENABLED)
    return bool(raw)
