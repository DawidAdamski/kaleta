# SPDX-License-Identifier: AGPL-3.0-or-later
from typing import Any

from nicegui import app, ui

from kaleta.i18n import t
from kaleta.schemas.category import CategoryCreate, CategoryResponse, CategoryType, CategoryUpdate
from kaleta.schemas.category_template import TemplateSelection
from kaleta.services import CategoryService, CategoryTemplateService, with_session
from kaleta.views.components.icon_button import icon_button
from kaleta.views.components.submit_form import submit_form
from kaleta.views.layout import page_layout
from kaleta.views.theme import BODY_MUTED, DIALOG_TITLE, PAGE_TITLE, SECTION_CARD


def register() -> None:
    @ui.page("/categories")
    async def categories_page() -> None:

        edit_state: dict[str, int | None] = {"id": None}
        delete_state: dict[str, int | None] = {"id": None}

        # ── Add dialog ────────────────────────────────────────────────────
        with ui.dialog() as add_dialog, ui.card().classes("w-96"):
            ui.label(t("categories.add")).classes(f"{DIALOG_TITLE} mb-2")

            async def save_add() -> None:
                if not add_name.value.strip():
                    ui.notify(t("categories.name_required"), type="negative")
                    return
                parent_id = add_parent.value if add_parent.value != 0 else None
                data = CategoryCreate(
                    name=add_name.value.strip(),
                    type=CategoryType(add_type.value),
                    parent_id=parent_id,
                )

                async def _persist(session: Any) -> None:
                    await CategoryService(session).create(data)

                await with_session(_persist)
                ui.notify(t("categories.created"), type="positive")
                add_name.set_value("")
                add_parent.set_value(0)
                add_dialog.close()
                category_list.refresh()

            with submit_form(save_add).classes("items-start"):
                add_name = ui.input(f"{t('common.name')} *").classes("w-full")
                add_type = ui.select(
                    {
                        CategoryType.EXPENSE.value: t("common.expense"),
                        CategoryType.INCOME.value: t("common.income"),
                    },
                    label=t("common.type"),
                    value=CategoryType.EXPENSE.value,
                ).classes("w-full")
                add_parent = ui.select(
                    {0: t("categories.none_parent")}, label=t("categories.parent"), value=0
                ).classes("w-full")

                async def _load_add_parents(cat_type: str, select: int = 0) -> None:
                    async def _load(session: Any) -> list[CategoryResponse]:
                        return await CategoryService(session).list_tree(type=CategoryType(cat_type))

                    roots = await with_session(_load)
                    options: dict[int, str] = {0: t("categories.none_parent")}
                    options.update({c.id: c.name for c in roots})
                    add_parent.set_options(options, value=select if select in options else 0)

                async def _on_add_type_change(cat_type: str) -> None:
                    # Reload the parent list only for an *interactive* type change
                    # while the dialog is open. During the preset flow
                    # (open_add_dialog) the dialog is still closed and sets the
                    # parent itself; reacting here would schedule a second load
                    # that lands after the preset and resets the Parent select to
                    # "no parent" — so an "add subcategory" would be saved as a
                    # top-level root (the race this guards against).
                    if not add_dialog.value:
                        return
                    await _load_add_parents(cat_type)

                add_type.on_value_change(lambda e: _on_add_type_change(e.value))

                with ui.row().classes("w-full justify-end gap-2 mt-4"):
                    ui.button(t("common.cancel"), on_click=add_dialog.close).props("flat")
                    ui.button(t("common.save")).props("color=primary type=submit")

        async def open_add_dialog(
            preset_type: CategoryType = CategoryType.EXPENSE,
            preset_parent_id: int | None = None,
            preset_parent_name: str = "",
        ) -> None:
            add_name.set_value("")
            # The dialog is still closed here, so the Type change handler
            # (_on_add_type_change) deliberately no-ops; this load is the one
            # authoritative source of both the options and the preset parent.
            add_type.set_value(preset_type.value)
            await _load_add_parents(preset_type.value, select=preset_parent_id or 0)
            add_dialog.open()

        # ── Edit dialog ───────────────────────────────────────────────────
        with ui.dialog() as edit_dialog, ui.card().classes("w-96"):
            ui.label(t("categories.edit")).classes(f"{DIALOG_TITLE} mb-2")

            async def save_edit() -> None:
                category_id = edit_state["id"]
                if category_id is None:
                    return
                if not edit_name.value.strip():
                    ui.notify(t("categories.name_required"), type="negative")
                    return
                parent_id = edit_parent.value if edit_parent.value != 0 else None
                data = CategoryUpdate(
                    name=edit_name.value.strip(),
                    type=CategoryType(edit_type.value),
                    parent_id=parent_id,
                )

                async def _persist(session: Any) -> None:
                    await CategoryService(session).update(category_id, data)

                await with_session(_persist)
                ui.notify(t("categories.updated"), type="positive")
                edit_dialog.close()
                category_list.refresh()

            with submit_form(save_edit).classes("items-start"):
                edit_name = ui.input(f"{t('common.name')} *").classes("w-full")
                edit_type = ui.select(
                    {
                        CategoryType.EXPENSE.value: t("common.expense"),
                        CategoryType.INCOME.value: t("common.income"),
                    },
                    label=t("common.type"),
                ).classes("w-full")
                edit_parent = ui.select(
                    {0: t("categories.none_parent")}, label=t("categories.parent"), value=0
                ).classes("w-full")

                with ui.row().classes("w-full justify-end gap-2 mt-4"):
                    ui.button(t("common.cancel"), on_click=edit_dialog.close).props("flat")
                    ui.button(t("common.save")).props("color=primary type=submit")

        async def open_edit_dialog(
            cat: CategoryResponse, cat_type: CategoryType, parent_id: int | None
        ) -> None:
            edit_state["id"] = cat.id
            edit_name.set_value(cat.name)
            edit_type.set_value(cat_type.value)

            async def _load(session: Any) -> list[CategoryResponse]:
                return await CategoryService(session).list_tree(type=cat_type)

            roots = await with_session(_load)
            options: dict[int, str] = {0: t("categories.none_parent")}
            options.update({c.id: c.name for c in roots if c.id != cat.id})
            edit_parent.set_options(options, value=parent_id or 0)
            edit_dialog.open()

        # ── Delete dialog ─────────────────────────────────────────────────
        with ui.dialog() as delete_dialog, ui.card().classes("w-80"):
            ui.label(t("common.delete")).classes(f"{DIALOG_TITLE} mb-2")
            delete_label = ui.label("").classes("text-sm mb-4")

            async def confirm_delete() -> None:
                category_id = delete_state["id"]
                if category_id is None:
                    return

                async def _delete(session: Any) -> None:
                    await CategoryService(session).delete(category_id)

                await with_session(_delete)
                ui.notify(t("categories.deleted"), type="positive")
                delete_dialog.close()
                category_list.refresh()

            with ui.row().classes("w-full justify-end gap-2 mt-4"):
                ui.button(t("common.cancel"), on_click=delete_dialog.close).props("flat")
                ui.button(t("common.delete"), on_click=confirm_delete).props("color=negative")

        def open_delete_dialog(cat: CategoryResponse, has_children: bool) -> None:
            delete_state["id"] = cat.id
            suffix = f" {t('categories.delete_subcategory_warning')}" if has_children else ""
            delete_label.set_text(f"{t('categories.delete_confirm', name=cat.name)}{suffix}")
            delete_dialog.open()

        # ── Refreshable tree list ─────────────────────────────────────────
        @ui.refreshable
        async def category_list() -> None:
            async def _load(
                session: Any,
            ) -> tuple[list[CategoryResponse], list[CategoryResponse]]:
                svc = CategoryService(session)
                income = await svc.list_tree(type=CategoryType.INCOME)
                expense = await svc.list_tree(type=CategoryType.EXPENSE)
                return income, expense

            income_roots, expense_roots = await with_session(_load)

            def _render_group(roots: list[CategoryResponse], group_type: CategoryType) -> None:
                total = sum(1 + len(r.children) for r in roots)
                is_income = group_type == CategoryType.INCOME
                color = "green" if is_income else "red"
                icon = "trending_up" if is_income else "trending_down"
                label = t("categories.income_type") if is_income else t("categories.expense")

                with ui.card().classes(f"{SECTION_CARD} p-0 overflow-hidden"):
                    # Header row
                    with ui.row().classes("items-center gap-2 px-4 py-3 border-b"):
                        ui.icon(icon, color=color).classes("text-xl")
                        ui.label(label).classes("k-heading text-lg font-semibold flex-1")
                        ui.badge(str(total), color=color)
                        icon_button(
                            "add",
                            t("categories.add_type_category", type=label),
                            on_click=lambda gt=group_type: open_add_dialog(gt),
                        ).props("flat round dense color=primary size=sm")

                    if not roots:
                        ui.label(t("categories.no_categories")).classes(f"{BODY_MUTED} px-4 py-3")
                        return

                    # Tree rows
                    with ui.column().classes("w-full gap-0"):
                        for parent in sorted(roots, key=lambda c: c.name):
                            # Parent row
                            with ui.row().classes(
                                "k-cat-row items-center w-full px-4 py-2 gap-2"
                                " hover:bg-slate-50 border-b border-slate-200"
                            ):
                                ui.icon("folder_open").classes("text-primary/70")
                                ui.label(parent.name).classes("flex-1 font-medium")
                                if not parent.children:
                                    # Only show "add child" on parents without children limit
                                    pass
                                icon_button(
                                    "add_circle_outline",
                                    t("categories.add_subcategory"),
                                    on_click=lambda p=parent, gt=group_type: open_add_dialog(
                                        gt, p.id, p.name
                                    ),
                                ).props("flat round dense size=sm color=grey-6")
                                icon_button(
                                    "edit",
                                    t("common.edit"),
                                    on_click=lambda c=parent, gt=group_type: open_edit_dialog(
                                        c, gt, c.parent_id
                                    ),
                                    tooltip=False,
                                ).props("flat round dense size=sm color=primary")
                                # The subscriptions root anchors the whole
                                # subscriptions feature; deleting it breaks the
                                # panel and the radar, so it offers no delete.
                                if not parent.is_subscriptions_root:
                                    icon_button(
                                        "delete",
                                        t("common.delete"),
                                        on_click=lambda c=parent: open_delete_dialog(
                                            c, bool(c.children)
                                        ),
                                        tooltip=False,
                                    ).props("flat round dense size=sm color=negative")

                            # Child rows
                            for child in sorted(parent.children, key=lambda c: c.name):
                                with ui.row().classes(
                                    "k-cat-row items-center w-full pl-10 pr-4 py-1 gap-2"
                                    " hover:bg-slate-50 border-b border-slate-200"
                                ):
                                    ui.icon("subdirectory_arrow_right").classes(
                                        "text-slate-400 text-sm"
                                    )
                                    ui.label(child.name).classes(
                                        "k-subcat-label flex-1 text-slate-700"
                                    )
                                    icon_button(
                                        "edit",
                                        t("common.edit"),
                                        on_click=lambda c=child, gt=group_type: open_edit_dialog(
                                            c, gt, c.parent_id
                                        ),
                                        tooltip=False,
                                    ).props("flat round dense size=sm color=primary")
                                    icon_button(
                                        "delete",
                                        t("common.delete"),
                                        on_click=lambda c=child: open_delete_dialog(c, False),
                                        tooltip=False,
                                    ).props("flat round dense size=sm color=negative")

            _render_group(income_roots, CategoryType.INCOME)
            _render_group(expense_roots, CategoryType.EXPENSE)

        # ── Template picker + preview ─────────────────────────────────────
        # Build the tree from who you are: pick templates (single, family, a car,
        # a company, …) and Kaleta merges their categories into one tree. Names
        # come from the template catalogue in the family's language; a repeatable
        # template (a car, a company) takes a per-copy name so two cars are two
        # subtrees. See the ``category-templates`` plan.
        language = app.storage.user.get("language", "en")
        templates = CategoryTemplateService.list()
        # key → (checkbox, copy-name input | None); the input exists only for
        # repeatable templates.
        picks: dict[str, tuple[Any, Any]] = {}
        selection_state: dict[str, list[TemplateSelection]] = {"selections": []}

        def _current_selections() -> list[TemplateSelection]:
            selections: list[TemplateSelection] = []
            for tmpl in templates:
                checkbox, copy_input = picks[tmpl.key]
                if not checkbox.value:
                    continue
                copy_name = copy_input.value.strip() if copy_input is not None else None
                selections.append(TemplateSelection(key=tmpl.key, copy_name=copy_name or None))
            return selections

        with ui.dialog() as template_preview_dialog, ui.card().classes("w-[460px]"):
            ui.label(t("categories.template_preview_title")).classes(f"{DIALOG_TITLE} mb-2")
            preview_summary = ui.label("").classes("text-sm mb-3")
            preview_list = ui.column().classes("gap-0 max-h-80 overflow-auto w-full")

            async def _apply_preview() -> None:
                selections = selection_state["selections"]
                if not selections:
                    return

                async def _apply(session: Any) -> int:
                    result = await CategoryTemplateService(session).apply(
                        selections, language=language
                    )
                    return result.created

                created = await with_session(_apply)
                ui.notify(t("categories.template_applied", count=created), type="positive")
                # Clear the picker so reopening it starts fresh, not on the just-applied set.
                for checkbox, copy_input in picks.values():
                    checkbox.value = False
                    if copy_input is not None:
                        copy_input.value = ""
                selection_state["selections"] = []
                template_preview_dialog.close()
                category_list.refresh()

            with ui.row().classes("w-full justify-end gap-2 mt-4"):
                ui.button(t("common.cancel"), on_click=template_preview_dialog.close).props("flat")
                apply_btn = ui.button(
                    t("categories.template_apply"), on_click=_apply_preview
                ).props("color=primary")

        def _type_icon(row_type: CategoryType) -> tuple[str, str]:
            if row_type == CategoryType.INCOME:
                return "trending_up", "green"
            return "trending_down", "red"

        async def _open_preview() -> None:
            selections = _current_selections()
            if not selections:
                ui.notify(t("categories.template_pick_one"), type="warning")
                return
            selection_state["selections"] = selections

            async def _load(session: Any) -> Any:
                return await CategoryTemplateService(session).preview(selections, language=language)

            preview = await with_session(_load)
            template_picker_dialog.close()
            if preview.to_add == 0:
                preview_summary.set_text(t("categories.template_nothing_to_add"))
                apply_btn.props("disable")
            else:
                preview_summary.set_text(t("categories.template_will_add", count=preview.to_add))
                apply_btn.props(remove="disable")
            preview_list.clear()
            with preview_list:
                for prow in preview.rows:
                    icon, color = _type_icon(prow.type)
                    row_classes = "items-center gap-2 py-1" + (" opacity-50" if prow.exists else "")
                    with ui.row().classes(row_classes):
                        ui.icon(icon, color=color).classes("text-sm")
                        ui.label(prow.label).classes("text-sm")
                        if prow.exists:
                            ui.icon("check", color="grey").classes("text-sm")
            template_preview_dialog.open()

        with ui.dialog() as template_picker_dialog, ui.card().classes("w-[460px]"):
            ui.label(t("categories.template_picker_title")).classes(f"{DIALOG_TITLE} mb-1")
            ui.label(t("categories.template_picker_hint")).classes(f"{BODY_MUTED} text-xs mb-2")
            with ui.column().classes("gap-2 w-full max-h-96 overflow-auto"):
                for tmpl in templates:
                    with ui.card().classes("w-full p-3 border"):
                        checkbox = ui.checkbox(tmpl.display_name(language)).classes("font-medium")
                        ui.label(t(f"categories.template_desc_{tmpl.key}")).classes(
                            f"{BODY_MUTED} text-xs ml-8"
                        )
                        copy_input = None
                        if tmpl.repeatable:
                            copy_input = (
                                ui.input(placeholder=t("categories.template_copy_name"))
                                .props("dense outlined")
                                .classes("ml-8 w-56")
                            )
                        picks[tmpl.key] = (checkbox, copy_input)
            with ui.row().classes("w-full justify-end gap-2 mt-3"):
                ui.button(t("common.cancel"), on_click=template_picker_dialog.close).props("flat")
                ui.button(t("categories.template_preview_button"), on_click=_open_preview).props(
                    "color=primary"
                )

        # ── Page layout ───────────────────────────────────────────────────
        with page_layout(t("categories.title")):
            with ui.row().classes("w-full items-center justify-between"):
                ui.label(t("categories.title")).classes(PAGE_TITLE)
                with ui.row().classes("gap-2"):
                    ui.button(
                        t("categories.load_template"),
                        icon="library_add",
                        on_click=template_picker_dialog.open,
                    ).props("outline color=primary")
                    ui.button(
                        t("categories.add"), icon="add", on_click=lambda: open_add_dialog()
                    ).props("color=primary")

            await category_list()
