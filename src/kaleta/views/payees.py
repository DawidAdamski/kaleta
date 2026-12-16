# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import html
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from nicegui import ui

from kaleta.exceptions import ConflictError
from kaleta.i18n import t
from kaleta.schemas.payee import PayeeCreate, PayeeResponse, PayeeUpdate
from kaleta.schemas.payee_identity import (
    PayeeIdentityCreate,
    PayeeIdentityResponse,
    PayeeIdentityUpdate,
)
from kaleta.services import DedupeService, PayeeService, with_session
from kaleta.services.dedupe_service import PayeeGroup
from kaleta.views.components.payee_merge import MergeConfirmDialog, PayeeMergeSuggestion
from kaleta.views.components.submit_form import submit_form
from kaleta.views.error_handling import handle_kaleta_error
from kaleta.views.layout import page_layout
from kaleta.views.settings.user_prefs import get_payee_dedupe_max_distance
from kaleta.views.theme import (
    BODY_MUTED,
    DIALOG_TITLE,
    PAGE_TITLE,
    SECTION_CARD,
    SECTION_HEADING,
    SELECTION_BAR,
    TABLE_SURFACE,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


def register() -> None:
    @ui.page("/payees")
    async def payees_page() -> None:

        # Mutable state
        dialog_payee_id: dict[str, int | None] = {"value": None}
        delete_id: dict[str, int | None] = {"value": None}
        selected_ids: list[int] = []

        # ── Add / Edit dialog ──────────────────────────────────────────────────
        dialog = ui.dialog()
        with dialog, ui.card().classes("w-[520px] gap-3"):
            dialog_title = ui.label("").classes(DIALOG_TITLE)

            async def _submit() -> None:
                name = (name_input.value or "").strip()
                if not name:
                    ui.notify(t("payees.name_required"), type="negative")
                    return
                payload = PayeeCreate(
                    name=name,
                    website=(website_input.value or "").strip() or None,
                    address=(address_input.value or "").strip() or None,
                    city=(city_input.value or "").strip() or None,
                    country=(country_input.value or "").strip() or None,
                    email=(email_input.value or "").strip() or None,
                    phone=(phone_input.value or "").strip() or None,
                    notes=(notes_input.value or "").strip() or None,
                )

                async def _save(session: Any) -> None:
                    svc = PayeeService(session)
                    if dialog_payee_id["value"] is None:
                        await svc.create(payload)
                        ui.notify(t("payees.created"), type="positive")
                    else:
                        await svc.update(
                            dialog_payee_id["value"],
                            PayeeUpdate(**payload.model_dump()),
                        )
                        ui.notify(t("payees.updated"), type="positive")

                await with_session(_save)
                dialog.close()
                payees_list.refresh()
                suggestions.refresh()

            with submit_form(_submit).classes("items-start gap-3", remove="gap-4"):
                name_input = ui.input(t("payees.name")).classes("w-full").props("autofocus")

                with ui.expansion(  # noqa: SIM117
                    t("payees.contact_details"), icon="contact_page"
                ).classes("w-full"):
                    with ui.column().classes("w-full gap-2"):
                        website_input = ui.input(t("payees.website")).classes("w-full")
                        with ui.row().classes("w-full gap-2"):
                            address_input = ui.input(t("payees.address")).classes("flex-1")
                            city_input = ui.input(t("payees.city")).classes("w-32")
                        with ui.row().classes("w-full gap-2"):
                            country_input = ui.input(t("payees.country")).classes("flex-1")
                            phone_input = ui.input(t("payees.phone")).classes("flex-1")
                        email_input = ui.input(t("payees.email")).classes("w-full")

                notes_input = (
                    ui.textarea(
                        t("payees.notes"),
                        placeholder=t("payees.notes_hint"),
                    )
                    .classes("w-full")
                    .props("rows=3 autogrow")
                )

                with ui.row().classes("w-full justify-end gap-2 mt-1"):
                    ui.button(t("common.cancel"), on_click=dialog.close).props("flat")
                    ui.button(t("common.save")).props("color=primary type=submit")

        # ── Delete dialog ──────────────────────────────────────────────────────
        delete_dialog = ui.dialog()
        with delete_dialog, ui.card().classes("w-[400px]"):
            delete_label = ui.label("").classes("text-base")
            with ui.row().classes("w-full justify-end gap-2 mt-4"):
                ui.button(t("common.cancel"), on_click=delete_dialog.close).props("flat")

                async def _do_delete() -> None:
                    pid = delete_id["value"]
                    if pid is not None:

                        async def _delete(session: Any) -> None:
                            await PayeeService(session).delete(pid)

                        await with_session(_delete)
                    ui.notify(t("payees.deleted"), type="positive")
                    delete_dialog.close()
                    payees_list.refresh()
                    suggestions.refresh()

                ui.button(t("common.delete"), icon="delete", on_click=_do_delete).props(
                    "color=negative"
                )

        # ── Merge dialog ───────────────────────────────────────────────────────
        merge_state: dict[str, Any] = {"keep_id": None, "merge_ids": [], "payee_options": {}}

        merge_dialog = ui.dialog()
        with merge_dialog, ui.card().classes("w-[440px] gap-3"):
            ui.label(t("payees.merge_title")).classes(DIALOG_TITLE)
            ui.label(t("payees.merge_hint")).classes(BODY_MUTED)
            merge_keep_sel = ui.select({}, label=t("payees.merge_keep")).classes("w-full")
            merge_new_name = (
                ui.input(
                    t("housekeeping.new_name_label"),
                    placeholder=t("housekeeping.new_name_placeholder"),
                )
                .props("maxlength=200")
                .classes("w-full")
            )
            with ui.row().classes("w-full justify-end gap-2 mt-2"):
                ui.button(t("common.cancel"), on_click=merge_dialog.close).props("flat")

                async def _do_merge() -> None:
                    keep = merge_keep_sel.value
                    if keep is None:
                        ui.notify(t("payees.merge_keep_required"), type="negative")
                        return
                    merge_ids = [i for i in merge_state["merge_ids"] if i != keep]
                    new_name = (merge_new_name.value or "").strip() or None

                    async def _merge(session: Any) -> None:
                        await PayeeService(session).merge(keep, merge_ids, new_name=new_name)

                    try:
                        await with_session(_merge)
                    except Exception as exc:
                        if handle_kaleta_error(exc):
                            return
                        raise
                    ui.notify(t("payees.merged"), type="positive")
                    selected_ids.clear()
                    merge_dialog.close()
                    payees_list.refresh()
                    selection_bar.refresh()
                    suggestions.refresh()

                ui.button(t("payees.merge_confirm"), icon="merge", on_click=_do_merge).props(
                    "color=primary"
                )

        # ── Helpers ────────────────────────────────────────────────────────────
        def _open_add() -> None:
            dialog_payee_id["value"] = None
            dialog_title.set_text(t("payees.add"))
            name_input.set_value("")
            website_input.set_value("")
            address_input.set_value("")
            city_input.set_value("")
            country_input.set_value("")
            email_input.set_value("")
            phone_input.set_value("")
            notes_input.set_value("")
            dialog.open()

        def _open_edit(payee: PayeeResponse) -> None:
            dialog_payee_id["value"] = payee.id
            dialog_title.set_text(t("payees.edit"))
            name_input.set_value(payee.name)
            website_input.set_value(payee.website or "")
            address_input.set_value(payee.address or "")
            city_input.set_value(payee.city or "")
            country_input.set_value(payee.country or "")
            email_input.set_value(payee.email or "")
            phone_input.set_value(payee.phone or "")
            notes_input.set_value(payee.notes or "")
            dialog.open()

        def _open_delete(payee: PayeeResponse, *, last_identity: bool = False) -> None:
            delete_id["value"] = payee.id
            key = (
                "payees.delete_last_identity_confirm" if last_identity else "payees.delete_confirm"
            )
            delete_label.set_text(t(key, name=payee.name))
            delete_dialog.open()

        def _open_merge(all_payees: list[PayeeResponse]) -> None:
            opts = {p.id: p.name for p in all_payees if p.id in selected_ids}
            merge_state["merge_ids"] = list(selected_ids)
            merge_state["payee_options"] = opts
            merge_keep_sel.options = opts
            merge_keep_sel.value = next(iter(opts)) if opts else None
            merge_new_name.set_value("")
            merge_dialog.open()

        # ── Selection action bar ───────────────────────────────────────────────
        @ui.refreshable
        def selection_bar() -> None:
            if len(selected_ids) >= 2:
                with ui.row().classes(
                    f"{SELECTION_BAR} w-full items-center gap-2 px-1 py-2 rounded"
                ):
                    ui.label(t("payees.selected_count", count=len(selected_ids))).classes(
                        "text-sm flex-1"
                    )
                    ui.button(
                        t("payees.merge"),
                        icon="merge",
                        on_click=lambda: _open_merge_from_bar(),
                    ).props("color=primary dense")

        def _open_merge_from_bar() -> None:
            # need current payees list — captured via closure from payees_list
            _open_merge(_current_payees["list"])

        _current_payees: dict[str, list[PayeeResponse]] = {"list": []}

        # ── Merge suggestions ──────────────────────────────────────────────────
        def _after_suggested_merge() -> None:
            selected_ids.clear()
            payees_list.refresh()
            selection_bar.refresh()
            suggestions.refresh()

        confirm = MergeConfirmDialog(on_done=_after_suggested_merge)
        payee_max_distance = get_payee_dedupe_max_distance()

        @ui.refreshable
        async def suggestions() -> None:
            async def _load(session: Any) -> list[PayeeGroup]:
                return await DedupeService(session).similar_payees(
                    payee_max_distance=payee_max_distance
                )

            groups = await with_session(_load)
            if not groups:
                return
            with ui.card().classes(SECTION_CARD):
                with ui.row().classes("w-full items-center gap-3"):
                    ui.label(t("payees.suggestions_heading")).classes(SECTION_HEADING)
                    ui.badge(t("housekeeping.group_count", count=len(groups))).props(
                        "color=amber-7 rounded"
                    )
                ui.label(t("payees.suggestions_hint")).classes(BODY_MUTED)
                for group in groups:
                    PayeeMergeSuggestion(group, confirm.ask)

        # ── Payees list ────────────────────────────────────────────────────────
        @ui.refreshable
        async def payees_list() -> None:
            async def _load(
                session: AsyncSession,
            ) -> tuple[list[tuple[PayeeResponse, int]], dict[int, list[PayeeIdentityResponse]]]:
                svc = PayeeService(session)
                rows_with_counts = await svc.list_with_counts()
                identities = await svc.identities_by_payee()
                return (
                    [(PayeeResponse.model_validate(p), cnt) for p, cnt in rows_with_counts],
                    {
                        pid: [PayeeIdentityResponse.model_validate(i) for i in items]
                        for pid, items in identities.items()
                    },
                )

            rows_with_counts, identities_by_payee = await with_session(_load)
            all_payees = [p for p, _ in rows_with_counts]
            _current_payees["list"] = all_payees

            if not all_payees:
                with ui.column().classes("w-full items-center py-20 gap-3 text-slate-400"):
                    ui.icon("person_off", size="4rem")
                    ui.label(t("payees.no_payees")).classes("text-lg")
                    ui.label(t("payees.no_payees_hint")).classes("text-sm text-center max-w-md")
                return

            tbl = (
                ui.table(
                    columns=[
                        {
                            "name": "name",
                            "label": t("payees.name"),
                            "field": "name",
                            "align": "left",
                            "sortable": True,
                        },
                        {
                            "name": "identities",
                            "label": t("payees.identities"),
                            "field": "identity_label",
                            "align": "left",
                        },
                        {
                            "name": "tx_count",
                            "label": t("payees.tx_count"),
                            "field": "tx_count",
                            "align": "right",
                        },
                        {
                            "name": "notes",
                            "label": t("payees.notes"),
                            "field": "notes",
                            "align": "left",
                        },
                        {
                            "name": "actions",
                            "label": "",
                            "field": "actions",
                            "align": "right",
                        },
                    ],
                    rows=[
                        {
                            "id": p.id,
                            "name": p.name,
                            "tx_count": cnt,
                            "notes": (p.notes or "")[:80],
                            **_identity_fields(identities_by_payee.get(p.id, [])),
                        }
                        for p, cnt in rows_with_counts
                    ],
                    row_key="id",
                )
                .classes(TABLE_SURFACE)
                .props("flat bordered selection=multiple")
            )

            tbl.add_slot("body", _body_slot())

            def _on_edit(e: object) -> None:
                pid = e.args  # type: ignore[attr-defined]
                payee = next((p for p in all_payees if p.id == pid), None)
                if payee:
                    _open_edit(payee)

            def _on_delete(e: object) -> None:
                pid = e.args  # type: ignore[attr-defined]
                payee = next((p for p in all_payees if p.id == pid), None)
                if payee:
                    _open_delete(payee)

            def _on_selection(e: object) -> None:
                rows_list = getattr(e, "args", None) or []
                selected_ids.clear()
                selected_ids.extend(r["id"] for r in rows_list)
                selection_bar.refresh()

            async def _refresh_identities(payee_id: int) -> None:
                async def _load_one(session: AsyncSession) -> list[PayeeIdentityResponse]:
                    items = await PayeeService(session).list_identities(payee_id)
                    return [PayeeIdentityResponse.model_validate(i) for i in items]

                fresh = await with_session(_load_one)
                for row in tbl.rows:
                    if row["id"] == payee_id:
                        row.update(_identity_fields(fresh))
                tbl.update()

            async def _identity_call(
                payee_id: int, action: Callable[[AsyncSession], Awaitable[None]]
            ) -> bool:
                try:
                    await with_session(action)
                except Exception as exc:
                    if handle_kaleta_error(exc):
                        await _refresh_identities(payee_id)
                        return False
                    raise
                await _refresh_identities(payee_id)
                return True

            async def _on_add_identity(e: object) -> None:
                args = getattr(e, "args", None) or {}
                payee_id = int(args["payee_id"])
                pattern = " ".join(str(args.get("pattern") or "").split())
                if not pattern:
                    return
                data = PayeeIdentityCreate(pattern=pattern[:200])

                async def _add(session: AsyncSession) -> None:
                    await PayeeService(session).add_identity(payee_id, data)

                if await _identity_call(payee_id, _add):
                    ui.notify(t("payees.identity_added"), type="positive")

            async def _on_edit_identity(e: object) -> None:
                args = getattr(e, "args", None) or {}
                payee_id = int(args["payee_id"])
                identity_id = int(args["id"])
                pattern = " ".join(str(args.get("pattern") or "").split())
                if not pattern:
                    await _refresh_identities(payee_id)
                    return
                data = PayeeIdentityUpdate(pattern=pattern[:200])

                async def _edit(session: AsyncSession) -> None:
                    await PayeeService(session).update_identity(payee_id, identity_id, data)

                if await _identity_call(payee_id, _edit):
                    ui.notify(t("payees.identity_updated"), type="positive")

            async def _on_delete_identity(e: object) -> None:
                args = getattr(e, "args", None) or {}
                payee_id = int(args["payee_id"])
                identity_id = int(args["id"])
                payee = next((p for p in all_payees if p.id == payee_id), None)
                if payee is None:
                    return

                async def _delete(session: AsyncSession) -> None:
                    await PayeeService(session).delete_identity(payee_id, identity_id)

                try:
                    await with_session(_delete)
                except ConflictError as exc:
                    # The last spelling cannot go on its own: offer deleting
                    # the payee instead of a dead-end error toast.
                    if exc.code == "last_identity":
                        _open_delete(payee, last_identity=True)
                    else:
                        handle_kaleta_error(exc)
                    return
                except Exception as exc:
                    if handle_kaleta_error(exc):
                        return
                    raise
                await _refresh_identities(payee_id)
                ui.notify(t("payees.identity_deleted"), type="positive")

            tbl.on("edit_p", _on_edit)
            tbl.on("delete_p", _on_delete)
            tbl.on("update:selected", _on_selection)
            tbl.on("add_identity", _on_add_identity)
            tbl.on("edit_identity", _on_edit_identity)
            tbl.on("delete_identity", _on_delete_identity)

        # ── Page ───────────────────────────────────────────────────────────────
        with page_layout(t("payees.title")):
            with ui.row().classes("w-full items-center justify-between"):
                ui.label(t("payees.title")).classes(PAGE_TITLE)
                ui.button(t("payees.add"), icon="person_add", on_click=_open_add).props(
                    "color=primary"
                )

            await suggestions()
            selection_bar()
            await payees_list()


def _identity_fields(identities: list[PayeeIdentityResponse]) -> dict[str, Any]:
    """Row fields behind a payee's identity toggle and its inline panel."""
    return {
        "identities": [{"id": i.id, "pattern": i.pattern} for i in identities],
        "identity_label": t("payees.identity_count", count=len(identities)),
    }


def _body_slot() -> str:
    """A payee row plus, when expanded, its identities — listed, edited, added inline.

    The panel row uses ``v-if`` so a collapsed payee renders no second copy of
    its name. Edits go through ``q-popup-edit``; its value lives in the popup,
    so the row data from the server is never mutated in the browser.
    """
    add_label = html.escape(t("payees.identity_add"))
    new_label = html.escape(t("payees.identity_new_label"))
    edit_label = html.escape(t("common.edit"), quote=True)
    delete_label = html.escape(t("common.delete"), quote=True)
    remove_label = html.escape(t("common.remove"), quote=True)
    return (
        '<q-tr :props="props">'
        '<q-td auto-width><q-checkbox v-model="props.selected" dense /></q-td>'
        '<q-td key="name" :props="props">{{ props.row.name }}</q-td>'
        '<q-td key="identities" :props="props">'
        '<q-btn flat dense no-caps size="sm" data-identities-toggle'
        ' :label="props.row.identity_label"'
        " :icon-right=\"props.expand ? 'expand_less' : 'expand_more'\""
        ' @click="props.expand = !props.expand" />'
        "</q-td>"
        '<q-td key="tx_count" :props="props">{{ props.row.tx_count }}</q-td>'
        '<q-td key="notes" :props="props">{{ props.row.notes }}</q-td>'
        '<q-td key="actions" :props="props" auto-width>'
        '<q-btn flat round dense icon="edit" color="primary" size="sm"'
        f' aria-label="{edit_label}"'
        " @click=\"$parent.$emit('edit_p', props.row.id)\" />"
        '<q-btn flat round dense icon="delete" color="negative" size="sm"'
        f' aria-label="{delete_label}"'
        " @click=\"$parent.$emit('delete_p', props.row.id)\" />"
        "</q-td>"
        "</q-tr>"
        '<q-tr v-if="props.expand" :props="props" data-identity-panel>'
        '<q-td colspan="100%">'
        '<div class="column q-gutter-xs q-py-xs q-pl-xl">'
        '<div v-for="ident in props.row.identities" :key="ident.id"'
        ' class="row items-center no-wrap q-gutter-sm" data-identity>'
        # A button, so Tab reaches the pattern and Enter opens its editor.
        # The size on a span: `.k-plain-button`'s `font:inherit` outranks
        # Tailwind's `text-sm` on the button itself.
        '<button type="button" class="k-plain-button cursor-pointer"'
        ' data-identity-pattern><span class="text-sm">{{ ident.pattern }}</span>'
        '<q-popup-edit :model-value="ident.pattern" v-slot="scope"'
        " @save=\"(val) => $parent.$emit('edit_identity',"
        ' {payee_id: props.row.id, id: ident.id, pattern: val})">'
        '<q-input v-model="scope.value" dense autofocus maxlength="200"'
        ' @keyup.enter="scope.set" />'
        "</q-popup-edit>"
        "</button>"
        '<q-btn flat round dense size="sm" icon="close" color="negative" data-identity-delete'
        f' aria-label="{remove_label}"'
        " @click=\"$parent.$emit('delete_identity', {payee_id: props.row.id, id: ident.id})\" />"
        "</div>"
        f'<div><q-btn flat dense no-caps size="sm" icon="add" color="primary" label="{add_label}"'
        " data-identity-add>"
        '<q-popup-edit model-value="" v-slot="scope"'
        " @save=\"(val) => $parent.$emit('add_identity', {payee_id: props.row.id, pattern: val})\">"
        f'<q-input v-model="scope.value" dense autofocus maxlength="200" label="{new_label}"'
        ' @keyup.enter="scope.set" />'
        "</q-popup-edit>"
        "</q-btn></div>"
        "</div>"
        "</q-td>"
        "</q-tr>"
    )
