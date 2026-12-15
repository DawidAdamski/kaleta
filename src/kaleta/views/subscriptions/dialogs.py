# SPDX-License-Identifier: AGPL-3.0-or-later
"""Subscription add/edit/delete and detector confirm dialogs."""

from __future__ import annotations

import asyncio
import datetime
from collections.abc import Awaitable, Callable
from typing import Any

from nicegui import ui

from kaleta.exceptions import KaletaError
from kaleta.i18n import t
from kaleta.schemas.subscription import DetectorCandidate, SubscriptionResponse, SubscriptionUpdate
from kaleta.services import SubscriptionService, with_session
from kaleta.services.subscription_service import (
    SubscriptionFormError,
    parse_subscription_form,
    suggest_purpose_index,
)
from kaleta.views.error_handling import notify_kaleta_error, resolve_toast_text
from kaleta.views.theme import BODY_MUTED


def build_subscription_dialogs(
    *,
    sub_category_opts: dict[int, str],
    purpose_index_to_id: dict[int, int],
    detector_days: int | None,
) -> tuple[
    Callable[[], None],
    Callable[[SubscriptionResponse], None],
    Callable[[SubscriptionResponse], None],
    Callable[[DetectorCandidate], None],
    Callable[[DetectorCandidate], Awaitable[None]],
    Callable[[DetectorCandidate], Awaitable[None]],
    Callable[[int], Awaitable[None]],
    Callable[[int], Awaitable[None]],
    Callable[[int], Awaitable[None]],
]:
    editing_state: dict[str, int | None] = {"id": None, "old_category_id": None}
    pending_delete: dict[str, Any] = {"id": 0, "name": ""}
    pending_candidate: dict[str, DetectorCandidate | None] = {"cand": None}
    refile_state: dict[str, int] = {"sub_id": 0, "cat_id": 0}

    with ui.dialog() as fund_dialog, ui.card().classes("w-[520px] gap-3"):
        dialog_title = ui.label(t("subscriptions.dialog_title_new")).classes("text-lg font-bold")
        name_in = (
            ui.input(label=t("subscriptions.field_name")).props("dense outlined").classes("w-full")
        )
        with ui.row().classes("w-full gap-2"):
            amount_in = (
                ui.number(
                    label=t("subscriptions.field_amount"),
                    value=0,
                    min=0,
                    format="%.2f",
                    precision=2,
                )
                .props("dense outlined")
                .classes("flex-1")
            )
            cadence_in = (
                ui.number(
                    label=t("subscriptions.field_cadence"),
                    value=30,
                    min=1,
                    max=400,
                    format="%d",
                    precision=0,
                )
                .props("dense outlined")
                .classes("flex-1")
            )
        ui.label(t("subscriptions.field_cadence_hint")).classes(BODY_MUTED)
        with ui.row().classes("w-full gap-2"):
            first_seen_in = (
                ui.input(label=t("subscriptions.field_first_seen"))
                .props("dense outlined type=date")
                .classes("flex-1")
            )
            next_expected_in = (
                ui.input(label=t("subscriptions.field_next_expected"))
                .props("dense outlined type=date")
                .classes("flex-1")
            )
        # The category is the subscription's purpose child in the Subscriptions
        # tree (ADR-28): filing it here re-files the matching history (Part B).
        if sub_category_opts:
            category_in = (
                ui.select(
                    options=sub_category_opts,
                    label=t("subscriptions.field_category"),
                    with_input=True,
                )
                .props("dense outlined clearable")
                .classes("w-full")
            )
        else:
            category_in = None
        url_in = (
            ui.input(label=t("subscriptions.field_url")).props("dense outlined").classes("w-full")
        )
        notes_in = (
            ui.textarea(label=t("subscriptions.field_notes"))
            .props("dense outlined rows=3 autogrow")
            .classes("w-full")
        )
        auto_renew_cb = ui.checkbox(t("subscriptions.field_auto_renew"), value=True)

        with ui.row().classes("w-full justify-end gap-2 mt-2"):
            ui.button(t("common.cancel"), on_click=fund_dialog.close).props("flat")
            save_btn = ui.button(t("common.save"), icon="check").props("color=primary unelevated")

    with ui.dialog() as delete_dialog, ui.card().classes("w-[440px] gap-3"):
        ui.label(t("subscriptions.confirm_delete_title")).classes("text-lg font-bold")
        delete_body = ui.label("").classes(BODY_MUTED)
        with ui.row().classes("w-full justify-end gap-2 mt-2"):
            ui.button(t("common.cancel"), on_click=delete_dialog.close).props("flat")
            confirm_delete_btn = ui.button(
                t("subscriptions.confirm_delete_confirm"), icon="delete"
            ).props("color=negative unelevated")

    with ui.dialog() as cancel_dialog, ui.card().classes("w-[440px] gap-3"):
        ui.label(t("subscriptions.cancel_dialog_title")).classes("text-lg font-bold")
        cancel_date_in = (
            ui.input(label=t("subscriptions.cancel_dialog_date"))
            .props("dense outlined type=date")
            .classes("w-full")
        )
        ui.label(t("subscriptions.cancel_dialog_hint")).classes(BODY_MUTED)
        with ui.row().classes("w-full justify-end gap-2 mt-2"):
            ui.button(t("common.cancel"), on_click=cancel_dialog.close).props("flat")
            confirm_cancel_btn = ui.button(
                t("subscriptions.cancel_dialog_confirm"), icon="event_busy"
            ).props("color=amber-8 unelevated")

    with ui.dialog() as refile_dialog, ui.card().classes("w-[440px] gap-3"):
        ui.label(t("subscriptions.refile_title")).classes("text-lg font-bold")
        refile_body = ui.label("").classes(BODY_MUTED)
        with ui.row().classes("w-full justify-end gap-2 mt-2"):
            refile_skip_btn = ui.button(t("subscriptions.refile_skip")).props("flat")
            refile_confirm_btn = ui.button(
                t("subscriptions.refile_confirm"), icon="drive_file_move"
            ).props("color=primary unelevated")

    with ui.dialog() as confirm_dialog, ui.card().classes("w-[480px] gap-3"):
        ui.label(t("subscriptions.confirm_title")).classes("text-lg font-bold")
        confirm_body = ui.label("").classes(BODY_MUTED)
        default_sub_cat = next(iter(sub_category_opts)) if sub_category_opts else None
        sub_cat_select = (
            ui.select(
                options=sub_category_opts,
                label=t("subscriptions.confirm_sub_category"),
                value=default_sub_cat,
            )
            .props("dense outlined")
            .classes("w-full")
        )
        ui.label(t("subscriptions.confirm_hint")).classes(BODY_MUTED)
        with ui.row().classes("w-full justify-end gap-2 mt-2"):
            ui.button(t("common.cancel"), on_click=confirm_dialog.close).props("flat")
            confirm_track_btn = ui.button(t("subscriptions.detector_confirm"), icon="check").props(
                "color=primary unelevated"
            )

    def open_add_dialog() -> None:
        editing_state["id"] = None
        editing_state["old_category_id"] = None
        dialog_title.set_text(t("subscriptions.dialog_title_new"))
        name_in.set_value("")
        amount_in.set_value(0)
        cadence_in.set_value(30)
        first_seen_in.set_value("")
        next_expected_in.set_value("")
        if category_in is not None:
            category_in.set_value(None)
        url_in.set_value("")
        notes_in.set_value("")
        auto_renew_cb.set_value(True)
        fund_dialog.open()

    def open_edit_dialog(sub: SubscriptionResponse) -> None:
        editing_state["id"] = sub.id
        editing_state["old_category_id"] = sub.category_id
        dialog_title.set_text(t("subscriptions.dialog_title_edit"))
        name_in.set_value(sub.name)
        amount_in.set_value(float(sub.amount))
        cadence_in.set_value(sub.cadence_days)
        first_seen_in.set_value(sub.first_seen_at.isoformat() if sub.first_seen_at else "")
        next_expected_in.set_value(sub.next_expected_at.isoformat() if sub.next_expected_at else "")
        if category_in is not None:
            category_in.set_value(sub.category_id)
        url_in.set_value(sub.url or "")
        notes_in.set_value(sub.notes or "")
        auto_renew_cb.set_value(sub.auto_renew)
        fund_dialog.open()

    async def save_sub() -> None:
        try:
            payload = parse_subscription_form(
                name=name_in.value or "",
                amount_value=amount_in.value,
                cadence_value=cadence_in.value,
                first_seen_value=first_seen_in.value or "",
                next_expected_value=next_expected_in.value or "",
                category_id_value=category_in.value if category_in is not None else None,
                url_value=url_in.value or "",
                notes_value=notes_in.value or "",
                auto_renew=bool(auto_renew_cb.value),
            )
        except SubscriptionFormError as exc:
            ui.notify(resolve_toast_text(exc), type="warning")
            return

        editing_id = editing_state["id"]
        new_cat = payload.category_id
        old_cat = editing_state["old_category_id"]
        category_changed = editing_id is not None and new_cat is not None and new_cat != old_cat

        async def _persist(session: Any) -> int:
            sub_svc = SubscriptionService(session)
            if editing_id is None:
                await sub_svc.create(payload)
                return 0
            await sub_svc.update(editing_id, SubscriptionUpdate(**payload.model_dump()))
            # Filing under a new purpose child offers to re-file the history too,
            # over the same window the detector itself uses.
            if category_changed and new_cat is not None:
                return await sub_svc.count_refilable(editing_id, new_cat, window_days=detector_days)
            return 0

        movable = await with_session(_persist)
        fund_dialog.close()
        ui.notify(t("subscriptions.saved"), type="positive")
        if category_changed and editing_id is not None and new_cat is not None and movable > 0:
            refile_state["sub_id"] = editing_id
            refile_state["cat_id"] = new_cat
            refile_body.set_text(
                t(
                    "subscriptions.refile_body",
                    count=movable,
                    category=sub_category_opts.get(new_cat, ""),
                )
            )
            refile_dialog.open()
            return
        ui.navigate.reload()

    save_btn.on_click(save_sub)

    async def confirm_refile() -> None:
        async def _refile(session: Any) -> None:
            await SubscriptionService(session).refile(
                refile_state["sub_id"], refile_state["cat_id"], window_days=detector_days
            )

        await with_session(_refile)
        refile_dialog.close()
        ui.notify(t("subscriptions.refiled"), type="positive")
        ui.navigate.reload()

    def skip_refile() -> None:
        # The subscription's own filing is already saved; leave the history as it is.
        refile_dialog.close()
        ui.navigate.reload()

    refile_confirm_btn.on_click(confirm_refile)
    refile_skip_btn.on_click(skip_refile)

    def open_delete_dialog(sub: SubscriptionResponse) -> None:
        pending_delete["id"] = sub.id
        pending_delete["name"] = sub.name
        delete_body.set_text(t("subscriptions.confirm_delete_body", name=sub.name))
        delete_dialog.open()

    async def confirm_delete() -> None:
        async def _delete(session: Any) -> None:
            await SubscriptionService(session).delete(int(pending_delete["id"]))

        await with_session(_delete)
        delete_dialog.close()
        ui.notify(t("subscriptions.deleted"), type="positive")
        ui.navigate.reload()

    confirm_delete_btn.on_click(confirm_delete)

    async def do_track() -> None:
        cand = pending_candidate["cand"]
        if cand is None:
            return
        sub_cat_id = int(sub_cat_select.value) if sub_cat_select.value is not None else None

        async def _track(session: Any) -> None:
            await SubscriptionService(session).create_from_candidate(
                cand,
                sub_category_id=sub_cat_id,
                window_days=detector_days,
            )

        await with_session(_track)
        confirm_dialog.close()
        ui.notify(t("subscriptions.tracked", name=cand.payee_name), type="positive")
        ui.navigate.reload()

    confirm_track_btn.on_click(do_track)

    # Tracked so a silent track is not garbage-collected before it finishes.
    background_tasks: set[asyncio.Task[None]] = set()

    async def silent_track_async(cand: DetectorCandidate) -> None:
        async def _track(session: Any) -> None:
            await SubscriptionService(session).create_from_candidate(cand)

        await with_session(_track)
        ui.notify(t("subscriptions.tracked", name=cand.payee_name), type="positive")
        ui.navigate.reload()

    def silent_track(cand: DetectorCandidate) -> None:
        task = asyncio.create_task(silent_track_async(cand))
        background_tasks.add(task)
        task.add_done_callback(background_tasks.discard)

    def confirm_candidate(cand: DetectorCandidate) -> None:
        pending_candidate["cand"] = cand
        confirm_body.set_text(t("subscriptions.confirm_body", name=cand.payee_name))
        if not sub_category_opts:
            silent_track(cand)
            return
        # Pre-select the purpose a curated merchant map suggests (Part B); the
        # user can still change it before confirming.
        index = suggest_purpose_index(cand.payee_name)
        suggested = purpose_index_to_id.get(index) if index is not None else None
        sub_cat_select.set_value(suggested if suggested is not None else default_sub_cat)
        confirm_dialog.open()

    async def dismiss_candidate(cand: DetectorCandidate) -> None:
        async def _dismiss(session: Any) -> None:
            await SubscriptionService(session).dismiss_candidate(cand)

        await with_session(_dismiss)
        ui.notify(t("subscriptions.dismissed_msg"), type="info")
        ui.navigate.reload()

    async def plan_candidate(cand: DetectorCandidate) -> None:
        async def _plan(session: Any) -> None:
            await SubscriptionService(session).create_planned_from_candidate(cand)

        try:
            await with_session(_plan)
        except KaletaError as exc:
            notify_kaleta_error(exc)
            return
        ui.notify(t("subscriptions.planned_created", name=cand.payee_name), type="positive")
        ui.navigate.reload()

    async def mute(sub_id: int) -> None:
        async def _mute(session: Any) -> None:
            await SubscriptionService(session).mute_one_cycle(sub_id)

        await with_session(_mute)
        ui.notify(t("subscriptions.muted"), type="positive")
        ui.navigate.reload()

    pending_cancel: dict[str, int] = {"id": 0}

    async def cancel(sub_id: int) -> None:
        pending_cancel["id"] = sub_id
        cancel_date_in.set_value(datetime.date.today().isoformat())
        cancel_dialog.open()

    async def confirm_cancel() -> None:
        try:
            effective_on = datetime.date.fromisoformat(cancel_date_in.value or "")
        except ValueError:
            ui.notify(t("subscriptions.cancel_dialog_date_required"), type="negative")
            return

        async def _cancel(session: Any) -> None:
            await SubscriptionService(session).cancel(
                pending_cancel["id"], effective_on=effective_on
            )

        await with_session(_cancel)
        cancel_dialog.close()
        ui.notify(t("subscriptions.cancelled"), type="positive")
        ui.navigate.reload()

    confirm_cancel_btn.on_click(confirm_cancel)

    async def reactivate(sub_id: int) -> None:
        async def _reactivate(session: Any) -> None:
            await SubscriptionService(session).reactivate(sub_id)

        await with_session(_reactivate)
        ui.notify(t("subscriptions.reactivated"), type="positive")
        ui.navigate.reload()

    return (
        open_add_dialog,
        open_edit_dialog,
        open_delete_dialog,
        confirm_candidate,
        dismiss_candidate,
        plan_candidate,
        mute,
        cancel,
        reactivate,
    )
