# SPDX-License-Identifier: AGPL-3.0-or-later
"""The header's bell: an unread badge and a side drawer of reminders.

What it lists is the signed-in member's view (``NotificationService``): due,
not dismissed, not muted. Read and dismissed are this member's alone.
"""

from __future__ import annotations

import datetime
import itertools
from typing import Any

from nicegui import app, ui

from kaleta.auth.session import SESSION_USER_ID
from kaleta.exceptions import KaletaError
from kaleta.i18n import t
from kaleta.schemas.notification import NotificationResponse
from kaleta.services import NotificationService, with_session
from kaleta.views.components.icon_button import icon_button
from kaleta.views.error_handling import notify_kaleta_error


class NotificationBell:
    """Build inside the header row; loads its count once the page is up."""

    def __init__(self, *, button_classes: str) -> None:
        raw = app.storage.user.get(SESSION_USER_ID)
        self.user_id: int | None = int(raw) if raw is not None else None
        self.lang: str = app.storage.user.get("language", "en")
        with (
            icon_button("notifications", t("notifications.bell"), on_click=self.open, color=None)
            .props('flat round dense data-testid="notification-bell"')
            .classes(button_classes) as self.button
        ):
            self.badge = ui.badge("", color="negative").props(
                'floating rounded data-testid="notification-badge"'
            )
        self.badge.set_visibility(False)
        with (
            ui.dialog().props("position=right") as self.dialog,
            ui.card().classes("w-[380px] max-w-full h-screen gap-3 p-4 overflow-y-auto"),
        ):
            with ui.row().classes("w-full items-center justify-between"):
                ui.label(t("notifications.drawer_title")).classes("text-lg font-semibold")
                with ui.row().classes("gap-1"):
                    icon_button(
                        "done_all", t("notifications.mark_all_read"), on_click=self._mark_all_read
                    ).props('flat round dense data-testid="notification-mark-all"')
                    icon_button(
                        "close", t("common.close"), on_click=self.dialog.close, tooltip=False
                    ).props("flat round dense")
            self.list = ui.column().classes("w-full gap-3").props('data-testid="notification-list"')
        if self.user_id is not None:
            ui.timer(0.2, self.refresh, once=True)

    async def _items(self) -> list[NotificationResponse]:
        user_id = self.user_id
        if user_id is None:
            return []

        async def _load(session: Any) -> list[NotificationResponse]:
            return await NotificationService(session).list_for_member(
                user_id, today=datetime.date.today(), lang=self.lang
            )

        return await with_session(_load)

    async def refresh(self) -> None:
        """Reload the badge and the drawer's list."""
        try:
            items = await self._items()
        except KaletaError as exc:
            notify_kaleta_error(exc)
            return
        unread = sum(1 for n in items if n.read_at is None)
        self.badge.set_text(str(unread))
        self.badge.set_visibility(unread > 0)
        self._render(items)

    def _render(self, items: list[NotificationResponse]) -> None:
        self.list.clear()
        with self.list:
            if not items:
                ui.label(t("notifications.empty")).classes("text-sm opacity-70").props(
                    'data-testid="notification-empty"'
                )
                return
            for day, group in itertools.groupby(items, key=lambda n: n.target_date):
                ui.label(day.isoformat()).classes("text-xs uppercase opacity-60")
                for item in group:
                    self._item(item)

    def _item(self, item: NotificationResponse) -> None:
        unread = item.read_at is None
        with (
            ui.card()
            .classes("w-full gap-1 p-3" + (" border-l-4 border-primary" if unread else ""))
            .props(f'flat bordered data-testid="notification-{item.id}"')
        ):
            ui.label(item.title).classes("font-medium" if unread else "")
            ui.label(item.body).classes("text-sm opacity-80")
            with ui.row().classes("gap-1 pt-1"):
                ui.button(
                    t("notifications.open"),
                    on_click=lambda n=item: self._open_source(n),
                ).props(f'flat dense no-caps size=sm data-testid="notification-open-{item.id}"')
                if unread:
                    ui.button(
                        t("notifications.mark_read"),
                        on_click=lambda n=item: self._mark_read(n.id),
                    ).props(f'flat dense no-caps size=sm data-testid="notification-read-{item.id}"')
                ui.button(
                    t("notifications.dismiss"),
                    on_click=lambda n=item: self._dismiss(n.id),
                ).props(f'flat dense no-caps size=sm data-testid="notification-dismiss-{item.id}"')

    async def open(self) -> None:
        await self.refresh()
        self.dialog.open()

    async def _act(self, action: str, notification_id: int | None = None) -> None:
        user_id = self.user_id
        if user_id is None:
            return

        async def _call(session: Any) -> None:
            service = NotificationService(session)
            if action == "read" and notification_id is not None:
                await service.mark_read(notification_id, user_id)
            elif action == "dismiss" and notification_id is not None:
                await service.dismiss(notification_id, user_id)
            elif action == "all":
                await service.mark_all_read(user_id, today=datetime.date.today())

        try:
            await with_session(_call)
        except KaletaError as exc:
            notify_kaleta_error(exc)
        await self.refresh()

    async def _mark_read(self, notification_id: int) -> None:
        await self._act("read", notification_id)

    async def _dismiss(self, notification_id: int) -> None:
        await self._act("dismiss", notification_id)

    async def _mark_all_read(self) -> None:
        await self._act("all")

    async def _open_source(self, item: NotificationResponse) -> None:
        """Mark it read and go to its page.

        No ``refresh`` first: it would clear the list, taking the clicked
        button — and the client context ``navigate`` needs — with it. The next
        page draws a fresh bell.
        """
        user_id = self.user_id
        if user_id is not None:

            async def _call(session: Any) -> None:
                await NotificationService(session).mark_read(item.id, user_id)

            try:
                await with_session(_call)
            except KaletaError as exc:
                notify_kaleta_error(exc)
        self.dialog.close()
        ui.navigate.to(item.link)
