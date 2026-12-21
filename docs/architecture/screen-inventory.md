# Screen inventory

Every NiceGUI page, what the API still lacks for it, and which rules have to leave
the view before the page is ported to the SPA
([ADR-42](../adr/042-vue-spa-replaces-nicegui.md),
[plan](../plans/leave-nicegui.md)).

`uv run python scripts/screen_inventory.py check` compares this table with the
code. Porting a screen changes its state here in the same pull request.

- **Gaps:** service calls the API does not cover, or covers only in part.
- **Rules:** business rules in the view that would otherwise be repeated in
  TypeScript.
- **Size:** S to XL, by view code and interaction.
- **Verdict:** `port`, `merge` or `drop`. A merge or drop is a proposal until the
  owner confirms it.
- **State:** `nicegui`, `ported`, or `gone` (merged or dropped).

The code shared by all pages is described in [shared](screens/shared.md#shell).

## Ledger

| Path | Details | Size | Gaps | Rules | Artboard | Verdict | State |
|---|---|---|---|---|---|---|---|
| `/accounts` | [ledger](screens/ledger.md#page-accounts) | M | 3 | 5 | — | port | nicegui |
| `/institutions` | [ledger](screens/ledger.md#page-institutions) | M | 3 | 5 | — | port | nicegui |
| `/categories` | [ledger](screens/ledger.md#page-categories) | M | 5 | 5 | — | port | nicegui |
| `/tags` | [ledger](screens/ledger.md#page-tags) | S | 0 | 3 | — | port | nicegui |
| `/payees` | [ledger](screens/ledger.md#page-payees) | L | 5 | 5 | — | port | nicegui |
| `/rules` | [ledger](screens/ledger.md#page-rules) | S | 1 | 0 | — | port | nicegui |
| `/housekeeping` | [ledger](screens/ledger.md#page-housekeeping) | M | 8 | 7 | — | port | nicegui |
| `/transactions` | [ledger](screens/ledger.md#page-transactions) | XL | 10 | 17 | 2a | port | nicegui |

## Planning

| Path | Details | Size | Gaps | Rules | Artboard | Verdict | State |
|---|---|---|---|---|---|---|---|
| `/budgets` | [planning](screens/planning.md#page-budgets) | XL | 6 | 12 | 2b | port | nicegui |
| `/budget-plan` | [planning](screens/planning.md#page-budget-plan) | L | 4 | 10 | 2c | merge | nicegui |
| `/wizard/budget-builder` | [planning](screens/planning.md#page-wizard-budget-builder) | M | 5 | 7 | — | port | nicegui |
| `/payment-calendar` | [planning](screens/planning.md#page-payment-calendar) | L | 10 | 9 | 3c | port | nicegui |
| `/planned` | [planning](screens/planning.md#page-planned) | M | 5 | 6 | — | port | nicegui |
| `/forecast` | [planning](screens/planning.md#page-forecast) | L | 5 | 6 | 3a | port | nicegui |
| `/wizard/subscriptions` | [planning](screens/planning.md#page-wizard-subscriptions) | L | 13 | 10 | — | port | nicegui |
| `/wizard/safety-funds/{fund_id}` | [planning](screens/planning.md#page-wizard-safety-funds-fund-id) | L | 7 | 10 | — | port | nicegui |
| `/wizard/safety-funds` | [planning](screens/planning.md#page-wizard-safety-funds) | L | 5 | 10 | — | port | nicegui |
| `/wizard` | [planning](screens/planning.md#page-wizard) | M | 5 | 5 | 3d | port | nicegui |
| `/wizard/monthly-readiness` | [planning](screens/planning.md#page-wizard-monthly-readiness) | S | 6 | 4 | — | port | nicegui |
| `/wizard/pay-yourself` | [planning](screens/planning.md#page-wizard-pay-yourself) | M | 3 | 6 | — | port | nicegui |
| `/wizard/scenarios` | [planning](screens/planning.md#page-wizard-scenarios) | M | 3 | 8 | — | port | nicegui |
| `/wizard/unplanned-radar` | [planning](screens/planning.md#page-wizard-unplanned-radar) | M | 5 | 5 | — | port | nicegui |
| `/wizard/annual-review` | [planning](screens/planning.md#page-wizard-annual-review) | M | 7 | 5 | — | port | nicegui |
| `/wizard/gifts` | [planning](screens/planning.md#page-wizard-gifts) | L | 12 | 6 | — | port | nicegui |
| `/wizard/personal-loans` | [planning](screens/planning.md#page-wizard-personal-loans) | M | 3 | 4 | — | port | nicegui |

## Dashboard, reports and wealth

| Path | Details | Size | Gaps | Rules | Artboard | Verdict | State |
|---|---|---|---|---|---|---|---|
| `/` | [insight](screens/insight.md#page-dashboard) | XL | 16 | 17 | 1c, 1d, 1f | port | nicegui |
| `/reports` | [insight](screens/insight.md#page-reports) | S | 0 | 0 | — | port | nicegui |
| `/reports/budget-variance` | [insight](screens/insight.md#page-reports-budget-variance) | S | 1 | 1 | — | merge | nicegui |
| `/reports/cash-flow` | [insight](screens/insight.md#page-reports-cash-flow) | S | 1 | 1 | — | merge | nicegui |
| `/reports/income-statement` | [insight](screens/insight.md#page-reports-income-statement) | S | 1 | 1 | — | port | nicegui |
| `/reports/largest-transactions` | [insight](screens/insight.md#page-reports-largest-transactions) | S | 1 | 0 | — | port | nicegui |
| `/reports/money-flow` | [insight](screens/insight.md#page-reports-money-flow) | M | 1 | 3 | — | port | nicegui |
| `/reports/net-worth-statement` | [insight](screens/insight.md#page-reports-net-worth-statement) | S | 2 | 1 | — | merge | nicegui |
| `/reports/savings-rate` | [insight](screens/insight.md#page-reports-savings-rate) | S | 2 | 2 | — | port | nicegui |
| `/reports/spending-by-category` | [insight](screens/insight.md#page-reports-spending-by-category) | S | 1 | 3 | — | port | nicegui |
| `/reports/top-merchants` | [insight](screens/insight.md#page-reports-top-merchants) | S | 1 | 3 | — | port | nicegui |
| `/reports/yoy` | [insight](screens/insight.md#page-reports-yoy) | S | 0 | 2 | — | port | nicegui |
| `/reports/ytd-summary` | [insight](screens/insight.md#page-reports-ytd-summary) | S | 0 | 2 | — | port | nicegui |
| `/reports/builder` | [insight](screens/insight.md#page-reports-builder) | XL | 6 | 14 | 3e | port | nicegui |
| `/net-worth` | [insight](screens/insight.md#page-net-worth) | M | 6 | 5 | 3b | port | nicegui |
| `/investments` | [insight](screens/insight.md#page-investments) | M | 0 | 3 | — | port | nicegui |
| `/credit` | [insight](screens/insight.md#page-credit) | M | 6 | 8 | — | port | nicegui |
| `/credit-calculator` | [insight](screens/insight.md#page-credit-calculator) | M | 1 | 8 | — | port | nicegui |

## Import

| Path | Details | Size | Gaps | Rules | Artboard | Verdict | State |
|---|---|---|---|---|---|---|---|
| `/import` | [import](screens/import.md#page-import) | XL | 17 | 18 | 2d | port | nicegui |

## Sign-in, settings and admin

| Path | Details | Size | Gaps | Rules | Artboard | Verdict | State |
|---|---|---|---|---|---|---|---|
| `/settings` | [identity](screens/identity.md#page-settings) | XL | 45 | 45 | — | port | nicegui |
| `/login` | [identity](screens/identity.md#page-login) | M | 7 | 7 | 3f | port | nicegui |
| `/login/mfa` | [identity](screens/identity.md#page-login-mfa) | M | 5 | 8 | — | port | nicegui |
| `/auth/magic` | [identity](screens/identity.md#page-auth-magic) | S | 2 | 3 | — | port | nicegui |
| `/create-account` | [identity](screens/identity.md#page-create-account) | S | 5 | 5 | — | port | nicegui |
| `/join` | [identity](screens/identity.md#page-join) | S | 4 | 3 | — | port | nicegui |
| `/reset-password` | [identity](screens/identity.md#page-reset-password) | S | 3 | 3 | — | port | nicegui |
| `/change-password` | [identity](screens/identity.md#page-change-password) | S | 3 | 1 | — | port | nicegui |
| `/unlock` | [identity](screens/identity.md#page-unlock) | M | 9 | 7 | — | port | nicegui |
| `/admin` | [identity](screens/identity.md#page-admin) | M | 11 | 5 | — | port | nicegui |

## Merges to decide

- `/budget-plan` into `/budgets`: the address is already only a redirect to the
  Plan tab.
- `/reports/cash-flow` into `/reports/income-statement`: the same figures under
  other names, with a different chart.
- `/reports/net-worth-statement` into `/net-worth`: the same data. The CSV export
  has to move.
- `/reports/budget-variance` into the Realization tab of `/budgets`: the two treat
  uncategorised and unbudgeted spending differently, so one rule has to be chosen
  first. The CSV export and the chart have to move.
