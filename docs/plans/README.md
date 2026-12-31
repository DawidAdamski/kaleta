# Implementation Plans

Active plan files live in this folder. Each plan captures one unit of
work — small enough to ship in one or a few PRs. Completed plans move
to [`archive/`](archive/) with their commit reference appended.

Findings too small for a plan go in [`chores.md`](chores.md) — the chore
inbox — rather than becoming files here. `AGENTS.md` has the rule of
thumb for which is which.

See the [roadmap](../roadmap.md) for the big picture and the
[product docs](../product/index.md) for deep-dives on dashboard and
wizard.

## Lifecycle

```
draft ──► in-progress ──► ready-to-archive ──► archived
```

1. **Draft.** Plan written; not picked up yet.
2. **In-progress.** Implementation started. Status field updated in
   the plan frontmatter.
3. **Ready-to-archive.** Implementation merged. Plan is handed to the
   `plan-archiver` subagent which stamps it with the commit
   reference(s) and moves it to `archive/`.
4. **Archived.** Frozen historical record. Never edited.

## Plan file template

```markdown
---
plan_id: <kebab-slug>
title: <human title>
area: <module — accounts, wizard, dashboard, ...>
effort: small | medium | large
status: draft | in-progress | ready-to-archive | archived
roadmap_ref: ../roadmap.md#<anchor>
---

# <title>

## Intent
One paragraph — user need being solved.

## Scope
Bullet list — what this plan covers and explicitly what it does not.

## Acceptance criteria
Testable outcomes. Reference BDD scenarios if available.

Write criteria as **executable commands** wherever possible — one
backtick-wrapped command per bullet. The `plan-archiver` runs these
before archiving; archive is blocked on failure.

```markdown
## Acceptance criteria

- `uv run pytest tests/unit/services/test_foo.py -q`
- `grep -c "KAL-TXN" docs/bdd.md | grep -qE '^[1-9]'`
- `uv run python scripts/spec_coverage.py`

Prose-only checks (visual review, UX judgement) must start with
`[manual]` — the archiver skips them:

- `[manual]` Dialog uses theme tokens in dark mode.
```

Supported command forms: `uv run …`, `./scripts/…`, `grep …`,
`test …`, `python …`. Do not embed commands in prose paragraphs.

**A screen that has an artboard is not a `[manual]` check.** "Matches
artboard 2a" goes in as
`uv run python scripts/restyle_fidelity.py check 2a` (Working Agreement
§12), and the plan's Scope cites `docs/design/restyle/artboards/2a.html`,
not the README's paragraph about it. The first restyle pass left all
fifteen comparisons `[manual]`; none was ever made. The report behind that
check is written by an independent critic (`restyle_fidelity.py critique`),
not by whoever built the screen: `check` requires `author: critic`, the
screenshot hashes, and the worst-differing tiles explained.

## Touchpoints
Files, models, services, i18n keys, migrations likely to change.

## Open questions
Anything to resolve before starting (or during).

## Implementation notes
Filled in as work progresses.

## Implementation (filled by plan-archiver)
Commit SHAs and short summaries; added when the plan archives.
```

## Archiving a plan

Use the `plan-archiver` subagent:

> "Archive plan `accounts-group-by-switch`. Implementation landed in
> commit abc1234."

The subagent:
1. reads `docs/plans/<plan_id>.md`,
2. verifies the commit(s) exist and touch the expected files,
3. appends an `## Implementation` section with SHA, author, date,
   short message, and files changed,
4. flips `status: archived` in frontmatter,
5. moves the file to `docs/plans/archive/<plan_id>.md`,
6. updates the index table below.

## Plans index

### Import — findings from the 2026-11-09 mBank import (execute in this order)

Found while importing 9 mBank statements on a self-hosted 0.8.0 instance, half
through the import page and half through the API. Overview:
[`import-ui-vs-api.svg`](../images/import-ui-vs-api.svg). Drafted with the
Elephant-Goldfish method (three fresh-context reviewers: codebase details,
implementation readiness, design). BDD ids reserved: KAL-CSV-039–042,
KAL-API-008–009.

| # | Plan | Status | Effort | Depends on |
|---|---|---|---|---|
| 1 | [import-mbank-transfer-account-suffix](archive/import-mbank-transfer-account-suffix.md) | archived | small | — |
| 2 | [import-preview-final-description](archive/import-preview-final-description.md) | archived | small | — |
| 3 | [import-remember-mapping-pattern](archive/import-remember-mapping-pattern.md) | archived | small | — |
| 4 | [import-queue-survives-navigation](archive/import-queue-survives-navigation.md) | archived | small | — |
| 5 | [import-pipeline-service](archive/import-pipeline-service.md) | archived | medium | 1, 2 |
| 6 | [import-api-endpoint](archive/import-api-endpoint.md) | archived | medium | 5 |
| 7 | [import-transfer-pairs-api](archive/import-transfer-pairs-api.md) | archived | medium | 5 (constants); ship after 6 |

1–4 are independent; 1 and 2 go before 5 so the extraction moves fixed logic.

### Leave NiceGUI — Vue SPA, screen by screen (execute in this order)

Overall plan: [leave-nicegui](leave-nicegui.md). Decision:
[ADR-42](../adr/042-vue-spa-replaces-nicegui.md), accepted after the pilot. BDD ids
reserved: KAL-SPA-001–014.

| # | Plan | Status | Effort | Depends on |
|---|---|---|---|---|
| 1 | [spa-screen-inventory](archive/spa-screen-inventory.md) | archived | small | — |
| 2 | [spa-session-writes](archive/spa-session-writes.md) | archived | medium | — |
| 3 | [spa-foundation](archive/spa-foundation.md) | archived | large | 2 |
| 4 | [spa-gate-checks](archive/spa-gate-checks.md) | archived | small (`harness: true`) | 3 |
| 5 | [spa-pilot-tags](archive/spa-pilot-tags.md) | archived | medium | 3, 4; ends in go or no-go |
| 5a | [spa-api-payees](archive/spa-api-payees.md) | archived | medium | 5 |
| 5b | [spa-screen-payees](archive/spa-screen-payees.md) | archived | large | 5a; the first screen with a table, alone |
| 6 | [spa-api-gaps](spa-api-gaps.md) | draft | large (parent) | 1, 5 |
| 6a | [spa-ledger-setup](archive/spa-ledger-setup.md) | archived | large | 5b; accounts, institutions, categories, rules and housekeeping together |
| 6b | [spa-api-transactions](archive/spa-api-transactions.md) | archived | large | 6a; the API of `/transactions`, before its screen |
| 6c | [spa-fidelity-sources](archive/spa-fidelity-sources.md) | archived | small (`harness: true`) | 6b; the fidelity check learns ported screens |
| 6d | [spa-screen-transactions](archive/spa-screen-transactions.md) | archived | large | 6b, 6c; the ledger screen, three lanes |
| 6e | [spa-fidelity-drawer](archive/spa-fidelity-drawer.md) | archived | small (`harness: true`) | 6c; the shooter waits for the SPA shell |
| 6f | [spa-fidelity-artboards](archive/spa-fidelity-artboards.md) | archived | small (`harness: true`) | 6e; every remaining artboard's SPA side |
| 7 | [spa-screens-ledger](spa-screens-ledger.md) | draft | large (parent) | 6, ledger wave |
| 8 | [spa-screens-planning](spa-screens-planning.md) | draft | large (parent) | 6, planning wave; 7 |
| 8a | [spa-planning-wave-a](archive/spa-planning-wave-a.md) | archived | large | 6, 6f; budgets, budget builder, planned, payment calendar, forecast |
| 9 | [spa-screens-insight](spa-screens-insight.md) | draft | large (parent) | 6, insight wave; 7 |
| 9c | [spa-insight-wave-c](archive/spa-insight-wave-c.md) | archived | large | 9; the dashboard, three lanes; folds in dashboard-first-load-speed |
| 9d | [spa-fidelity-dashboard-shell](spa-fidelity-dashboard-shell.md) | draft | small (`harness: true`) | 9c; artboards 1c and 1d on the SPA |
| 9e | [spa-insight-wave-d](archive/spa-insight-wave-d.md) | archived | large | 9c; the report builder, two lanes (API, then page) |
| 10 | [spa-screens-import](spa-screens-import.md) | draft | large (parent) | 6, import wave; 7 |
| 10a | [spa-import-wave-a](archive/spa-import-wave-a.md) | archived | large | 9e; tests, `parse_csv` split and the rules moved into services, three lanes; no screen change |
| 10b | [spa-import-wave-b](archive/spa-import-wave-b.md) | archived | large | 10a; the import API and the Vue wizard from artboard `2d`, two lanes (API, then page) |
| 11 | [spa-screens-identity](spa-screens-identity.md) | draft | large (parent) | 6, identity wave; 7–10 |
| 12 | [spa-session-store](spa-session-store.md) | draft | large | 2, 5 |
| 13 | [nicegui-removal](nicegui-removal.md) | draft | medium | 7–12 |
| 14 | [swarm-refactor](swarm-refactor.md) | draft | large (parent) | 13 |

### Modern web — browser-side audit of 2026-12-13 (execute in this order)

Findings and evidence: [modern-web-audit](../ux/modern-web-audit.md). Drafted with the
Elephant-Goldfish method (three fresh-context reviewers: scope, implementation readiness,
codebase details). BDD ids reserved: KAL-UIX-002–010, KAL-PWA-001–002, KAL-AUTH-043–044,
KAL-NAV-010–012.

| # | Plan | Status | Effort | Depends on |
|---|---|---|---|---|
| 1 | [axe-accessibility-gate](archive/axe-accessibility-gate.md) | archived | small | — |
| 2 | [pwa-cache-privacy](archive/pwa-cache-privacy.md) | archived | small | — |
| 3 | [page-shell-semantics](archive/page-shell-semantics.md) | archived | small | 2 |
| 4 | [auth-forms-autofill](archive/auth-forms-autofill.md) | archived | small | 3 |
| 5 | [dialog-enter-submits](archive/dialog-enter-submits.md) | archived | small | 4 |
| 6 | [navigation-real-links](archive/navigation-real-links.md) | archived | medium | 3 |
| 7 | [icon-button-names](archive/icon-button-names.md) | archived | medium | 1, 6 |
| 8 | [pointer-only-controls](archive/pointer-only-controls.md) | archived | medium | 7 |

### Harness — measurable critic, deterministic judge (execute in this order)

Decision: [ADR-39](../adr/039-measurable-critic-deterministic-judge.md). The
reviewer stops being the judge: it answers narrow questions with a sampled
probability, and a pure-function judge applies an owner-signed profile and
picks the autonomy mode per change. All plans are `harness: true`: implement
them interactively in a `KALETA_HARNESS_MAINTAINER=1 claude` session, never
with `plan_runner.sh`.

| # | Plan | Status | Effort | Depends on |
|---|---|---|---|---|
| 1 | [harness-maintainer-mode](archive/harness-maintainer-mode.md) | archived | small | — (bootstrap by hand) |
| 2 | [gate-audit-log](archive/gate-audit-log.md) | archived | medium | 1 |
| 3 | [critic-narrow-questions](archive/critic-narrow-questions.md) | archived | medium | 2 |
| 4 | [judge-profile-and-autonomy](archive/judge-profile-and-autonomy.md) | archived | large | 3 |
| 5 | [critic-calibration-set](archive/critic-calibration-set.md) | archived | large | 3, 4 |
| 6 | [fidelity-independent-critic](archive/fidelity-independent-critic.md) | archived | medium | 1, 2 |
| 7 | [review-canary](archive/review-canary.md) | archived | medium | 5 |
| 8 | [critic-calibration-coverage](archive/critic-calibration-coverage.md) | archived | medium | 5 (after the API PRs #435–#440) |
| 9 | [archive-image-links](archive/archive-image-links.md) | archived | small | — (fixes the docs site; any order) |

Nothing here merges automatically: mode A is a label until the owner sets
`allow_auto_merge = true` on the strength of a calibration report.

### Gate speed — same checks, half the wait (execute in this order)

From the 2026-12-15 critical-mirror and egm review of the DoD gate's run time:
`verify.sh --e2e` takes about 20 of the Stop hook's 30 minutes, two thirds of
it serial e2e. Plan 1 is an ordinary plan; plan 2 is `harness: true` and needs
a `KALETA_HARNESS_MAINTAINER=1 claude` session.

| # | Plan | Status | Effort | Depends on |
|---|---|---|---|---|
| 1 | [e2e-order-independence](archive/e2e-order-independence.md) | archived | medium | — |
| 2 | [verify-parallel-e2e](archive/verify-parallel-e2e.md) | archived | small | 1 |

### Bugs from the 2026-12-17 self-hosted check (any order)

Reported by the owner on a 0.12.0 instance; causes 1, 2, 4 and 5 confirmed
with read-only queries against that instance, 3 and 6 from the code. BDD ids
reserved: KAL-CRD-009–010, KAL-SUB-012–013, KAL-WAC-006–007, KAL-DSH-013–015.

| # | Plan | Status | Effort | Depends on |
|---|---|---|---|---|
| 1 | credit-card-existing-account | folded into [spa-insight-wave-b](archive/spa-insight-wave-b.md) | archived | — |
| 2 | [subscription-charge-matching](subscription-charge-matching.md) | draft | medium | — |
| 3 | [wizard-action-items-explained](wizard-action-items-explained.md) | draft | medium | — (ship after 2 reads better) |
| 4 | [net-worth-chart-negative-liabilities](archive/net-worth-chart-negative-liabilities.md) | archived | small | — |
| 5 | net-worth-investments-placement | folded into [spa-insight-wave-b](archive/spa-insight-wave-b.md) | archived | — |
| 6 | dashboard-first-load-speed | folded into [spa-insight-wave-c](archive/spa-insight-wave-c.md) | archived | — |

### Restyle — sand palette (design handoff, execute in this order)

Spec: [`docs/design/restyle/README.md`](../design/restyle/README.md) and the
canvas `docs/design/restyle/Kaleta Dashboard.dc.html` (artboard ids in
brackets). Plan 1 is the foundation; 2–13 each ship one screen and are
independent of each other unless noted.

| # | Plan | Artboard | Status | Depends on |
|---|---|---|---|---|
| 1 | [restyle-theme-tokens](archive/restyle-theme-tokens.md) | archived | draft | — |
| 2 | [restyle-transactions-filter-chips](archive/restyle-transactions-filter-chips.md) | archived | draft | 1 |
| 3 | [restyle-budgets-pace-bars](archive/restyle-budgets-pace-bars.md) | archived | draft | 1 |
| 4 | [restyle-dashboard](archive/restyle-dashboard.md) | archived | draft | 1 |
| 5 | [restyle-import-mapping](archive/restyle-import-mapping.md) | archived | draft | 1 |
| 6 | [restyle-forecast-on-load](archive/restyle-forecast-on-load.md) | archived | draft | 1 |
| 7 | [restyle-login-split](archive/restyle-login-split.md) | archived | draft | 1 |
| 8 | [restyle-budget-plan-grid](archive/restyle-budget-plan-grid.md) | archived | draft | 1 |
| 9 | [restyle-net-worth](archive/restyle-net-worth.md) | archived | draft | 1 |
| 10 | [restyle-payment-calendar](archive/restyle-payment-calendar.md) | archived | draft | 1 |
| 11 | [restyle-wizard-index](archive/restyle-wizard-index.md) | archived | draft | 1 |
| 12 | [restyle-reports-sentence](archive/restyle-reports-sentence.md) | archived | draft | 1 |
| 13 | [restyle-dashboard-mobile](archive/restyle-dashboard-mobile.md) | archived | draft | 4 (needs a safe-to-spend service method) |
| 14 | [restyle-dashboard-rethink](archive/restyle-dashboard-rethink.md) | `1e` | archived | 4, 13 |
| 15 | [restyle-import-wizard](archive/restyle-import-wizard.md) | `2d` (the page `2d` sits on) | archived | 1, 5 |

Not planned: `1a` (before-picture), `1b` (superseded by 4).

Plan 15 has no artboard of its own: `2d` draws step 3 of the import
wizard, and plan 5 built that step's contents. What `2d` also implies —
one step on screen, `Back` / `Continue` under it — is the page those
contents sit in, and plan 5 put it out of scope. Plan 15 is that page.

`1e` was held back until 4 had been lived with; plan 14 writes it down
so the decision to start is a decision, not an omission. Most of what it
needs — `safe_to_spend`, the hero, `Band` / `BAND_OF` /
`bands_for_layout` — arrived with 13.

### Restyle — fidelity pass (execute in this order)

The programme above shipped behaviour, not the picture: plans were written
from the handoff's prose, every comparison was left `[manual]`, and plan 14
built `1e`, which is not a target. Targets are `1c` / `1d` / `1f`, `2a`–`2d`,
`3a`–`3f`; see "Read this first" in the
[handoff README](../design/restyle/README.md).

| # | Plan | Artboards | Status | Depends on |
|---|---|---|---|---|
| 1 | [restyle-fidelity-shell-dashboard](archive/restyle-fidelity-shell-dashboard.md) | archived | draft | — |
| 2 | [restyle-fidelity-screens](archive/restyle-fidelity-screens.md) | archived | draft | 1 |

### PostgreSQL only — one layout, self-hosted or hosted (execute in this order)

Decision record: [ADR-38](../adr/038-postgresql-only-one-tenancy-layout.md)
— PostgreSQL is the only database, every instance (a homelab or the hosted
one) runs ADR-35's registry + schema per family with encryption always on,
local logins work on that layout, a family has up to ten members. SQLite,
the desktop window and app-managed backups are removed.

| # | Plan | Effort | Status | Depends on |
|---|---|---|---|---|
| 1 | [test-suite-speed](archive/test-suite-speed.md) | medium | archived | — |
| 2 | [postgres-only](archive/postgres-only.md) | archived | draft | 1 |
| 3 | [instance-admin-panel](archive/instance-admin-panel.md) | medium | archived | 2 |
| 4 | [hosted-household-sharing](archive/hosted-household-sharing.md) | large | archived | 2 |
| 5 | [self-host-guide](archive/self-host-guide.md) | small | archived | 2 |

### Hosted — Supabase multi-tenant (execute in this order)

Decision record: [ADR-35](../adr/035-hosted-multi-tenancy-and-user-held-encryption.md)
— one Postgres schema per account (a household of up to four members),
Supabase Auth for identity, and field-level encryption under keys only
the members hold. The self-hosted Podman/SQLite path stays the default
and is untouched.

| # | Plan | Effort | Status | Depends on |
|---|---|---|---|---|
| 1 | [hosted-tenancy-foundation](archive/hosted-tenancy-foundation.md) | archived | draft | — |
| 2 | [hosted-field-encryption](archive/hosted-field-encryption.md) | archived | draft | 1 |
| 3 | [hosted-household-sharing](archive/hosted-household-sharing.md) | large | archived | 1, 2 — now also PostgreSQL-only plan 2 |
| 4 | [hosted-supabase-rollout](archive/hosted-supabase-rollout.md) | archived | draft | 1, 2 (3 before public launch) |
| 5 | [auth-two-factor](archive/auth-two-factor.md) | archived | draft | Phase A: — ; Phase B: 1 |
| 5b | [auth-hosted-email-links](archive/auth-hosted-email-links.md) | archived | draft | 1 |
| [auth-session-rotate-on-login](archive/auth-session-rotate-on-login.md) | archived | Auth — session hardening (2) |
| [auth-session-revocation](archive/auth-session-revocation.md) | archived | Auth — session hardening (3) |
| [auth-session-hosted-readiness](archive/auth-session-hosted-readiness.md) | archived | Auth — session hardening (5) |
| 6 | [bug-reports-and-logging](archive/bug-reports-and-logging.md) | archived | draft | — (public-schema table needs 1) |

### Auth — session hardening (any order; 1 and 4 first)

Audit of `auth/session.py`, `auth/middleware.py` and `api/deps.py`
(2026-09-24): server-side state, HttpOnly cookie, bearer-only writes on
the API — sound. What is missing is everything a hosted deployment
assumes: cookie flags, a new id on login, a way to end sessions from the
server, an idle limit, and state that survives a restart or a second
replica. Nothing here is a hole on `127.0.0.1`; all of it is a
precondition for `hosted-supabase-rollout`.

| # | Plan | Effort | Status | Depends on |
|---|---|---|---|---|
| 1 | [auth-session-cookie-flags](archive/auth-session-cookie-flags.md) | archived | draft | — |
| 2 | [auth-session-rotate-on-login](archive/auth-session-rotate-on-login.md) | archived | draft | — |
| 3 | [auth-session-revocation](archive/auth-session-revocation.md) | archived | draft | — |
| 4 | [auth-session-idle-timeout](archive/auth-session-idle-timeout.md) | archived | draft | — |
| 5 | [auth-session-hosted-readiness](archive/auth-session-hosted-readiness.md) | archived | draft | — (before hosted rollout 4) |

### Reports — ad-hoc analysis (execute in this order)

The builder answers *one dimension × one metric*; two-dimensional
questions (category **by month**) and trend questions (is it going
up?) are today answered outside the app with `sqlite3` or DuckDB.
Plan 1 makes the builder two-dimensional; plan 2 adds derived
columns on top. Neither touches the canned `ReportService` reports.

| # | Plan | Effort | Status | Depends on |
|---|---|---|---|---|
| 1 | [reports-second-dimension-pivot](archive/reports-second-dimension-pivot.md) | archived | draft | — |
| 2 | [reports-trend-columns](archive/reports-trend-columns.md) | archived | draft | 1 |
| 3 | [reports-i18n-display-keys](archive/reports-i18n-display-keys.md) | large | archived | — (finishes the i18n left by 1) |

### Internationalisation (i18n) debt

User-facing strings that reach a Polish session in English because a
service emits words instead of keys. Each plan moves the key resolution
into the view layer (`t()`), keeping services presentation-free.

| Plan | Area | Effort | Status | Depends on |
|---|---|---|---|---|
| [errors-i18n-message-keys](archive/errors-i18n-message-keys.md) | cross-cutting | large | archived | — (ships carrier + first cohort; rest in follow-up slices) |
| [errors-i18n-transactions](archive/errors-i18n-transactions.md) | cross-cutting | small | archived | [errors-i18n-message-keys](archive/errors-i18n-message-keys.md) (slice: transaction_service) |
| [errors-i18n-funds-cohort](archive/errors-i18n-funds-cohort.md) | cross-cutting | small | archived | [errors-i18n-message-keys](archive/errors-i18n-message-keys.md) (slice: reserve_fund + gift + salary + personal_loan) |
| [errors-i18n-irregular-items](archive/errors-i18n-irregular-items.md) | cross-cutting | small | archived | [errors-i18n-message-keys](archive/errors-i18n-message-keys.md) (slice: irregular_item_service) |
| [errors-i18n-core-cohort](archive/errors-i18n-core-cohort.md) | cross-cutting | small | archived | [errors-i18n-message-keys](archive/errors-i18n-message-keys.md) (slice: rule + subscription + category + budget + account) |
| [errors-i18n-household](archive/errors-i18n-household.md) | cross-cutting | small | archived | [errors-i18n-message-keys](archive/errors-i18n-message-keys.md) (slice: household_service) |
| [errors-i18n-2fa](archive/errors-i18n-2fa.md) | cross-cutting | small | archived | [errors-i18n-message-keys](archive/errors-i18n-message-keys.md) (slice: mfa_service + hosted_mfa_service + api_token_service) |
| [errors-i18n-encryption](archive/errors-i18n-encryption.md) | cross-cutting | small | archived | [errors-i18n-message-keys](archive/errors-i18n-message-keys.md) (slice: key_service + local_identity_service; low yield — most raises are caught-by-type/inline) |
| [errors-i18n-admin-infra](archive/errors-i18n-admin-infra.md) | cross-cutting | small | archived | [errors-i18n-message-keys](archive/errors-i18n-message-keys.md) (slice: tenant + instance_admin + backup + nbp_rate + bug_report; low yield — most raises are inline/CLI/background/by-type; backup migrates zero) |
| [errors-i18n-tail](archive/errors-i18n-tail.md) | cross-cutting | small | archived | [errors-i18n-message-keys](archive/errors-i18n-message-keys.md) (slice: long-tail services; 13 of 26 raises migrated — import_rule/annual_review/unplanned_radar/planned_transaction/planned_price_drift/account_deletion; rest inline/by-type/no-toast-arm; scenario + forecast raise nothing) |
| [reports-i18n-display-keys](archive/reports-i18n-display-keys.md) | reports | large | archived | — (also listed under Reports) |

### `@planned` gap-closing (from audit-planned-vs-code)

One plan per feature issue whose `@planned` scenarios sit on partial
code. Each lists what exists, what is missing, and closes by retagging
its `KAL-` scenarios. Greenfield features (`KAL-INV` #15, `KAL-GFT` #11,
`KAL-AIN` #16) keep their issue as the only entry.

| Plan | Issue | Effort | Status | Depends on |
|---|---|---|---|---|
| [transactions-search-render-race](archive/transactions-search-render-race.md) | archived | small | in-progress | — |
| [transactions-display-defaults](archive/transactions-display-defaults.md) | dogfooding | small | archived | — |
| [transfers-manual-pairing](archive/transfers-manual-pairing.md) | archived | medium | draft | — |
| [payees-merge-suggestions-gaps](archive/payees-merge-suggestions-gaps.md) | archived | small | draft | — |
| [subscriptions-panel-gaps](archive/subscriptions-panel-gaps.md) | archived | small | draft | — |
| [transactions-quick-entry-flow](archive/transactions-quick-entry-flow.md) | archived | small | draft | — |
| [funds-reserve-derived-target](archive/funds-reserve-derived-target.md) | archived | small | draft | — |
| [debts-ledger-link](archive/debts-ledger-link.md) | archived | medium | draft | — |
| [recurring-to-planned](archive/recurring-to-planned.md) | archived | medium | draft | — |
| [budgets-plan-comparisons-gaps](archive/budgets-plan-comparisons-gaps.md) | archived | medium | draft | coordinate with budgets-plan-unification |
| [funds-savings-goals](archive/funds-savings-goals.md) | archived | medium | draft | [accounts-ledger-balances](archive/accounts-ledger-balances.md) |
| [funds-irregular-items](archive/funds-irregular-items.md) | archived | large | draft | [accounts-ledger-balances](archive/accounts-ledger-balances.md) |
| [budgets-annual-review](archive/budgets-annual-review.md) | #9 ANR | large | archived | funds-irregular-items (step 3) |

### Q4 2026 — Open-source launch (execute in this order)

| # | Plan | Status | Depends on |
|---|---|---|---|
| 1 | [q4-licence-and-cla](archive/q4-licence-and-cla.md) | archived | — |
| 2 | [q4-public-repo-readiness](archive/q4-public-repo-readiness.md) | archived | 1 (CONTRIBUTING references CLA) |
| 3 | [q4-supabase-deployment](archive/q4-supabase-deployment.md) | archived | Repo scope done; live host + HTTPS manual |
| 4 | [q4-dashboard-design-refresh](archive/q4-dashboard-design-refresh.md) | archived | — |

### Q3 2026 — Stabilisation & debt (execute in this order)

| # | Plan | Status | Depends on |
|---|---|---|---|
| 1 | [q3-test-safety-net](archive/q3-test-safety-net.md) | archived | — |
| 2 | [q3-views-refactor](archive/q3-views-refactor.md) | archived | 1 (e2e green first) |
| 3 | [q3-auth-single-user](archive/q3-auth-single-user.md) | archived | 1 (updates API tests) |
| 4 | [q3-forecast-optional-prophet](archive/q3-forecast-optional-prophet.md) | archived | — (parallel-safe) |
| 5 | [q3-engineering-hygiene](archive/q3-engineering-hygiene.md) | archived | CI after 1; exceptions parallel-safe |
| 6 | [q3-spec-enforcement](archive/q3-spec-enforcement.md) | archived | CI from 5; import-linter ignores burned down by 2 |
| 7 | [lint-hardening](archive/lint-hardening.md) | archived | — (follow-up to 5: security lint as a gate, honest suppressions, pre-commit) |

See [roadmap → Q3 2026](../roadmap.md#q3-2026-jul-sep-stabilisation--debt)
and [ADR-032](../adr/032-retire-the-controller-layer-views-call-services-directly.md).

### Quick wins (small)

| Plan | Status | Roadmap ref |
|---|---|---|
| [debts-loan-linked-exclusion](archive/debts-loan-linked-exclusion.md) | archived | Q3 2026 — Stabilisation & debt (KAL-DBT-005) |
| [login-per-email-throttle](archive/login-per-email-throttle.md) | archived | Q3 2026 — Stabilisation & debt (chore 502; KAL-AUTH-042) |
| [subscription-settlement-scheduler](archive/subscription-settlement-scheduler.md) | archived | Q3 2026 — Stabilisation & debt (chore 287; KAL-SUB-010) |
| [categories-name-unique-per-type](archive/categories-name-unique-per-type.md) | archived | Categories — dogfooding bug |
| [backup-scheduler-active-db-url](archive/backup-scheduler-active-db-url.md) | archived | Settings / data safety — dogfooding bug |
| [import-flow-polish](archive/import-flow-polish.md) | archived | Import — dogfooding UX |
| [transactions-type-labels-i18n](archive/transactions-type-labels-i18n.md) | archived | Transactions — dogfooding bug |
| [transactions-split-discoverability](archive/transactions-split-discoverability.md) | archived | Transactions — dogfooding UX |
| [dogfooding-bugs-wave-1](archive/dogfooding-bugs-wave-1.md) | archived | Categories / Import / Transactions / Settings — dogfooding bugs |
| [dogfooding-bugs-wave-2](archive/dogfooding-bugs-wave-2.md) | archived | Transactions / Accounts / Import / Theme — dogfooding bugs |
| [auth-reset-password-cli](archive/auth-reset-password-cli.md) | archived | Auth (audit P1.10) |
| [dashboard-customize-reset-options](archive/dashboard-customize-reset-options.md) | archived | Dashboard |
| [transactions-notes-field](archive/transactions-notes-field.md) | archived | Transactions |
| [wizard-action-items-widget](archive/wizard-action-items-widget.md) | archived | Wizard |
| [seed-payees-tags-coverage](archive/seed-payees-tags-coverage.md) | archived | Seed |
| [seed-payment-calendar](archive/seed-payment-calendar.md) | archived | Payment Calendar |
| [settings-panel-color-fix](archive/settings-panel-color-fix.md) | archived | Settings — folded into views-refactor |
| [credit-dark-mode-color-fix](archive/credit-dark-mode-color-fix.md) | archived | Credit — folded into views-refactor |
| [dashboard-chart-fluid-height](archive/dashboard-chart-fluid-height.md) | archived | Dashboard — folded into views-refactor |
| [accounts-group-by-switch](archive/accounts-group-by-switch.md) | archived | Accounts |
| [transactions-colored-amounts](archive/transactions-colored-amounts.md) | archived | Transactions + cross-cutting colours |
| [tags-seed-list](archive/tags-seed-list.md) | archived | Tags |
| [categories-templates](archive/categories-templates.md) | archived | Categories |
| [institutions-logos](archive/institutions-logos.md) | archived | Institutions |
| [wizard-getting-started-mentor](archive/wizard-getting-started-mentor.md) | archived | Wizard → Getting Started |
| [safety-funds-months-bar](archive/safety-funds-months-bar.md) | archived | Wizard → Safety funds |
| [subscriptions-notes](archive/subscriptions-notes.md) | archived | Wizard → Subscriptions |
| [auth-session-cookie-flags](archive/auth-session-cookie-flags.md) | archived | Auth — session hardening (1) |
| [auth-session-idle-timeout](archive/auth-session-idle-timeout.md) | archived | Auth — session hardening (4) |
| [gifts-remove-person-clears-amounts](archive/gifts-remove-person-clears-amounts.md) | archived | Wizard → Gifts |
| [planned-update-payee-target](archive/planned-update-payee-target.md) | archived | Payment Calendar — planned edit |
| [investments-api-gaps](archive/investments-api-gaps.md) | archived | Investments API — totals, candidates, price correction |

### Medium

| Plan | Status | Roadmap ref |
|---|---|---|
| [sentry-sdk-3-upgrade](archive/sentry-sdk-3-upgrade.md) | archived | Platform — sentry-sdk 2 → 3 (breaking: `send_default_pii` removed) |
| [nicegui-4-2-upgrade](archive/nicegui-4-2-upgrade.md) | archived | Platform — NiceGUI 4.1 → 4.2 (breaking: `format` no longer rounds; orjson advisory) |
| [nicegui-4-upgrade](archive/nicegui-4-upgrade.md) | archived | Platform — NiceGUI 3.18 → 4.0 (breaking: httpx, empty inputs, DOM ids) |
| [gifts-grid](archive/gifts-grid.md) | archived | Gift planning — people × occasions grid per year |
| [subscriptions-categories](archive/subscriptions-categories.md) | archived | Subscriptions — group by purpose |
| [auth-hosted-email-links](archive/auth-hosted-email-links.md) | archived | Hosted programme — resend confirmation, magic-link sign-in |
| [audit-production-readiness](archive/audit-production-readiness.md) | archived | Cross-cutting audit (data-safety / ops lens) |
| [p2-hardening-analysis](archive/p2-hardening-analysis.md) | archived | Auth / API / Settings (audit P2) |
| [sqlite-integrity-scheduled-backups](archive/sqlite-integrity-scheduled-backups.md) | archived | DB / Housekeeping / Settings |
| [migrate-on-startup](archive/migrate-on-startup.md) | archived | Setup / ops (audit P0.4) |
| [currency-nbp-rates](archive/currency-nbp-rates.md) | archived | Settings / FX (audit P1.5) |
| [deploy-local-health](archive/deploy-local-health.md) | archived | Ops / API (audit P1.9) |
| [backup-full-schema-roundtrip](archive/backup-full-schema-roundtrip.md) | archived | Settings / Data |
| [dashboard-edit-mode-drag](archive/dashboard-edit-mode-drag.md) | archived | Dashboard |
| [dashboard-widget-resize](archive/dashboard-widget-resize.md) | archived | Dashboard |
| [import-bank-profiles](archive/import-bank-profiles.md) | archived | Import — registry + mBank (#63) + Wise (#64) |
| [import-wise-qif](archive/import-wise-qif.md) | archived | Import — Wise QIF (after CSV) |
| [import-wise-mt940](archive/import-wise-mt940.md) | archived | Import — Wise MT940 (after CSV) |
| [import-wise-xlsx](archive/import-wise-xlsx.md) | archived | Import — Wise XLSX (after CSV) |
| [import-filename-currency-guard](archive/import-filename-currency-guard.md) | archived | Import — currency guard for QIF (after import-wise-qif) |
| [import-mapping-wizard](archive/import-mapping-wizard.md) | archived | Import — dogfooding UX |
| [import-history-account-coverage](archive/import-history-account-coverage.md) | archived | Import — dogfooding UX |
| [import-per-file-mapping-memory](archive/import-per-file-mapping-memory.md) | archived | Import — after import-mapping-wizard |
| [wizard-unplanned-radar](archive/wizard-unplanned-radar.md) | archived | Wizard — dogfooding gap (Coming soon tile) |
| [wizard-pay-yourself-salary](archive/wizard-pay-yourself-salary.md) | archived | Wizard — dogfooding gap (Coming soon tile) |
| [reports-money-flow](archive/reports-money-flow.md) | archived | Reports — money flow Sankey |
| [rules-auto-categorisation](archive/rules-auto-categorisation.md) | archived | Import / Rules |
| [payees-identities-automerge](archive/payees-identities-automerge.md) | archived | Payees |
| [auth-two-factor](archive/auth-two-factor.md) | archived | Auth — see Hosted programme |
| [bug-reports-and-logging](archive/bug-reports-and-logging.md) | archived | Observability — see Hosted programme |
| [settings-week-debug-seed](archive/settings-week-debug-seed.md) | archived | Settings |
| [hosted-supabase-rollout](archive/hosted-supabase-rollout.md) | archived | Hosted programme (4) |
| [planned-transactions-post-due](archive/planned-transactions-post-due.md) | archived | Planned transactions |
| [transactions-splits-integrity](archive/transactions-splits-integrity.md) | archived | Transactions |
| [transactions-payee-autocomplete](archive/transactions-payee-autocomplete.md) | archived | Transactions |
| [transactions-upcoming-planned](archive/transactions-upcoming-planned.md) | archived | Transactions |
| [ux-audit-feature-categorization](archive/ux-audit-feature-categorization.md) | archived | UX / IA |
| [ux-sidebar-workflow-and-settings](archive/ux-sidebar-workflow-and-settings.md) | archived | UX — sidebar nav (#42) + settings expansion (#60) |
| [setup-zero-config-bootstrap](archive/setup-zero-config-bootstrap.md) | archived | Setup |
| [net-worth-layout-refresh](archive/net-worth-layout-refresh.md) | archived | Net Worth |
| [observability-anonymous-events](archive/observability-anonymous-events.md) | archived | Q4 — error events (#62) |
| [transactions-reconcile](archive/transactions-reconcile.md) | archived | Transactions |
| [budgets-realization-view](archive/budgets-realization-view.md) | archived | Budgets |
| [import-multi-file-queue](archive/import-multi-file-queue.md) | archived | Import |
| [forecast-model-presets](archive/forecast-model-presets.md) | archived | Forecast |
| [reports-library](archive/reports-library.md) | archived | Reports |
| [reports-second-dimension-pivot](archive/reports-second-dimension-pivot.md) | archived | Reports — ad-hoc programme (1) |
| [reports-trend-columns](archive/reports-trend-columns.md) | archived | Reports — ad-hoc programme (2) |
| [settings-expansion](archive/settings-expansion.md) | archived | Settings |
| [dedupe-suggestions](archive/dedupe-suggestions.md) | archived | Cross-cutting |
| [wizard-safety-funds](archive/wizard-safety-funds.md) | archived | Wizard → Safety funds |
| [wizard-personal-loans](archive/wizard-personal-loans.md) | archived | Wizard → Personal loans |
| [subscriptions-category-driven](archive/subscriptions-category-driven.md) | archived | Wizard → Subscriptions |
| [payment-calendar-accuracy](archive/payment-calendar-accuracy.md) | archived | Payment Calendar — real charge days, planned auto-match, skip |
| [irregular-fund-panel](archive/irregular-fund-panel.md) | archived | Wizard → Irregular fund panel |

### Large

| Plan | Status | Roadmap ref |
|---|---|---|
| [category-templates](archive/category-templates.md) | archived | Setup — category templates per persona |
| [security-assessment](archive/security-assessment.md) | archived | Security — pre-launch assessment |
| [deploy-k3s](deploy-k3s.md) | draft | Deploy — self-hosted k3s (do last) |
| [accounts-ledger-balances](archive/accounts-ledger-balances.md) | archived | Accounts — balances follow the ledger (blocks funds-savings-goals, funds-irregular-items) |
| [budgets-plan-unification](archive/budgets-plan-unification.md) | archived | Budgets |
| [hosted-tenancy-foundation](archive/hosted-tenancy-foundation.md) | archived | Hosted programme (1) |
| [hosted-field-encryption](archive/hosted-field-encryption.md) | archived | Hosted programme (2) |
| [hosted-household-sharing](archive/hosted-household-sharing.md) | archived | Hosted programme (3) |
| [wizard-what-if-scenarios](archive/wizard-what-if-scenarios.md) | archived | Wizard / Forecast — dogfooding gap (Coming soon tile) |
| [wizard-reminders](archive/wizard-reminders.md) | archived | Wizard → notifications |
| [funds-reservoir-view](archive/funds-reservoir-view.md) | archived | Funds — reservoir view (after reports-money-flow) |
| [dashboard-command-center](archive/dashboard-command-center.md) | archived | Dashboard |
| [budgets-rename-and-payment-calendar](archive/budgets-rename-and-payment-calendar.md) | archived | Budgets + new Payment Calendar |
| [credit-first-class](archive/credit-first-class.md) | archived | Credit |
| [wizard-monthly-readiness](archive/wizard-monthly-readiness.md) | archived | Wizard → Monthly Readiness |
| [wizard-subscriptions](archive/wizard-subscriptions.md) | archived | Wizard → Subscriptions |
| [wizard-budget-builder](archive/wizard-budget-builder.md) | archived | Wizard → Budget Builder |
| [wizard-cross-panel-data](archive/wizard-cross-panel-data.md) | archived | Wizard → cross-panel data flow |
