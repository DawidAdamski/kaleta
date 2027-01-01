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
| `/accounts` | [ledger](screens/ledger.md#page-accounts) | M | 0 | 0 | — | port | ported |
| `/institutions` | [ledger](screens/ledger.md#page-institutions) | M | 3 | 5 | — | port | ported |
| `/categories` | [ledger](screens/ledger.md#page-categories) | M | 5 | 5 | — | port | ported |
| `/tags` | [ledger](screens/ledger.md#page-tags) | S | 0 | 0 | — | port | ported |
| `/payees` | [ledger](screens/ledger.md#page-payees) | L | 5 | 5 | — | port | ported |
| `/rules` | [ledger](screens/ledger.md#page-rules) | S | 1 | 0 | — | port | ported |
| `/housekeeping` | [ledger](screens/ledger.md#page-housekeeping) | M | 0 | 0 | — | port | ported |
| `/transactions` | [ledger](screens/ledger.md#page-transactions) | XL | 10 | 17 | 2a | port | ported |

## Planning

| Path | Details | Size | Gaps | Rules | Artboard | Verdict | State |
|---|---|---|---|---|---|---|---|
| `/budgets` | [planning](screens/planning.md#page-budgets) | XL | 6 | 12 | 2b | port | ported |
| `/budget-plan` | [planning](screens/planning.md#page-budget-plan) | L | 4 | 10 | 2c | merge | gone |
| `/wizard/budget-builder` | [planning](screens/planning.md#page-wizard-budget-builder) | M | 5 | 7 | — | port | ported |
| `/payment-calendar` | [planning](screens/planning.md#page-payment-calendar) | L | 10 | 9 | 3c | port | ported |
| `/planned` | [planning](screens/planning.md#page-planned) | M | 5 | 6 | — | port | ported |
| `/forecast` | [planning](screens/planning.md#page-forecast) | L | 5 | 6 | 3a | port | ported |
| `/wizard/subscriptions` | [planning](screens/planning.md#page-wizard-subscriptions) | L | 13 | 10 | — | port | ported |
| `/wizard/safety-funds/{fund_id}` | [planning](screens/planning.md#page-wizard-safety-funds-fund-id) | L | 7 | 10 | — | port | ported |
| `/wizard/safety-funds` | [planning](screens/planning.md#page-wizard-safety-funds) | L | 5 | 10 | — | port | ported |
| `/wizard` | [planning](screens/planning.md#page-wizard) | M | 5 | 5 | 3d | port | ported |
| `/wizard/monthly-readiness` | [planning](screens/planning.md#page-wizard-monthly-readiness) | S | 6 | 4 | — | port | ported |
| `/wizard/pay-yourself` | [planning](screens/planning.md#page-wizard-pay-yourself) | M | 3 | 6 | — | port | ported |
| `/wizard/scenarios` | [planning](screens/planning.md#page-wizard-scenarios) | M | 3 | 8 | — | port | ported |
| `/wizard/unplanned-radar` | [planning](screens/planning.md#page-wizard-unplanned-radar) | M | 5 | 5 | — | port | ported |
| `/wizard/annual-review` | [planning](screens/planning.md#page-wizard-annual-review) | M | 7 | 5 | — | port | ported |
| `/wizard/gifts` | [planning](screens/planning.md#page-wizard-gifts) | L | 12 | 6 | — | port | ported |
| `/wizard/personal-loans` | [planning](screens/planning.md#page-wizard-personal-loans) | M | 3 | 4 | — | port | ported |

## Dashboard, reports and wealth

| Path | Details | Size | Gaps | Rules | Artboard | Verdict | State |
|---|---|---|---|---|---|---|---|
| `/` | [insight](screens/insight.md#page-dashboard) | XL | 16 | 17 | 1c, 1d, 1f | port | ported |
| `/reports` | [insight](screens/insight.md#page-reports) | S | 0 | 0 | — | port | ported |
| `/reports/budget-variance` | [insight](screens/insight.md#page-reports-budget-variance) | S | 1 | 1 | — | merge | ported |
| `/reports/cash-flow` | [insight](screens/insight.md#page-reports-cash-flow) | S | 1 | 1 | — | merge | gone |
| `/reports/income-statement` | [insight](screens/insight.md#page-reports-income-statement) | S | 1 | 1 | — | port | ported |
| `/reports/largest-transactions` | [insight](screens/insight.md#page-reports-largest-transactions) | S | 1 | 0 | — | port | ported |
| `/reports/money-flow` | [insight](screens/insight.md#page-reports-money-flow) | M | 1 | 3 | — | port | ported |
| `/reports/net-worth-statement` | [insight](screens/insight.md#page-reports-net-worth-statement) | S | 2 | 1 | — | merge | gone |
| `/reports/savings-rate` | [insight](screens/insight.md#page-reports-savings-rate) | S | 2 | 2 | — | port | ported |
| `/reports/spending-by-category` | [insight](screens/insight.md#page-reports-spending-by-category) | S | 1 | 3 | — | port | ported |
| `/reports/top-merchants` | [insight](screens/insight.md#page-reports-top-merchants) | S | 1 | 3 | — | port | ported |
| `/reports/yoy` | [insight](screens/insight.md#page-reports-yoy) | S | 0 | 2 | — | port | ported |
| `/reports/ytd-summary` | [insight](screens/insight.md#page-reports-ytd-summary) | S | 0 | 2 | — | port | ported |
| `/reports/builder` | [insight](screens/insight.md#page-reports-builder) | XL | 6 | 14 | 3e | port | ported |
| `/net-worth` | [insight](screens/insight.md#page-net-worth) | M | 6 | 5 | 3b | port | ported |
| `/investments` | [insight](screens/insight.md#page-investments) | M | 0 | 3 | — | port | ported |
| `/credit` | [insight](screens/insight.md#page-credit) | M | 6 | 8 | — | port | ported |
| `/credit-calculator` | [insight](screens/insight.md#page-credit-calculator) | M | 1 | 8 | — | port | ported |

## Import

| Path | Details | Size | Gaps | Rules | Artboard | Verdict | State |
|---|---|---|---|---|---|---|---|
| `/import` | [import](screens/import.md#page-import) | XL | 17 | 18 | 2d | port | ported |

## Sign-in, settings and admin

| Path | Details | Size | Gaps | Rules | Artboard | Verdict | State |
|---|---|---|---|---|---|---|---|
| `/settings` | [identity](screens/identity.md#page-settings) | XL | 45 | 45 | — | port | nicegui |
| `/settings/{tab}` | [identity](screens/identity.md#page-settings-tab) | XL | — | — | — | port | ported |
| `/login` | [identity](screens/identity.md#page-login) | M | 7 | 7 | 3f | port | nicegui |
| `/login/mfa` | [identity](screens/identity.md#page-login-mfa) | M | 5 | 8 | — | port | nicegui |
| `/auth/magic` | [identity](screens/identity.md#page-auth-magic) | S | 2 | 3 | — | port | nicegui |
| `/create-account` | [identity](screens/identity.md#page-create-account) | S | 5 | 5 | — | port | nicegui |
| `/join` | [identity](screens/identity.md#page-join) | S | 4 | 3 | — | port | nicegui |
| `/reset-password` | [identity](screens/identity.md#page-reset-password) | S | 3 | 3 | — | port | nicegui |
| `/change-password` | [identity](screens/identity.md#page-change-password) | S | 3 | 1 | — | port | nicegui |
| `/unlock` | [identity](screens/identity.md#page-unlock) | M | 9 | 7 | — | port | nicegui |
| `/admin` | [identity](screens/identity.md#page-admin) | M | 11 | 5 | — | port | nicegui |

## Merges decided

The owner decided on 2026-12-23:

- `/budget-plan` into `/budgets`: merged. The address stays a redirect to the
  Plan tab for one release.
- `/reports/cash-flow` into `/reports/income-statement`: merged.
- `/reports/net-worth-statement` into `/net-worth`: merged; the CSV export moves
  to `/net-worth`.
- `/reports/budget-variance` into the Realization tab of `/budgets`: kept
  separate for now. The rule for uncategorised and unbudgeted spending is a
  later decision.
