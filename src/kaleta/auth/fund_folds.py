# SPDX-License-Identifier: AGPL-3.0-or-later
"""The folded groups of an irregular fund's page, as this browser's session keeps them.

The key is the one the NiceGUI page wrote (``irregular_collapsed:<fund_id>``), so
a group a member folded before the page moved stays folded (``KAL-IRR-007``).
"""

from __future__ import annotations

from nicegui import app

from kaleta.schemas.irregular_item import MAX_FOLDED_GROUPS

__all__ = ["FundFoldStore"]


class FundFoldStore:
    """Reads and writes one fund's folded group keys in ``app.storage.user``."""

    @staticmethod
    def key(fund_id: int) -> str:
        return f"irregular_collapsed:{fund_id}"

    @classmethod
    def read(cls, fund_id: int) -> list[str]:
        stored = app.storage.user.get(cls.key(fund_id))
        if not isinstance(stored, list):
            return []
        return [group for group in stored if isinstance(group, str)][:MAX_FOLDED_GROUPS]

    @classmethod
    def save(cls, fund_id: int, groups: list[str]) -> None:
        app.storage.user[cls.key(fund_id)] = sorted(set(groups))
