---
plan_id: net-worth-chart-negative-liabilities
title: Net Worth chart does not dive when a card is overpaid
area: net-worth
effort: small
status: archived
archived_at: 2026-12-21
roadmap_ref: ../../roadmap.md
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

- **One rule, applied at each month's end.** `counts_as_asset(type, balance)`
  replaces `is_asset_kind` / `is_liability_kind`, which had no other callers.
  `AccountSnapshot.is_asset` and `_monthly_history` both use it, so
  `account_assets`, `total_liabilities` and `balance_sheet_split` follow
  without a change of their own. A credit account at exactly 0.00 stays a
  liability.
- **`is_asset` changes, not only `asset_value` / `liability_value`.** The Net
  Worth page and the net worth statement choose a row's side with `is_asset`.
  Had only the values changed, the page would list the overpaid card under
  Liabilities as -25.00, below a total that leaves it out. The card now moves
  to the Assets table, and the statement and its CSV call it an asset. No view
  file changed.
- **An existing test encoded the bug.**
  `test_monthly_history_liabilities_tracked_separately` (a service test, not a
  view test) expected `-100.00` liabilities for an overpaid month. It now
  expects 0.00 liabilities, 100.00 assets and the same net worth, 100.00.
- **Other callers.** `GET /api/v1/net-worth/` returns the same totals, so its
  `total_assets` and `total_liabilities` change with the split. The dashboard
  widgets read net worth only and do not change.
- **Left for a view change.** The docstring of `sheet_balance` in
  `views/net_worth.py` still describes an overpaid card as a liability row.
  The page no longer passes it one.

## Implementation (filled by plan-archiver)

## Implementation

Landed on 2026-12-21 (PR #548).

| SHA | Author | Date | Message |
|---|---|---|---|
| `35137c0c` | Dawid Adamski | 2026-12-21 | Merge pull request #548 from DawidAdamski/plan/net-worth-chart-negative-liabilities |

**Files changed:**
- docs/bdd.md
- docs/plans/net-worth-chart-negative-liabilities.md
- src/kaleta/services/net_worth_service.py
- tests/integration/test_net_worth_history.py
- tests/unit/services/test_net_worth_service.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
