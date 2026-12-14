# SPDX-License-Identifier: AGPL-3.0-or-later
import base64
from typing import Any

from nicegui import events, ui

from kaleta.exceptions import ValidationError
from kaleta.i18n import t
from kaleta.schemas.institution import (
    InstitutionCreate,
    InstitutionResponse,
    InstitutionType,
    InstitutionUpdate,
)
from kaleta.services import InstitutionService, with_session
from kaleta.services.institution_service import MAX_LOGO_BYTES, logo_mime_for
from kaleta.views.components.icon_button import icon_button
from kaleta.views.components.submit_form import submit_form
from kaleta.views.institution_avatar import institution_avatar, logo_url
from kaleta.views.layout import page_layout


def _logo_data_uri(content: bytes, mime: str) -> str:
    """An inline preview source for a freshly-uploaded logo (no row id yet)."""
    return f"data:{mime};base64,{base64.b64encode(content).decode('ascii')}"


def _type_labels() -> dict[str, str]:
    return {
        InstitutionType.BANK: t("institutions.bank"),
        InstitutionType.FINTECH: t("institutions.fintech"),
        InstitutionType.CREDIT_UNION: t("institutions.credit_union"),
        InstitutionType.BROKER: t("institutions.broker"),
        InstitutionType.INSURANCE: t("institutions.insurance"),
        InstitutionType.OTHER: t("institutions.other"),
    }


def register() -> None:
    @ui.page("/institutions")
    async def institutions_page() -> None:
        async def _load(session: Any) -> list[InstitutionResponse]:
            institutions = await InstitutionService(session).list()
            return [InstitutionResponse.model_validate(i) for i in institutions]

        institution_list = await with_session(_load)

        selected_id: list[int | None] = [None]
        # Pending logo uploads: (content, filename). The row has no id during
        # Add, so the bytes wait here and are stored right after create().
        add_logo_pending: list[tuple[bytes, str] | None] = [None]
        edit_logo_new: list[tuple[bytes, str] | None] = [None]
        edit_logo_cleared: list[bool] = [False]

        with page_layout(t("institutions.title")):
            with ui.row().classes("w-full items-center justify-between"):
                ui.label(t("institutions.title")).classes("text-2xl font-bold")
                ui.button(t("institutions.add"), icon="add", on_click=lambda: _open_add()).props(
                    "color=primary"
                )

            @ui.refreshable
            def institution_cards() -> None:
                labels = _type_labels()
                if not institution_list:
                    ui.label(t("institutions.no_institutions")).classes("text-slate-500 mt-8")
                    return
                with ui.grid(columns=3).classes("w-full gap-4"):
                    for inst in institution_list:
                        with ui.card().classes("p-4 gap-2"):
                            with ui.row().classes("items-center gap-3 w-full"):
                                institution_avatar(inst, size=40)
                                with ui.column().classes("gap-0 flex-1 min-w-0"):
                                    ui.label(inst.name).classes("font-bold text-base truncate")
                                    ui.label(labels.get(inst.type, inst.type)).classes(
                                        "text-xs text-slate-500"
                                    )
                            if inst.description:
                                ui.label(inst.description).classes(
                                    "text-sm text-slate-600 line-clamp-2"
                                )
                            if inst.website:
                                ui.label(inst.website).classes("text-xs text-blue-6 truncate")
                            with ui.row().classes("w-full justify-end gap-1 mt-1"):
                                icon_button(
                                    "edit",
                                    t("common.edit"),
                                    on_click=lambda i=inst: _open_edit(i),
                                    tooltip=False,
                                ).props("flat round dense color=primary size=sm")
                                icon_button(
                                    "delete",
                                    t("common.delete"),
                                    on_click=lambda i=inst: _open_delete(i),
                                    tooltip=False,
                                ).props("flat round dense color=negative size=sm")

            institution_cards()

        _swatch_style = (
            "width:36px;height:36px;border-radius:6px;"
            "border:1px solid rgba(0,0,0,0.2);flex-shrink:0;background:{}"
        )

        # ── Add dialog ────────────────────────────────────────────────────────
        with ui.dialog() as add_dialog, ui.card().classes("w-[480px]"):
            ui.label(t("institutions.add")).classes("text-lg font-bold mb-2")

            async def save_add() -> None:
                if not add_name.value or not add_name.value.strip():
                    ui.notify(t("institutions.name_required"), type="negative")
                    return
                data = InstitutionCreate(
                    name=add_name.value.strip(),
                    type=InstitutionType(add_type.value),
                    color=add_color.value.strip() or None,
                    website=add_website.value.strip() or None,
                    description=add_desc.value.strip() or None,
                )

                async def _persist(session: Any) -> InstitutionResponse:
                    svc = InstitutionService(session)
                    inst = await svc.create(data)
                    if add_logo_pending[0] is not None:
                        content, filename = add_logo_pending[0]
                        await svc.set_logo(inst.id, filename, content)
                        # set_logo committed and expired the row; reload the
                        # non-deferred attrs so has_logo is accurate (async-safe).
                        await session.refresh(inst)
                    return InstitutionResponse.model_validate(inst)

                institution_list.append(await with_session(_persist))
                institution_cards.refresh()
                ui.notify(t("institutions.created"), type="positive")
                add_dialog.close()

            with submit_form(save_add).classes("items-start"):
                add_name = ui.input(f"{t('common.name')} *").classes("w-full")
                add_type = ui.select(
                    {it.value: _type_labels()[it] for it in InstitutionType},
                    label=t("common.type"),
                    value=InstitutionType.BANK.value,
                ).classes("w-full")

                with ui.row().classes("items-center gap-2 w-full"):
                    add_swatch = ui.element("div").style(_swatch_style.format("#1976d2"))
                    add_color = ui.input(t("institutions.color"), value="#1976d2").classes("flex-1")

                    def _add_sync_swatch() -> None:
                        add_swatch.style(_swatch_style.format(add_color.value or "#1976d2"))

                    add_color.on_value_change(lambda _: _add_sync_swatch())

                    def _pick_add_color(e: object) -> None:
                        add_color.set_value(e.color)  # type: ignore[attr-defined]
                        _add_sync_swatch()

                    with icon_button("colorize", t("institutions.pick_color")).props(
                        "flat round dense"
                    ):
                        ui.color_picker(on_pick=_pick_add_color)

                add_website = ui.input(t("institutions.website")).classes("w-full")
                add_desc = ui.textarea(t("common.description")).classes("w-full").props("rows=2")

                with ui.row().classes("items-center gap-2 w-full"):
                    add_logo_preview = (
                        ui.image("")
                        .classes("rounded-lg bg-white")
                        .style(
                            "width:40px;height:40px;object-fit:contain;"
                            "border:1px solid rgba(0,0,0,0.1)"
                        )
                    )
                    add_logo_preview.visible = False

                    async def _add_upload(e: events.UploadEventArguments) -> None:
                        content = await e.file.read()
                        try:
                            mime = logo_mime_for(e.file.name)
                        except ValidationError:
                            ui.notify(t("institutions.logo_invalid_format"), type="negative")
                            return
                        if len(content) > MAX_LOGO_BYTES:
                            # Reject here so the oversize bytes never reach set_logo
                            # after create() — that would orphan a logo-less row.
                            ui.notify(t("institutions.logo_too_large"), type="negative")
                            return
                        add_logo_pending[0] = (content, e.file.name)
                        add_logo_preview.set_source(_logo_data_uri(content, mime))
                        add_logo_preview.visible = True

                    def _add_remove_logo() -> None:
                        add_logo_pending[0] = None
                        add_logo_preview.set_source("")
                        add_logo_preview.visible = False

                    ui.upload(
                        label=t("institutions.upload_logo"),
                        on_upload=_add_upload,
                        auto_upload=True,
                        max_files=1,
                    ).props("accept=image/* flat dense").classes("flex-1")
                    icon_button(
                        "close", t("institutions.remove_logo"), on_click=_add_remove_logo
                    ).props("flat round dense color=negative")

                with ui.row().classes("w-full justify-end gap-2 mt-4"):
                    ui.button(t("common.cancel"), on_click=add_dialog.close).props("flat")
                    ui.button(t("common.save")).props("color=primary type=submit")

        # ── Edit dialog ───────────────────────────────────────────────────────
        with ui.dialog() as edit_dialog, ui.card().classes("w-[480px]"):
            ui.label(t("institutions.edit")).classes("text-lg font-bold mb-2")

            async def save_edit() -> None:
                iid = selected_id[0]
                if iid is None:
                    return
                if not edit_name.value or not edit_name.value.strip():
                    ui.notify(t("institutions.name_required"), type="negative")
                    return
                data = InstitutionUpdate(
                    name=edit_name.value.strip(),
                    type=InstitutionType(edit_type.value),
                    color=edit_color.value.strip() or None,
                    website=edit_website.value.strip() or None,
                    description=edit_desc.value.strip() or None,
                )

                async def _persist(session: Any) -> InstitutionResponse | None:
                    svc = InstitutionService(session)
                    updated = await svc.update(iid, data)
                    if updated is None:
                        return None
                    if edit_logo_new[0] is not None:
                        content, filename = edit_logo_new[0]
                        await svc.set_logo(iid, filename, content)
                    elif edit_logo_cleared[0]:
                        await svc.clear_logo(iid)
                    await session.refresh(updated)
                    return InstitutionResponse.model_validate(updated)

                updated = await with_session(_persist)
                if updated:
                    for idx, inst in enumerate(institution_list):
                        if inst.id == iid:
                            institution_list[idx] = updated
                            break
                institution_cards.refresh()
                ui.notify(t("institutions.updated"), type="positive")
                edit_dialog.close()

            with submit_form(save_edit).classes("items-start"):
                edit_name = ui.input(f"{t('common.name')} *").classes("w-full")
                edit_type = ui.select(
                    {it.value: _type_labels()[it] for it in InstitutionType},
                    label=t("common.type"),
                ).classes("w-full")

                with ui.row().classes("items-center gap-2 w-full"):
                    edit_swatch = ui.element("div").style(_swatch_style.format("#1976d2"))
                    edit_color = ui.input(t("institutions.color"), value="#1976d2").classes(
                        "flex-1"
                    )

                    def _edit_sync_swatch() -> None:
                        edit_swatch.style(_swatch_style.format(edit_color.value or "#1976d2"))

                    edit_color.on_value_change(lambda _: _edit_sync_swatch())

                    def _pick_edit_color(e: object) -> None:
                        edit_color.set_value(e.color)  # type: ignore[attr-defined]
                        _edit_sync_swatch()

                    with icon_button("colorize", t("institutions.pick_color")).props(
                        "flat round dense"
                    ):
                        ui.color_picker(on_pick=_pick_edit_color)

                edit_website = ui.input(t("institutions.website")).classes("w-full")
                edit_desc = ui.textarea(t("common.description")).classes("w-full").props("rows=2")

                with ui.row().classes("items-center gap-2 w-full"):
                    edit_logo_preview = (
                        ui.image("")
                        .classes("rounded-lg bg-white")
                        .style(
                            "width:40px;height:40px;object-fit:contain;"
                            "border:1px solid rgba(0,0,0,0.1)"
                        )
                    )
                    edit_logo_preview.visible = False

                    async def _edit_upload(e: events.UploadEventArguments) -> None:
                        content = await e.file.read()
                        try:
                            mime = logo_mime_for(e.file.name)
                        except ValidationError:
                            ui.notify(t("institutions.logo_invalid_format"), type="negative")
                            return
                        if len(content) > MAX_LOGO_BYTES:
                            ui.notify(t("institutions.logo_too_large"), type="negative")
                            return
                        edit_logo_new[0] = (content, e.file.name)
                        edit_logo_cleared[0] = False
                        edit_logo_preview.set_source(_logo_data_uri(content, mime))
                        edit_logo_preview.visible = True

                    def _edit_remove_logo() -> None:
                        edit_logo_new[0] = None
                        edit_logo_cleared[0] = True
                        edit_logo_preview.set_source("")
                        edit_logo_preview.visible = False

                    ui.upload(
                        label=t("institutions.upload_logo"),
                        on_upload=_edit_upload,
                        auto_upload=True,
                        max_files=1,
                    ).props("accept=image/* flat dense").classes("flex-1")
                    icon_button(
                        "close", t("institutions.remove_logo"), on_click=_edit_remove_logo
                    ).props("flat round dense color=negative")

                with ui.row().classes("w-full justify-end gap-2 mt-4"):
                    ui.button(t("common.cancel"), on_click=edit_dialog.close).props("flat")
                    ui.button(t("common.save")).props("color=primary type=submit")

        # ── Delete dialog ─────────────────────────────────────────────────────
        with ui.dialog() as delete_dialog, ui.card().classes("w-96"):
            delete_label = ui.label("").classes("text-base mb-4")

            async def confirm_delete() -> None:
                iid = selected_id[0]
                if iid is None:
                    return

                async def _delete(session: Any) -> None:
                    await InstitutionService(session).delete(iid)

                await with_session(_delete)
                for inst in institution_list:
                    if inst.id == iid:
                        institution_list.remove(inst)
                        break
                institution_cards.refresh()
                ui.notify(t("institutions.deleted"), type="positive")
                delete_dialog.close()

            with ui.row().classes("w-full justify-end gap-2 mt-2"):
                ui.button(t("common.cancel"), on_click=delete_dialog.close).props("flat")
                ui.button(t("common.delete"), on_click=confirm_delete).props("color=negative")

        def _open_add() -> None:
            add_name.set_value("")
            add_type.set_value(InstitutionType.BANK.value)
            add_color.set_value("#1976d2")
            _add_sync_swatch()
            add_website.set_value("")
            add_desc.set_value("")
            add_logo_pending[0] = None
            add_logo_preview.set_source("")
            add_logo_preview.visible = False
            add_dialog.open()

        def _open_edit(inst: InstitutionResponse) -> None:
            selected_id[0] = inst.id
            edit_name.set_value(inst.name)
            edit_type.set_value(inst.type.value)
            edit_color.set_value(inst.color or "#1976d2")
            edit_website.set_value(inst.website or "")
            edit_desc.set_value(inst.description or "")
            _edit_sync_swatch()
            edit_logo_new[0] = None
            edit_logo_cleared[0] = False
            if inst.has_logo:
                edit_logo_preview.set_source(logo_url(inst))
                edit_logo_preview.visible = True
            else:
                edit_logo_preview.set_source("")
                edit_logo_preview.visible = False
            edit_dialog.open()

        def _open_delete(inst: InstitutionResponse) -> None:
            selected_id[0] = inst.id
            delete_label.set_text(t("institutions.delete_confirm", name=inst.name))
            delete_dialog.open()
