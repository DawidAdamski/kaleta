---
plan_id: subscription-charge-matching
title: Imported charges settle subscriptions whose name differs from the bank description
area: subscriptions
effort: medium
status: draft
roadmap_ref: ../roadmap.md
---

# Imported charges settle subscriptions whose name differs from the bank description

## Intent

"X renewal is due" shows up in Needs attention on every login and never goes
away. The item is raised for every ACTIVE subscription whose
`next_expected_at` has passed (`WizardActionService._subscriptions`).
`next_expected_at` moves only when an import matches a charge
(`ImportPipeline` → `SubscriptionService.advance_on_charges` →
`_charge_matches`). For a subscription without a payee, the match needs
`merchant_key_from_description(sub.name) == merchant_key_from_description(tx.description)`,
an exact equality of the uppercased first `/`-segment.

Seen on a self-hosted 0.12.0 instance (2026-12-17, read-only queries):
about a dozen ACTIVE subscriptions overdue, all with `payee_id` NULL and `last_seen_at`
NULL, so none has ever been settled. For almost all of them, the 2026-12-15 import
holds an expense that passes the amount (±10 %) and date (±5 days) tests,
often exactly (19.99 on the expected day, 12.30 on the expected day). The
name test is what fails: names such as "Biuro Alfa" or "Serwer Plus"
are not the bank's description key. (Names and descriptions are encrypted;
the last step was inferred from the plaintext columns, confirm it with a
unit test built from made-up data of the same shape.)

## Scope

- Make the name test tolerant: a charge matches when the subscription's
  merchant key is a prefix of, or contained in, the transaction's merchant
  key (both normalised), or vice versa. Keep the amount and date tests as
  they are. Pick the rule with a unit table of made-up pairs (card
  descriptions with city or reference suffixes, `PAYPAL *X`, `GOOGLE *X`).
- When a match settles a subscription that has no payee and the
  transaction has one, set the subscription's `payee_id` from it, so the
  next match uses the payee path.
- A one-off backfill for existing data: a "Check past charges" action on
  the subscriptions page that runs `match_existing` for every ACTIVE
  overdue subscription (the method exists; today it runs one id via the
  API). No migration.
- If, after a match attempt, the charge is still missing, the Needs
  attention text should say so ("no charge found since <date>") rather than
  "renewal is due" — the body key exists; only the wording changes.
- Not in scope: fuzzy matching on amount; a UI to link a charge by hand
  (separate plan if wanted); the wizard page showing the items (plan
  `wizard-action-items-explained`).

## Acceptance criteria

- `uv run pytest tests/unit -q -k "charge_matches"`
- `uv run pytest tests/integration -q -k "subscription and settle"`
- `grep -q "KAL-SUB-012" docs/bdd.md`
- `grep -q "KAL-SUB-013" docs/bdd.md`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`

## BDD (reserved ids)

- KAL-SUB-012: Given an ACTIVE subscription named "Serwer Plus" without a
  payee, expected on 2026-12-07 at 19.99, when a statement is imported with
  an expense "SERWER PLUS HOSTING/POZNAN" of 19.99 on 2026-12-07, then its
  next expected date moves to 2027-01-07 and no "renewal is due" item shows.
- KAL-SUB-013: Given overdue subscriptions whose charges are already in the
  ledger, when I run "Check past charges", then each one with a matching
  charge moves past it.

## Touchpoints

- `src/kaleta/services/subscription_service.py` (`_charge_matches`,
  `_settle_charge`, a `match_all_overdue` wrapper)
- `src/kaleta/services/merchant_key.py`
- `src/kaleta/views/subscriptions/` (backfill action)
- `src/kaleta/i18n/en.json`, `pl.json`
- `docs/bdd.md`

## Open questions

- Is containment too loose for very short keys (e.g. "PL")? Proposed: a
  minimum key length of 4 for the containment rule.

## Implementation notes

## Implementation (filled by plan-archiver)
