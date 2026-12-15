# SPDX-License-Identifier: AGPL-3.0-or-later
"""Budget plan edit dialogs — single cell, fill-all-months, yearly spread."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from decimal import Decimal, InvalidOperation
from inspect import isawaitable
from typing import Any

from nicegui import ui

from kaleta.i18n import t
from kaleta.schemas.budget import BudgetCreate
from kaleta.services import BudgetService, with_session
from kaleta.services.budget_service import category_yearly_total, per_month_from_yearly_total
from kaleta.views.budget_plan.constants import month_labels
from kaleta.views.components.submit_form import submit_form


class EditDialogs:
    """Cell, monthly, and yearly budget edit dialogs."""

    def __init__(
        self,
        state: dict[str, Any],
        *,
        on_saved: Callable[[], Awaitable[None] | None],
    ) -> None:
        self._state = state
        self._on_saved = on_saved
        self._build()

    def _build(self) -> None:
        with ui.dialog() as self.cell_dialog, ui.card().classes("w-72"):
            self.cell_title = ui.label("").classes("text-base font-bold mb-3")
            with submit_form(self._save_cell).classes("items-start"):
                self.cell_amount = ui.number(
                    t("budgets.amount_pln"), min=0, format="%.2f", precision=2
                ).classes("w-full")
                ui.label(t("budget_plan.set_zero_hint")).classes("text-xs text-slate-400 mt-1")

                with ui.row().classes("w-full justify-end gap-2 mt-4"):
                    ui.button(t("common.cancel"), on_click=self.cell_dialog.close).props("flat")
                    ui.button(t("common.save")).props("color=primary type=submit")

        with ui.dialog() as self.monthly_dialog, ui.card().classes("w-72"):
            self.monthly_title = ui.label("").classes("text-base font-bold mb-1")
            ui.label(t("budget_plan.set_all_hint")).classes("text-xs text-slate-400 mb-3")
            with submit_form(self._save_monthly).classes("items-start"):
                self.monthly_amount = ui.number(
                    t("budget_plan.monthly_amount_pln"), min=0, format="%.2f", precision=2
                ).classes("w-full")

                with ui.row().classes("w-full justify-end gap-2 mt-4"):
                    ui.button(t("common.cancel"), on_click=self.monthly_dialog.close).props("flat")
                    ui.button(t("budget_plan.apply_all")).props("color=primary type=submit")

        with ui.dialog() as self.yearly_dialog, ui.card().classes("w-72"):
            self.yearly_title = ui.label("").classes("text-base font-bold mb-3")
            with submit_form(self._save_yearly).classes("items-start"):
                self.yearly_amount = ui.number(
                    t("budget_plan.yearly_total"), min=0, format="%.2f", precision=2
                ).classes("w-full")
                self.yearly_preview = ui.label("").classes("text-xs text-slate-400 mt-1")
                self.yearly_amount.on_value_change(self._update_yearly_preview)

                with ui.row().classes("w-full justify-end gap-2 mt-4"):
                    ui.button(t("common.cancel"), on_click=self.yearly_dialog.close).props("flat")
                    ui.button(t("budget_plan.distribute_evenly")).props("color=primary type=submit")

    def open_cell(
        self,
        *,
        cat_id: int,
        month: int,
        cat_name: str,
        current: Decimal | None,
    ) -> None:
        self._state["cat_id"] = cat_id
        self._state["month"] = month
        edit_year: int = self._state["edit_year"]
        self.cell_title.set_text(f"{cat_name} — {month_labels()[month - 1]} {edit_year}")
        self.cell_amount.set_value(float(current) if current else 0)
        self.cell_dialog.open()

    def open_monthly(self, *, cat_id: int, cat_name: str, suggest: float) -> None:
        self._state["cat_id"] = cat_id
        self.monthly_title.set_text(cat_name)
        self.monthly_amount.set_value(round(suggest, 2))
        self.monthly_dialog.open()

    def open_yearly(
        self,
        *,
        cat_id: int,
        cat_name: str,
        budget_map: dict[tuple[int, int], Decimal],
    ) -> None:
        self._state["cat_id"] = cat_id
        total = category_yearly_total(budget_map, cat_id)
        self.yearly_title.set_text(cat_name)
        self.yearly_amount.set_value(float(total))
        self.yearly_preview.set_text(
            t("budget_plan.per_month_preview", amount=f"{float(total) / 12:,.2f}") if total else ""
        )
        self.yearly_dialog.open()

    def _update_yearly_preview(self, e: object) -> None:
        try:
            total_val = float(self.yearly_amount.value or 0)
            self.yearly_preview.set_text(
                t("budget_plan.per_month_preview", amount=f"{total_val / 12:,.2f}")
            )
        except (TypeError, ZeroDivisionError):
            self.yearly_preview.set_text("")

    async def _call_saved(self) -> None:
        result = self._on_saved()
        if isawaitable(result):
            await result

    async def _save_cell(self) -> None:
        # Enter saves with the field still focused, and a number field only
        # applies its limits and rounding when it loses the focus.
        self.cell_amount.sanitize()
        amount = Decimal(str(self.cell_amount.value or 0))
        cat_id = int(self._state["cat_id"])
        month = int(self._state["month"])
        year: int = self._state["edit_year"]

        async def _persist(session: Any) -> None:
            svc = BudgetService(session)
            if amount > 0:
                await svc.upsert(
                    BudgetCreate(category_id=cat_id, amount=amount, month=month, year=year)
                )
            else:
                existing = await svc.get_by_category_period(cat_id, month, year)
                if existing:
                    await svc.delete(existing.id)

        await with_session(_persist)
        await self._call_saved()
        self.cell_dialog.close()

    async def _save_monthly(self) -> None:
        self.monthly_amount.sanitize()
        try:
            amount = Decimal(str(self.monthly_amount.value or 0))
        except InvalidOperation:
            ui.notify(t("budget_plan.invalid_amount"), type="negative")
            return
        if amount <= 0:
            ui.notify(t("budget_plan.amount_positive"), type="warning")
            return
        cat_id = int(self._state["cat_id"])
        year: int = self._state["edit_year"]

        async def _persist(session: Any) -> None:
            svc = BudgetService(session)
            for month in range(1, 13):
                await svc.upsert(
                    BudgetCreate(category_id=cat_id, amount=amount, month=month, year=year)
                )

        await with_session(_persist)
        ui.notify(t("budget_plan.monthly_set"), type="positive")
        await self._call_saved()
        self.monthly_dialog.close()

    async def _save_yearly(self) -> None:
        self.yearly_amount.sanitize()
        try:
            total = Decimal(str(self.yearly_amount.value or 0))
        except InvalidOperation:
            ui.notify(t("budget_plan.invalid_amount"), type="negative")
            return
        if total <= 0:
            ui.notify(t("budget_plan.amount_positive"), type="warning")
            return
        monthly = per_month_from_yearly_total(total)
        cat_id = int(self._state["cat_id"])
        year: int = self._state["edit_year"]

        async def _persist(session: Any) -> None:
            svc = BudgetService(session)
            for month in range(1, 13):
                await svc.upsert(
                    BudgetCreate(category_id=cat_id, amount=monthly, month=month, year=year)
                )

        await with_session(_persist)
        ui.notify(t("budget_plan.yearly_set", amount=f"{monthly:,.2f}"), type="positive")
        await self._call_saved()
        self.yearly_dialog.close()
