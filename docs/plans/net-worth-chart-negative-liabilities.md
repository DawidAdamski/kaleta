---
plan_id: net-worth-chart-negative-liabilities
title: Net Worth chart does not dive when a card is overpaid
area: net-worth
effort: small
status: draft
roadmap_ref: ../roadmap.md
---

# Net Worth chart does not dive when a card is overpaid

## Intent

"Assets and liabilities over time" stacks liabilities on top of assets
(`net_worth_chart_options`, `stack: "total"`). When a credit card ends a
month overpaid, its balance is positive, `liability_value` is negative and
the month's `total_liabilities` goes below zero. ECharts stacks negative
values on a separate stack from 0 downward, so the upper line drops from
the total assets level to ~0 for that month, and `smooth: true` draws a deep curve.

Seen on a self-hosted 0.12.0 instance (2026-12-17): the card account's
balance at the end of one month was slightly positive (an overpayment,
found by rolling the current negative balance back with the monthly
deltas), and the dive sits exactly on that month. Example figures below are
invented.

## Scope

- In `NetWorthService._monthly_history` and the current summary, an
  overpaid liability-kind account counts as an asset for that month (its
  positive balance goes to `total_assets`, not to `total_liabilities`
  as a negative). Net worth does not change; only the split does.
- Same rule in `balance_sheet_split` / the proportional bar, so the bar and
  the chart agree.
- Not in scope: smoothing choices, the chart's layout (plan
  `net-worth-investments-placement`).

## Acceptance criteria

- `uv run pytest tests/unit -q -k "net_worth and overpaid"`
- `uv run pytest tests/integration -q -k "net_worth_history"`
- `grep -q "KAL-DSH-015" docs/bdd.md`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh`

## BDD (reserved ids)

- KAL-DSH-015: Given a credit card that ended March overpaid by 25.00 PLN,
  when I open Net Worth, then March's liabilities are 0.00 and its assets
  include the 25.00, and net worth for March is unchanged.

## Touchpoints

- `src/kaleta/services/net_worth_service.py` (`AccountSnapshot.asset_value`
  / `liability_value`, `_monthly_history`, `balance_sheet_split`)
- `tests/unit/`, `tests/integration/` for net worth
- `docs/bdd.md`

## Open questions

- None known. If a view test asserts a negative liabilities figure, it
  encoded the bug; say so in Implementation notes.

## Implementation notes

## Implementation (filled by plan-archiver)
