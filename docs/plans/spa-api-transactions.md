---
plan_id: spa-api-transactions
title: The API the transactions screen needs
area: api
effort: large
status: in-progress
roadmap_ref: ../roadmap.md#leave-nicegui
---

# The API the transactions screen needs

Parent: [spa-screens-ledger](spa-screens-ledger.md), wave of
[spa-api-gaps](spa-api-gaps.md). Decision: [ADR-42](../adr/042-vue-spa-replaces-nicegui.md).
What the page does: [screens/ledger](../architecture/screens/ledger.md#page-transactions).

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

(filled in as work progresses)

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

### Preferences notes

(filled in as work progresses)
