---
plan_id: payment-calendar-accuracy
title: Payment Calendar shows subscription charges and planned items on the real days
area: payment-calendar, subscriptions, planned, import
effort: medium
status: in-progress
roadmap_ref: ../roadmap.md#payment-calendar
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
