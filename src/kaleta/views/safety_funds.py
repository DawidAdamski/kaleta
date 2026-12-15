# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import datetime
from decimal import Decimal
from typing import Any

from nicegui import ui

from kaleta.exceptions import KaletaError
from kaleta.i18n import t
from kaleta.schemas.reserve_fund import (
    GoalClose,
    GoalContribution,
    ReserveFundBackingMode,
    ReserveFundCreate,
    ReserveFundKind,
    ReserveFundUpdate,
    ReserveFundWithProgress,
)
from kaleta.services import AccountService, ReserveFundService, with_session
from kaleta.services.reserve_fund_service import GOAL_KIND
from kaleta.views.components.icon_button import icon_button
from kaleta.views.components.reservoir import (
    RESERVOIR_VISIBILITY_JS,
    Reservoir,
    width_ratio,
)
from kaleta.views.error_handling import notify_kaleta_error
from kaleta.views.layout import page_layout
from kaleta.views.theme import (
    BODY_MUTED,
    PAGE_TITLE,
    SECTION_CARD,
    SECTION_HEADING,
)

_KIND_ICONS: dict[ReserveFundKind, str] = {
    ReserveFundKind.EMERGENCY: "local_fire_department",
    ReserveFundKind.IRREGULAR: "build_circle",
    ReserveFundKind.VACATION: "beach_access",
}


def _fmt_amount(d: Decimal) -> str:
    return f"{d:,.2f}"


#: The page's filter values (``?show=``). Goals are a view of this page, not a
#: page of their own: every fund lives in one place.
SHOW_ALL = "all"
SHOW_GOALS = "goals"

#: The card layout (``?layout=``): progress bars (the default) or reservoirs.
#: Only the card body swaps; header, actions and dialogs are shared.
LAYOUT_BARS = "bars"
LAYOUT_RESERVOIRS = "reservoirs"


def _page_url(show: str, layout: str) -> str:
    """The page's URL for a filter and a layout, dropping default values."""
    params = []
    if show != SHOW_ALL:
        params.append(f"show={show}")
    if layout != LAYOUT_BARS:
        params.append(f"layout={layout}")
    return "/wizard/safety-funds" + ("?" + "&".join(params) if params else "")


def _parse_date(value: Any) -> datetime.date | None:
    if not value:
        return None
    try:
        return datetime.date.fromisoformat(str(value))
    except ValueError:
        return None


def _progress_color(pct: Decimal) -> str:
    """Return a Quasar colour token for the progress bar."""
    if pct >= Decimal("1"):
        return "positive"
    if pct >= Decimal("0.5"):
        return "amber-7"
    return "negative"


def register() -> None:
    @ui.page("/wizard/safety-funds")
    async def safety_funds_page(show: str = SHOW_ALL, layout: str = LAYOUT_BARS) -> None:
        goals_only = show == SHOW_GOALS
        show = SHOW_GOALS if goals_only else SHOW_ALL
        reservoirs = layout == LAYOUT_RESERVOIRS
        layout = LAYOUT_RESERVOIRS if reservoirs else LAYOUT_BARS

        async def _load(
            session: Any,
        ) -> tuple[
            dict[int, str],
            dict[int, str],
            list[ReserveFundWithProgress],
            list[ReserveFundWithProgress],
            Decimal,
        ]:
            accounts = await AccountService(session).list()
            svc = ReserveFundService(session)
            active_funds = await svc.list_with_progress(include_archived=False)
            all_funds = await svc.list_with_progress(include_archived=True)
            target_monthly = await svc.target_monthly_expense()
            account_opts = {a.id: a.name for a in accounts}
            account_currency = {a.id: a.currency for a in accounts}
            return account_opts, account_currency, active_funds, all_funds, target_monthly

        (
            account_opts,
            account_currency,
            active_funds,
            all_funds,
            target_monthly,
        ) = await with_session(_load)

        archived_funds = [f for f in all_funds if f.is_archived]
        if goals_only:
            active_funds = [f for f in active_funds if f.kind == GOAL_KIND]
            archived_funds = [f for f in archived_funds if f.kind == GOAL_KIND]

        with page_layout(t("safety_funds.title"), wide=True):
            # ── Header ───────────────────────────────────────────────────
            with ui.row().classes("w-full items-center justify-between gap-4 flex-wrap"):
                with ui.column().classes("gap-1"):
                    ui.label(t("safety_funds.title")).classes(PAGE_TITLE)
                    ui.label(t("safety_funds.subtitle")).classes(BODY_MUTED)
                with ui.row().classes("items-center gap-2"):
                    ui.toggle(
                        {
                            SHOW_ALL: t("safety_funds.filter_all"),
                            SHOW_GOALS: t("safety_funds.filter_goals"),
                        },
                        value=show,
                        on_change=lambda e: ui.navigate.to(_page_url(e.value, layout)),
                    ).props("dense no-caps unelevated")
                    layout_toggle = ui.toggle(
                        {
                            LAYOUT_BARS: t("safety_funds.layout_bars"),
                            LAYOUT_RESERVOIRS: t("safety_funds.layout_reservoirs"),
                        },
                        value=layout,
                        on_change=lambda e: ui.navigate.to(_page_url(show, e.value)),
                    ).props("dense no-caps unelevated")
                    # Set as a dict entry, not parsed from the props string, so a
                    # translation containing a quote cannot break it.
                    layout_toggle.props["aria-label"] = t("safety_funds.layout_label")
                    add_btn = ui.button(
                        t("safety_funds.add_goal" if goals_only else "safety_funds.add"),
                        icon="add",
                    ).props("color=primary unelevated size=md")

            # ── Add/Edit dialog ──────────────────────────────────────────
            editing_state: dict[str, int | None] = {"id": None}

            with ui.dialog() as fund_dialog, ui.card().classes("w-[520px] gap-3"):
                dialog_title = ui.label(t("safety_funds.dialog_title")).classes("text-lg font-bold")

                kind_in = (
                    ui.select(
                        options={
                            ReserveFundKind.EMERGENCY.value: t("safety_funds.kind_emergency"),
                            ReserveFundKind.IRREGULAR.value: t("safety_funds.kind_irregular"),
                            ReserveFundKind.VACATION.value: t("safety_funds.kind_vacation"),
                        },
                        label=t("safety_funds.kind"),
                        value=ReserveFundKind.EMERGENCY.value,
                    )
                    .props("dense outlined")
                    .classes("w-full")
                )

                name_in = (
                    ui.input(
                        label=t("safety_funds.name"),
                        value=t("safety_funds.default_name_emergency"),
                    )
                    .props("dense outlined")
                    .classes("w-full")
                )

                multiplier_row = ui.row().classes("w-full items-center gap-2")
                with multiplier_row:
                    ui.label(t("safety_funds.multiplier")).classes("text-sm text-slate-500")
                    multiplier_in = (
                        ui.number(value=3, min=1, max=24, format="%d", precision=0)
                        .props("dense outlined")
                        .classes("flex-1")
                    )
                    ui.label(t("safety_funds.multiplier_unit")).classes(BODY_MUTED)

                derive_row = ui.column().classes("w-full gap-1")
                with derive_row:
                    derive_in = ui.switch(t("safety_funds.target_from_spending"), value=False)
                    derive_hint = ui.label("").classes(f"{BODY_MUTED} text-xs")

                target_in = (
                    ui.number(
                        label=t("safety_funds.target"),
                        value=0,
                        min=0,
                        format="%.2f",
                        precision=2,
                    )
                    .props("dense outlined")
                    .classes("w-full")
                )

                def _refresh_derive() -> None:
                    # A derived target is computed, not typed: lock the input
                    # and show the figure the service will use.
                    derived = bool(derive_in.value)
                    months = int(multiplier_in.value or 3)
                    target_in.set_enabled(not derived)
                    derive_hint.set_visibility(derived)
                    derive_hint.set_text(
                        t(
                            "safety_funds.target_from_spending_hint",
                            months=months,
                            average=_fmt_amount(target_monthly),
                            target=_fmt_amount(
                                ReserveFundService.target_from_monthly(target_monthly, months)
                            ),
                        )
                    )

                derive_in.on_value_change(lambda _e: _refresh_derive())
                multiplier_in.on_value_change(lambda _e: _refresh_derive())

                target_date_in = (
                    ui.input(label=t("safety_funds.target_date"))
                    .props("dense outlined type=date")
                    .classes("w-full")
                )

                if account_opts:
                    account_in = (
                        ui.select(
                            options=account_opts,
                            label=t("safety_funds.backing_account"),
                            value=next(iter(account_opts)),
                            with_input=True,
                        )
                        .props("dense outlined")
                        .classes("w-full")
                    )
                else:
                    account_in = None
                    ui.label(t("safety_funds.need_account")).classes(f"{BODY_MUTED} k-trend--warn")

                def _on_kind_change(_e: Any = None) -> None:
                    # Show multiplier only for emergency; update default name
                    # only when creating a new fund (don't clobber user edits).
                    # Read the select's own value, not the raw Quasar event
                    # payload: for a ui.select `e.args` is not the option key, so
                    # switching the kind back to Emergency never re-showed its
                    # fields (dogfooding #20).
                    kind_value = kind_in.value
                    is_emergency = kind_value == ReserveFundKind.EMERGENCY.value
                    multiplier_row.set_visibility(is_emergency)
                    derive_row.set_visibility(is_emergency)
                    target_date_in.set_visibility(kind_value == GOAL_KIND.value)
                    if not is_emergency:
                        derive_in.set_value(False)
                    if editing_state["id"] is None:
                        defaults = {
                            ReserveFundKind.EMERGENCY.value: t(
                                "safety_funds.default_name_emergency"
                            ),
                            ReserveFundKind.IRREGULAR.value: t(
                                "safety_funds.default_name_irregular"
                            ),
                            ReserveFundKind.VACATION.value: t("safety_funds.default_name_vacation"),
                        }
                        name_in.set_value(defaults[kind_value])

                kind_in.on("update:model-value", _on_kind_change)

                with ui.row().classes("w-full justify-end gap-2 mt-2"):
                    ui.button(t("common.cancel"), on_click=fund_dialog.close).props("flat")
                    save_btn = ui.button(t("common.save"), icon="check").props(
                        "color=primary unelevated"
                    )

            async def _save_fund() -> None:
                if account_in is None or account_in.value is None:
                    ui.notify(t("safety_funds.need_account"), type="warning")
                    return
                try:
                    kind = ReserveFundKind(kind_in.value)
                    name = (name_in.value or "").strip() or t(
                        f"safety_funds.default_name_{kind.value}"
                    )
                    target = Decimal(str(target_in.value or 0))
                    account_id = int(account_in.value)
                    multiplier = (
                        int(multiplier_in.value or 3) if kind == ReserveFundKind.EMERGENCY else None
                    )
                    from_spending = bool(derive_in.value) and kind == ReserveFundKind.EMERGENCY
                    target_date = _parse_date(target_date_in.value) if kind == GOAL_KIND else None
                except Exception as exc:  # pragma: no cover — defensive
                    ui.notify(str(exc), type="negative")
                    return

                async def _save(session: Any) -> None:
                    fund_svc = ReserveFundService(session)
                    if editing_state["id"] is None:
                        try:
                            payload = ReserveFundCreate(
                                name=name,
                                kind=kind,
                                target_amount=target,
                                backing_mode=ReserveFundBackingMode.ACCOUNT,
                                backing_account_id=account_id,
                                emergency_multiplier=multiplier,
                                target_from_spending=from_spending,
                                target_date=target_date,
                            )
                        except Exception as exc:  # pragma: no cover — defensive
                            ui.notify(str(exc), type="negative")
                            return
                        await fund_svc.create(payload)
                    else:
                        await fund_svc.update(
                            editing_state["id"],
                            ReserveFundUpdate(
                                name=name,
                                kind=kind,
                                target_amount=target,
                                backing_account_id=account_id,
                                emergency_multiplier=multiplier,
                                target_from_spending=from_spending,
                                target_date=target_date,
                            ),
                        )

                await with_session(_save)
                fund_dialog.close()
                ui.notify(t("safety_funds.saved"), type="positive")
                ui.navigate.reload()

            save_btn.on_click(_save_fund)

            def _open_add_dialog() -> None:
                if not account_opts:
                    ui.notify(t("safety_funds.need_account"), type="warning")
                    return
                editing_state["id"] = None
                dialog_title.set_text(t("safety_funds.dialog_title"))
                # On the Goals filter "Add" means a goal.
                kind = GOAL_KIND if goals_only else ReserveFundKind.EMERGENCY
                kind_in.set_value(kind.value)
                name_in.set_value(
                    t("safety_funds.default_name_goal")
                    if goals_only
                    else t(f"safety_funds.default_name_{kind.value}")
                )
                target_in.set_value(0)
                multiplier_in.set_value(3)
                multiplier_row.set_visibility(kind == ReserveFundKind.EMERGENCY)
                derive_in.set_value(False)
                derive_row.set_visibility(kind == ReserveFundKind.EMERGENCY)
                target_date_in.set_value("")
                target_date_in.set_visibility(kind == GOAL_KIND)
                _refresh_derive()
                if account_in is not None and account_opts:
                    account_in.set_value(next(iter(account_opts)))
                fund_dialog.open()

            add_btn.on_click(_open_add_dialog)

            def _open_edit_dialog(fund: ReserveFundWithProgress) -> None:
                editing_state["id"] = fund.id
                dialog_title.set_text(t("safety_funds.dialog_edit_title"))
                kind_in.set_value(fund.kind.value)
                name_in.set_value(fund.name)
                target_in.set_value(float(fund.target_amount))
                multiplier_in.set_value(fund.emergency_multiplier or 3)
                multiplier_row.set_visibility(fund.kind == ReserveFundKind.EMERGENCY)
                derive_in.set_value(fund.target_from_spending)
                derive_row.set_visibility(fund.kind == ReserveFundKind.EMERGENCY)
                target_date_in.set_value(fund.target_date.isoformat() if fund.target_date else "")
                target_date_in.set_visibility(fund.kind == GOAL_KIND)
                _refresh_derive()
                if (
                    account_in is not None
                    and fund.backing_account_id is not None
                    and fund.backing_account_id in account_opts
                ):
                    account_in.set_value(fund.backing_account_id)
                fund_dialog.open()

            # ── Delete confirmation dialog ───────────────────────────────
            pending_delete: dict[str, int | str] = {"id": 0, "name": ""}

            with ui.dialog() as delete_dialog, ui.card().classes("w-[440px] gap-3"):
                ui.label(t("safety_funds.confirm_delete_title")).classes("text-lg font-bold")
                delete_body = ui.label("").classes(BODY_MUTED)
                with ui.row().classes("w-full justify-end gap-2 mt-2"):
                    ui.button(t("common.cancel"), on_click=delete_dialog.close).props("flat")
                    confirm_delete_btn = ui.button(
                        t("safety_funds.confirm_delete_confirm"), icon="delete"
                    ).props("color=negative unelevated")

            async def _confirm_delete() -> None:
                fund_id = int(pending_delete["id"])

                async def _delete(session: Any) -> None:
                    await ReserveFundService(session).delete(fund_id)

                await with_session(_delete)
                delete_dialog.close()
                ui.notify(t("safety_funds.deleted"), type="positive")
                ui.navigate.reload()

            confirm_delete_btn.on_click(_confirm_delete)

            def _open_delete_dialog(fund: ReserveFundWithProgress) -> None:
                pending_delete["id"] = fund.id
                pending_delete["name"] = fund.name
                delete_body.set_text(t("safety_funds.confirm_delete_body", name=fund.name))
                delete_dialog.open()

            async def _archive_fund(fund_id: int) -> None:
                async def _archive(session: Any) -> None:
                    await ReserveFundService(session).archive(fund_id)

                await with_session(_archive)
                ui.notify(t("safety_funds.archived_msg"), type="positive")
                ui.navigate.reload()

            async def _unarchive_fund(fund_id: int) -> None:
                async def _unarchive(session: Any) -> None:
                    await ReserveFundService(session).unarchive(fund_id)

                await with_session(_unarchive)
                ui.notify(t("safety_funds.unarchived_msg"), type="positive")
                ui.navigate.reload()

            # ── Contribute dialog (goals) ────────────────────────────────
            goal_state: dict[str, Any] = {"fund": None}

            with ui.dialog() as contribute_dialog, ui.card().classes("w-[420px] gap-3"):
                contribute_title = ui.label("").classes("text-lg font-bold")
                contribute_amount = (
                    ui.number(
                        label=t("safety_funds.contribute_amount"),
                        min=0.01,
                        format="%.2f",
                        precision=2,
                    )
                    .props("dense outlined")
                    .classes("w-full")
                )
                contribute_from = (
                    ui.select(options={}, label=t("safety_funds.contribute_from"))
                    .props("dense outlined")
                    .classes("w-full")
                )
                with ui.row().classes("w-full justify-end gap-2 mt-2"):
                    ui.button(t("common.cancel"), on_click=contribute_dialog.close).props("flat")
                    contribute_btn = ui.button(t("safety_funds.contribute"), icon="savings").props(
                        "color=primary unelevated"
                    )

            def _other_accounts(fund: ReserveFundWithProgress) -> dict[int, str]:
                return {
                    aid: name
                    for aid, name in account_opts.items()
                    if aid != fund.backing_account_id
                }

            def _open_contribute(fund: ReserveFundWithProgress) -> None:
                options = _other_accounts(fund)
                if not options:
                    ui.notify(t("safety_funds.need_second_account"), type="warning")
                    return
                goal_state["fund"] = fund
                contribute_title.set_text(t("safety_funds.contribute_title", name=fund.name))
                contribute_amount.set_value(None)
                contribute_from.set_options(options, value=next(iter(options)))
                contribute_dialog.open()

            async def _contribute() -> None:
                fund: ReserveFundWithProgress = goal_state["fund"]
                if not contribute_amount.value or contribute_amount.value <= 0:
                    ui.notify(t("safety_funds.amount_positive"), type="warning")
                    return
                payload = GoalContribution(
                    amount=Decimal(str(contribute_amount.value)).quantize(Decimal("0.01")),
                    from_account_id=int(contribute_from.value),
                    date=datetime.date.today(),
                    description=t("safety_funds.contribution_description", name=fund.name),
                )

                async def _save(session: Any) -> None:
                    await ReserveFundService(session).contribute(fund.id, payload)

                try:
                    await with_session(_save)
                except KaletaError as exc:
                    notify_kaleta_error(exc)
                    return
                contribute_dialog.close()
                ui.notify(t("safety_funds.contributed"), type="positive")
                ui.navigate.reload()

            contribute_btn.on_click(_contribute)

            # ── Close-goal dialog ────────────────────────────────────────
            with ui.dialog() as close_dialog, ui.card().classes("w-[440px] gap-3"):
                close_title = ui.label("").classes("text-lg font-bold")
                close_body = ui.label("").classes(BODY_MUTED)
                release_to = (
                    ui.select(options={}, label=t("safety_funds.release_to"))
                    .props("dense outlined")
                    .classes("w-full")
                )
                with ui.row().classes("w-full justify-end gap-2 mt-2"):
                    ui.button(t("common.cancel"), on_click=close_dialog.close).props("flat")
                    close_btn = ui.button(t("safety_funds.close_goal"), icon="check_circle").props(
                        "color=primary unelevated"
                    )

            async def _open_close(fund: ReserveFundWithProgress) -> None:
                async def _source(session: Any) -> int | None:
                    return await ReserveFundService(session).last_contribution_source(fund.id)

                source = await with_session(_source)
                # 0 = keep the money where it is.
                options: dict[int, str] = {0: t("safety_funds.release_keep")}
                options.update(_other_accounts(fund))
                goal_state["fund"] = fund
                close_title.set_text(t("safety_funds.close_title", name=fund.name))
                close_body.set_text(
                    t("safety_funds.close_body", amount=_fmt_amount(fund.current_balance))
                )
                # Back where the money came from; with no contribution on
                # record, nowhere until the user picks an account.
                release_to.set_options(options, value=source if source in options else 0)
                close_dialog.open()

            async def _close_goal() -> None:
                fund: ReserveFundWithProgress = goal_state["fund"]
                target = int(release_to.value or 0)
                payload = GoalClose(
                    release_to_account_id=target or None,
                    date=datetime.date.today(),
                    description=t("safety_funds.release_description", name=fund.name),
                )

                async def _save(session: Any) -> None:
                    await ReserveFundService(session).close(fund.id, payload)

                try:
                    await with_session(_save)
                except KaletaError as exc:
                    notify_kaleta_error(exc)
                    return
                close_dialog.close()
                ui.notify(t("safety_funds.closed_msg"), type="positive")
                ui.navigate.reload()

            close_btn.on_click(_close_goal)

            # ── Active funds ─────────────────────────────────────────────
            if not active_funds:
                with (
                    ui.card().classes(SECTION_CARD),
                    ui.row().classes("w-full items-center gap-3"),
                ):
                    ui.icon("savings", size="1.8rem").classes("text-slate-400")
                    with ui.column().classes("gap-0.5"):
                        ui.label(t("safety_funds.empty_heading")).classes(SECTION_HEADING)
                        ui.label(t("safety_funds.empty_body")).classes(BODY_MUTED)

            if reservoirs:
                ui.add_body_html(RESERVOIR_VISIBILITY_JS)
            largest_target = max((f.target_amount for f in active_funds), default=Decimal("0"))
            for f in active_funds:
                _render_fund_card(
                    f,
                    account_opts,
                    reservoir=(
                        _FundReservoir(account_currency, largest_target) if reservoirs else None
                    ),
                    on_edit=_open_edit_dialog,
                    on_archive=_archive_fund,
                    on_delete=_open_delete_dialog,
                    on_contribute=_open_contribute,
                    on_close=_open_close,
                )

            # ── Archived funds ───────────────────────────────────────────
            if archived_funds:
                with (
                    ui.expansion(
                        t("safety_funds.archived_section_heading"),
                        icon="archive",
                    )
                    .classes("w-full mt-4")
                    .props("dense")
                ):
                    ui.label(t("safety_funds.archived_section_body")).classes(
                        f"{BODY_MUTED} text-xs mb-2"
                    )
                    for f in archived_funds:
                        _render_archived_card(
                            f,
                            account_opts,
                            on_unarchive=_unarchive_fund,
                            on_delete=_open_delete_dialog,
                        )


def _render_fund_card(
    fund: ReserveFundWithProgress,
    account_opts: dict[int, str],
    *,
    on_edit: Any,
    on_archive: Any,
    on_delete: Any,
    on_contribute: Any,
    on_close: Any,
    reservoir: _FundReservoir | None = None,
) -> None:
    is_goal = fund.kind == GOAL_KIND
    pct_clamped = min(float(fund.progress_pct), 1.0)
    colour = _progress_color(fund.progress_pct)
    account_name = (
        account_opts.get(fund.backing_account_id, "—")
        if fund.backing_account_id is not None
        else "—"
    )

    with ui.card().classes(SECTION_CARD):
        with ui.row().classes("w-full items-center justify-between gap-3"):
            with ui.row().classes("items-center gap-3"):
                ui.icon(_KIND_ICONS[fund.kind], size="1.6rem").classes("text-primary")
                with ui.column().classes("gap-0"):
                    ui.label(fund.name).classes("text-lg font-semibold")
                    ui.label(t(f"safety_funds.kind_{fund.kind.value}")).classes(BODY_MUTED)
            with ui.row().classes("items-center gap-1"):
                with ui.column().classes("items-end gap-0 mr-2"):
                    ui.label(
                        f"{_fmt_amount(fund.current_balance)} / {_fmt_amount(fund.target_amount)}"
                    ).classes("text-base font-semibold")
                    pct_label = round(float(fund.progress_pct) * 100)
                    ui.label(f"{pct_label}%").classes(f"text-sm text-{colour}")
                    if fund.target_from_spending:
                        ui.label(t("safety_funds.target_derived_badge")).classes(
                            f"{BODY_MUTED} text-xs"
                        )
                if fund.kind == ReserveFundKind.IRREGULAR:
                    # The plan behind the fund — its items — has a page of its own.
                    ui.button(
                        t("safety_funds.items"),
                        icon="list_alt",
                        on_click=lambda _e, fid=fund.id: ui.navigate.to(
                            f"/wizard/safety-funds/{fid}"
                        ),
                    ).props("flat dense no-caps color=primary")
                if is_goal:
                    ui.button(
                        t("safety_funds.contribute"),
                        icon="savings",
                        on_click=lambda _e, f=fund: on_contribute(f),
                    ).props("flat dense no-caps color=primary")
                icon_button(
                    "edit", t("safety_funds.edit"), on_click=lambda _e, f=fund: on_edit(f)
                ).props("flat dense round color=grey-7")
                if is_goal:
                    # Closing a goal is archiving it, with the money released.
                    icon_button(
                        "check_circle",
                        t("safety_funds.close_goal"),
                        on_click=lambda _e, f=fund: on_close(f),
                    ).props("flat dense round color=grey-7")
                else:
                    icon_button(
                        "archive",
                        t("safety_funds.archive"),
                        on_click=lambda _e, fid=fund.id: on_archive(fid),
                    ).props("flat dense round color=grey-7")
                icon_button(
                    "delete", t("safety_funds.delete"), on_click=lambda _e, f=fund: on_delete(f)
                ).props("flat dense round color=negative")

        # Progress bar — for emergency funds with a multiplier >= 2 we overlay
        # tick marks so each segment represents one "month of survival money"
        # (= target ÷ multiplier). For all other funds it's a plain bar.
        show_ticks = (
            fund.kind == ReserveFundKind.EMERGENCY
            and fund.emergency_multiplier is not None
            and fund.emergency_multiplier >= 2
        )
        if reservoir is not None:
            # Reservoir layout: the bar (and its month ticks) is replaced by
            # the reservoir; the header figures and the footer stay as they are.
            reservoir.render(fund, account_opts)
        elif show_ticks:
            # Slightly taller container so ticks stick out above and below the
            # 8px track — that way a single hard edge reads against green,
            # amber, red fills and the unfilled grey rail alike.
            with ui.element("div").classes("relative w-full mt-3 h-4 flex items-center"):
                ui.linear_progress(
                    value=pct_clamped, size="8px", show_value=False, color=colour
                ).classes("w-full")
                # Full-height dark ticks with a 2px width and a faint white
                # shadow. mypy/narrowing: show_ticks guard ensures multiplier.
                multiplier = fund.emergency_multiplier or 0
                for i in range(1, multiplier):
                    pct = round(i * 100 / multiplier)
                    ui.element("div").classes(
                        "absolute top-0 bottom-0 w-0.5 bg-slate-900/70 "
                        "[box-shadow:0_0_0_1px_rgba(255,255,255,0.35)] "
                        "-translate-x-1/2"
                    ).style(f"left: {pct}%;")
        else:
            ui.linear_progress(
                value=pct_clamped, size="8px", show_value=False, color=colour
            ).classes("w-full mt-3")

        with ui.row().classes("w-full items-center justify-between mt-2 text-xs"):
            ui.label(t("safety_funds.backed_by", account=account_name)).classes(BODY_MUTED)
            if is_goal and fund.target_date is not None and fund.monthly_pace is not None:
                ui.label(_goal_pace_text(fund)).classes(BODY_MUTED)
            # Survival-months footer: only for emergency funds with a multiplier
            # and a non-zero target (required for the per-chunk math).
            if (
                fund.kind == ReserveFundKind.EMERGENCY
                and fund.emergency_multiplier is not None
                and fund.emergency_multiplier >= 1
                and fund.target_amount > 0
            ):
                chunk = fund.target_amount / Decimal(fund.emergency_multiplier)
                survived = (fund.current_balance / chunk).quantize(Decimal("0.1"))
                ui.label(
                    t(
                        "safety_funds.survival_months",
                        months=f"{survived:.1f}",
                        goal=fund.emergency_multiplier,
                    )
                ).classes(BODY_MUTED)
            elif fund.kind == ReserveFundKind.EMERGENCY and fund.months_of_coverage is not None:
                # Legacy fallback: emergency fund without a multiplier still
                # gets the old trailing-spend line so the card isn't empty.
                months_txt = f"{fund.months_of_coverage:.1f}"
                if fund.emergency_multiplier is not None:
                    label_text = t(
                        "safety_funds.months_of_coverage_goal",
                        months=months_txt,
                        goal=fund.emergency_multiplier,
                    )
                else:
                    label_text = t(
                        "safety_funds.months_of_coverage",
                        months=months_txt,
                    )
                ui.label(label_text).classes(BODY_MUTED)


class _FundReservoir:
    """Draws a fund card's reservoir, sized against the page's largest target."""

    def __init__(self, account_currency: dict[int, str], largest_target: Decimal) -> None:
        self._currency = account_currency
        self._largest = largest_target

    def render(self, fund: ReserveFundWithProgress, account_opts: dict[int, str]) -> None:
        # No backing account — never set, or since deleted — means no water
        # to measure: the reservoir degrades to its empty state.
        account_id = fund.backing_account_id
        backed = account_id is not None and account_id in account_opts
        currency = self._currency.get(account_id, "") if account_id is not None else ""
        Reservoir(
            fund.name,
            fund.current_balance,
            fund.target_amount,
            currency,
            width=width_ratio(fund.target_amount, self._largest),
            available=backed,
        ).render()


def _goal_pace_text(fund: ReserveFundWithProgress) -> str:
    """The goal footer: what to put in each month to be ready on time."""
    by = fund.target_date.isoformat() if fund.target_date else ""
    pace = fund.monthly_pace or Decimal("0")
    if pace == 0:
        return t("safety_funds.goal_reached", date=by)
    if not fund.months_left:
        return t("safety_funds.goal_due_now", amount=_fmt_amount(pace), date=by)
    return t("safety_funds.goal_pace", amount=_fmt_amount(pace), date=by)


def _render_archived_card(
    fund: ReserveFundWithProgress,
    account_opts: dict[int, str],
    *,
    on_unarchive: Any,
    on_delete: Any,
) -> None:
    account_name = (
        account_opts.get(fund.backing_account_id, "—")
        if fund.backing_account_id is not None
        else "—"
    )
    with (
        ui.card().classes(f"{SECTION_CARD} opacity-75"),
        ui.row().classes("w-full items-center justify-between gap-3"),
    ):
        with ui.row().classes("items-center gap-3"):
            ui.icon(_KIND_ICONS[fund.kind], size="1.3rem").classes("text-slate-400")
            with ui.column().classes("gap-0"):
                ui.label(fund.name).classes("text-base font-medium")
                ui.label(t("safety_funds.backed_by", account=account_name)).classes(
                    f"{BODY_MUTED} text-xs"
                )
        with ui.row().classes("items-center gap-1"):
            ui.label(_fmt_amount(fund.target_amount)).classes(f"{BODY_MUTED} text-sm mr-2")
            icon_button(
                "unarchive",
                t("safety_funds.unarchive"),
                on_click=lambda _e, fid=fund.id: on_unarchive(fid),
            ).props("flat dense round color=primary")
            icon_button(
                "delete", t("safety_funds.delete"), on_click=lambda _e, f=fund: on_delete(f)
            ).props("flat dense round color=negative")
