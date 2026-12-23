# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the Forecast page shows, as this browser's session storage keeps it.

The keys are the ones the NiceGUI page wrote, so a member's account, horizon,
preset and what-ifs survive the move to the SPA. Storage is a JSON blob an older
build may have written: reading never fails, a value not on offer reads as the
default, and a what-if that cannot be read is left out on its own.
"""

from __future__ import annotations

from typing import cast, get_args

from nicegui import app
from pydantic import ValidationError as PydanticValidationError

from kaleta.schemas.forecast import (
    MAX_FORECAST_SCENARIOS,
    ForecastHorizon,
    ForecastPresetName,
    ForecastScenarioInput,
    ForecastSettings,
)

__all__ = ["ForecastPreferenceStore"]

ACCOUNT_KEY = "forecast_account"
HORIZON_KEY = "forecast_horizon"
PRESET_KEY = "forecast_preset"
SCENARIOS_KEY = "forecast_scenarios"
#: How the old page stored "all accounts".
ALL_ACCOUNTS = "all"

_HORIZONS: tuple[int, ...] = get_args(ForecastHorizon)
_PRESETS: tuple[str, ...] = get_args(ForecastPresetName)


class ForecastPreferenceStore:
    """Reads and writes the Forecast page's keys of ``app.storage.user``."""

    @staticmethod
    def read() -> ForecastSettings:
        stored = app.storage.user
        return ForecastSettings(
            account_id=_account(stored.get(ACCOUNT_KEY)),
            horizon_days=_horizon(stored.get(HORIZON_KEY)),
            preset=_preset(stored.get(PRESET_KEY)),
            scenarios=_scenarios(stored.get(SCENARIOS_KEY)),
        )

    @staticmethod
    def save(settings: ForecastSettings) -> None:
        app.storage.user.update(
            {
                ACCOUNT_KEY: ALL_ACCOUNTS if settings.account_id is None else settings.account_id,
                HORIZON_KEY: settings.horizon_days,
                PRESET_KEY: settings.preset,
                SCENARIOS_KEY: [
                    {
                        "label": scenario.label,
                        "date": scenario.date.isoformat(),
                        "amount": str(scenario.amount),
                    }
                    for scenario in settings.scenarios
                ],
            }
        )


def _account(raw: object) -> int | None:
    """An id, as the page wrote it (``7``, or ``"7"`` after a JSON round trip)."""
    if isinstance(raw, bool):
        return None
    try:
        value = int(cast("int | str", raw))
    except (TypeError, ValueError):
        return None
    return value if 1 <= value <= 2**31 - 1 else None


def _horizon(raw: object) -> ForecastHorizon:
    value = _account(raw)
    return cast("ForecastHorizon", value) if value in _HORIZONS else 60


def _preset(raw: object) -> ForecastPresetName:
    return cast("ForecastPresetName", raw) if raw in _PRESETS else "baseline"


def _scenarios(raw: object) -> list[ForecastScenarioInput]:
    if not isinstance(raw, list):
        return []
    readable = (_scenario(entry) for entry in raw)
    return [scenario for scenario in readable if scenario is not None][:MAX_FORECAST_SCENARIOS]


def _scenario(raw: object) -> ForecastScenarioInput | None:
    """One stored what-if, or ``None`` when any part of it cannot be read.

    Through the request schema, so a stored what-if obeys the rules of a new one.
    The old page kept the amount as a float; its text reads the same.
    """
    if not isinstance(raw, dict):
        return None
    try:
        return ForecastScenarioInput.model_validate(
            {
                "label": str(raw.get("label", "")),
                "date": str(raw.get("date", "")),
                "amount": str(raw.get("amount", "")),
            }
        )
    except PydanticValidationError:
        return None
