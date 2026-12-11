# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pure parts of reminders: rendering, quiet hours, the outbound-host guard."""

from __future__ import annotations

import datetime
from decimal import Decimal

import pytest

from kaleta.exceptions import ValidationError
from kaleta.i18n.catalog import translate
from kaleta.models.notification import Notification, NotificationKind, NotificationSource
from kaleta.services.notification_service import (
    MemberPreferences,
    NotificationRenderer,
    OutboundHostGuard,
    _first_of_next_month,
    _parse_kinds,
)


def _loan(kind: NotificationKind, variant: str) -> Notification:
    return Notification(
        kind=kind,
        source_kind=NotificationSource.PERSONAL_LOAN,
        source_id=7,
        event_date=datetime.date(2026, 3, 27),
        target_date=datetime.date(2026, 3, 20),
        amount=Decimal("1500.00"),
        currency="PLN",
        variant=variant,
    )


class TestRenderer:
    def test_a_borrowed_loan_reads_as_a_repayment(self) -> None:
        rendered = NotificationRenderer.render(
            _loan(NotificationKind.LOAN_DUE_SOON, "incoming"), "en"
        )
        assert rendered.title == "A loan you owe is due soon"
        assert rendered.body == "You are due to repay 1 500.00 PLN on 2026-03-27."
        assert rendered.link == "/wizard/personal-loans"

    def test_polish_overdue_wording(self) -> None:
        rendered = NotificationRenderer.render(
            _loan(NotificationKind.LOAN_OVERDUE, "outgoing"), "pl"
        )
        assert rendered.title == "Udzielona pożyczka jest po terminie"

    def test_an_unknown_language_falls_back_to_english(self) -> None:
        rendered = NotificationRenderer.render(
            _loan(NotificationKind.LOAN_DUE_SOON, "outgoing"), "xx"
        )
        assert rendered.title == "A loan you gave is due soon"


class TestQuietHours:
    @pytest.mark.parametrize(
        ("at", "quiet"),
        [("23:00", True), ("06:59", True), ("07:00", False), ("12:00", False)],
    )
    def test_a_window_across_midnight(self, at: str, quiet: bool) -> None:
        prefs = MemberPreferences(quiet_start=datetime.time(22, 0), quiet_end=datetime.time(7, 0))
        assert prefs.is_quiet(datetime.time.fromisoformat(at)) is quiet

    def test_a_daytime_window(self) -> None:
        prefs = MemberPreferences(quiet_start=datetime.time(12, 0), quiet_end=datetime.time(14, 0))
        assert prefs.is_quiet(datetime.time(13, 0))
        assert not prefs.is_quiet(datetime.time(14, 0))

    def test_no_window_is_never_quiet(self) -> None:
        assert not MemberPreferences().is_quiet(datetime.time(3, 0))


class TestOutboundHostGuard:
    @pytest.mark.parametrize(
        "host", ["127.0.0.1", "10.0.0.5", "192.168.1.10", "169.254.169.254", "::1", "[::1]"]
    )
    async def test_private_and_local_addresses_are_refused(self, host: str) -> None:
        with pytest.raises(ValidationError) as caught:
            await OutboundHostGuard.check(host)
        assert caught.value.message_key == "errors.notification.host_private"

    async def test_a_public_address_passes(self) -> None:
        await OutboundHostGuard.check("93.184.216.34")

    async def test_a_webhook_must_be_https(self) -> None:
        with pytest.raises(ValidationError) as caught:
            await OutboundHostGuard.check_webhook("http://93.184.216.34/hook")
        assert caught.value.message_key == "errors.notification.webhook_https"

    async def test_an_empty_host_is_refused(self) -> None:
        with pytest.raises(ValidationError):
            await OutboundHostGuard.check("  ")


class TestHelpers:
    def test_december_rolls_into_january(self) -> None:
        assert _first_of_next_month(datetime.date(2026, 12, 31)) == datetime.date(2027, 1, 1)

    def test_muted_kinds_ignore_garbage(self) -> None:
        assert _parse_kinds('["subs_review", "nope", 3]') == [NotificationKind.SUBS_REVIEW]
        assert _parse_kinds("not json") == []


class TestLanguageCode:
    def test_a_path_is_never_a_language(self) -> None:
        key = "notifications.kinds.custom.title"
        assert translate("../../x", key) == "Reminder"
        assert translate("pl", key) == "Przypomnienie"
