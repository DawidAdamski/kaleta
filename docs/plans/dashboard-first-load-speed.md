---
plan_id: dashboard-first-load-speed
title: Dashboard widgets after the first one appear without a long wait
area: dashboard
effort: medium
status: draft
roadmap_ref: ../roadmap.md
---

# Dashboard widgets after the first one appear without a long wait

## Intent

On the first visit after login, the dashboard draws its first widgets and
then the rest take a long time to show. The cause is not yet known; this
plan measures first and fixes what the measurement shows.

Static reading of `views/dashboard.py`: the watch band and every widget
render one after another in one session (`_render_bands` →
`await widget.render(session, ctx)`), so the slowest call holds up
everything after it. Candidates, none measured yet:

- `ForecastService.forecast_account(..., horizon_days=30)` in the watch band
  (Prophet: cold import and model fit on the first call of the process).
- `WizardActionService.get_action_items()` in the Needs attention widget,
  which runs `SubscriptionService.detect_candidates` over the transaction
  history on every render.
- `NetWorthService.get_summary` and `ReportService.savings_rate`.

## Scope

1. Measure: log each widget's and each watch-band figure's render time
   (`logging`, debug level, behind `KALETA_DEBUG`), on a database with a
   realistic volume (the seeders, or a made-up set of ~10 000
   transactions). Record the numbers, cold and warm, in Implementation
   notes.
2. Fix the top one or two causes found. Options, chosen by the numbers:
   render the page skeleton first and fill slow widgets afterwards (each
   with its own session, so one slow widget does not block the others);
   cache a result per family for the day (forecast, subscription
   candidates); move a heavy computation off the request path.
3. A regression guard: a test that fails if the dashboard's first paint
   waits on the slow call again (e.g. the slow widget's placeholder is
   present before its data).

- Not in scope: other pages; changing what the widgets show.

## Acceptance criteria

- `uv run pytest tests/e2e -q -k "dashboard"`
- `grep -q "KAL-DSH-013" docs/bdd.md`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- `[manual]` Cold and warm timings before and after are written in
  Implementation notes.

## BDD (reserved ids)

- KAL-DSH-013: Given a family with several years of transactions, when I
  open the dashboard for the first time after login, then every widget
  shows its content or a loading placeholder at once, and no widget waits
  for another to finish.

## Touchpoints

- `src/kaleta/views/dashboard.py`, `src/kaleta/views/dashboard_widgets/`
- `src/kaleta/services/forecast_service.py`,
  `wizard_action_service.py`, `subscription_service.py`
- `docs/bdd.md`

## Open questions

- Is the slowness only after a pod restart (cold process) or after every
  login? The measurement answers it; if only cold, a warm-up at startup may
  be the whole fix.

## Implementation notes

## Implementation (filled by plan-archiver)
