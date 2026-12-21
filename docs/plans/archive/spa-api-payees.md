---
plan_id: spa-api-payees
title: The API covers the payees screen
area: api
effort: medium
status: archived
archived_at: 2026-12-21
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# The API covers the payees screen

Parent: [spa-api-gaps](../spa-api-gaps.md). Followed by
[spa-screen-payees](../spa-screen-payees.md). Decision:
[ADR-42](../../adr/042-vue-spa-replaces-nicegui.md).

## Intent

`/payees` is the first screen with a table to leave NiceGUI. Its page calls services
the API does not offer, and holds rules an API client gets around. Close both gaps
first, while the NiceGUI page keeps working.

## Scope

- `GET /api/v1/payees/` also returns each payee's `transaction_count` and `identities`,
  in a fixed number of queries. The other routes that return a payee stay as they are.
- `GET /api/v1/payees/look-alikes?max_distance=` returns the groups of
  `DedupeService.similar_payees`, each with its suggested `keeper_id`: the payee with
  the most transactions, the lowest id on a tie. `max_distance` is 1 to 5, default 2.
  The NiceGUI component uses the same suggestion instead of working it out itself.
- `GET /api/v1/session` also returns `payee_dedupe_max_distance`, cleaned up as
  `views/settings/user_prefs.py` does. One function holds that rule.
- A name that is taken: 409 with `field: "name"` and a translation, from `PayeeService`,
  on create and update. Today it is a 500.
- `PayeeCreate` and `PayeeUpdate` strip text; blank optional text becomes null; a blank
  name is refused at its field. `PayeeResponse` gets no new rule, so old rows stay
  readable: it no longer inherits from the request schema.
- An identity's pattern has its inner whitespace collapsed by the schema.
- Refusals of the payee routes carry `message_key`, and `field` where one input is to
  blame. `last_identity` keeps its code.
- `POST /api/v1/payees/merge` is the one merge for the page. Make sure it and
  `DedupeService.merge_payees` move the same references, and that a keeper that does
  not exist is a 404 which changes nothing.

Not in scope: any page; paging or search on the server (names are encrypted, so the
server reads all of them either way); undo for a manual merge; hiding look-alikes that
were dismissed in Housekeeping (goes to `chores.md`).

## Acceptance criteria

- `uv run pytest tests/integration tests/unit -q -k "payee"`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`

## BDD

- KAL-PAY-011: an API client reads the payees with their counts and identities.
- KAL-PAY-012: an API client reads the look-alike payees and the suggested keeper.
- KAL-PAY-013: payees marked as different are not suggested again.

## Touchpoints

- `src/kaleta/api/v1/payees.py`, `src/kaleta/api/v1/session.py`,
  `src/kaleta/schemas/payee.py`, `src/kaleta/schemas/payee_identity.py`,
  `src/kaleta/services/payee_service.py`, `src/kaleta/services/dedupe_service.py`,
  `src/kaleta/views/components/payee_merge.py`,
  `src/kaleta/views/settings/user_prefs.py`, `src/kaleta/i18n/locales/`,
  `web/src/generated/`, `docs/bdd.md`, `src/kaleta/auth/session.py`,
  `src/kaleta/schemas/auth.py`, `src/kaleta/schemas/fields.py`,
  `src/kaleta/services/payee_merge_service.py`, `src/kaleta/views/settings/constants.py`

## Open questions

- Can a taken name be refused in a race? Default: the check in the service is enough;
  the unique index still protects the data.

## Implementation notes

### Decisions

- **One merge.** `DedupeService.merge_payees` now calls `PayeeService.merge`. Both moved
  the same three references and the identities, but only by coincidence. A keeper that
  does not exist was a foreign-key error (500) without a new name; now it is a 404
  from the service before anything is written. The count is of payees that were really
  deleted; before, `DedupeService` counted the ids it was given.
- **`keep_id` among `merge_ids` is now 422, not 400.** The rule moved from the route to the
  service, and `ValidationError` is a 422 everywhere. Code `validation_error`, field
  `merge_ids`. The message is unchanged.
- **A name in `PayeeUpdate` that is `null` is refused** like a blank one. It was a 500.
- **The blank-name rule is in the schema**, unlike the one for tags, which is in its
  service: `PayeeCreate` had `min_length=1` with unit tests, and the pydantic error type
  (`string_too_short`) stays the same. The uniqueness check is in the service.
- **`payee_max_distance` in `dedupe_service.py`** is the one rule for the stored distance.
  `user_prefs.py`, the settings default and `GET /session` use it. A cleared field is
  stored as 0 by Settings and reads as 1, as before.
- **`CollapsedText`** in `schemas/fields.py` collapses before the length is checked, so
  padding from a bank line does not make a spelling too long.
- **A taken name can still be refused in a race** by the index alone, as a 500. That is the
  default of the open question.
- **Looking for look-alikes is about ten times faster with many payees.** With 1,000 of
  them it held the server, which has one event loop, for 3 seconds, on every visit of the
  old page. The SPA would do that after every save. Pairs with too many different letters
  are now skipped before their distance is worked out; the groups are the same.
- The two routes of merge proposals got their `message_key` too; `last-used` as well.

### For whoever merges by API

A merge deletes the merged payees with their contact details and notes. They are not
copied to the kept one, on this page and in the API alike. That is how it was.

### After the security audit

- **The look-alike search has a bound.** Names of 200 characters with the same letters
  got past the quick check, and each pair cost the full table: 2.1 ms, or minutes for a
  few hundred payees. A comparison now stops once the limit is passed: 300 such names take
  0.7 s. It runs in a thread, so the server answers others meanwhile. The groups are the
  same as before.
- **A merge takes at most 1,000 ids**, each one the database can hold.
- A test makes a merge fail at its last step and finds everything unchanged.
- Not changed: merging a payee that was the keeper of an earlier automatic merge removes
  the record that could undo that one. It did before; noted in `chores.md`.

### Asked for by the owner after trying the page

These go beyond the scope above:

- **Names follow the Polish alphabet**, in every list the services sort by name: Ćwiartka
  after Cukiernia, Żabka after Zoo. Python has no such order without a library, so
  `text_key` spells out the nine letters. The database cannot do it; names are encrypted.
- **Payees marked as not the same are not suggested again**, on either page.
- **A merge says that contact details and notes are lost**, on `/housekeeping` too.
- **In the dark theme a placeholder no longer lies over its label.**

## Implementation

Landed on 2026-12-21 (PR #561).

| SHA | Author | Date | Message |
|---|---|---|---|
| `d450e2fc` | Dawid Adamski | 2026-12-21 | Merge pull request #561 from DawidAdamski/plan/spa-api-payees |

**Files changed:**
- docs/bdd.md
- docs/plans/README.md
- docs/plans/chores.md
- docs/plans/spa-api-payees.md
- docs/plans/spa-screen-payees.md
- src/kaleta/api/v1/payees.py
- src/kaleta/auth/session.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/schemas/auth.py
- src/kaleta/schemas/fields.py
- src/kaleta/schemas/payee.py
- src/kaleta/schemas/payee_identity.py
- src/kaleta/services/dedupe_service.py
- src/kaleta/services/payee_merge_service.py
- src/kaleta/services/payee_service.py
- src/kaleta/services/text_order.py
- src/kaleta/views/components/payee_merge.py
- src/kaleta/views/housekeeping.py
- src/kaleta/views/settings/constants.py
- src/kaleta/views/settings/user_prefs.py
- src/kaleta/views/theme.py
- tests/integration/test_payees_screen_api.py
- tests/integration/test_session_writes.py
- tests/unit/services/test_dedupe_service.py
- tests/unit/services/test_text_order.py
- web/src/generated/api.d.ts
- web/src/generated/theme.css
- web/tests/support.ts

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
