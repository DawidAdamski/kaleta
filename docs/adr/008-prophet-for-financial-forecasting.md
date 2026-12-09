---
adr_id: "008"
title: "Prophet for Financial Forecasting"
status: accepted
---

# ADR-8: Prophet for Financial Forecasting

- **Decision**: Use Meta's Prophet library for time-series forecasting.
- **Rationale**: Prophet handles seasonality, holidays, and missing data well — making
  it a natural fit for forecasting monthly expenses, income trends, and budget projections.
  Simple API with Pydantic-friendly outputs.
- **Consequence**: Forecasting logic lives in `services/forecast_service.py`.
  Prophet is CPU-bound; runs in a thread pool via `asyncio.run_in_executor` to avoid
  blocking the async event loop.

> **Current state** (checked against the code, 2026-12-09): Prophet is
> optional. It is the `forecast` extra in `pyproject.toml`
> ([`q3-forecast-optional-prophet`](../plans/archive/q3-forecast-optional-prophet.md));
> without it, `kaleta.services.forecasters` falls back to a naive projection
> (`is_prophet_available()` is `False`) and the forecast still renders. The
> container image installs the extra, so forecasting with Prophet works out
> of the box there. Forecasters live in `services/forecasters/` and still run
> in a thread pool via `run_in_executor`.
