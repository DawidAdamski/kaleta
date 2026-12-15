# SPDX-License-Identifier: AGPL-3.0-or-later
"""Optional Sentry-protocol forwarding of the anonymous event, behind a flag.

``KALETA_ERROR_TRACKER_DSN`` points at a self-hosted GlitchTip (or Sentry).
Default off, and an outgoing event is cut down to exactly the fields the
anonymous ``app_events`` row already holds — nothing about the ledger, the
request body or the user leaves the instance.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, cast

from kaleta.config import settings
from kaleta.observability import app_version, current_event_id, current_route, redact

if TYPE_CHECKING:
    from sentry_sdk.types import DataCollectionUserOptions, Event, Hint

logger = logging.getLogger(__name__)

#: Everything else is dropped by :func:`scrub_event` before it is sent.
ALLOWED_KEYS = frozenset(
    {"event_id", "exception", "level", "logger", "platform", "release", "tags", "timestamp"}
)
ALLOWED_TAGS = frozenset({"route", "kaleta_event_id"})

#: sentry-sdk 3 ``data_collection`` with every collector off. The defaults
#: collect more than ``send_default_pii=False`` did (user, bodies, headers,
#: cookies, file paths); :func:`scrub_event` would drop all of it, but the SDK
#: should not gather it in the first place. Frame locals can hold decrypted
#: ledger values. Stricter than the SDK's 2.x → 3.x migration guide, whose
#: ``denylist`` modes still collect every header, cookie and query parameter
#: that does not look like an IP or a user; ``off`` collects none.
TRACKER_DATA_COLLECTION: DataCollectionUserOptions = {
    "user_info": False,
    "stack_frame_variables": False,
    "frame_context_lines": 0,
    "http_bodies": [],
    "graphql": {"document": False, "variables": False},
    "gen_ai": {"inputs": False, "outputs": False},
    "mcp": {"inputs": False, "outputs": False},
    "database_query_data": False,
    "queues": False,
    "http_headers": {"request": {"mode": "off"}},
    "cookies": {"mode": "off"},
    "url_query_params": {"mode": "off"},
}


def tracker_dsn() -> str | None:
    return settings.error_tracker_dsn or None


def _scrub_exception(exception: Any) -> Any:
    """Keep the exception type and redacted frames; drop values and locals."""
    if not isinstance(exception, dict):
        return exception
    values = exception.get("values")
    if not isinstance(values, list):
        return exception
    scrubbed = []
    for entry in values:
        if not isinstance(entry, dict):
            continue
        item: dict[str, Any] = {"type": entry.get("type")}
        if isinstance(entry.get("value"), str):
            item["value"] = redact(entry["value"])
        stacktrace = entry.get("stacktrace")
        if isinstance(stacktrace, dict) and isinstance(stacktrace.get("frames"), list):
            item["stacktrace"] = {
                "frames": [
                    {
                        "filename": frame.get("filename"),
                        "lineno": frame.get("lineno"),
                        "function": frame.get("function"),
                    }
                    for frame in stacktrace["frames"]
                    if isinstance(frame, dict)
                ]
            }
        scrubbed.append(item)
    return {"values": scrubbed}


def scrub_event(event: dict[str, Any], _hint: dict[str, Any] | None = None) -> dict[str, Any]:
    """``before_send`` — strip the event down to the anonymous fields."""
    scrubbed = {key: value for key, value in event.items() if key in ALLOWED_KEYS}
    if "exception" in scrubbed:
        scrubbed["exception"] = _scrub_exception(scrubbed["exception"])
    tags = scrubbed.get("tags")
    scrubbed["tags"] = (
        {key: value for key, value in tags.items() if key in ALLOWED_TAGS}
        if isinstance(tags, dict)
        else {}
    )
    scrubbed["release"] = app_version()
    return scrubbed


def _before_send(event: Event, hint: Hint) -> Event | None:
    """The SDK's typed hook around :func:`scrub_event`, which works on plain dicts."""
    return cast("Event", scrub_event(cast("dict[str, Any]", event), hint))


def init_error_tracker() -> bool:
    """Initialise the tracker when a DSN is configured; ``False`` otherwise."""
    dsn = tracker_dsn()
    if not dsn:
        return False
    try:
        import sentry_sdk  # type: ignore[import-not-found,unused-ignore]
        from sentry_sdk.integrations.atexit import AtexitIntegration
        from sentry_sdk.integrations.dedupe import DedupeIntegration
    except ImportError:
        logger.warning(
            "KALETA_ERROR_TRACKER_DSN is set but sentry-sdk is missing "
            "— install the 'tracker' extra"
        )
        return False
    try:
        sentry_sdk.init(
            dsn=dsn,
            release=app_version(),
            data_collection=TRACKER_DATA_COLLECTION,
            max_request_body_size="never",
            before_send=_before_send,
            # Only what Kaleta forwards itself (``forward_exception``, the
            # ``app_events`` errors): no integration captures on its own, so no
            # excepthook, threading or Starlette events. Atexit flushes the
            # queue on shutdown; dedupe drops a second send of one exception.
            default_integrations=False,
            auto_enabling_integrations=False,
            integrations=[AtexitIntegration(), DedupeIntegration()],
        )
    except Exception:
        # The tracker is optional: an SDK that refuses its options (as 3.0 did
        # with ``send_default_pii``) must not stop the app from starting.
        logger.exception("Error tracker could not start; continuing without it")
        return False
    logger.info("Error tracker enabled (release=%s)", app_version())
    return True


def forward_exception(exc: BaseException, *, event_id: str | None = None) -> None:
    """Forward an already-captured error; never raise into the caller."""
    if not tracker_dsn():
        return
    try:
        import sentry_sdk  # type: ignore[import-not-found,unused-ignore]

        with sentry_sdk.new_scope() as scope:
            scope.set_tag("route", current_route() or "?")
            scope.set_tag("kaleta_event_id", event_id or current_event_id() or "?")
            sentry_sdk.capture_exception(exc)
    except Exception:
        logger.exception("Error tracker forwarding failed")
