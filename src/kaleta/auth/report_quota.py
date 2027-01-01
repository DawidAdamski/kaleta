# SPDX-License-Identifier: AGPL-3.0-or-later
"""How many problem reports a member may file: five an hour, per family and member.

Counted before the report is stored and never given back, so withdrawing a
report, signing in again or sending requests side by side does not buy more.
"""

from __future__ import annotations

import logging

from kaleta.auth.login_rate_limit import (
    RATE_LIMITER_BACKEND_ERRORS,
    REPORTS_PER_HOUR,
    bug_report_quota,
)
from kaleta.auth.session import session_tenant
from kaleta.exceptions import ValidationError

__all__ = ["ReportQuota"]

logger = logging.getLogger(__name__)


class ReportQuota:
    """Takes one place of the member's hourly report quota, or refuses."""

    @staticmethod
    def key(user_id: int | None, *, session_ref: str | None) -> str:
        """Family and member; a session without a member by its reference."""
        tenant = session_tenant()
        family = tenant.tenant_id if tenant is not None else "local"
        if user_id is not None:
            return f"{family}:member:{user_id}"
        return f"{family}:session:{session_ref or 'unknown'}"

    @staticmethod
    def take(user_id: int | None, *, session_ref: str | None) -> None:
        key = ReportQuota.key(user_id, session_ref=session_ref)
        try:
            allowed = bug_report_quota.take(key)
        except RATE_LIMITER_BACKEND_ERRORS as exc:
            # Fails open: a report is how a member says something is broken, and
            # an unreachable Redis is such a thing.
            logger.warning("Report quota unavailable (%s); report allowed", type(exc).__name__)
            return
        if not allowed:
            raise ValidationError(
                f"Too many reports — try again in an hour (limit {REPORTS_PER_HOUR} per hour)",
                message_key="errors.bug_report.rate_limited",
                params={"limit": REPORTS_PER_HOUR},
            )
