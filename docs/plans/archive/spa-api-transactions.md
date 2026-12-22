---
plan_id: spa-api-transactions
title: The API the transactions screen needs
area: api
effort: large
status: archived
archived_at: 2026-12-22
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# The API the transactions screen needs

Parent: [spa-screens-ledger](../spa-screens-ledger.md), wave of
[spa-api-gaps](../spa-api-gaps.md). Decision: [ADR-42](../../adr/042-vue-spa-replaces-nicegui.md).
What the page does: [screens/ledger](../../architecture/screens/ledger.md#page-transactions).

## Intent

`/transactions` is the largest page, and the ledger grows to tens of thousands of rows.
The screen is ported in a second plan. This one gives it an API that serves one page of
the ledger at a time, already filtered, sorted and grouped by the server, and moves the
rules the dialogs hold into the services. The NiceGUI page keeps working on the same
services in between.

## Scope

### The ledger page (read)

- One route answers one page of the ledger: the rows with signed amounts, account,
  category, payee, tags and who added them, the group bands (none, week, month) with
  their nets, the total and the page that was served (clamped to the last one), and on
  the first page the upcoming planned rows, as the NiceGUI page shows them.
- Every filter of the page: dates, accounts, categories, types, tags, "added by", search.
  Search keeps its scan limit and says when it hit it.
- Page sizes 25 to 500, as the page offers. `GET /transactions/` keeps its shape and its
  limit for other clients.
- `TransactionResponse` gains tags and `user_id`, additive.
- Member names for "Added by", and whether the family has more than one member.
- The selection total: rows say whether they count in the net, so the page only adds up
  what the server marks, or the server answers the total of a selection.
- Fast with 50,000 transactions: one page in at most a few queries, measured.

### Writes and their rules

- An amount is greater than zero (decide about stored 0.00 rows, KAL-TXN-017).
- Income and expense rows, and split lines, take a category of their own type; a plain
  income or expense keeps a category on an edit.
- A transfer's edit keeps its payee.
- Deleting a selection is one request, all or none, bounded.
- Deleting one side of a linked transfer: test it first, then decide whether both go.
- A stale write (409) carries `message_key`, `params` and who changed the row.
- The rate and the destination amount of a transfer between currencies are rounded by
  the service, in `Decimal`.
- A payee's last booking takes the type, so that autofill offers a fitting category.
- A rule suggestion comes back with an update that changed the category.

### Preferences of the page

- Page size, grouping, upcoming days, week start, default account and the remembered
  account and date of the last save, through the session or the user preferences, as
  `porting-a-screen.md` says. Settings keeps writing them.

Not in scope: the screen itself, the NiceGUI page's look, CSV export, import, planned
payments' own pages.

## Acceptance criteria

- `uv run pytest tests/integration -q -k "transaction or ledger"`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- `[manual]` A page of 50 out of 50,000 transactions answers in under 200 ms on the
  owner's machine, recorded in the notes.

## BDD

- New scenarios from KAL-TXN-024 and KAL-PAG-006, for what an API client sees.

## Touchpoints

- `src/kaleta/api/v1/`, `src/kaleta/schemas/`, `src/kaleta/services/`,
  `src/kaleta/auth/session.py`, `tests/integration/`, `tests/unit/`, `docs/bdd.md`

## Open questions

- Stored 0.00 amounts. Default: they stay readable and editable in their other fields;
  a new or changed amount must be above zero.
- One side of a transfer deleted. Default: both sides go, and the question says so;
  decided after a test shows what happens today.
- Upcoming rows on a page with tag or "added by" filters. Default: not shown, as today.

## Implementation notes

### Ledger page notes

- Route: `GET /api/v1/ledger`, a router of its own (`api/v1/ledger.py`), not
  `/transactions/page`: a fixed path beside `/transactions/{transaction_id}` would depend on
  route order, and a new file keeps this lane's diff apart from the writes lane's.
  `POST /api/v1/ledger/net` and `GET /api/v1/ledger/members` sit beside it.
- One definition: `LedgerService.page` (`services/ledger_service.py`) counts, clamps the page,
  lists, adds the upcoming planned rows (first page, no tag or "added by" filter, window from
  `upcoming_window`), merges them and cuts the bands with the existing static helpers
  (`build_table_rows`, `merge_upcoming_rows`, `net_of_rows`). It returns the API answer and the
  NiceGUI table rows from the same pass; `views/transactions/page.py` now calls it (the allowed
  view change) and only translates. The old helpers stay: the NiceGUI table draws their dict
  rows, and harness critic cases patch them.
- Page numbers are 1-based in the API; a page past the end serves the last and says so.
  Page size 25 to 500 (the page offers 50 to 500). `week_start` and `upcoming_days` are query
  parameters until the preferences lane persists them; `upcoming_days` takes 0 to 366.
- Bands: `key` is `YYYY-MM` for a month and the week's first day for a week (a week number
  repeats under `month_day_1`); `start`, `end`, `index` (ISO week, or week of the month),
  `first_row`, `row_count`, `net`. `net` is `null` on a band of planned rows only, as the
  separator shows nothing there. Nets stay page-scoped and add currencies together, as today.
- Rows: signed `amount` (Decimal as a string), `currency`, `category` with `label`
  `Parent → Child` (or `null` on a split row, whose `splits` carry theirs), payee, full
  `description` (the page cuts it at 55 characters), `notes` and `has_notes`, tags by name
  (`by_name`), `user_id`, transfer link, `planned_transaction_id`, `investment_contribution`,
  `counts_in_net`, and `planned` (`key` as `planned:<id>:<date>`, plan id and name,
  `days_ahead`) on an upcoming row, whose `id` is `null`.
- Selection total: the server answers it (`POST /ledger/net`, 1 to 1,000 ids in int32 range).
  An id that is not a transaction of the family refuses the whole sum with 404
  `errors.transaction.not_found_id`. `counts_in_net` is on the rows for display only.
- Members: `{members: [{id, name}], is_household}` from `MemberNameService`; the name is the
  display name or the part of the e-mail before `@`, as the page shows it. No addresses.
- Search: `TransactionService` reads one row past `SEARCH_SCAN_LIMIT` and remembers whether
  there was one; `search_truncated` says so. Searches cost no extra query after the count.
- Sorting: newest first (date, then id), as the page. The page's column sort (date, amount)
  orders only the rows on screen; the SPA may reorder the served rows by those fields.
- `TransactionResponse` gains `tags` (id, name, colour, icon; by id) and `user_id`.
  `GET /transactions/` gains `tag_ids` and `user_ids` (and its count); `page_size` stays at 200.
- No "uncategorised" category filter: the page has none.
- Types shared with the preferences lane: `grouping` is `LedgerGrouping` and `week_start` is
  `WeekStartMode`; the selection's ids are `RowId`. Ids in a query string use `QueryRowId`
  (the same int32 range, not strict, because a query string is text and a strict int refuses
  it). The route's `page_size` keeps 25 to 500 and `upcoming_days` 0 to 366, wider than the
  stored preference (50/100/200/500 and 0/7/30), so a client can ask for any page the plan allows.
- Measured on 50,000 encrypted transactions (5 years, 8 accounts, 60 categories, 300 payees,
  tags on a tenth, two members), through the route with a bearer token, median of 5, on the
  owner's machine against the lane's PostgreSQL container:

  | filter | page of 50 | page of 500 |
  |---|---|---|
  | none | 32 ms | 60 ms |
  | week bands | 32 ms | 59 ms |
  | search (500 matches) | 94 ms | 135 ms |
  | account | 24 ms | 52 ms |
  | category | 26 ms | 50 ms |
  | type | 28 ms | 50 ms |
  | tag | 18 ms | 35 ms |
  | added by | 35 ms | 57 ms |
  | date range (one year) | 21 ms | 40 ms |
  | page 100 | 46 ms | 89 ms |
  | upcoming 30 days | 44 ms | 63 ms |

  The service alone, page of 50 in weeks: 21 ms; with search 80 ms. A page takes 8 queries
  whatever its size (count, page, its accounts, categories, payees, splits and tags, and the
  category labels), plus 1 for the upcoming plans; the bearer token adds its own. A fuller page
  takes no more queries (`test_a_fuller_page_needs_no_more_queries`).

### Writes notes

Scenarios KAL-TXN-024 to 033; tests in `tests/integration/test_transaction_writes_api.py`
and `test_transaction_delete.py`.

- **Amount (KAL-TXN-024).** The rule is in `TransactionService.create`, `create_many`
  and `update`, not in `TransactionCreate`: the import builds `TransactionCreate` rows
  from bank lines, and a 0.00 line stays as the bank sent it (`stage_bulk` is not
  checked). Open question decided as the default: a stored 0.00 saves other fields,
  and the amount it is sent back with is checked only when it changes.
  `TransactionSplitCreate` already had `gt=0`.
- **Categories (025, 026).** `_check_categories` reads the row's and the lines'
  categories in one query: unknown is 422 `category_not_found`, wrong type 422
  `category_type_mismatch` at `category_id` or `splits`. An update is checked only when
  it changes type, category or splitting, so an old row of the wrong type still saves
  its description. A new transfer with a category is refused
  (`transfer_no_category`); pairing already cleared it.
- **Transfer edit (027).** For a transfer, the update ignores `payee_id`/`payee_name`
  and sets the category to null; a category in the request is refused.
- **Delete (028, 029).** Characterised first: DELETE of one side was a 500
  (`transactions_linked_transaction_id_fkey`) and both rows stayed. Decided as the
  default: both sides go. `delete_many` locks the rows and their other sides lowest id
  first, refuses as a whole (404 `rows_gone`) when one is gone, clears the links in the
  database and deletes through the ORM (audit sees each row) in one commit. Splits,
  tags and dismissed pairs go by cascade; loans, repayments and holding purchases
  stay without the link (SET NULL); a posted plan occurrence is due again. Single
  `DELETE` uses the same method and keeps its 204. The two sides go in separate
  flushes: in a session without autoflush (the pages') one flush found a circle.
- **Stale write (030).** The envelope already carried `message_key` and `params`
  through `ErrorDetails`; params gained `changed_at` (ISO), next to `changed_by`.
- **FX (031).** `TransactionService.transfer_quote` is the one rounding; the add dialog's
  preview and its fallback amount × rate call it (the fallback was unrounded and failed
  the schema), `create_transfer_between` uses it. Stored rows are untouched.
- **Payee (032).** `last_used_for(payee_id, tx_type)`; `GET /payees/{id}/last-used?type=`.
- **Rule suggestion (033).** `update_and_suggest`, used by PUT and the edit dialog.

Measured on 50,000 seeded rows (8 accounts, 60 categories, 300 payees, tags on a
tenth), local Postgres: `delete_many` of 1 row 29 ms / 9 queries, 50 rows 83 ms / 10,
1000 rows 1.4 s / 12 (it was 2.9 s / 4104 before split lines and tags were loaded with
the lock); `update` 7 ms / 16 queries; `update_and_suggest` with a category change
21 ms / 22.
- **Review fixes.** A transfer is never split: a new transfer with lines, and a type change
  to transfer of a split row unless the same save sends `is_split: false`, are 422
  `transfer_not_split` at `splits` (refusing was simpler than clearing lines silently).
  Only an API client could store one before (the dialogs hide the switch, pairing refuses
  split rows); budgets read `type = expense`, so such lines were counted nowhere.
- Every request `exchange_rate` holds what `Numeric(15, 6)` holds (above zero, below 10^9,
  six places) or is 422 `exchange_rate_invalid`; `transfer_quote` computes what arrives
  from the rate as stored, and both legs carry that rate, so the answer echoes 0.231500.
- A quote or transfer whose product leaves the amount column is 422
  `to_amount_too_large` at `exchange_rate`; a rate from `to_amount` out of range is 422
  at `to_amount`. The quote route checks its rate in the service, so the refusal names
  its field.
- Ids in requests (account, category, payee, split line category, tags, transfer
  accounts, bulk category) use `_RowId` (int32), so 2^31 is a 422, not a 500. Only on
  `TransactionCreate`, not the base the response shares.

### Coordinator notes

- After the merge: an amount larger than the column, an account or payee that is not
  there, and a null in a required field (type, account, amount, date, description) were
  server errors (500). The first two are refused at their field now; a null leaves the
  value as it is, as it does on `/accounts`. That replaced the lane's refusal of a null
  amount.
- The NiceGUI delete question now says that a transfer's other side goes too, because a
  delete takes both sides since this plan.

### Preferences notes

- Where each value lives. All six already lived in the browser's `app.storage.user`
  (Settings writes them; NiceGUI's `app.storage.user` is per browser session and is
  carried over at sign-in). None moved: there is no per-user preferences table, a move
  would need a migration and would reset what members chose. So all go through the
  session, as `accounts_group_by` did: `GET /api/v1/session` answers
  `transactions_page_size`, `transactions_grouping`, `transactions_upcoming_days`,
  `week_start_mode` and `default_account_id`; `PATCH /api/v1/session` saves them under
  Settings' keys and types. Settings' NiceGUI code is unchanged and reads the same keys.
- One place for the rules. `schemas/ledger_preferences.py` holds the offered values as
  `Literal` types (`LedgerPageSize`, `LedgerGrouping`, `UpcomingDays`) and their
  defaults; `services/ledger_preferences.py` what a stored value means
  (`LedgerPreferences`) and the add form's rule (`QuickEntryContext`,
  `NewTransactionDefaultsService`); `auth/ledger_preferences.py` the storage keys
  (`LedgerPreferenceStore`). `views/settings/constants.py` and `user_prefs.py` derive
  from them; `views/transactions/quick_entry.py` is gone and the add dialog calls the
  shared rule (the one view change). The week start stays `kaleta.core.weeks`
  (`WeekStartMode`, `coerce_mode`): the ledger lane's bands should take
  `week_start_mode` from there too.
- Reading never fails: a stored value that is not on offer (an older build, a hand edit)
  reads as the default, as the NiceGUI getters did. `default_account_id` reads as stored
  and may name an account deleted since; the resolved one comes from the next route.
- Stricter for API clients (new fields, so nothing existing changes): page size one of
  50, 100, 200, 500; grouping `none`, `week`, `month`; upcoming days 0, 7, 30 (`true`
  and `false` refused, since Python counts `false` as 0); week start `iso_monday` or
  `month_day_1`; default account a positive int32 the family has (else 404 with
  `field: default_account_id` and `errors.transaction.account_not_found`). A refusal
  keeps nothing of the request. `default_account_id: null` forgets it (as Settings'
  "none" does); every other null leaves a value as it is.
- The add form. `GET /api/v1/session/new-transaction` answers `{account_id, date}`: the
  account of the last save while it exists, else the default account while it exists,
  else the first by name (the dialog's order, `AccountService.list`), null without
  accounts; the date of the last save on the day it was saved (server date), else today.
  `PUT` on the same path remembers `{account_id, date}` after a save; the server stamps
  the day. Both are cookie-only (bearer 401); the GET needs the unlocked data (423),
  because the order is by encrypted names. Remembering inside `POST /transactions` was
  rejected: it would tie one browser's form to every API client's write.
- Page sizes. The page offers 50, 100, 200, 500 (`PAGE_SIZES`, Settings). KAL-PAG-001
  and KAL-PAG-004 say 25, which the page has never offered; they are `@manual` and stay
  as they are. This plan's "25 to 500" is about the ledger route's `page_size`, which
  the ledger lane owns; the stored preference takes only the offered sizes.
- Queries, read from the code and not counted: `GET /session` reads no family table; `PATCH` one `SELECT id` when a
  default account is given; `GET /session/new-transaction` two (accounts and their
  institutions, by `AccountService.list`). Not measured on 50,000 transactions: none of
  them reads transactions.
- Scenarios: KAL-SET-034, KAL-SET-035, KAL-QIK-004, KAL-QIK-005; integration tests in
  `tests/integration/test_session_ledger_preferences.py`, the Settings path in
  `tests/e2e/test_settings_ledger_defaults.py`.

## Implementation

Landed on 2026-12-22 (PR #567).

| SHA | Author | Date | Message |
|---|---|---|---|
| `e97b68a1` | Dawid Adamski | 2026-12-22 | Merge pull request #567 from DawidAdamski/plan/spa-api-transactions |

**Files changed:**
- docs/bdd.md
- docs/plans/README.md
- docs/plans/chores.md
- docs/plans/spa-api-transactions.md
- src/kaleta/api/v1/__init__.py
- src/kaleta/api/v1/ledger.py
- src/kaleta/api/v1/payees.py
- src/kaleta/api/v1/session.py
- src/kaleta/api/v1/transactions.py
- src/kaleta/auth/ledger_preferences.py
- src/kaleta/auth/session.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/schemas/auth.py
- src/kaleta/schemas/fields.py
- src/kaleta/schemas/ledger.py
- src/kaleta/schemas/ledger_preferences.py
- src/kaleta/schemas/transaction.py
- src/kaleta/services/__init__.py
- src/kaleta/services/ledger_preferences.py
- src/kaleta/services/ledger_service.py
- src/kaleta/services/payee_service.py
- src/kaleta/services/transaction_service.py
- src/kaleta/views/settings/constants.py
- src/kaleta/views/settings/user_prefs.py
- src/kaleta/views/transactions/add_dialog.py
- src/kaleta/views/transactions/delete_dialog.py
- src/kaleta/views/transactions/edit_dialog.py
- src/kaleta/views/transactions/page.py
- src/kaleta/views/transactions/quick_entry.py
- tests/e2e/seed_helpers.py
- tests/e2e/test_settings_ledger_defaults.py
- tests/e2e/test_transactions.py
- tests/integration/test_error_i18n_transactions.py
- tests/integration/test_household_working_together.py
- tests/integration/test_ledger_page_api.py
- tests/integration/test_session_ledger_preferences.py
- tests/integration/test_session_writes.py
- tests/integration/test_transaction_delete.py
- tests/integration/test_transaction_writes_api.py
- tests/unit/schemas/test_transaction_schema.py
- tests/unit/services/test_budget_service.py
- tests/unit/services/test_quick_entry_context.py
- tests/unit/views/test_quick_entry_context.py
- web/src/generated/api.d.ts
- web/tests/support.ts

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
