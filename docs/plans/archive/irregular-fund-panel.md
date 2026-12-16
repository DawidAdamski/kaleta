---
plan_id: irregular-fund-panel
title: Irregular fund panel — grouped items and suggested items
area: wizard, funds, subscriptions, planned, radar
effort: medium
status: archived
archived_at: 2026-12-16
depends_on: irregular-fund-items-api (shipped in v0.11.0)
roadmap_ref: ../../roadmap.md#cross-cutting-principles
---

# Irregular fund panel — grouped items and suggested items

## Intent
The irregular fund page (`/wizard/safety-funds/{id}`) answers "what is my monthly transfer to
the irregular account made of?". With 20+ items, a flat list sorted by month stops answering
that question: insurance, yearly licences, savings contributions and gifts all sit in one
table. The user also retypes numbers Kaleta already holds, such as a yearly subscription's
price or a yearly planned payment.

Goal:
- Show the fund's items **grouped**, each with its yearly amount, monthly share and due
  month.
- **Propose** items from data Kaleta already has. Nothing is created without an explicit
  accept.

Example (made up): an "Insurance" group of 2 items, 2 400 zł/yr, 240 zł/mo, next due March.
Under the groups: "Suggested: Cloud backup, 300 zł/yr (yearly subscription), Accept /
Dismiss".

Terms:
- The **radar** is the unplanned-expenses radar (`/wizard/unplanned-radar`,
  `UnplannedRadarService`). It detects expenses that repeat every 2–15 months.
- A **derived line** is a read-only fund line whose amount another feature owns. Today the
  only one is the yearly gifts total.

## Current behaviour (code facts, v0.11.0)
- **Model.** `IrregularItem` (`models/irregular_item.py`) has `fund_id`, `name` (encrypted),
  `yearly_amount`, `due_month` (1–12 or `None`) and `category_id`. It has no group or source
  field. The tenant is the family database, and `user_id` (from `UserOwnedMixin`) is
  nullable.
- **Saving rule.** `core/irregular.py::monthly_contribution` returns yearly ÷ 10
  (`IRREGULAR_DIVISOR`).
- **Plan.** `IrregularItemService.plan(fund_id)` returns `IrregularFundPlan` with:
  - `items`, ordered by `items()` (due month, with `None` last, then name);
  - `derived_items`: today only `GIFTS_SOURCE = "gifts"`, attached to the oldest live
    irregular fund (`_primary_irregular_id`) and omitted when the total is ≤ 0;
  - `yearly_total`;
  - `monthly_total`, the sum of the per-row rounded contributions;
  - `balance`.

  `plan()` takes no date. It is served by `GET /reserve-funds/{id}/plan`, and item CRUD lives
  under `/reserve-funds/{id}/items`, all in `api/v1/reserve_funds.py`.
- **View.** In `views/irregular_fund.py`, class `_FundPage` has a refreshable `body()` that
  renders, in order:
  - the balance card;
  - `_items_card`: flat rows, then `_derived_row` per derived line, linked through
    `_DERIVED_SOURCES`;
  - the funding card;
  - the history card (only when `backing_account_id` is set).

  `_open(item)` and `_save()` drive the item dialog.
- **Subscriptions.** `Subscription` has `amount`, `cadence_days`, `category_id`, `payee_id`,
  `status` (active, muted or cancelled), `cancelled_at` and `next_expected_at`.
  - `category_id` is nullable but normally sits in the Subscriptions category tree (ADR 028:
    that tree is the source of truth for what counts as a subscription).
  - `services/subscription_service.py` treats cadence 350–380 as yearly
    (`YEARLY_CADENCE_RANGE`, `_to_monthly`).
  - `AnnualReviewService.commitments()` lists every active, not-cancelled subscription and
    every irregular item, using a different formula (`amount × 365 / cadence_days`).
- **Planned transactions.** `PlannedTransaction` has `frequency` (`RecurrenceFrequency`:
  ONCE … QUARTERLY, YEARLY), `interval`, `amount`, `type`, `is_active`, `end_date`,
  `payee_id` and `category_id`.
  - `_advance` steps QUARTERLY by 3 × `interval` months.
  - `PlannedTransactionService.next_occurrence(pt, after)` returns `None` once a plan has
    ended.
- **Radar.**
  - `UnplannedRadarService.detect(*, today, window_days)` returns `RadarCandidate`s with
    `yearly_estimate`, `payee_id`, `frequency`, `interval`, `next_expected_at` and
    `category_id`. Detection scans 3 years of expenses on every call.
  - `_tracked_sources()` drops payees and merchant keys already covered by a non-cancelled
    subscription or an active planned expense (matched by name). It never looks at
    irregular items, so a cost already saved for in the fund is still offered.
  - Its actions are "plan it" (`create_planned_from_candidate`) and dismiss
    (`DismissedCandidate`). A description-derived key is stored only as its blind index
    (`merchant_key_index`), never in clear text.
- **Categories** have `parent_id`. `CategoryService.build_option_labels` handles only two
  levels, so it cannot find the root of a deeper tree.

## Scope

### Stage 1 — grouped panel (no migration)
- `IrregularItemService.plan(fund_id, *, today=None)` adds
  `groups: list[IrregularFundGroup]`. Existing fields are unchanged.

  | Field | Meaning |
  |---|---|
  | `key` | `category:<root_id>`, `other` or `derived:<source>` |
  | `kind` | `category`, `other` or `derived` |
  | `category_id` | root category id, or `null` |
  | `label` | root category name for `category` groups; `null` otherwise, and the view uses `t()` |
  | `item_ids` | ids of the stored items in the group |
  | `derived_sources` | e.g. `["gifts"]` |
  | `yearly_total` | sum of the rows' yearly amounts |
  | `monthly_total` | sum of the rows' `monthly_contribution`, so the groups add up exactly to `plan.monthly_total` |
  | `next_due_month` | see below |

- **Root category**: walk `parent_id` to the top, keeping a visited set; a cycle or a missing
  parent stops the walk at the last valid node. An item with no category, or whose category
  was deleted (`SET NULL`), goes to `other`.
- **Order**: groups by `yearly_total` descending, ties by `text_key(label or key)`. Inside a
  group, keep the `items()` order.
- **Due dates**: `next_due_month` is the item month with the smallest
  `(due_month - today.month) mod 12`, where the current month counts as 0; it is `null` when
  no item has a month. A row is "due soon" when that distance is 0 or 1 (this month or
  next).
- **View**: `_items_card` renders one `ui.expansion` per group (the same pattern as
  `views/subscriptions/rows.py::render_category_group`). The header shows the label, count,
  yearly sum, monthly sum and next due month.
  - Rows show the month, or "anytime" when there is no month, plus a "due soon" badge.
  - Collapsed group keys persist in `app.storage.user["irregular_collapsed:{fund_id}"]`, as
    `views/accounts.py` does with `accounts_collapsed`.
  - Test ids: `irregular-group-category-<root_id>`, `irregular-group-other`,
    `irregular-group-derived-gifts`.
- **Radar (M8)**: `_tracked_sources()` also adds `merchant_key_from_description(item.name)`
  for every irregular item. This is the same coarse name match it already uses for planned
  transactions. It hides a radar candidate when the user named the fund item like the payee.

### Stage 2a — suggestions from subscriptions and planned transactions
**Semantics.** The source stays the payment schedule. The fund item only reserves money for
it. Accepting a suggestion changes no subscription, planned transaction, budget, Payment
Calendar entry or forecast. The Subscriptions page totals keep counting the subscription:
they describe subscriptions, not the fund. To avoid listing the same cost twice,
`AnnualReviewService.commitments()` skips an irregular item that is linked to a subscription
which is listed, and `adjust(SUBSCRIPTION, …)` also sets the linked item's `yearly_amount`.
That is an explicit user action, not a silent sync.

**Which fund.** Suggestions appear only on the primary irregular fund
(`_primary_irregular_id`, the same rule as gifts). A source linked to an item in any
irregular fund is never suggested.

**Migration** (`alembic/versions/<new>.py`, `down_revision = "e7a3c5b19d42"`):
- On `irregular_items`:
  - `source_subscription_id`: FK to `subscriptions.id`, `ON DELETE SET NULL`;
  - `source_planned_id`: FK to `planned_transactions.id`, `ON DELETE SET NULL`;
  - a partial unique index on each column `WHERE … IS NOT NULL`. The family database is
    the tenant, so no `user_id` goes in the index.
- New table `irregular_suggestion_dismissals`: `id`, `source_kind` (`subscription|planned`,
  non-native enum), `source_key` (`String(64)`: the source id as text), `created_at`, and
  `UNIQUE(source_kind, source_key)`.
- A dismissal suppresses by source only. There is no amount bucket, so a price rise does not
  bring the suggestion back. It applies to every fund.
- The downgrade drops the table, the indexes and the columns. The migration changes the
  schema only, so no data-migration test is needed.

**Sources** (`IrregularItemService.suggestions(fund_id, *, today=None)`):
1. **Subscriptions**: `status == ACTIVE`, `cancelled_at is None` and
   `cadence_days >= YEARLY_CADENCE_RANGE.start` (350). This is the same filter as
   `commitments()`, so muted subscriptions are excluded.
   - Yearly amount comes from a new helper, `yearly_amount(amount, cadence_days)`, in
     `subscription_service.py`: `amount` when the cadence is in `YEARLY_CADENCE_RANGE`,
     otherwise `amount × 365 / cadence_days`, rounded HALF_UP to 0.01 zł.
   - Due month: the month of `next_expected_at`, or `null` when there is none.
2. **Planned transactions**: `is_active`, `type == EXPENSE`, and a cadence of yearly or
   slower: YEARLY with any interval, MONTHLY with interval ≥ 12, or QUARTERLY with
   interval ≥ 4.
   - Yearly amount = `amount × 12 / months_between`, rounded HALF_UP to 0.01 zł, where
     `months_between` is 12 × interval for YEARLY, interval for MONTHLY and 3 × interval for
     QUARTERLY.
   - Due month: the month of `next_occurrence(pt, after=today)`. A plan for which this
     returns `None` (ended) is skipped.
   - Also skipped when an active subscription has the same non-null `payee_id`, so one cost
     entered both ways is suggested once.

A suggestion is hidden when its source is linked to any irregular item or has been dismissed.

**`IrregularSuggestion` fields**:
- `source_kind`, `source_id`;
- `name`, `yearly_amount`, `monthly_contribution`, `due_month`;
- `category_id`: the source's category, or `null` when it is in the Subscriptions tree
  (`CategoryService.subscription_category_ids`). A subscription-tree category would put
  every accepted item into one "Subscriptions" group, so the user picks a category instead.
- `evidence`: `{message_key, params}`, e.g. `irregular_fund.evidence_subscription` with the
  cadence and next date.

**API** (in `api/v1/reserve_funds.py`):

| Endpoint | Body | Result |
|---|---|---|
| `GET /reserve-funds/{id}/suggestions` | — | `list[IrregularSuggestion]`; empty for a non-primary fund |
| `POST /reserve-funds/{id}/suggestions/accept` | `IrregularSuggestionAccept{source_kind, source_id, overrides: {name?, yearly_amount?, due_month?, category_id?}}` | see below |
| `POST /reserve-funds/{id}/suggestions/dismiss` | `IrregularSuggestionDismiss{source_kind, source_id}` | 204, idempotent |

Accept behaviour:
- The server recomputes the suggestion from the live source and never trusts amounts from
  the client.
- It creates the item with the source FK set and returns 201 `IrregularItemResponse`.
- Errors:
  - the source is linked to another item: 409 `errors.irregular_item.source_already_linked`
    (the unique index is the backstop, and its IntegrityError maps to the same 409);
  - the source is not, or no longer, offered (dismissed, cancelled, wrong fund): 404
    `errors.irregular_item.suggestion_not_found`;
  - the fund is not irregular: 422 (existing check).
- A repeat accept of a source already linked in this fund returns that item with 200, which
  is safe against double clicks.

Item create, update and response gain `source_subscription_id` and `source_planned_id`.
Setting one through `PUT /items/{id}` is **Link to existing item**, and `null` unlinks. The
same 409 applies.

**View**: a "Suggested" card under the groups, grouped like Stage 1, with **Accept**, **Link
to existing item** and **Dismiss** on each row.
- Accept opens the existing item dialog pre-filled. `_FundPage._open` gains an optional
  `suggestion` argument, and `_save` calls accept instead of create when it is set.
- Link opens a select of this fund's unlinked items.
- Test ids: `irregular-suggestion-<kind>-<id>`, with buttons
  `irregular-suggestion-accept`, `-link` and `-dismiss`.

### Stage 2b — radar source (only after 2a proves useful)
- **Migration**: `irregular_items.source_payee_id` (FK to `payees.id`, `ON DELETE SET NULL`)
  and `source_merchant_bidx` (`String(64)`, the `merchant_key_index` value; the raw key is
  never stored), each with a partial unique index. Add `radar` to the dismissal
  `source_kind`; its `source_key` is `payee:<id>` or `mkey:<bidx>`.
- **Source**: any `detect(today=…)` candidate, including half-yearly ones. Yearly amount =
  `yearly_estimate`; due month from `next_expected_at`. `detect()` runs once per
  `suggestions()` call.
- **Radar exclusion**: `_tracked_sources()` adds `source_payee_id` to the tracked payees and
  returns a third set of `source_merchant_bidx` values. In `detect()`, the key branch also
  skips when `merchant_key_index(key)` is in that set.
- **Radar page** (`views/wizard_unplanned_radar.py`): a second row action, "Save for it in the
  irregular fund" (`radar-save-to-fund`), that calls the same accept endpoint for the primary
  irregular fund.
  - The dialog shows a fund select, defaulting to the primary fund, when there is more than
    one live irregular fund.
  - The action is hidden when there is none.
- **Staleness**: radar-linked items show "estimated from history". They get no staleness
  check, because once linked their source is excluded from `detect()` (see C1).

### Out of scope
- **Staleness flags for linked items** ("source now costs X", "source gone"). This is a
  follow-up plan once links are in use. It needs a separate `review()` call with batched
  source loads, never a lookup inside `plan()`. The `SET NULL` FKs already make "source
  gone" detectable.
- A group field separate from categories.
- Which irregular fund collects gifts and suggestions (still `_primary_irregular_id`).
- The ÷10 rule and per-item divisors.
- Auto-updating the funding transfer when the total changes.
- Savings targets (retirement-account contributions) from recurring transfers. The radar
  sees expenses only.
- Subscription date drift (separate plan: `payment-calendar-accuracy`).

## Files to change
**Stage 1**
- Modify:
  - `src/kaleta/schemas/irregular_item.py` (`IrregularFundGroup`, `IrregularFundPlan.groups`);
  - `src/kaleta/services/irregular_item_service.py` (`plan(today=)`, grouping);
  - `src/kaleta/views/irregular_fund.py` (`_items_card` groups);
  - `src/kaleta/services/unplanned_radar_service.py` (`_tracked_sources`);
  - `src/kaleta/i18n/locales/en.json`, `pl.json`;
  - tests (below).

**Stage 2a**
- Create:
  - `alembic/versions/<new>_irregular_item_sources.py`;
  - `src/kaleta/models/irregular_suggestion_dismissal.py`;
  - `tests/integration/test_irregular_suggestions.py`.
- Modify:
  - `src/kaleta/models/irregular_item.py`, `src/kaleta/models/__init__.py`;
  - `src/kaleta/schemas/irregular_item.py`;
  - `src/kaleta/services/irregular_item_service.py`;
  - `src/kaleta/services/subscription_service.py` (`yearly_amount` helper);
  - `src/kaleta/services/annual_review_service.py`;
  - `src/kaleta/api/v1/reserve_funds.py`;
  - `src/kaleta/views/irregular_fund.py`;
  - the i18n locale files (including the new `errors.irregular_item.*` keys).

**Stage 2b**
- Create: a new alembic revision.
- Modify:
  - `models/irregular_item.py`, `models/irregular_suggestion_dismissal.py`;
  - `services/irregular_item_service.py`, `services/unplanned_radar_service.py`;
  - `views/wizard_unplanned_radar.py`;
  - the locale files.

## Acceptance criteria

### Stage 1
- Integration (`tests/integration/test_irregular_fund.py`):
  - "Insurance → Car" and "Insurance → Home" items form one `category:<root>` group with
    summed totals.
  - An uncategorised item lands in `other`.
  - Gifts is `derived:gifts`.
  - With `today=2026-11-15`, items due in March and December give `next_due_month = 12`.
  - Group `monthly_total`s sum exactly to `plan.monthly_total`.
  - A category cycle does not hang.
- Integration (`tests/integration/test_api_irregular_items.py`): `GET /plan` includes
  `groups`, and existing fields are unchanged.
- Unit (`tests/unit/services/test_unplanned_radar_service.py`): an irregular item named like
  a payee hides that payee's candidate.
- E2E (`tests/e2e/test_irregular_fund.py`): two group headers render, and collapsing one
  hides its rows and survives a reload.
- `uv run pytest tests/integration/test_irregular_fund.py tests/integration/test_api_irregular_items.py tests/unit/services/test_unplanned_radar_service.py -q`
- `uv run pytest tests/e2e/test_irregular_fund.py -q`

### Stage 2a
- Integration (`tests/integration/test_irregular_suggestions.py`):

  **Subscriptions**
  - Cadence 365, 300 zł, next 2027-03-10: suggested at 300.00, due March.
  - Cadence 360: suggested at 300.00, not 304.17.
  - Cadence 730, 600 zł: suggested at 300.00.
  - Not suggested: monthly, cancelled, `cancelled_at` set, muted.
  - `next_expected_at=None`: `due_month` is `null`.
  - A subscription-tree category gives `category_id` `null`.

  **Planned transactions**
  - Yearly, 1 200: suggested at 1 200.
  - YEARLY with interval 2, 1 200: suggested at 600.
  - QUARTERLY with interval 4: suggested.
  - Not suggested: monthly with interval 1, ended, inactive, income.
  - A planned plan sharing `payee_id` with an active subscription is not suggested.

  **Accept and dismiss**
  - Accept creates a linked item, and the suggestion disappears in every fund.
  - A second accept in the same fund returns the same item (200).
  - Accept while the source is linked in another fund: 409.
  - Accept of a dismissed source: 404.
  - Dismiss is idempotent, and the suggestion stays hidden after a price change.
  - A non-primary fund gets an empty list.
  - Overrides (name, category, yearly amount) are stored. Without overrides, the item gets
    the server's computed values, and the body carries no amount of its own.
  - Deleting the source subscription sets the link to `NULL`, and the item stays.
- Integration (`tests/integration/test_api_irregular_items.py`):
  - the three endpoints' status codes;
  - `PUT` link/unlink;
  - 409 on linking a source already linked.
- Integration (`tests/integration/test_annual_review.py`):
  - an accepted subscription appears once in `commitments()`;
  - `adjust(SUBSCRIPTION)` updates the linked item's yearly amount.
- E2E (`tests/e2e/test_irregular_fund.py`): accept one suggestion; it appears in its group,
  and the monthly total rises by yearly ÷ 10.
- `uv run pytest tests/integration/test_irregular_suggestions.py tests/integration/test_api_irregular_items.py tests/integration/test_annual_review.py -q`

### Stage 2b
- Integration (`tests/integration/test_irregular_suggestions.py`):
  - a yearly and a half-yearly radar candidate are suggested;
  - after accept, `detect()` no longer returns either;
  - a key-sourced item stores only the blind index;
  - a radar-linked item shows "estimated from history".
- Unit (`tests/unit/services/test_unplanned_radar_service.py`): tracked
  `source_merchant_bidx` hides the key candidate.
- E2E (`tests/e2e/test_unplanned_radar.py`): "Save for it in the irregular fund" adds the
  item to the primary fund.
- Command: `uv run pytest tests/integration/test_irregular_suggestions.py tests/unit/services/test_unplanned_radar_service.py tests/e2e/test_unplanned_radar.py -q`

## Notes
- Stage 1 alone answers "what is the transfer made of?" without a migration. Ship it first.
- Grouping is only as good as the user's category tree. Someone who files insurance under
  "Car" gets a "Car" group, which is acceptable for a first step.
- All suggestions come from existing detectors and schedules; there is no new detection
  logic.
- `roadmap_ref` points to an existing anchor because the roadmap has no Wizard/Funds anchor.
  Adding one belongs in a roadmap chore, not this plan.

## Changes after EGM review
- **C1**: Stage 3 staleness moved to Out of scope. In 2b, radar items are explicitly excluded
  from staleness ("estimated from history").
- **C2**: radar links use the typed `source_payee_id` and `source_merchant_bidx` (blind index
  only). 2a uses integer FKs only.
- **M1**: new `irregular_suggestion_dismissals` table, keyed by source with no amount bucket.
  It applies across funds. `DismissedCandidate` is not reused.
- **M2**: planned yearly formula with `interval`, QUARTERLY ≥ 4, `is_active`, EXPENSE,
  `next_occurrence`, ended plans skipped; biennial test added.
- **M3**: one `yearly_amount` helper on `YEARLY_CADENCE_RANGE`, threshold 350, `cancelled_at`
  and muted excluded; 360- and 730-day tests added.
- **M4**: accept and dismiss schemas named; the server recomputes amounts; 404/409/200
  semantics; partial unique indexes with IntegrityError mapped to 409; link and unlink go
  through `PUT`; router named.
- **M5**: suggestions only on `_primary_irregular_id`. The radar action targets it, with a
  fund select when there are several funds and hidden when there are none.
- **M6**: the "looks like X, link?" heuristic is dropped in favour of an explicit link picker.
  A subscription-tree category is not copied, so the user picks one. The Intent example is
  aligned.
- **M7**: Semantics paragraph added; `commitments()` dedup and `adjust()` propagation, with a
  test; planned/subscription payee dedup.
- **M8**: irregular item names added to `_tracked_sources` in Stage 1.
- **M9**: `IrregularFundGroup` fields, keys, root walk with a visited set,
  `plan(today=)`, the next-due definition, the sum invariant and the tie-break all specified.
  `needs_review_count` is dropped because staleness is out of scope.
- **M10**: covered by deferring staleness. The future design note asks for `review()` with
  batched loads, never inside `plan()`.
- **M11**: a test file for every bullet and a command per stage.
- **M12**: Files to change section added.
- **M13**: the split adopted: Stage 1, Stage 2a, Stage 2b, staleness deferred.
- **m1**: `_FundPage` and the refreshable `body()` named; history card condition stated.
- **m2**: "normally" in the Subscriptions tree, ADR 028 summarised.
- **m3**: "Integration" labels.
- **m4**: `ui.expansion` plus `app.storage.user`, following `views/accounts.py`; test ids
  given.
- **m5**: 2b accepts half-yearly radar candidates.
- **m6**: `roadmap_ref` points to an existing anchor.
- **m7**: title matches the H1.
- **m8**: Acceptance criteria mirror the stage headings; Out of scope separated from the
  stages.
- **m9**: `_open(suggestion=…)` and `_save` routing.
- **m10**: the open questions are decided (savings out of scope; accept has no
  budget/schedule effect).
- **m11**: `evidence` is `{message_key, params}`.
- **m12**: superseded by M1 (new table, no enum change on `DismissedCandidate`).
- **m13**: `depends_on` added; routes and test file confirmed in v0.11.0.
- **m14**: Intent list shortened.
- **m15**: radar, derived line and 0.01 zł defined.
- **Rejected:**
  - M9's suggestion to reuse `CategoryService.build_option_labels` for the root walk: it only
    handles two levels.
  - M5's "link to fund creation when none": hiding the action is enough.

## Implementation notes
- **Stages taken.** Stage 1 and Stage 2a. Stage 2b is deferred: the plan gates
  it on 2a proving useful ("only after 2a proves useful"), which only use can
  show. Its criteria stay listed, without backticked command bullets, and
  need their own plan or a later pass.
- **Executable criteria.** The commands sat in nested bullets, which the
  gate's parser (`scripts/harness/planfile.py`, top-level `` - `cmd` ``) does
  not read, so the plan had no executable criteria. They are now top-level
  bullets. Stage 2a's e2e command was the same as Stage 1's, so it is listed
  once.
- **Groups (`KAL-IRR-007`).** `IrregularItemService.plan(fund_id, *, today=None)`
  adds `groups`; the existing fields are unchanged. The root walk loads every
  category's `(id, parent_id, name)` in one query and keeps a visited set: in
  a cycle, each category stops at the last one it reached before repeating,
  so two categories of one cycle can land in two groups. That is the plan's
  "stop at the last valid node", not a merge. A category id that is gone
  goes to `other`. The "due soon" rule (`months_until_due(...) <= 1`, this
  month or the next) and the distance live in `kaleta.core.irregular`, so the
  service and the view share them.
- **View.** One `ui.expansion` per group, label as title and the count, sums
  and next due month as caption; rows keep their `irregular-item-<id>` test
  ids, so the existing e2e tests still find them. The collapsed keys sit in
  `app.storage.user["irregular_collapsed:<fund_id>"]`, sorted.
- **Radar (`KAL-IRR-008`).** `_tracked_sources()` adds the merchant key of
  every irregular item's name, from every fund. The unit test the plan names
  is in `test_unplanned_radar_service.py`; `spec_coverage` reads only
  integration and e2e tests, so `test_irregular_fund.py` covers the scenario
  too.
- **Migration** `a7c2e9d41b38` revises `f4460c3f7461` (payment-calendar-accuracy
  had moved the head since the plan named `e7a3c5b19d42`). It adds the two
  `SET NULL` FKs with named constraints, the two partial unique indexes and
  `irregular_suggestion_dismissals` (`source_kind` non-native enum, stored as
  the member name like the other non-native enums, plus `source_key`). Checked
  on a scratch schema: no drift against the models for the irregular tables,
  and downgrade then upgrade again works. The backup round-trip seeds a
  dismissal and links its fund item to a planned transaction, because it
  requires a row in every table.
- **Suggestions (`KAL-IRR-009`, `-010`).** `IrregularItemService.suggestions`
  follows the plan's filters. `next_occurrence(pt, after=today)` is strictly
  after `today`, so a plan due today suggests next year's month. A
  subscription's name is cut to 100 characters, the item's limit. Each
  suggestion also carries `group_key` and `group_label`, the Stage 1 group it
  would join, so the "Suggested" card is grouped the same way. These two fields
  are not in the plan's field list.
- **Accept, link, dismiss (`KAL-IRR-011`).** `accept` returns `(item, created)`;
  the route answers 201 or, for a source already linked in this fund, 200.
  The overrides that count are those present in the body (`model_fields_set`),
  so an explicit `category_id: null` clears the category. The view sends only
  the fields the user changed. `create` and `update` check a source the same
  way (`_check_sources`): a source that does not exist is 404
  `errors.irregular_item.source_not_found` (a key the plan did not name), and
  one linked to another item is 409. An `IntegrityError` on commit maps to
  the same 409. A dismissal is idempotent and holds for every fund.
- **Annual review.** `commitments()` leaves out an item whose
  `source_subscription_id` is among the subscriptions it lists.
  `adjust(SUBSCRIPTION)` then sets the linked item's yearly amount
  through `IrregularItemService.sync_from_subscription`, using the same
  `yearly_amount` helper.
- **View.** "Link to existing item" offers only this fund's items without a
  source; when there is none it says so and disables Save.

## Implementation

Landed on 2026-12-16 (PR #534).

| SHA | Author | Date | Message |
|---|---|---|---|
| `b4fb81c9` | Dawid Adamski | 2026-12-16 | Merge pull request #534 from DawidAdamski/plan/irregular-fund-panel |

**Files changed:**
- alembic/versions/a7c2e9d41b38_irregular_item_sources.py
- docs/bdd.md
- docs/harness/runs/irregular-fund-panel.jsonl
- docs/plans/irregular-fund-panel.md
- src/kaleta/api/v1/reserve_funds.py
- src/kaleta/core/irregular.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/models/__init__.py
- src/kaleta/models/irregular_item.py
- src/kaleta/models/irregular_suggestion_dismissal.py
- src/kaleta/schemas/irregular_item.py
- src/kaleta/services/annual_review_service.py
- src/kaleta/services/irregular_item_service.py
- src/kaleta/services/subscription_service.py
- src/kaleta/services/unplanned_radar_service.py
- src/kaleta/views/irregular_fund.py
- tests/backup_helpers.py
- tests/e2e/seed_helpers.py
- tests/e2e/test_irregular_fund.py
- tests/integration/test_annual_review.py
- tests/integration/test_api_irregular_items.py
- tests/integration/test_api_reserve_funds.py
- tests/integration/test_irregular_fund.py
- tests/integration/test_irregular_suggestions.py
- tests/unit/services/test_unplanned_radar_service.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
