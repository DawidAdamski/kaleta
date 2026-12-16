---
plan_id: payment-calendar-accuracy
title: Payment Calendar shows subscription charges and planned items on the real days
area: payment-calendar, subscriptions, planned, import
effort: medium
status: archived
archived_at: 2026-12-16
roadmap_ref: ../../roadmap.md#payment-calendar
---

# Payment Calendar shows subscription charges and planned items on the real days

## Intent
Checked 16.11.2026 on a real ledger (December 2026 view). Two problems make the calendar
unreliable:

1. **Subscription charges drift.** `WizardProjectionService.get_payment_calendar_sources`
   walks from `first_seen_at` (else `next_expected_at`) in fixed `cadence_days` steps.
   Monthly charges happen on the same day of the month, so 30-day steps drift ~5 days a
   year: a charge that always lands on the 8th is shown on 5.12, one on the 7th on 30.12,
   and one on the 1st appears twice, on 1.12 and 31.12. Updating
   `next_expected_at` through the API changes nothing, because `first_seen_at` wins.
   `next_expected_at` is also never advanced when a charge is imported (`last_seen_at` is
   `None` on every subscription), so the Subscriptions page shows past dates (e.g.
   "next 07.11" on 16.11).
2. **Imported transactions never satisfy a planned occurrence.** An occurrence counts as
   posted only if a transaction has `planned_transaction_id = plan.id` **and the exact
   occurrence date** (`_posted_keys`). Imports never set `planned_transaction_id`, so the
   real monthly salary imported from the bank statement left the planned salary overdue,
   and the offered fix, "Post", would create a duplicate income. A transfer arriving a
   day early (9.10 instead of 10.10) can never match, even when linked by hand.

## Scope
- **Projection anchor:** project from `next_expected_at` going forward, and from the last
  matched charge going back, instead of from `first_seen_at`. `first_seen_at` stays as
  history only.
- **Calendar cadence:** a cadence of 28–31 days means "monthly on day D" (D = day of
  `next_expected_at`, clamped to month end); 365/366 means "yearly on the same date";
  7/14 stay as day steps. Store it as `cadence_unit` (`day|month|year`) + `cadence_count`,
  with a migration from `cadence_days`, or derive it at projection time (decide in the PR,
  derivation is enough for the first step).
- **Advance on charge:** when an imported or manual expense matches an active subscription
  (same payee/description rule the detector already uses, amount within ±10%, date within
  ±5 days of `next_expected_at`), set `last_seen_at` = that date and `next_expected_at` =
  the next one. Run it inside `ImportPipeline` after categorisation, and expose
  `POST /subscriptions/{id}/match` to backfill.
- **Planned auto-match on import:** for each imported row, look for an unposted planned
  occurrence on the same account and type, with the same amount (exact for transfers and
  standing orders; ±10% for income/expense), dated within ±3 days. Set
  `planned_transaction_id` and store the **occurrence date** it satisfies, so a payment a
  day early or late still counts. Change `_posted_keys` to use that stored date
  (`planned_occurrence_date`, new nullable column) when present, else the transaction date.
- **"Post" guard:** the overdue strip offers "Link to existing…" (a list of candidate
  transactions from the window above) next to "Post", so a real payment is never
  duplicated.
- **Skip / dismiss an occurrence:** a third action, "Skip", for an occurrence that will not
  happen or was paid outside the tracked accounts (cash, a one-off change of a standing order).
  Store it in a new `planned_occurrence_skip` table (`planned_transaction_id`,
  `occurrence_date`, `created_at`, unique pair); `_posted_keys` treats a skipped occurrence as
  settled, so it leaves the overdue strip and the calendar. "Undo skip" in the occurrence menu
  deletes the row. API: `POST/DELETE /planned-transactions/{id}/occurrences/{date}/skip`.
  Skipping never creates a transaction.
- Out of scope: two-legged own transfers on import, and multi-currency.

## Acceptance criteria
- Unit: a monthly subscription anchored 2023-01-08 (`cadence_days=30`) projects onto
  2026-12-08, not 2026-12-05; one anchored on the 31st projects on 30.11 and 31.12.
- Unit: a subscription with `next_expected_at` 2026-12-01, cadence 30 has exactly one charge in
  December 2026.
- Unit: importing a matching row on 2026-12-08 sets `last_seen_at=2026-12-08`,
  `next_expected_at=2027-01-08`.
- Unit: importing a 1 080,00 income on day 10 links it to a planned income of 1 000,00
  (+8%, within ±10%) on the same account and the month grid has no overdue items;
  a row dated one day before the occurrence satisfies it.
- Unit: a transfer that differs in amount does not match.
- Unit: skipping an overdue occurrence removes it from the overdue list and the calendar,
  creates no transaction; undo brings it back; skipping twice → 409 or idempotent 200.
- `uv run pytest tests/unit/services/test_wizard_projection_service.py tests/unit/services/test_planned_transaction_service.py tests/unit/services/test_import_pipeline.py -q`
- E2E: Payment Calendar for a seeded user shows a monthly charge on its real day and no overdue salary
  after importing the statement.

## Notes
- Data workaround used 16.11.2026: `next_expected_at` set to the real December dates for
  a few monthly subscriptions (helps the Subscriptions page, not the calendar), and one
  imported salary linked by hand to its planned transaction.
- Monthly totals in the calendar are already roughly right; this is about the days.

## Implementation notes
- **Cadence is derived, not stored** (the plan's own choice for a first
  step). `kaleta/core/cadence.py`'s `CalendarCadence.from_days` reads 27–33
  days as monthly on the anchor's day (clamped to the month's end), 350–380
  as yearly on its date (29 February is the 28th in other years), anything
  else as day steps. The two ranges moved there from `subscription_service`,
  which re-uses them.
- **Projection anchor.** In the Payment Calendar
  (`get_payment_calendar_sources`): `next_expected_at`, else the new
  `last_seen_at`, else `first_seen_at`; the series runs both ways from it,
  and nothing is projected before `first_seen_at`. Setting a date has its
  own anchors, on the same calendar rule (`CalendarCadence.after`), so a new
  subscription does not start drifted: `_project_next_expected` (create and
  reactivate) walks from `first_seen_at`; `_next_expected_after` (the
  detector's Track and Plan) keeps the candidate's `next_expected_at` when
  it is after today, else walks from it; `_settle_charge` (a matched charge)
  walks from the `next_expected_at` the charge settled.
  `test_monthly_subscription_occurs_within_window` keeps its expected date
  (2026-04-05); only its comment, which described 30-day steps, changed.
- **Advance on charge.** `SubscriptionService.advance_on_charges` runs inside
  `ImportPipeline.apply`, after categorisation and before its one commit.
  The match is the detector's identity rule (the subscription's payee, or for
  one without a payee the merchant key of its name against the row's
  description), amount within ±10 %, date within ±5 days of
  `next_expected_at`. `next_expected_at` moves to the date after the one the
  charge settled, so a charge two days early keeps the series on its day.
  Charges are taken in date order, so one statement can move it several
  months. `POST /subscriptions/{id}/match` (`match_existing`) applies the
  same rule to the ledger from five days before `next_expected_at` to today.
  A charge entered by hand is not matched on save: the scope names the
  import and the backfill endpoint, and that endpoint covers manual rows.
- **Planned auto-match.** `PlannedTransactionService.match_imported`, in the
  same place: an unsettled occurrence on the same account and type within
  ±3 days; amount exact for a transfer (a standing order between accounts),
  ±10 % for income and expense. The closest date wins, then the closest
  amount. `transactions.planned_occurrence_date` is stored only when it is
  not the row's own date; `_posted_keys` and `_find_posted` read
  `coalesce(planned_occurrence_date, date)`, so "Post" on an occurrence a
  row already settles returns that row instead of writing a second one. A
  plan keeps at most one row per date (`uq_transactions_planned_occurrence`),
  so a second row on a date the plan already has is left unlinked.
  `ImportOutcome` gains `planned_matched_count` and
  `subscription_charge_count`; the API response is unchanged.
- **Two guards on matching and linking** (from the critic's review). A
  planned transfer leaves its account, so only an outgoing leg
  (`transfer_direction = OUT`) can pay it; an incoming leg of the same
  amount is never matched or offered. And a row dated on another occurrence
  of the same plan pays only that occurrence: linked elsewhere it would hold
  the plan's (plan, date) key for a day that is still due, and posting that
  day would then trip `uq_transactions_planned_occurrence`. Auto-match skips
  such a pair; "Link to existing…" does not list it, and
  `PlannedTransactionService.link_occurrence` refuses it with a
  `ConflictError` (`errors.planned_transaction.other_occurrence_date`).
  Linking has no REST endpoint; the view calls the service.
- **Dedupe keeps the settled occurrence.** Merging duplicates carries a
  duplicate's plan link to the keeper (KAL-DUP-001); it now carries the
  occurrence that duplicate settled too (`planned_occurrence_date`, or its own
  date), stored on the keeper only when it differs from the keeper's date.
  Without it, a payment a day late that was merged away reopened its
  occurrence as overdue.
- **"Link to existing…"** sits in a menu next to "Post" on each due item of
  the overdue strip and the day sheet. `link_candidates` lists unlinked rows
  on the plan's account and type within ±3 days; the amount does not filter
  (a person linking by hand knows better), it orders, closest first.
- **Skip.** `planned_occurrence_skips`, unique per (plan, date), cascades with
  the plan. `_posted_keys` counts a skip as settled, so the occurrence leaves
  the overdue strip, the calendar, the ledger's upcoming rows and `post_due`.
  Skipping twice returns the same skip (200); `DELETE` on an occurrence that
  is not skipped is 404; a date that is not one of the plan's occurrences is
  422. A skipped occurrence is gone from the grid, so "Undo skip" lives in
  the day sheet, under "Skipped", on the day it was skipped.
- **Migration** `f4460c3f7461` adds the two columns and the table; the backup
  round-trip fixture (`tests/backup_helpers.py`) seeds one skip, as that test
  needs a row in every table. `test_every_operation_has_a_summary` counts the
  planned-transaction operations: 7 became 9 (skip and unskip).
- **Tests.** The plan's unit criteria are in the three named files; the
  REST paths in `tests/integration/test_payment_calendar_accuracy.py`
  (KAL-PLN-032 to 035); the browser in
  `tests/e2e/test_payment_calendar_accuracy.py` (KAL-PLN-031, 032, 034, 036).
  With `main`'s `src/`, the e2e tests for the charge's day and the imported
  salary both fail.
- **KAL-PLN-020's test** found "the" button of the overdue strip by role
  alone; each item now carries its own "More actions" button too, so it
  failed on a strict-mode violation. It now finds the button named
  "Post N" and asserts there is exactly one; every other assertion stands.
- Out of scope, as the plan says: two-legged own transfers on import, and
  multi-currency.


## Implementation

Landed on 2026-12-16 (PR #532).

| SHA | Author | Date | Message |
|---|---|---|---|
| `4646058e` | Dawid Adamski | 2026-12-16 | Merge pull request #532 from DawidAdamski/plan/payment-calendar-accuracy |

**Files changed:**
- alembic/versions/f4460c3f7461_payment_calendar_accuracy.py
- docs/bdd.md
- docs/harness/runs/payment-calendar-accuracy.jsonl
- docs/plans/payment-calendar-accuracy.md
- src/kaleta/api/v1/planned.py
- src/kaleta/api/v1/subscriptions.py
- src/kaleta/core/cadence.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/models/__init__.py
- src/kaleta/models/planned_occurrence_skip.py
- src/kaleta/models/subscription.py
- src/kaleta/models/transaction.py
- src/kaleta/schemas/planned_transaction.py
- src/kaleta/schemas/subscription.py
- src/kaleta/services/dedupe_service.py
- src/kaleta/services/import_pipeline.py
- src/kaleta/services/planned_transaction_service.py
- src/kaleta/services/subscription_service.py
- src/kaleta/services/transaction_service.py
- src/kaleta/services/wizard_projection_service.py
- src/kaleta/views/payment_calendar.py
- src/kaleta/views/subscriptions/helpers.py
- tests/backup_helpers.py
- tests/e2e/seed_helpers.py
- tests/e2e/test_payment_calendar_accuracy.py
- tests/e2e/test_planned_transactions.py
- tests/integration/test_api_planned.py
- tests/integration/test_dedupe_merge_links.py
- tests/integration/test_payment_calendar_accuracy.py
- tests/unit/services/test_import_pipeline.py
- tests/unit/services/test_planned_transaction_service.py
- tests/unit/services/test_subscription_service.py
- tests/unit/services/test_wizard_projection_service.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
