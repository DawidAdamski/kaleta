# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from collections import defaultdict
from typing import Any

from nicegui import app, ui

from kaleta.i18n import t
from kaleta.schemas.account import (
    AccountActivityResponse,
    AccountCreate,
    AccountType,
    AccountUpdate,
)
from kaleta.schemas.institution import InstitutionResponse
from kaleta.services import AccountService, InstitutionService, with_session
from kaleta.views.components.icon_button import icon_button
from kaleta.views.components.submit_form import submit_form
from kaleta.views.institution_avatar import institution_avatar
from kaleta.views.layout import page_layout
from kaleta.views.theme import BODY_MUTED, PAGE_TITLE, SECTION_CARD, SEGMENT


def _fmt_activity(value: object | None) -> str:
    if value is None:
        return "—"
    iso = getattr(value, "isoformat", None)
    if callable(iso):
        return str(iso())
    return "—"


def _activity_sort_key(account: AccountActivityResponse) -> tuple[int, str, str]:
    """Unloaded accounts first within a group (cluster empty last-activity)."""
    newest = account.newest_transaction_date
    if newest is None:
        return (0, "", account.name.lower())
    return (1, newest.isoformat(), account.name.lower())


COMMON_CURRENCIES: list[str] = [
    "PLN",
    "EUR",
    "USD",
    "GBP",
    "CHF",
    "JPY",
    "CZK",
    "HUF",
    "NOK",
    "SEK",
    "DKK",
]

_TYPE_ICONS: dict[str, str] = {
    AccountType.CHECKING: "account_balance_wallet",
    AccountType.SAVINGS: "savings",
    AccountType.CASH: "payments",
    AccountType.CREDIT: "credit_card",
}


def _type_labels() -> dict[str, str]:
    return {
        AccountType.CHECKING: t("accounts.checking"),
        AccountType.SAVINGS: t("accounts.savings"),
        AccountType.CASH: t("accounts.cash"),
        AccountType.CREDIT: t("accounts.credit"),
    }


def _group_icon(by: str, name: str, accts: list[AccountActivityResponse]) -> str:
    labels = _type_labels()
    if by == "type":
        rev = {v: k for k, v in labels.items()}
        atype = rev.get(name)
        return _TYPE_ICONS.get(atype, "folder") if atype else "folder"
    return "account_balance" if accts and accts[0].institution_id else "folder_off"


def register() -> None:
    @ui.page("/accounts")
    async def accounts_page() -> None:
        async def _load_page(
            session: Any,
        ) -> tuple[list[AccountActivityResponse], list[InstitutionResponse]]:
            accounts = await AccountService(session).list_with_activity()
            institutions = await InstitutionService(session).list()
            return (
                accounts,
                [InstitutionResponse.model_validate(i) for i in institutions],
            )

        account_list, institution_list = await with_session(_load_page)
        institutions_by_id: dict[int, InstitutionResponse] = {i.id: i for i in institution_list}

        inst_options: dict[int, str] = {0: t("common.none")}
        inst_options.update({i.id: i.name for i in institution_list})
        state: dict[str, Any] = {
            "group_by": app.storage.user.get("accounts_group_by", "type"),
            "selected_id": None,
        }
        # Collapsed group keys stored in user storage so they survive page reloads.
        # Key format: "{group_by}:{group_name}"
        _collapsed: set[str] = set(app.storage.user.get("accounts_collapsed", []))

        def _is_expanded(gk: str) -> bool:
            return gk not in _collapsed

        def _set_expanded(gk: str, expanded: bool) -> None:
            if expanded:
                _collapsed.discard(gk)
            else:
                _collapsed.add(gk)
            app.storage.user["accounts_collapsed"] = list(_collapsed)

        def _set_group(by: str | None) -> None:
            if by not in ("type", "institution"):
                return
            state["group_by"] = by
            app.storage.user["accounts_group_by"] = by
            account_table.refresh()

        with page_layout(t("accounts.title")):
            # ── Dialogs (defined first so handlers below can reference them) ──

            with ui.dialog() as add_dialog, ui.card().classes("w-[420px]"):
                ui.label(t("accounts.add")).classes("text-lg font-bold mb-2")

                async def save_add() -> None:
                    # Enter saves with the field still focused, and a number field only
                    # applies its limits and rounding when it loses the focus.
                    add_balance.sanitize()
                    if not add_name.value or not add_name.value.strip():
                        ui.notify(t("accounts.name_required"), type="negative")
                        return
                    inst_id = add_inst.value if add_inst.value != 0 else None
                    data = AccountCreate(
                        name=add_name.value.strip(),
                        type=AccountType(add_type.value),
                        balance=add_balance.value,
                        currency=add_currency.value or "PLN",
                        institution_id=inst_id,
                    )

                    async def _persist(session: Any) -> AccountActivityResponse | None:
                        created = await AccountService(session).create(data)
                        return await AccountService(session).get_activity_row(created.id)

                    reloaded_acc = await with_session(_persist)
                    if reloaded_acc:
                        account_list.append(reloaded_acc)
                    account_table.refresh()
                    ui.notify(t("accounts.created"), type="positive")
                    add_dialog.close()

                with submit_form(save_add).classes("items-start"):
                    add_name = ui.input(f"{t('common.name')} *").classes("w-full")
                    add_type = ui.select(
                        {at.value: _type_labels()[at] for at in AccountType},
                        label=t("common.type"),
                        value=AccountType.CHECKING.value,
                    ).classes("w-full")
                    add_currency = (
                        ui.select(
                            COMMON_CURRENCIES,
                            label=t("accounts.currency"),
                            value="PLN",
                        )
                        .classes("w-full")
                        .tooltip(t("accounts.currency_hint"))
                    )
                    add_balance = ui.number(
                        t("common.balance"), value=0, format="%.2f", precision=2
                    ).classes("w-full")
                    add_inst = ui.select(
                        inst_options, label=t("common.institution"), value=0
                    ).classes("w-full")

                    with ui.row().classes("w-full justify-end gap-2 mt-4"):
                        ui.button(t("common.cancel"), on_click=add_dialog.close).props("flat")
                        ui.button(t("common.save")).props("color=primary type=submit")

            with ui.dialog() as edit_dialog, ui.card().classes("w-[420px]"):
                ui.label(t("accounts.edit")).classes("text-lg font-bold mb-2")

                async def save_edit() -> None:
                    aid = state["selected_id"]
                    if aid is None:
                        return
                    if not edit_name.value or not edit_name.value.strip():
                        ui.notify(t("accounts.name_required"), type="negative")
                        return
                    inst_id = edit_inst.value if edit_inst.value != 0 else None
                    data = AccountUpdate(
                        name=edit_name.value.strip(),
                        type=AccountType(edit_type.value),
                        currency=edit_currency.value or "PLN",
                        institution_id=inst_id,
                    )
                    new_balance = AccountService.edited_balance(
                        state["opened_balance"], edit_balance.value
                    )
                    if new_balance is not None:
                        data.balance = new_balance

                    async def _persist(session: Any) -> AccountActivityResponse | None:
                        updated_row = await AccountService(session).update(aid, data)
                        if updated_row is None:
                            return None
                        row = await AccountService(session).get_activity_row(aid)
                        if row is None:
                            return None
                        previous = next((a for a in account_list if a.id == aid), None)
                        if previous is None:
                            return row
                        return row.model_copy(
                            update={
                                "newest_transaction_date": previous.newest_transaction_date,
                                "last_import_at": previous.last_import_at,
                                "last_import_filename": previous.last_import_filename,
                            }
                        )

                    updated = await with_session(_persist)
                    if updated:
                        for idx, a in enumerate(account_list):
                            if a.id == aid:
                                account_list[idx] = updated
                                break
                    account_table.refresh()
                    ui.notify(t("accounts.updated"), type="positive")
                    edit_dialog.close()

                with submit_form(save_edit).classes("items-start"):
                    edit_name = ui.input(f"{t('common.name')} *").classes("w-full")
                    edit_type = ui.select(
                        {at.value: _type_labels()[at] for at in AccountType},
                        label=t("common.type"),
                    ).classes("w-full")
                    edit_currency = (
                        ui.select(
                            COMMON_CURRENCIES,
                            label=t("accounts.currency"),
                            value="PLN",
                        )
                        .classes("w-full")
                        .tooltip(t("accounts.currency_hint"))
                    )
                    edit_balance = (
                        ui.number(t("common.balance"), format="%.2f", precision=2)
                        .classes("w-full")
                        .props(f'hint="{t("accounts.balance_hint")}"')
                    )
                    edit_inst = ui.select(
                        inst_options, label=t("common.institution"), value=0
                    ).classes("w-full")

                    with ui.row().classes("w-full justify-end gap-2 mt-4"):
                        ui.button(t("common.cancel"), on_click=edit_dialog.close).props("flat")
                        ui.button(t("common.save")).props("color=primary type=submit")

            with ui.dialog() as delete_dialog, ui.card().classes("w-96"):
                delete_label = ui.label("").classes("text-base mb-4")

                async def confirm_delete() -> None:
                    aid = state["selected_id"]
                    if aid is None:
                        return

                    async def _delete(session: Any) -> None:
                        await AccountService(session).delete(aid)

                    await with_session(_delete)
                    for a in account_list:
                        if a.id == aid:
                            account_list.remove(a)
                            break
                    account_table.refresh()
                    ui.notify(t("accounts.deleted"), type="positive")
                    delete_dialog.close()

                with ui.row().classes("w-full justify-end gap-2 mt-2"):
                    ui.button(t("common.cancel"), on_click=delete_dialog.close).props("flat")
                    ui.button(t("common.delete"), on_click=confirm_delete).props("color=negative")

            # ── Action handlers (defined after dialogs, before table) ─────────

            def _open_add() -> None:
                add_name.set_value("")
                add_type.set_value(AccountType.CHECKING.value)
                add_currency.set_value("PLN")
                add_balance.set_value(0)
                add_inst.set_value(0)
                add_dialog.open()

            def _open_edit(a: AccountActivityResponse) -> None:
                state["selected_id"] = a.id
                edit_name.set_value(a.name)
                edit_type.set_value(a.type.value)
                edit_currency.set_value(a.currency)
                edit_balance.set_value(float(a.balance))
                state["opened_balance"] = a.balance
                edit_inst.set_value(a.institution_id or 0)
                edit_dialog.open()

            def _open_delete(a: AccountActivityResponse) -> None:
                state["selected_id"] = a.id
                delete_label.set_text(t("accounts.delete_confirm", name=a.name))
                delete_dialog.open()

            # ── Header ────────────────────────────────────────────────────────
            with ui.row().classes("w-full items-center justify-between gap-4 flex-wrap"):
                ui.label(t("accounts.title")).classes(PAGE_TITLE)
                with ui.row().classes("gap-2 items-center"):
                    ui.label(t("accounts.group_by")).classes(BODY_MUTED)
                    # `k-segment` is the brand's group-by control (its CSS says
                    # so): it fills the chosen option with ink so the active
                    # grouping is visible at a glance, which a plain
                    # `color=primary` toggle left ambiguous.
                    ui.toggle(
                        {
                            "type": t("accounts.group_type"),
                            "institution": t("accounts.group_institution"),
                        },
                        value=state["group_by"],
                        on_change=lambda e: _set_group(e.value),
                    ).props("dense unelevated no-caps toggle-text-color=info").classes(SEGMENT)
                    ui.button(t("accounts.add"), icon="add", on_click=_open_add).props(
                        "color=primary"
                    )

            # ── Account table ─────────────────────────────────────────────────
            @ui.refreshable
            def account_table() -> None:
                labels = _type_labels()
                by = state["group_by"]

                groups: dict[str, list[AccountActivityResponse]] = defaultdict(list)
                if by == "institution":
                    inst_name_by_id: dict[int, str] = {i.id: i.name for i in institution_list}
                    for a in account_list:
                        key = inst_name_by_id.get(
                            a.institution_id or -1, t("accounts.no_institution")
                        )
                        groups[key].append(a)
                else:
                    for a in account_list:
                        groups[labels.get(a.type, a.type.value)].append(a)

                if not groups:
                    ui.label(t("accounts.no_accounts")).classes(f"{BODY_MUTED} mt-8")
                    return

                for group_name in sorted(groups.keys()):
                    accts = sorted(groups[group_name], key=_activity_sort_key)
                    group_key = f"{by}:{group_name}"
                    exp = ui.expansion(
                        group_name,
                        icon=_group_icon(by, group_name, accts),
                        value=_is_expanded(group_key),
                    ).classes(f"{SECTION_CARD} mb-2")
                    exp.on("after-show", lambda gk=group_key: _set_expanded(gk, True))
                    exp.on("after-hide", lambda gk=group_key: _set_expanded(gk, False))

                    with exp:
                        # Column headers
                        with ui.row().classes(
                            "w-full px-4 py-1 text-xs text-slate-500 font-medium border-b"
                        ):
                            ui.label(t("common.name")).classes("flex-1")
                            if by == "type":
                                ui.label(t("common.institution")).classes("w-44")
                            else:
                                ui.label(t("common.type")).classes("w-44")
                            ui.label(t("common.balance")).classes("w-36 text-right pr-2")
                            ui.label(t("accounts.last_activity")).classes("w-36")
                            ui.label("").classes("w-20")

                        # Account rows — Python buttons, no JS event emission
                        for a in accts:
                            inst = (
                                institutions_by_id.get(a.institution_id)
                                if a.institution_id
                                else None
                            )
                            with ui.row().classes("w-full px-4 py-2 items-center border-b"):
                                with ui.row().classes("flex-1 items-center gap-2 min-w-0"):
                                    institution_avatar(inst, size=24)
                                    ui.label(a.name).classes("font-medium truncate")
                                if by == "type":
                                    ui.label(inst.name if inst else "—").classes(
                                        "w-44 text-slate-500 text-sm"
                                    )
                                else:
                                    ui.label(labels.get(a.type, a.type.value)).classes(
                                        "w-44 text-slate-500 text-sm"
                                    )
                                ui.label(f"{a.balance:,.2f} {a.currency}").classes(
                                    "w-36 text-right font-mono text-sm pr-2"
                                )
                                ui.label(_fmt_activity(a.newest_transaction_date)).classes(
                                    "w-36 text-sm font-mono"
                                )
                                with ui.row().classes("w-20 justify-end gap-1"):
                                    icon_button(
                                        "edit",
                                        t("common.edit"),
                                        on_click=lambda acc=a: _open_edit(acc),
                                        tooltip=False,
                                    ).props("flat round dense color=primary size=sm")
                                    icon_button(
                                        "delete",
                                        t("common.delete"),
                                        on_click=lambda acc=a: _open_delete(acc),
                                        tooltip=False,
                                    ).props("flat round dense color=negative size=sm")

            account_table()
