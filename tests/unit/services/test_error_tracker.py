# SPDX-License-Identifier: AGPL-3.0-or-later
"""The optional tracker forwards no more than the anonymous event already holds."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from typing import Any

import pytest

from kaleta.services import error_tracker


def _sentry_event() -> dict[str, Any]:
    return {
        "event_id": "abc",
        "level": "error",
        "tags": {"route": "/budgets", "kaleta_event_id": "EV1", "user_email": "ana@example.com"},
        "user": {"id": 7, "email": "ana@example.com"},
        "request": {"url": "https://kaleta.test/budgets?q=zabka", "data": {"amount": "12.34"}},
        "extra": {"description": "Biedronka zakupy"},
        "breadcrumbs": [{"message": "typed 120.00 into Amount"}],
        "exception": {
            "values": [
                {
                    "type": "ValueError",
                    "value": "bad amount for ana@example.com",
                    "stacktrace": {
                        "frames": [
                            {
                                "filename": "budget_service.py",
                                "lineno": 42,
                                "function": "realize",
                                "vars": {"description": "Biedronka zakupy"},
                            }
                        ]
                    },
                }
            ]
        },
    }


class TestScrubEvent:
    def test_user_request_and_breadcrumbs_are_dropped(self) -> None:
        scrubbed = error_tracker.scrub_event(_sentry_event())
        assert set(scrubbed) <= error_tracker.ALLOWED_KEYS
        for dropped in ("user", "request", "extra", "breadcrumbs"):
            assert dropped not in scrubbed

    def test_only_the_two_known_tags_survive(self) -> None:
        scrubbed = error_tracker.scrub_event(_sentry_event())
        assert scrubbed["tags"] == {"route": "/budgets", "kaleta_event_id": "EV1"}

    def test_frame_locals_are_dropped_and_the_value_is_redacted(self) -> None:
        scrubbed = error_tracker.scrub_event(_sentry_event())
        entry = scrubbed["exception"]["values"][0]
        assert entry["type"] == "ValueError"
        assert "ana@example.com" not in entry["value"]
        frame = entry["stacktrace"]["frames"][0]
        assert frame == {"filename": "budget_service.py", "lineno": 42, "function": "realize"}

    def test_the_release_is_always_this_build(self) -> None:
        assert error_tracker.scrub_event({"event_id": "abc"})["release"]


class TestInit:
    def test_without_a_dsn_the_tracker_stays_off(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(error_tracker, "tracker_dsn", lambda: None)
        assert error_tracker.init_error_tracker() is False

    def test_forwarding_without_a_dsn_does_nothing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(error_tracker, "tracker_dsn", lambda: None)
        error_tracker.forward_exception(RuntimeError("boom"))


# ── The real SDK (sentry-sdk 3.x) ─────────────────────────────────────────


class _Captured:
    """What the SDK hands to its transport: (item type, JSON payload) pairs."""

    def __init__(self) -> None:
        self.items: list[tuple[str | None, Any]] = []
        self.raw: list[bytes] = []


@pytest.fixture
def captured(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Captured]:
    """Run ``init_error_tracker`` against the real SDK with a capturing transport.

    ``sentry_sdk.init`` is wrapped, not replaced, so the SDK still validates
    every option Kaleta passes: the 3.0 removal of ``send_default_pii`` is
    exactly what that validation catches.
    """
    import sentry_sdk
    from sentry_sdk.transport import Transport

    box = _Captured()

    class _Capture(Transport):
        def capture_envelope(self, envelope: Any) -> None:
            box.raw.append(envelope.serialize())
            for item in envelope.items:
                box.items.append((item.headers.get("type"), item.payload.json))

    real_init = sentry_sdk.init

    def _init(*args: Any, **kwargs: Any) -> Any:
        return real_init(*args, transport=_Capture, **kwargs)

    monkeypatch.setattr(error_tracker, "tracker_dsn", lambda: _DSN)
    monkeypatch.setattr(sentry_sdk, "init", _init)
    monkeypatch.setenv("SENTRY_AGENT_HINTS", "0")
    try:
        yield box
    finally:
        sentry_sdk.get_client().close()
        sentry_sdk.get_global_scope().set_client(None)


_DSN = "https://public@tracker.invalid/1"


def _flush() -> None:
    import sentry_sdk

    sentry_sdk.flush(timeout=2)


class TestRealSdk:
    def test_a_dsn_starts_the_tracker(self, captured: _Captured) -> None:
        """sentry-sdk 3 refuses ``send_default_pii``; the tracker must still start."""
        assert error_tracker.init_error_tracker() is True

    def test_the_sdk_collects_nothing_the_scrubber_would_drop(self, captured: _Captured) -> None:
        import sentry_sdk

        error_tracker.init_error_tracker()
        options = sentry_sdk.get_client().options
        for key, value in error_tracker.TRACKER_DATA_COLLECTION.items():
            assert options["data_collection"][key] == value, key
        assert error_tracker.TRACKER_DATA_COLLECTION["stack_frame_variables"] is False
        assert error_tracker.TRACKER_DATA_COLLECTION["user_info"] is False
        assert options["max_request_body_size"] == "never"
        for collector in ("cookies", "url_query_params"):
            assert error_tracker.TRACKER_DATA_COLLECTION[collector] == {"mode": "off"}
        assert error_tracker.TRACKER_DATA_COLLECTION["http_headers"] == {"request": {"mode": "off"}}

    def test_no_integration_captures_on_its_own(self, captured: _Captured) -> None:
        """Only forwarded errors leave: no excepthook, threading or Starlette events."""
        import sentry_sdk

        error_tracker.init_error_tracker()
        assert set(sentry_sdk.get_client().integrations) == {"atexit", "dedupe"}

    def test_a_forwarded_error_carries_only_the_anonymous_fields(self, captured: _Captured) -> None:
        import sentry_sdk

        error_tracker.init_error_tracker()
        sentry_sdk.get_isolation_scope().set_user({"id": 7, "email": "ana@example.com"})
        description = "Biedronka zakupy"  # a local only: the SDK must not pick it up
        try:
            raise ValueError("bad amount for ana@example.com")
        except ValueError as exc:
            assert description
            error_tracker.forward_exception(exc, event_id="EV1")
        _flush()

        assert [kind for kind, _ in captured.items] == ["event"]
        event = captured.items[0][1]
        assert set(event) <= error_tracker.ALLOWED_KEYS
        assert set(event["tags"]) <= error_tracker.ALLOWED_TAGS
        assert event["tags"]["kaleta_event_id"] == "EV1"
        for entry in event["exception"]["values"]:
            for frame in entry["stacktrace"]["frames"]:
                assert "vars" not in frame
        sent = b"".join(captured.raw)
        assert b"ana@example.com" not in sent
        assert b"Biedronka" not in sent

    def test_a_log_line_sends_nothing(self, captured: _Captured) -> None:
        error_tracker.init_error_tracker()
        logging.getLogger("kaleta.services.budget_service").error("failed for ana@example.com")
        _flush()
        assert captured.items == []

    def test_a_failing_init_leaves_the_app_running(
        self, captured: _Captured, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import sentry_sdk

        def _broken(*_args: Any, **_kwargs: Any) -> None:
            raise TypeError("Unknown option 'some_future_option'")

        monkeypatch.setattr(sentry_sdk, "init", _broken)
        assert error_tracker.init_error_tracker() is False
