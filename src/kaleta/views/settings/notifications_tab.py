# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings — Notifications tab: the household's schedule and the member's channels.

The first card is the family's (on/off, run hour, how far ahead each reminder
comes); the second is the signed-in member's own (channels, which kinds,
quiet hours). A member's own mail server and the messenger webhook appear only
when the instance allows them (``KALETA_NOTIFY_CUSTOM_CHANNELS``).
"""

from __future__ import annotations

import datetime
from typing import Any

from nicegui import app, ui

from kaleta.auth.session import SESSION_USER_ID
from kaleta.exceptions import KaletaError
from kaleta.i18n import t
from kaleta.schemas.notification import (
    NotificationKind,
    NotificationPreferenceUpdate,
    NotificationSettingsUpdate,
)
from kaleta.services import NotificationService, with_session
from kaleta.services.notification_service import (
    MemberPreferences,
    custom_channels_allowed,
    operator_smtp,
)
from kaleta.views.error_handling import notify_kaleta_error

_TOGGLED_KINDS = (
    NotificationKind.MONTHLY_READINESS_PLAN,
    NotificationKind.SUBS_REVIEW,
    NotificationKind.LOAN_DUE_SOON,
    NotificationKind.LOAN_OVERDUE,
)


def _time_text(value: datetime.time | None) -> str:
    return value.strftime("%H:%M") if value else ""


def _parse_time(text: str | None) -> datetime.time | None:
    if not text:
        return None
    try:
        return datetime.time.fromisoformat(text)
    except ValueError:
        return None


async def render_notifications_tab() -> None:
    raw = app.storage.user.get(SESSION_USER_ID)
    user_id = int(raw) if raw is not None else None
    custom = custom_channels_allowed()

    async def _load(session: Any) -> tuple[Any, MemberPreferences, Any, str | None]:
        service = NotificationService(session)
        config = await service.settings()
        if user_id is None:
            return config, MemberPreferences(), None, None
        return (
            config,
            await service.preferences(user_id),
            await service.preference_row(user_id),
            await service.member_email(user_id),
        )

    config, prefs, row, email = await with_session(_load)

    with ui.card().classes("p-6 w-full gap-3").props('data-testid="notif-family"'):
        ui.label(t("notifications.settings.family_title")).classes("text-lg font-semibold")
        ui.label(t("notifications.settings.family_hint")).classes("text-sm opacity-70")
        enabled = ui.switch(t("notifications.settings.enabled"), value=config.enabled).props(
            'data-testid="notif-enabled"'
        )
        with ui.row().classes("w-full gap-4 flex-wrap"):
            run_hour = ui.number(
                t("notifications.settings.run_hour"), value=config.run_hour, min=0, max=23
            ).props('data-testid="notif-run-hour"')
            readiness = ui.number(
                t("notifications.settings.readiness_days"),
                value=config.readiness_days_before,
                min=1,
                max=27,
            )
            subs = ui.number(
                t("notifications.settings.subs_months"),
                value=config.subs_review_months,
                min=1,
                max=12,
            )
            loans = ui.number(
                t("notifications.settings.loan_days"),
                value=config.loan_due_days_before,
                min=1,
                max=60,
            ).props('data-testid="notif-loan-days"')

    if user_id is None:
        return

    smtp_ready = operator_smtp() is not None or (custom and prefs.smtp is not None)
    with ui.card().classes("p-6 w-full gap-3").props('data-testid="notif-member"'):
        ui.label(t("notifications.settings.member_title")).classes("text-lg font-semibold")
        ui.label(t("notifications.settings.member_hint")).classes("text-sm opacity-70")
        in_app = ui.checkbox(t("notifications.settings.in_app"), value=prefs.in_app).props(
            'data-testid="notif-in-app"'
        )
        email_label = (
            t("notifications.settings.email", email=email)
            if email
            else t("notifications.settings.email_no_address")
        )
        email_box = ui.checkbox(email_label, value=prefs.email).props('data-testid="notif-email"')
        if not email:
            email_box.disable()
        if not smtp_ready:
            ui.label(t("notifications.settings.email_no_server")).classes("text-xs opacity-70")

        messenger = webhook = None
        smtp_inputs: dict[str, Any] = {}
        if custom:
            messenger = ui.checkbox(
                t("notifications.settings.messenger"), value=prefs.messenger
            ).props('data-testid="notif-messenger"')
            webhook = ui.input(t("notifications.settings.webhook_url")).props(
                'type=url data-testid="notif-webhook"'
            )
            if prefs.webhook_url:
                ui.label(t("notifications.settings.webhook_set")).classes("text-xs opacity-70")
            with ui.expansion(t("notifications.settings.smtp_title")).classes("w-full"):
                smtp_inputs["smtp_host"] = ui.input(
                    t("notifications.settings.smtp_host"), value=row.smtp_host if row else ""
                )
                smtp_inputs["smtp_port"] = ui.number(
                    t("notifications.settings.smtp_port"),
                    value=(row.smtp_port if row else None) or 587,
                    min=1,
                    max=65535,
                )
                smtp_inputs["smtp_username"] = ui.input(
                    t("notifications.settings.smtp_username"),
                    value=row.smtp_username if row else "",
                )
                smtp_inputs["smtp_password"] = ui.input(
                    t("notifications.settings.smtp_password"), password=True
                )
                if row and row.smtp_password:
                    ui.label(t("notifications.settings.smtp_password_set")).classes(
                        "text-xs opacity-70"
                    )
                smtp_inputs["smtp_from"] = ui.input(
                    t("notifications.settings.smtp_from"), value=row.smtp_from if row else ""
                )

        ui.label(t("notifications.settings.kinds_title")).classes("font-medium pt-2")
        kind_boxes = {
            kind: ui.checkbox(
                t(f"notifications.kind_names.{kind.value}"),
                value=kind not in prefs.muted_kinds,
            ).props(f'data-testid="notif-kind-{kind.value}"')
            for kind in _TOGGLED_KINDS
        }

        ui.label(t("notifications.settings.quiet_title")).classes("font-medium pt-2")
        ui.label(t("notifications.settings.quiet_hint")).classes("text-xs opacity-70")
        with ui.row().classes("gap-4"):
            quiet_start = ui.input(
                t("notifications.settings.quiet_start"), value=_time_text(prefs.quiet_start)
            ).props('type=time data-testid="notif-quiet-start"')
            quiet_end = ui.input(
                t("notifications.settings.quiet_end"), value=_time_text(prefs.quiet_end)
            ).props('type=time data-testid="notif-quiet-end"')

    async def _save() -> None:
        family = NotificationSettingsUpdate(
            enabled=bool(enabled.value),
            run_hour=int(run_hour.value or 0),
            readiness_days_before=int(readiness.value or 1),
            subs_review_months=int(subs.value or 1),
            loan_due_days_before=int(loans.value or 1),
        )
        start, end = _parse_time(quiet_start.value), _parse_time(quiet_end.value)
        member: dict[str, Any] = {
            "in_app": bool(in_app.value),
            "email": bool(email_box.value) and bool(email),
            "muted_kinds": [k for k, box in kind_boxes.items() if not box.value],
            "quiet_start": start,
            "quiet_end": end,
            "clear_quiet_hours": start is None or end is None,
            "locale": app.storage.user.get("language", "en"),
        }
        if custom and messenger is not None and webhook is not None:
            member["messenger"] = bool(messenger.value)
            if webhook.value:
                member["webhook_url"] = webhook.value
            for field, element in smtp_inputs.items():
                value = element.value
                if field == "smtp_port":
                    member[field] = int(value) if value else None
                elif field == "smtp_password":
                    if value:
                        member[field] = value
                else:
                    member[field] = value or ""
        payload = NotificationPreferenceUpdate(**member)

        async def _call(session: Any) -> None:
            service = NotificationService(session)
            await service.update_settings(family)
            await service.update_preferences(user_id, payload)

        try:
            await with_session(_call)
        except KaletaError as exc:
            notify_kaleta_error(exc)
            return
        ui.notify(t("notifications.settings.saved"), type="positive")

    ui.button(t("notifications.settings.save"), on_click=_save).props(
        'color=primary unelevated no-caps data-testid="notif-save"'
    )
