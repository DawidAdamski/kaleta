# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/investments`` — holdings, their purchases, prices and contributions (KAL-INV-001..004).

One card per holding: what it is, the figures on the day (units, cost, price,
value, gain), and its purchases, each of which can name the ledger row that
paid for it. Prices are entered by hand (ADR-40). Every change goes through
:class:`InvestmentService` and reloads the page.
"""

from __future__ import annotations

import datetime
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Any

from nicegui import app, ui

from kaleta.exceptions import KaletaError
from kaleta.i18n import t
from kaleta.schemas.holding import (
    HoldingCreate,
    HoldingUpdate,
    InstrumentKind,
    PurchaseCreate,
    ValuationCreate,
)
from kaleta.services import InvestmentService, with_session
from kaleta.services.investment_service import HoldingSnapshot
from kaleta.views.components.amount_label import spaced_thousands
from kaleta.views.error_handling import notify_kaleta_error
from kaleta.views.layout import page_layout
from kaleta.views.theme import (
    AMOUNT_EXPENSE,
    AMOUNT_INCOME,
    BODY_MUTED,
    CARD_TITLE_SM,
    INK,
    MONO,
    MUTED,
    SECTION_CARD,
)

INVESTMENTS_URL = "/investments"


def _fmt(amount: Decimal, currency: str) -> str:
    return spaced_thousands(f"{amount:,.2f} {currency}")


def _fmt_units(units: Decimal) -> str:
    """Units without trailing zeros: 10, 2.5, 0.12345678."""
    text = f"{units.normalize():f}"
    return text if text else "0"


def _signed(amount: Decimal, currency: str) -> str:
    sign = "+" if amount > 0 else ""
    return f"{sign}{_fmt(amount, currency)}"


def _kind_labels() -> dict[str, str]:
    return {kind.value: t(f"investments.kind_{kind.value}") for kind in InstrumentKind}


def _decimal(value: float | int | str | None) -> Decimal | None:
    if value is None or value == "":
        return None
    return Decimal(str(value))


class InvestmentsPage:
    """The holdings list and the dialogs around it."""

    def __init__(
        self,
        snapshots: list[HoldingSnapshot],
        candidates: list[tuple[int, str]],
        default_currency: str,
    ) -> None:
        self.snapshots = snapshots
        self.candidates = candidates
        self.default_currency = default_currency

    # ── Plumbing ───────────────────────────────────────────────────────────

    @staticmethod
    def _reload() -> None:
        ui.navigate.to(INVESTMENTS_URL)

    @staticmethod
    async def _run(action: Callable[[InvestmentService], Awaitable[Any]]) -> bool:
        """Run one service call; a domain error becomes a toast and ``False``."""

        async def _call(session: Any) -> Any:
            return await action(InvestmentService(session))

        try:
            await with_session(_call)
        except KaletaError as exc:
            notify_kaleta_error(exc)
            return False
        return True

    # ── Page ───────────────────────────────────────────────────────────────

    def render(self) -> None:
        with ui.row().classes("w-full items-center justify-between gap-3 flex-wrap"):
            ui.label(t("investments.intro")).classes(BODY_MUTED)
            ui.button(
                t("investments.add_holding"), icon="add", on_click=self._open_add_holding
            ).props("color=primary unelevated no-caps").props('data-testid="add-holding"')
        active = [s for s in self.snapshots if not s.holding.archived]
        if active:
            self._totals(active)
        if not self.snapshots:
            ui.label(t("investments.empty")).classes(f"{MUTED} text-sm py-6")
            return
        for snapshot in self.snapshots:
            self._holding_card(snapshot)

    def _totals(self, active: list[HoldingSnapshot]) -> None:
        """Totals per currency — a sum across currencies would mean nothing here."""
        by_currency: dict[str, list[HoldingSnapshot]] = {}
        for s in active:
            by_currency.setdefault(s.holding.currency, []).append(s)
        with ui.row().classes("w-full gap-8 flex-wrap mt-2"):
            for currency, group in sorted(by_currency.items()):
                value = sum((s.position.value for s in group), Decimal("0"))
                cost = sum((s.position.cost_basis for s in group), Decimal("0"))
                gain = value - cost
                with ui.column().classes("gap-0"):
                    ui.label(t("investments.total_value", currency=currency)).classes(
                        f"{MUTED} text-xs"
                    )
                    ui.label(_fmt(value, currency)).classes(f"{MONO} {INK} text-xl").props(
                        f'data-testid="investments-total-{currency}"'
                    )
                    ui.label(t("investments.total_gain", gain=_signed(gain, currency))).classes(
                        f"{MONO} text-xs {AMOUNT_INCOME if gain >= 0 else AMOUNT_EXPENSE}"
                    )

    def _holding_card(self, snapshot: HoldingSnapshot) -> None:
        h, p = snapshot.holding, snapshot.position
        currency = h.currency
        kinds = _kind_labels()
        with (
            ui.card().classes(f"{SECTION_CARD} w-full gap-2").props(f'data-testid="holding-{h.id}"')
        ):
            with ui.row().classes("w-full items-baseline justify-between gap-2 flex-wrap"):
                with ui.row().classes("items-baseline gap-2 min-w-0"):
                    ui.label(h.name).classes(f"{CARD_TITLE_SM} truncate")
                    if h.symbol:
                        ui.label(h.symbol).classes(f"{MONO} {MUTED} text-xs")
                    ui.label(kinds.get(h.kind.value, h.kind.value)).classes(f"{MUTED} text-xs")
                    if h.archived:
                        ui.badge(t("investments.archived")).props("outline color=grey")
                self._holding_menu(snapshot)

            figures = "grid grid-cols-2 sm:grid-cols-5 gap-x-6 gap-y-2 w-full"
            with ui.element("div").classes(figures):
                self._figure(t("investments.units"), _fmt_units(p.units), f"units-{h.id}")
                self._figure(
                    t("investments.cost_basis"), _fmt(p.cost_basis, currency), f"cost-{h.id}"
                )
                self._figure(
                    t("investments.unit_price"), _fmt(p.unit_price, currency), f"price-{h.id}"
                )
                self._figure(t("investments.value"), _fmt(p.value, currency), f"value-{h.id}")
                gain_text = _signed(p.gain, currency)
                if p.gain_pct is not None:
                    gain_text += f" ({p.gain_pct:+}%)"
                self._figure(
                    t("investments.gain"),
                    gain_text,
                    f"gain-{h.id}",
                    tone=AMOUNT_INCOME if p.gain >= 0 else AMOUNT_EXPENSE,
                )

            with (
                ui.expansion(t("investments.purchases", count=len(h.purchases)))
                .classes("w-full")
                .props("dense")
            ):
                for purchase in h.purchases:
                    with ui.row().classes("w-full items-center gap-3 flex-wrap py-1"):
                        ui.label(purchase.purchased_on.isoformat()).classes(f"{MONO} text-xs")
                        ui.label(
                            t(
                                "investments.purchase_line",
                                units=_fmt_units(purchase.units),
                                price=_fmt(purchase.unit_price, currency),
                            )
                        ).classes("text-sm")
                        if purchase.transaction_id is not None:
                            ui.badge(t("investments.contribution")).props(
                                f'outline color=primary data-testid="contribution-{purchase.id}"'
                            )
                            ui.button(
                                t("investments.unlink"),
                                on_click=lambda _e, pid=purchase.id: self._unlink(pid),
                            ).props("flat dense no-caps size=sm")
                        else:
                            ui.button(
                                t("investments.link"),
                                icon="link",
                                on_click=lambda _e, pid=purchase.id: self._open_link(pid),
                            ).props(f'flat dense no-caps size=sm data-testid="link-{purchase.id}"')
                        ui.button(
                            icon="delete",
                            on_click=lambda _e, pid=purchase.id: self._delete_purchase(pid),
                        ).props("flat dense round size=sm").classes(MUTED).tooltip(
                            t("investments.delete_purchase")
                        )

    @staticmethod
    def _figure(label: str, value: str, testid: str, tone: str = INK) -> None:
        with ui.column().classes("gap-0 min-w-0"):
            ui.label(label).classes(f"{MUTED} text-[11px]")
            ui.label(value).classes(f"{MONO} {tone} text-sm").props(f'data-testid="{testid}"')

    def _holding_menu(self, snapshot: HoldingSnapshot) -> None:
        h = snapshot.holding
        with ui.row().classes("gap-1"):
            ui.button(
                t("investments.update_price"),
                icon="sell",
                on_click=lambda _e: self._open_price(snapshot),
            ).props(f'flat dense no-caps size=sm data-testid="price-btn-{h.id}"')
            ui.button(
                t("investments.add_purchase"),
                icon="add_shopping_cart",
                on_click=lambda _e: self._open_purchase(snapshot),
            ).props(f'flat dense no-caps size=sm data-testid="purchase-btn-{h.id}"')
            with ui.button(icon="more_vert").props("flat dense round size=sm"), ui.menu():
                ui.menu_item(
                    t("investments.unarchive") if h.archived else t("investments.archive"),
                    on_click=lambda _e: self._toggle_archive(snapshot),
                )
                ui.menu_item(
                    t("investments.delete_holding"),
                    on_click=lambda _e: self._open_delete(snapshot),
                )

    # ── Dialogs ────────────────────────────────────────────────────────────

    def _open_add_holding(self) -> None:
        with ui.dialog() as dialog, ui.card().classes("w-[460px] gap-2"):
            ui.label(t("investments.add_holding")).classes("text-lg font-bold")
            name = ui.input(t("investments.name")).classes("w-full")
            symbol = ui.input(t("investments.symbol")).classes("w-full")
            kind = ui.select(
                _kind_labels(), label=t("investments.kind"), value=InstrumentKind.ETF.value
            ).classes("w-full")
            currency = ui.input(t("investments.currency"), value=self.default_currency).classes(
                "w-full"
            )
            ui.label(t("investments.first_purchase")).classes(f"{MUTED} text-xs mt-2")
            bought_on = (
                ui.input(t("investments.date"), value=datetime.date.today().isoformat())
                .props("type=date")
                .classes("w-full")
            )
            units = ui.number(t("investments.units"), min=0, step=1).classes("w-full")
            price = ui.number(t("investments.unit_price"), min=0, step=0.01).classes("w-full")

            async def _save() -> None:
                units_v, price_v = _decimal(units.value), _decimal(price.value)
                if not (name.value or "").strip() or not units_v or price_v is None:
                    ui.notify(t("investments.required"), type="warning")
                    return
                data = HoldingCreate(
                    name=name.value.strip(),
                    symbol=symbol.value or None,
                    kind=InstrumentKind(kind.value),
                    currency=(currency.value or self.default_currency).strip().upper(),
                    first_purchase=PurchaseCreate(
                        purchased_on=datetime.date.fromisoformat(bought_on.value),
                        units=units_v,
                        unit_price=price_v,
                    ),
                )
                if await self._run(lambda svc: svc.create(data)):
                    dialog.close()
                    self._reload()

            self._dialog_buttons(dialog, _save, "save-holding")
        dialog.open()

    def _open_purchase(self, snapshot: HoldingSnapshot) -> None:
        holding_id = snapshot.holding.id
        with ui.dialog() as dialog, ui.card().classes("w-[420px] gap-2"):
            ui.label(t("investments.add_purchase_to", name=snapshot.holding.name)).classes(
                "text-lg font-bold"
            )
            bought_on = (
                ui.input(t("investments.date"), value=datetime.date.today().isoformat())
                .props("type=date")
                .classes("w-full")
            )
            units = ui.number(t("investments.units"), min=0, step=1).classes("w-full")
            price = ui.number(t("investments.unit_price"), min=0, step=0.01).classes("w-full")

            async def _save() -> None:
                units_v, price_v = _decimal(units.value), _decimal(price.value)
                if not units_v or price_v is None:
                    ui.notify(t("investments.required"), type="warning")
                    return
                data = PurchaseCreate(
                    purchased_on=datetime.date.fromisoformat(bought_on.value),
                    units=units_v,
                    unit_price=price_v,
                )
                if await self._run(lambda svc: svc.add_purchase(holding_id, data)):
                    dialog.close()
                    self._reload()

            self._dialog_buttons(dialog, _save, "save-purchase")
        dialog.open()

    def _open_price(self, snapshot: HoldingSnapshot) -> None:
        holding_id = snapshot.holding.id
        with ui.dialog() as dialog, ui.card().classes("w-[420px] gap-2"):
            ui.label(t("investments.update_price_of", name=snapshot.holding.name)).classes(
                "text-lg font-bold"
            )
            ui.label(t("investments.update_price_hint")).classes(BODY_MUTED)
            valued_on = (
                ui.input(t("investments.date"), value=datetime.date.today().isoformat())
                .props("type=date")
                .classes("w-full")
            )
            price = ui.number(
                t("investments.unit_price"),
                value=float(snapshot.position.unit_price),
                min=0,
                step=0.01,
            ).classes("w-full")

            async def _save() -> None:
                price_v = _decimal(price.value)
                if price_v is None:
                    ui.notify(t("investments.required"), type="warning")
                    return
                data = ValuationCreate(
                    valued_on=datetime.date.fromisoformat(valued_on.value), unit_price=price_v
                )
                if await self._run(lambda svc: svc.set_valuation(holding_id, data)):
                    dialog.close()
                    self._reload()

            self._dialog_buttons(dialog, _save, "save-price")
        dialog.open()

    def _open_link(self, purchase_id: int) -> None:
        if not self.candidates:
            ui.notify(t("investments.link_no_tx"), type="warning")
            return
        with ui.dialog() as dialog, ui.card().classes("w-[480px] gap-3"):
            ui.label(t("investments.link_title")).classes("text-lg font-bold")
            ui.label(t("investments.link_body")).classes(BODY_MUTED)
            tx_select = (
                ui.select(dict(self.candidates), label=t("investments.link_pick"), with_input=True)
                .props("dense outlined")
                .classes("w-full")
            )

            async def _save() -> None:
                if not tx_select.value:
                    ui.notify(t("investments.link_pick_required"), type="warning")
                    return
                tx_id = int(tx_select.value)
                if await self._run(lambda svc: svc.link_contribution(purchase_id, tx_id)):
                    dialog.close()
                    self._reload()

            self._dialog_buttons(dialog, _save, "save-link")
        dialog.open()

    def _open_delete(self, snapshot: HoldingSnapshot) -> None:
        holding_id = snapshot.holding.id
        with ui.dialog() as dialog, ui.card().classes("w-[400px] gap-2"):
            ui.label(t("investments.delete_confirm", name=snapshot.holding.name)).classes(
                "text-lg font-bold"
            )
            ui.label(t("investments.delete_hint")).classes(BODY_MUTED)

            async def _confirm() -> None:
                if await self._run(lambda svc: svc.delete(holding_id)):
                    dialog.close()
                    self._reload()

            with ui.row().classes("w-full justify-end gap-2 mt-2"):
                ui.button(t("common.cancel"), on_click=dialog.close).props("flat")
                ui.button(t("common.delete"), on_click=_confirm).props("color=negative")
        dialog.open()

    @staticmethod
    def _dialog_buttons(dialog: ui.dialog, on_save: Callable[[], Any], testid: str) -> None:
        with ui.row().classes("w-full justify-end gap-2 mt-2"):
            ui.button(t("common.cancel"), on_click=dialog.close).props("flat")
            ui.button(t("common.save"), icon="check", on_click=on_save).props(
                f'color=primary unelevated data-testid="{testid}"'
            )

    # ── Quick actions ──────────────────────────────────────────────────────

    async def _unlink(self, purchase_id: int) -> None:
        if await self._run(lambda svc: svc.unlink_contribution(purchase_id)):
            self._reload()

    async def _delete_purchase(self, purchase_id: int) -> None:
        if await self._run(lambda svc: svc.delete_purchase(purchase_id)):
            self._reload()

    async def _toggle_archive(self, snapshot: HoldingSnapshot) -> None:
        holding_id = snapshot.holding.id
        data = HoldingUpdate(archived=not snapshot.holding.archived)
        if await self._run(lambda svc: svc.update(holding_id, data)):
            self._reload()


def register() -> None:
    @ui.page(INVESTMENTS_URL)
    async def investments_page() -> None:
        default_currency: str = app.storage.user.get("currency", "PLN")

        async def _load(session: Any) -> tuple[list[HoldingSnapshot], list[tuple[int, str]]]:
            svc = InvestmentService(session)
            snapshots = await svc.snapshots()
            candidates = [
                (
                    tx.id,
                    (
                        f"{tx.date.isoformat()} · {tx.description or '—'} · "
                        f"{_fmt(tx.amount, tx.account.currency)}"
                    ),
                )
                for tx in await svc.contribution_candidates(limit=50)
            ]
            return snapshots, candidates

        snapshots, candidates = await with_session(_load)
        with page_layout(t("investments.title"), wide=True):
            InvestmentsPage(snapshots, candidates, default_currency).render()
