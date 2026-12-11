# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pure parts of reminders: rendering, quiet hours, the outbound-host guard."""

from __future__ import annotations

import asyncio
import datetime
from decimal import Decimal
from email.message import EmailMessage
from typing import Any, ClassVar

import httpx
import pytest

from kaleta.exceptions import ValidationError
from kaleta.i18n.catalog import translate
from kaleta.models.notification import Notification, NotificationKind, NotificationSource
from kaleta.services import notification_service as ns
from kaleta.services.notification_scheduler import NotificationScheduler
from kaleta.services.notification_service import (
    EmailChannel,
    MemberPreferences,
    NotificationRenderer,
    OutboundHostGuard,
    SmtpConfig,
    WebhookChannel,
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
        # Without the check this path exists and would load Polish.
        assert translate("../locales/pl", key) == "Reminder"
        assert translate("pl", key) == "Przypomnienie"


class _FakeSmtp:
    calls: ClassVar[list[tuple[str, object]]] = []
    sent: ClassVar[list[EmailMessage]] = []

    def __init__(self, host: str, port: int, timeout: float) -> None:
        _FakeSmtp.calls.append(("connect", (host, port)))

    def __enter__(self) -> _FakeSmtp:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None

    def starttls(self) -> None:
        _FakeSmtp.calls.append(("starttls", None))

    def login(self, user: str, password: str) -> None:
        _FakeSmtp.calls.append(("login", user))

    def send_message(self, message: EmailMessage) -> None:
        _FakeSmtp.calls.append(("send", None))
        _FakeSmtp.sent.append(message)


class TestChannels:
    async def test_email_uses_starttls_login_and_the_sender(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _FakeSmtp.calls, _FakeSmtp.sent = [], []
        monkeypatch.setattr(ns.smtplib, "SMTP", _FakeSmtp)
        config = SmtpConfig(
            host="mail.example.test",
            port=2525,
            username="me",
            password="not-a-real-password",
            sender="me@example.test",
        )

        await EmailChannel.send(config, "member@example.test", "[Kaleta] Hi", "Body")

        steps = [step for step, _ in _FakeSmtp.calls]
        assert steps == ["connect", "starttls", "login", "send"]
        assert _FakeSmtp.calls[0][1] == ("mail.example.test", 2525)
        [message] = _FakeSmtp.sent
        assert message["From"] == "me@example.test"
        assert message["To"] == "member@example.test"

    async def test_email_without_credentials_skips_login(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _FakeSmtp.calls, _FakeSmtp.sent = [], []
        monkeypatch.setattr(ns.smtplib, "SMTP", _FakeSmtp)
        config = SmtpConfig(
            host="mail.example.test",
            port=25,
            username=None,
            password=None,
            sender="kaleta@example.test",
            starttls=False,
        )

        await EmailChannel.send(config, "member@example.test", "s", "b")

        assert [step for step, _ in _FakeSmtp.calls] == ["connect", "send"]

    async def test_the_webhook_posts_json_and_does_not_follow_redirects(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen: list[httpx.Request] = []

        def _handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(302, headers={"Location": "http://10.0.0.1/"})

        real = httpx.AsyncClient

        def _client(**kwargs: Any) -> httpx.AsyncClient:
            assert kwargs.get("follow_redirects") is False
            return real(transport=httpx.MockTransport(_handler), **kwargs)

        monkeypatch.setattr(ns.httpx, "AsyncClient", _client)

        with pytest.raises(httpx.HTTPStatusError):
            await WebhookChannel.post("https://hooks.example.test/k", {"title": "T"})
        [request] = seen
        assert request.method == "POST"
        assert request.read() == b'{"title":"T"}'


class TestHostNames:
    @staticmethod
    def _resolve_to(monkeypatch: pytest.MonkeyPatch, *addresses: str) -> None:
        loop = asyncio.get_running_loop()

        async def _getaddrinfo(host: str, port: object) -> list[tuple[Any, ...]]:
            if not addresses:
                raise OSError("no such host")
            return [(None, None, None, "", (a, 0)) for a in addresses]

        monkeypatch.setattr(loop, "getaddrinfo", _getaddrinfo)

    async def test_a_name_that_resolves_to_a_private_address_is_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self._resolve_to(monkeypatch, "93.184.216.34", "10.0.0.7")
        with pytest.raises(ValidationError) as caught:
            await OutboundHostGuard.check("mail.example.test")
        assert caught.value.message_key == "errors.notification.host_private"

    async def test_a_name_that_resolves_publicly_passes(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self._resolve_to(monkeypatch, "93.184.216.34")
        await OutboundHostGuard.check("mail.example.test")

    async def test_a_name_that_does_not_resolve_is_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self._resolve_to(monkeypatch)
        with pytest.raises(ValidationError) as caught:
            await OutboundHostGuard.check("nowhere.example.test")
        assert caught.value.message_key == "errors.notification.host_unresolved"


class TestSchedulerLifecycle:
    async def test_start_ticks_once_and_stop_cancels(self, monkeypatch: pytest.MonkeyPatch) -> None:

        ticks: list[datetime.datetime] = []

        async def _tick(now: datetime.datetime) -> None:
            ticks.append(now)

        monkeypatch.setattr(NotificationScheduler, "tick", staticmethod(_tick))
        NotificationScheduler.start()
        NotificationScheduler.start()  # a second start is a no-op
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        await NotificationScheduler.stop()

        assert len(ticks) == 1
        assert NotificationScheduler._task is None
