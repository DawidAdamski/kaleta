# SPDX-License-Identifier: AGPL-3.0-or-later
"""``/wizard/safety-funds/{fund_id}``: an irregular-expenses fund's plan and history.

``funds-irregular-items`` (``KAL-IRR-001``…``005``). What the fund holds, the
yearly costs it saves for (each at a tenth a month) and their total, the
proposal that turns the total into a monthly planned transfer into the fund's
account, and the fund's history: what came in, which item each payment paid,
and what was paid that no item planned for.
"""

from __future__ import annotations

import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from nicegui import app, ui

from kaleta.core.irregular import DUE_SOON_MONTHS, months_until_due
from kaleta.exceptions import KaletaError
from kaleta.i18n import t
from kaleta.schemas.category import CategoryType
from kaleta.schemas.irregular_item import (
    DerivedFundItem,
    IrregularEntryKind,
    IrregularFundEntry,
    IrregularFundGroup,
    IrregularFundingCreate,
    IrregularFundPlan,
    IrregularGroupKind,
    IrregularItemCreate,
    IrregularItemResponse,
    IrregularItemUpdate,
    IrregularPaymentCreate,
    IrregularSourceKind,
    IrregularSuggestion,
    IrregularSuggestionAccept,
    IrregularSuggestionOverrides,
)
from kaleta.services import (
    AccountService,
    CategoryService,
    IrregularItemService,
    with_session,
)
from kaleta.views.components.icon_button import icon_button
from kaleta.views.error_handling import notify_kaleta_error
from kaleta.views.layout import page_layout
from kaleta.views.theme import BODY_MUTED, PAGE_TITLE, SECTION_CARD, SECTION_HEADING

FUNDS_URL = "/wizard/safety-funds"
GIFTS_URL = "/wizard/gifts"

#: Derived fund lines the items card knows how to render, keyed by the line's
#: ``source``: (label key, hint key, the page that owns it).
_DERIVED_SOURCES: dict[str, tuple[str, str, str]] = {
    "gifts": ("irregular_fund.gifts_item", "irregular_fund.gifts_item_hint", GIFTS_URL),
}


def fund_url(fund_id: int) -> str:
    return f"{FUNDS_URL}/{fund_id}"


def _fmt(amount: Decimal) -> str:
    return f"{amount:,.2f}"


def _first_of_next_month() -> datetime.date:
    today = datetime.date.today()
    year, month = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
    return datetime.date(year, month, 1)


def _month_options() -> dict[int, str]:
    return {m: t(f"payment_calendar.month_{m}") for m in range(1, 13)}


def _parse_amount(value: Any) -> Decimal | None:
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None
    return amount if amount > 0 else None


def register() -> None:
    @ui.page(f"{FUNDS_URL}/{{fund_id}}")
    async def irregular_fund_page(fund_id: int) -> None:
        async def _reference(session: Any) -> tuple[dict[int, str], dict[int, str]]:
            accounts = {a.id: a.name for a in await AccountService(session).list()}
            categories = await CategoryService(session).list()
            expense = CategoryService.build_option_labels(
                [c for c in categories if c.type == CategoryType.EXPENSE]
            )
            return accounts, expense

        try:
            accounts, categories = await with_session(_reference)

            async def _first_plan(session: Any) -> IrregularFundPlan:
                return await IrregularItemService(session).plan(fund_id)

            first = await with_session(_first_plan)
        except KaletaError:
            # Not an irregular fund (or gone): the funds list is where to be.
            ui.navigate.to(FUNDS_URL)
            return

        with page_layout(first.fund_name, wide=True):
            with ui.column().classes("gap-1"):
                ui.link(t("irregular_fund.back"), FUNDS_URL).classes(f"{BODY_MUTED} text-sm")
                ui.label(first.fund_name).classes(PAGE_TITLE)
                ui.label(t("irregular_fund.subtitle")).classes(BODY_MUTED)
            await _FundPage(fund_id, accounts, categories).render()


class _FundPage:
    """The page's two cards over one refreshable plan."""

    def __init__(self, fund_id: int, accounts: dict[int, str], categories: dict[int, str]) -> None:
        self.fund_id = fund_id
        self.accounts = accounts
        self.categories = categories
        self.editing: IrregularItemResponse | None = None
        self.suggestion: IrregularSuggestion | None = None

    async def render(self) -> None:
        self._build_item_dialog()
        self._build_payment_dialog()
        self._build_link_dialog()
        await self.body()

    async def _plan(self) -> IrregularFundPlan:
        async def _load(session: Any) -> IrregularFundPlan:
            return await IrregularItemService(session).plan(self.fund_id)

        return await with_session(_load)

    # ── The item dialog ───────────────────────────────────────────────────

    def _build_item_dialog(self) -> None:
        self.dialog = ui.dialog()
        with self.dialog, ui.card().classes("w-[420px] gap-3"):
            self.dialog_title = ui.label("").classes("text-lg font-semibold")
            self.name_in = ui.input(t("irregular_fund.item_name")).classes("w-full")
            self.yearly_in = (
                ui.number(
                    t("irregular_fund.yearly_amount"), min=0, step=10, format="%.2f", precision=2
                )
                .classes("w-full")
                .on_value_change(lambda _e: self._preview())
            )
            self.preview = (
                ui.label("")
                .classes(f"{BODY_MUTED} text-sm")
                .props('data-testid="irregular-item-preview"')
            )
            self.month_in = ui.select(
                _month_options(), label=t("irregular_fund.due_month"), clearable=True
            ).classes("w-full")
            # Typed to filter: a ledger's category list is long.
            self.category_in = ui.select(
                self.categories,
                label=t("irregular_fund.category"),
                clearable=True,
                with_input=True,
            ).classes("w-full")
            with ui.row().classes("w-full justify-end gap-2"):
                ui.button(t("common.cancel"), on_click=self.dialog.close).props("flat")
                ui.button(t("common.save"), on_click=self._save).props("color=primary")

    def _preview(self) -> None:
        amount = _parse_amount(self.yearly_in.value)
        self.preview.set_text(
            t(
                "irregular_fund.preview",
                monthly=_fmt(IrregularItemService.monthly_contribution(amount)),
            )
            if amount is not None
            else ""
        )

    def _open(
        self,
        item: IrregularItemResponse | None,
        suggestion: IrregularSuggestion | None = None,
    ) -> None:
        """The item dialog: a new item, an item to edit, or a suggestion to accept."""
        self.editing = item
        self.suggestion = suggestion
        self.dialog_title.set_text(
            t("irregular_fund.edit_item") if item else t("irregular_fund.add_item")
        )
        source = item or suggestion
        self.name_in.set_value(source.name if source else "")
        self.yearly_in.set_value(float(source.yearly_amount) if source else None)
        self.month_in.set_value(source.due_month if source else None)
        self.category_in.set_value(source.category_id if source else None)
        self._preview()
        self.dialog.open()

    def _overrides(
        self, suggestion: IrregularSuggestion, name: str, amount: Decimal
    ) -> IrregularSuggestionOverrides:
        """Only what the user changed: the rest is the server's, from the live source."""
        changed: dict[str, Any] = {}
        if name != suggestion.name:
            changed["name"] = name
        if amount != suggestion.yearly_amount:
            changed["yearly_amount"] = amount
        if self.month_in.value != suggestion.due_month:
            changed["due_month"] = self.month_in.value
        if self.category_in.value != suggestion.category_id:
            changed["category_id"] = self.category_in.value
        return IrregularSuggestionOverrides(**changed)

    async def _save(self) -> None:
        name = (self.name_in.value or "").strip()
        amount = _parse_amount(self.yearly_in.value)
        if not name or amount is None:
            ui.notify(t("irregular_fund.item_incomplete"), type="negative")
            return
        editing = self.editing
        suggestion = self.suggestion

        async def _write(session: Any) -> None:
            svc = IrregularItemService(session)
            if suggestion is not None:
                await svc.accept(
                    self.fund_id,
                    IrregularSuggestionAccept(
                        source_kind=suggestion.source_kind,
                        source_id=suggestion.source_id,
                        overrides=self._overrides(suggestion, name, amount),
                    ),
                )
            elif editing is None:
                await svc.create(
                    self.fund_id,
                    IrregularItemCreate(
                        name=name,
                        yearly_amount=amount,
                        due_month=self.month_in.value,
                        category_id=self.category_in.value,
                    ),
                )
            else:
                await svc.update(
                    editing.id,
                    IrregularItemUpdate(
                        name=name,
                        yearly_amount=amount,
                        due_month=self.month_in.value,
                        category_id=self.category_in.value,
                    ),
                )

        try:
            await with_session(_write)
        except KaletaError as exc:
            notify_kaleta_error(exc)
            return
        self.dialog.close()
        ui.notify(t("irregular_fund.item_saved"), type="positive")
        self.body.refresh()

    async def _delete(self, item: IrregularItemResponse) -> None:
        async def _remove(session: Any) -> None:
            await IrregularItemService(session).delete(item.id)

        try:
            await with_session(_remove)
        except KaletaError as exc:
            notify_kaleta_error(exc)
            return
        ui.notify(t("irregular_fund.item_deleted"), type="positive")
        self.body.refresh()

    # ── The payment dialog (``KAL-IRR-004``, ``-005``) ────────────────────

    def _build_payment_dialog(self) -> None:
        self.items: list[IrregularItemResponse] = []
        self.pay_dialog = ui.dialog()
        with self.pay_dialog, ui.card().classes("w-[420px] gap-3"):
            ui.label(t("irregular_fund.record_payment")).classes("text-lg font-semibold")
            self.pay_item = ui.select(
                _Payments.item_options([]),
                label=t("irregular_fund.paid_for"),
                value=_Payments.UNPLANNED,
            ).classes("w-full")
            self.pay_item.on_value_change(lambda _e: self._default_category())
            self.pay_amount = ui.number(
                t("common.amount"), min=0, step=10, format="%.2f", precision=2
            ).classes("w-full")
            self.pay_date = ui.input(t("common.date")).props("type=date").classes("w-full")
            self.pay_desc = ui.input(t("common.description")).classes("w-full")
            self.pay_category = ui.select(
                self.categories, label=t("common.category"), clearable=True, with_input=True
            ).classes("w-full")
            with ui.row().classes("w-full justify-end gap-2"):
                ui.button(t("common.cancel"), on_click=self.pay_dialog.close).props("flat")
                ui.button(t("irregular_fund.record"), on_click=self._record).props("color=primary")

    def _default_category(self) -> None:
        item = next((i for i in self.items if i.id == self.pay_item.value), None)
        if item is not None and item.category_id is not None:
            self.pay_category.set_value(item.category_id)

    def _open_payment(self) -> None:
        self.pay_item.set_options(_Payments.item_options(self.items), value=_Payments.UNPLANNED)
        self.pay_amount.set_value(None)
        self.pay_date.set_value(str(datetime.date.today()))
        self.pay_desc.set_value("")
        self.pay_category.set_value(None)
        self.pay_dialog.open()

    async def _record(self) -> None:
        amount = _parse_amount(self.pay_amount.value)
        if amount is None:
            ui.notify(t("irregular_fund.payment_needs_amount"), type="negative")
            return
        try:
            day = datetime.date.fromisoformat(self.pay_date.value)
        except (TypeError, ValueError):
            day = datetime.date.today()
        item_id = self.pay_item.value or None
        payload = IrregularPaymentCreate(
            item_id=item_id,
            amount=amount,
            date=day,
            description=self.pay_desc.value or "",
            category_id=self.pay_category.value,
        )

        async def _write(session: Any) -> None:
            await IrregularItemService(session).record_payment(self.fund_id, payload)

        try:
            await with_session(_write)
        except KaletaError as exc:
            notify_kaleta_error(exc)
            return
        self.pay_dialog.close()
        ui.notify(t("irregular_fund.payment_recorded"), type="positive")
        self.body.refresh()

    async def _link(self, entry: IrregularFundEntry, value: int | None) -> None:
        item_id = value or None

        async def _write(session: Any) -> None:
            await IrregularItemService(session).link_payment(
                self.fund_id, entry.transaction_id, item_id
            )

        try:
            await with_session(_write)
        except KaletaError as exc:
            notify_kaleta_error(exc)
        # Either way: a refused link puts the row's choice back to what is stored.
        self.body.refresh()

    # ── The page body ─────────────────────────────────────────────────────

    @ui.refreshable_method
    async def body(self) -> None:
        plan = await self._plan()
        self.items = plan.items
        self._balance_card(plan)
        self._items_card(plan)
        await self._suggestions_card()
        self._funding_card(plan)
        if plan.backing_account_id is not None:
            await self._history_card(plan)

    def _items_card(self, plan: IrregularFundPlan) -> None:
        months = _month_options()
        with ui.card().classes(SECTION_CARD):
            with ui.row().classes("w-full items-center justify-between"):
                ui.label(t("irregular_fund.items_title")).classes(SECTION_HEADING)
                ui.button(
                    t("irregular_fund.add_item"), icon="add", on_click=lambda: self._open(None)
                ).props("flat dense no-caps color=primary")
            if not plan.items and not plan.derived_items:
                ui.label(t("irregular_fund.no_items")).classes(BODY_MUTED)
                return
            with ui.row().classes("w-full px-2 text-xs font-medium border-b " + BODY_MUTED):
                ui.label(t("irregular_fund.item_name")).classes("flex-1")
                ui.label(t("irregular_fund.due_month")).classes("w-32")
                ui.label(t("irregular_fund.yearly_amount")).classes("w-32 text-right")
                ui.label(t("irregular_fund.monthly")).classes("w-32 text-right")
                ui.label("").classes("w-20")
            items = {i.id: i for i in plan.items}
            derived = {d.source: d for d in plan.derived_items}
            for group in plan.groups:
                self._group(group, items, derived, months)
            with ui.row().classes("w-full px-2 pt-2 items-center font-semibold"):
                ui.label(t("common.total")).classes("flex-1")
                ui.label("").classes("w-32")
                ui.label(_fmt(plan.yearly_total)).classes("w-32 text-right k-mono")
                ui.label(_fmt(plan.monthly_total)).classes("w-32 text-right k-mono").props(
                    'data-testid="irregular-monthly-total"'
                )
                ui.label("").classes("w-20")

    # ── Suggestions (``KAL-IRR-009``…``011``) ─────────────────────────────

    def _build_link_dialog(self) -> None:
        self.link_target: IrregularSuggestion | None = None
        self.link_dialog = ui.dialog()
        with self.link_dialog, ui.card().classes("w-[420px] gap-3"):
            self.link_title = ui.label("").classes("text-lg font-semibold")
            self.link_none = ui.label(t("irregular_fund.link_none")).classes(BODY_MUTED)
            self.link_item = ui.select({}, label=t("irregular_fund.link_item")).classes("w-full")
            with ui.row().classes("w-full justify-end gap-2"):
                ui.button(t("common.cancel"), on_click=self.link_dialog.close).props("flat")
                self.link_save = ui.button(t("common.save"), on_click=self._link_save).props(
                    "color=primary"
                )

    def _open_link(self, suggestion: IrregularSuggestion) -> None:
        self.link_target = suggestion
        unlinked = {
            i.id: i.name
            for i in self.items
            if i.source_subscription_id is None and i.source_planned_id is None
        }
        self.link_title.set_text(t("irregular_fund.link_title", name=suggestion.name))
        self.link_item.set_options(unlinked, value=next(iter(unlinked), None))
        self.link_item.set_visibility(bool(unlinked))
        self.link_none.set_visibility(not unlinked)
        self.link_save.set_enabled(bool(unlinked))
        self.link_dialog.open()

    async def _link_save(self) -> None:
        target, item_id = self.link_target, self.link_item.value
        if target is None or item_id is None:
            return
        update = (
            IrregularItemUpdate(source_subscription_id=target.source_id)
            if target.source_kind is IrregularSourceKind.SUBSCRIPTION
            else IrregularItemUpdate(source_planned_id=target.source_id)
        )

        async def _write(session: Any) -> None:
            await IrregularItemService(session).update(item_id, update, fund_id=self.fund_id)

        try:
            await with_session(_write)
        except KaletaError as exc:
            notify_kaleta_error(exc)
            return
        self.link_dialog.close()
        ui.notify(t("irregular_fund.suggestion_linked"), type="positive")
        self.body.refresh()

    async def _dismiss(self, suggestion: IrregularSuggestion) -> None:
        async def _write(session: Any) -> None:
            await IrregularItemService(session).dismiss(
                self.fund_id, suggestion.source_kind, suggestion.source_id
            )

        try:
            await with_session(_write)
        except KaletaError as exc:
            notify_kaleta_error(exc)
            return
        ui.notify(t("irregular_fund.suggestion_dismissed"), type="positive")
        self.body.refresh()

    async def _suggestions_card(self) -> None:
        """What Kaleta proposes from schedules it holds, grouped like the items."""

        async def _load(session: Any) -> list[IrregularSuggestion]:
            return await IrregularItemService(session).suggestions(self.fund_id)

        suggestions = await with_session(_load)
        if not suggestions:
            return
        months = _month_options()
        groups: dict[str, list[IrregularSuggestion]] = {}
        for suggestion in suggestions:
            groups.setdefault(suggestion.group_key, []).append(suggestion)
        with ui.card().classes(SECTION_CARD).props('data-testid="irregular-suggestions"'):
            ui.label(t("irregular_fund.suggested_title")).classes(SECTION_HEADING)
            ui.label(t("irregular_fund.suggested_hint")).classes(f"{BODY_MUTED} text-sm")
            for rows in groups.values():
                ui.label(rows[0].group_label or t("irregular_fund.group_other")).classes(
                    "text-sm font-medium mt-2"
                )
                for suggestion in rows:
                    self._suggestion_row(suggestion, months)

    def _suggestion_row(self, suggestion: IrregularSuggestion, months: dict[int, str]) -> None:
        test_id = f"irregular-suggestion-{suggestion.source_kind.value}-{suggestion.source_id}"
        with (
            ui.row()
            .classes("w-full px-2 py-1 items-center border-b")
            .props(f'data-testid="{test_id}"')
        ):
            with ui.column().classes("flex-1 gap-0"):
                ui.label(suggestion.name).classes("text-sm")
                ui.label(t(suggestion.evidence.message_key, **suggestion.evidence.params)).classes(
                    f"{BODY_MUTED} text-xs"
                )
            ui.label(
                months[suggestion.due_month]
                if suggestion.due_month is not None
                else t("irregular_fund.anytime")
            ).classes("w-32 text-sm")
            ui.label(_fmt(suggestion.yearly_amount)).classes("w-32 text-right k-mono")
            ui.label(_fmt(suggestion.monthly_contribution)).classes("w-32 text-right k-mono")
            with ui.row().classes("gap-1 no-wrap"):
                ui.button(
                    t("irregular_fund.suggestion_accept"),
                    on_click=lambda _e, s=suggestion: self._open(None, s),
                ).props(
                    'flat dense no-caps color=primary data-testid="irregular-suggestion-accept"'
                )
                ui.button(
                    t("irregular_fund.suggestion_link"),
                    on_click=lambda _e, s=suggestion: self._open_link(s),
                ).props('flat dense no-caps data-testid="irregular-suggestion-link"')
                ui.button(
                    t("irregular_fund.suggestion_dismiss"),
                    on_click=lambda _e, s=suggestion: self._dismiss(s),
                ).props(
                    'flat dense no-caps color=grey-7 data-testid="irregular-suggestion-dismiss"'
                )

    # ── Groups (``KAL-IRR-007``) ──────────────────────────────────────────

    def _collapsed_key(self) -> str:
        return f"irregular_collapsed:{self.fund_id}"

    def _collapsed(self) -> set[str]:
        return set(app.storage.user.get(self._collapsed_key(), []))

    def _set_expanded(self, group_key: str, expanded: bool) -> None:
        collapsed = self._collapsed()
        if expanded:
            collapsed.discard(group_key)
        else:
            collapsed.add(group_key)
        app.storage.user[self._collapsed_key()] = sorted(collapsed)

    @staticmethod
    def _group_label(group: IrregularFundGroup) -> str:
        if group.kind is IrregularGroupKind.CATEGORY and group.label:
            return group.label
        if group.kind is IrregularGroupKind.DERIVED and group.derived_sources:
            labels = _DERIVED_SOURCES.get(group.derived_sources[0])
            return t(labels[0]) if labels is not None else group.derived_sources[0]
        return t("irregular_fund.group_other")

    def _group(
        self,
        group: IrregularFundGroup,
        items: dict[int, IrregularItemResponse],
        derived: dict[str, DerivedFundItem],
        months: dict[int, str],
    ) -> None:
        """One collapsible block: the group's sums in its header, its rows inside."""
        count = t(
            "irregular_fund.group_count",
            count=len(group.item_ids) + len(group.derived_sources),
        )
        summary = (
            t(
                "irregular_fund.group_summary",
                count=count,
                yearly=_fmt(group.yearly_total),
                monthly=_fmt(group.monthly_total),
                month=months[group.next_due_month],
            )
            if group.next_due_month is not None
            else t(
                "irregular_fund.group_summary_no_month",
                count=count,
                yearly=_fmt(group.yearly_total),
                monthly=_fmt(group.monthly_total),
            )
        )
        test_id = "irregular-group-" + group.key.replace(":", "-")
        with (
            ui.expansion(
                self._group_label(group),
                caption=summary,
                value=group.key not in self._collapsed(),
                on_value_change=lambda e, k=group.key: self._set_expanded(k, bool(e.value)),
            )
            .classes("w-full")
            .props(f'dense data-testid="{test_id}"')
        ):
            for item_id in group.item_ids:
                if item_id in items:
                    self._item_row(items[item_id], months)
            for source in group.derived_sources:
                if source in derived:
                    self._derived_row(derived[source])

    def _item_row(self, item: IrregularItemResponse, months: dict[int, str]) -> None:
        today_month = datetime.date.today().month
        with (
            ui.row()
            .classes("w-full px-2 py-1 items-center border-b")
            .props(f'data-testid="irregular-item-{item.id}"')
        ):
            ui.label(item.name).classes("flex-1")
            with ui.row().classes("w-32 items-center gap-1 no-wrap"):
                ui.label(
                    months[item.due_month]
                    if item.due_month is not None
                    else t("irregular_fund.anytime")
                ).classes("text-sm")
                if (
                    item.due_month is not None
                    and months_until_due(item.due_month, today_month) <= DUE_SOON_MONTHS
                ):
                    ui.badge(t("irregular_fund.due_soon"), color="warning").props(
                        'data-testid="irregular-due-soon"'
                    )
            ui.label(_fmt(item.yearly_amount)).classes("w-32 text-right k-mono")
            ui.label(_fmt(item.monthly_contribution)).classes(
                "w-32 text-right k-mono font-semibold"
            ).props('data-testid="irregular-item-monthly"')
            with ui.row().classes("w-20 justify-end gap-0"):
                icon_button(
                    "edit", t("common.edit"), on_click=lambda _e, i=item: self._open(i)
                ).props("flat dense round size=sm color=grey-7")
                icon_button(
                    "delete",
                    t("common.delete"),
                    on_click=lambda _e, i=item: self._delete(i),
                ).props("flat dense round size=sm color=negative")

    def _derived_row(self, derived: DerivedFundItem) -> None:
        """A read-only line owned by another feature (e.g. the gifts total)."""
        labels = _DERIVED_SOURCES.get(derived.source)
        with (
            ui.row()
            .classes("w-full px-2 py-1 items-center border-b")
            .props(f'data-testid="irregular-derived-{derived.source}"')
        ):
            with ui.column().classes("flex-1 gap-0"):
                if labels is not None:
                    label_key, hint_key, url = labels
                    ui.link(t(label_key), url).classes("text-sm")
                    ui.label(t(hint_key)).classes(f"{BODY_MUTED} text-xs")
                else:
                    ui.label(derived.source).classes("text-sm")
            ui.label("—").classes("w-32 text-sm")
            ui.label(_fmt(derived.yearly_amount)).classes("w-32 text-right k-mono")
            ui.label(_fmt(derived.monthly_contribution)).classes(
                "w-32 text-right k-mono font-semibold"
            ).props('data-testid="irregular-derived-monthly"')
            ui.label("").classes("w-20")

    def _funding_card(self, plan: IrregularFundPlan) -> None:
        with ui.card().classes(SECTION_CARD):
            ui.label(t("irregular_fund.funding_title")).classes(SECTION_HEADING)
            if plan.backing_account_id is None:
                ui.label(t("irregular_fund.needs_account")).classes(BODY_MUTED)
                return
            if not plan.items and not plan.derived_items:
                ui.label(t("irregular_fund.needs_items")).classes(BODY_MUTED)
                return
            target = self.accounts.get(plan.backing_account_id, "—")
            ui.label(
                t("irregular_fund.funding_body", amount=_fmt(plan.monthly_total), account=target)
            ).classes("text-sm")
            sources = {k: v for k, v in self.accounts.items() if k != plan.backing_account_id}
            if not sources:
                ui.label(t("irregular_fund.needs_source")).classes(BODY_MUTED)
                return
            with ui.row().classes("w-full items-end gap-3"):
                source = ui.select(
                    sources, label=t("irregular_fund.from_account"), value=next(iter(sources))
                ).classes("w-64")
                start = ui.input(
                    t("irregular_fund.start_date"), value=str(_first_of_next_month())
                ).props("type=date")

                async def _create() -> None:
                    try:
                        start_date = datetime.date.fromisoformat(start.value)
                    except (TypeError, ValueError):
                        start_date = _first_of_next_month()
                    payload = IrregularFundingCreate(
                        from_account_id=source.value, start_date=start_date
                    )

                    async def _write(session: Any) -> None:
                        await IrregularItemService(session).create_funding_plan(
                            self.fund_id, payload
                        )

                    try:
                        await with_session(_write)
                    except KaletaError as exc:
                        notify_kaleta_error(exc)
                        return
                    ui.notify(
                        t("irregular_fund.funding_created", amount=_fmt(plan.monthly_total)),
                        type="positive",
                    )

                ui.button(t("irregular_fund.create_funding"), on_click=_create).props(
                    "color=primary no-caps"
                )

    def _balance_card(self, plan: IrregularFundPlan) -> None:
        with (
            ui.card().classes(SECTION_CARD),
            ui.row().classes("w-full items-center justify-between gap-3"),
        ):
            with ui.column().classes("gap-0"):
                ui.label(t("irregular_fund.holds")).classes(BODY_MUTED)
                ui.label(_fmt(plan.balance)).classes("text-2xl font-semibold k-mono").props(
                    'data-testid="irregular-balance"'
                )
            if plan.backing_account_id is not None:
                ui.button(
                    t("irregular_fund.record_payment"),
                    icon="payments",
                    on_click=self._open_payment,
                ).props("color=primary no-caps")

    async def _history_card(self, plan: IrregularFundPlan) -> None:
        async def _load(session: Any) -> list[IrregularFundEntry]:
            return await IrregularItemService(session).history(self.fund_id)

        entries = await with_session(_load)
        options = _Payments.item_options(plan.items)
        full = len(entries) >= IrregularItemService.HISTORY_LIMIT
        with ui.card().classes(SECTION_CARD):
            ui.label(t("irregular_fund.history_title")).classes(SECTION_HEADING)
            if not entries:
                ui.label(t("irregular_fund.no_history")).classes(BODY_MUTED)
                return
            for entry in entries:
                with (
                    ui.row()
                    .classes("w-full px-2 py-1 items-center gap-3 border-b")
                    .props(f'data-testid="irregular-entry-{entry.transaction_id}"')
                ):
                    ui.label(entry.date.isoformat()).classes("w-28 text-sm k-mono " + BODY_MUTED)
                    ui.label(entry.description or "—").classes("flex-1 truncate")
                    self._entry_kind(entry, options)
                    ui.label(_fmt(entry.amount)).classes("w-32 text-right k-mono")
            if full:
                # The balance counts everything; say the list does not.
                ui.label(
                    t("irregular_fund.history_latest", count=IrregularItemService.HISTORY_LIMIT)
                ).classes(f"{BODY_MUTED} text-xs mt-2")

    def _entry_kind(self, entry: IrregularFundEntry, options: dict[int, str]) -> None:
        with ui.row().classes("w-56 items-center gap-2 no-wrap"):
            if entry.kind in (IrregularEntryKind.PAYMENT, IrregularEntryKind.UNPLANNED):
                if entry.kind is IrregularEntryKind.UNPLANNED:
                    ui.badge(t("irregular_fund.kind_unplanned"), color="warning").props(
                        'data-testid="irregular-unplanned"'
                    )
                ui.select(
                    options,
                    value=entry.item_id or _Payments.UNPLANNED,
                    on_change=lambda e, en=entry: self._link(en, e.value),
                ).props('dense borderless data-testid="irregular-paid-for"').classes(
                    "flex-1 text-sm"
                )
            else:
                ui.label(t(f"irregular_fund.kind_{entry.kind.value}")).classes(
                    BODY_MUTED + " text-sm"
                )


class _Payments:
    """Labels for the history's kinds and the "paid for" choice, shared by the page."""

    UNPLANNED = 0

    @staticmethod
    def item_options(items: list[IrregularItemResponse]) -> dict[int, str]:
        return {_Payments.UNPLANNED: t("irregular_fund.unplanned_option")} | {
            i.id: i.name for i in items
        }
