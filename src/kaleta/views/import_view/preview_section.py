# SPDX-License-Identifier: AGPL-3.0-or-later
"""Parsed-row preview table and type stats."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from nicegui import ui

from kaleta.i18n import t
from kaleta.services.import_service import (
    ParsedRow,
    build_preview_table_rows,
    count_row_types,
)
from kaleta.views.components.amount_label import amount_body_cell_slot, spaced_thousands
from kaleta.views.components.empty_state import table_no_data_slot
from kaleta.views.theme import BODY_MUTED, CARD_TITLE, SECTION_CARD, TABLE_SURFACE


def space_amounts(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group the figures the way the restyle writes them: ``-2 400.00``."""
    for row in rows:
        for key in ("amount", "sep_net"):
            value = row.get(key)
            if isinstance(value, str):
                row[key] = spaced_thousands(value)
    return rows


@dataclass
class PreviewSection:
    card: ui.card
    stats_row: ui.row
    preview_table: ui.table

    def render(
        self,
        rows: list[ParsedRow],
        known_digits: set[str],
        *,
        profile: str,
        target_digits: str | None = None,
    ) -> None:
        # Transfers are counted for an mBank file only: no other profile's
        # commit stores one (KAL-CSV-039).
        counts = count_row_types(rows, known_digits, profile=profile, target_digits=target_digits)
        self.stats_row.clear()
        with self.stats_row:
            ui.label(f"\U0001f4e5 {t('import.stats_expense')}: {counts.expense}").classes(
                "k-stat-chip k-stat-chip--expense"
            )
            ui.label(f"\U0001f4e4 {t('import.stats_income')}: {counts.income}").classes(
                "k-stat-chip k-stat-chip--income"
            )
            ui.label(f"\U0001f504 {t('import.stats_transfer')}: {counts.transfer}").classes(
                "k-stat-chip k-stat-chip--transfer"
            )
        # Grouped the way `2d` writes it, at the point it is drawn: the
        # service's string is read by the API too.
        preview_rows = space_amounts(
            build_preview_table_rows(
                rows, known_digits, profile=profile, target_digits=target_digits
            )
        )
        for row in preview_rows:
            row["type_label"] = t(f"common.{row['type']}")
        self.preview_table.rows = preview_rows

    def set_visible(self, visible: bool) -> None:
        self.card.set_visibility(visible)


def build_preview_section() -> PreviewSection:
    card = ui.card().classes(f"{SECTION_CARD} gap-0")
    card.set_visibility(False)
    with card:
        ui.label(t("import.preview_section")).classes(CARD_TITLE)
        ui.label(t("import.preview_hint")).classes(f"{BODY_MUTED} mb-2")
        stats_row = ui.row().classes("gap-3 mb-3")
        preview_table = (
            ui.table(
                columns=[
                    {
                        "name": "date",
                        "label": t("common.date"),
                        "field": "date",
                        "align": "left",
                    },
                    {
                        "name": "amount",
                        "label": t("common.amount"),
                        "field": "amount",
                        "align": "right",
                    },
                    {
                        "name": "description",
                        "label": t("common.description"),
                        "field": "description",
                        "align": "left",
                    },
                    {
                        "name": "type",
                        "label": t("common.type"),
                        "field": "type_label",
                        "align": "left",
                    },
                ],
                rows=[],
                row_key="idx",
            )
            .classes(f"{TABLE_SURFACE}")
            .props("dense flat")
        )
        preview_table.add_slot("body-cell-amount", amount_body_cell_slot())
        preview_table.add_slot("no-data", table_no_data_slot("import.preview_hint"))
    return PreviewSection(card=card, stats_row=stats_row, preview_table=preview_table)
