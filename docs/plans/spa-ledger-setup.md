---
plan_id: spa-ledger-setup
title: Port accounts, institutions, categories, rules and housekeeping
area: frontend
effort: large
status: in-progress
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Port accounts, institutions, categories, rules and housekeeping

Parent: [spa-screens-ledger](spa-screens-ledger.md). Decision:
[ADR-42](../adr/042-vue-spa-replaces-nicegui.md). Method:
[porting-a-screen](../architecture/porting-a-screen.md). What each page does today:
[screens/ledger](../architecture/screens/ledger.md).

## Intent

The rest of the Setup menu, except Settings, leaves NiceGUI in one step. The five
screens do not depend on each other, so they are built side by side and checked,
tried and merged together. One plan and one pull request for five screens is the
owner's choice; it replaces the rule of one screen per pull request for this group.

## Scope

For every screen: end-to-end tests on the NiceGUI page first, rules into schemas and
services, API gaps, the page of the SPA, the old view deleted, its scenarios
automated, its row in the inventory `ported`.

### Accounts

- The list comes with `newest_transaction_date`, in the order of today: accounts
  without a transaction first, then the oldest activity, then the name. The order is
  decided in the service.
- The balance goes to the server only when the member changed it. Today a transaction
  posted while the form is open is overwritten.
- Amounts are rounded to two places and names stripped by the server.
- Grouping and folded groups are kept for this browser through `/api/v1/session`,
  under ids and type names, not under translated labels.
- The first amount field and the first money display of the SPA.
- The delete question keeps saying that the transactions go too.

### Institutions

- Routes to upload, replace and remove a logo, with the formats and the size limit
  the service already has. A logo is only ever shown through an `<img>`.
- A name that exists is a 409 at its field, not a 500. Blank texts become null.
- The first upload of the SPA.

### Categories

- Routes for the template catalogue, the preview and applying a selection.
- The server refuses a category that is its own parent, a cycle, a third level, and a
  child whose type differs from its parent's.
- The root of the subscriptions cannot be deleted, and the response says so.

### Rules

- The category picker shows "Parent → Child", with the label from the API.
- Editing and deleting get tests.

### Housekeeping

- Routes for duplicate transactions, redundant categories, payee proposals, the
  automatic merges and their undo; each merge names the suggested keeper.
- Merging categories keeps the categorisation rules, refuses the root of the
  subscriptions, never makes the keeper its own parent, and refuses mixed types.
- Lists of ids are bounded, and the comparison does not block the server.
- `views/components/payee_merge.py` goes with the page that used it last.

Not in scope: transactions, settings, new features, a new look. Differences the port
cannot avoid are listed in the notes for the owner.

## Acceptance criteria

- `test ! -e src/kaleta/views/accounts.py`
- `test ! -e src/kaleta/views/institutions.py`
- `test ! -e src/kaleta/views/categories.py`
- `test ! -e src/kaleta/views/rules.py`
- `test ! -e src/kaleta/views/housekeeping.py`
- `test ! -e src/kaleta/views/components/payee_merge.py`
- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- `[manual]` The owner clicked through the five pages on example data.

## BDD

- Existing scenarios keep their ids and meaning. New ones start at KAL-ACC-012,
  KAL-INS-011, KAL-CAT-015, KAL-CTP-008, KAL-RUL-006 and KAL-DUP-004.

## Touchpoints

- `web/src/`, `src/kaleta/spa.py`, `src/kaleta/main.py`, `src/kaleta/views/`,
  `src/kaleta/api/v1/`, `src/kaleta/services/`, `src/kaleta/schemas/`,
  `src/kaleta/i18n/locales/`, `tests/`, `docs/bdd.md`, `docs/architecture/`

## Open questions

- The language of a category template. Default: the member's language, as the page
  uses today; the request does not carry it.
- An error while a logo is uploaded after the institution was created. Default: the
  institution stays, and the form stays open on it with the refusal at the logo.

## Implementation notes

### Accounts notes

(filled in as work progresses)

### Institutions notes

(filled in as work progresses)

### Categories notes

(filled in as work progresses)

### Rules notes

(filled in as work progresses)

### Housekeeping notes

**API.** `GET /housekeeping/transactions?days=`, `/housekeeping/payees?max_distance=`
and `/housekeeping/categories` give `{total, groups}` with at most 100 groups, each with its
`keeper_id`. `POST /housekeeping/transactions/merge` and `/housekeeping/categories/merge` take
`{keep_id, merge_ids}`. `GET /payees/merges/recent` and `POST /payees/merges/{id}/undo` are for
the automatic merges. Payees are still merged with `POST /payees/merge`. The window of the
setting (0 means 365 days) is cleaned up in `duplicate_window_days` and given by
`GET /session` as `housekeeping_duplicate_days`.

**What the merges did wrong**, found by tests that failed on the old service
(`tests/integration/test_dedupe_merges.py`):

- Two merges at once, each keeping what the other deletes, deleted both transactions, and both
  payees with `PayeeService.merge`. All three merges now lock their rows, lowest id first.
- An income and an expense of one amount on one day counted as duplicates, because amounts
  have no sign. So did the two directions of a transfer.
- A merge did not check that the rows were still duplicates. It now refuses rows that differ
  in account, type, direction or amount, or are more than a day apart, so that the balance
  changes by the duplicate and nothing else. The balance itself is derived from the ledger.
- A linked transfer leg could not be deleted (500). The other side now points at the kept row.
  When the rows belong to two transfers, the merge is refused.
- A duplicate took its split, tags, category, payee, notes, dismissed transfer pairs and
  personal loan with it. The kept row now takes over what it lacks; tags are added up.
- Categories: rules were deleted, a kept child became its own parent, the root of the
  subscriptions could go, types could be mixed, two subcategories with one name gave a 500,
  and saved reports and yearly plans kept the id of a category that was gone.

**Decisions.**

- The root of the subscriptions may be kept but not merged away. Making it the keeper without
  asking would change what the member chose. It is the suggested keeper of its group.
- The suggested category is the most used one whose merge would be accepted.
- Of two budgets for one month the kept category's stays, as before and as the page says. The
  question now also says in how many months this happens. Adding them up is the alternative.
- A merge with any id that is gone is refused as a whole (404), and the page is read again.
- A test compares the foreign keys to transactions and categories with a list, so a new table
  cannot be forgotten.
- Undo is lost once the kept payee is merged or deleted. The merge leaves the list then, and a
  page that still has it says why.

**Numbers**, on the service and an M-series laptop. "Pause" is the longest time in which the
server answered nobody.

| What | Time | Pause |
|---|---|---|
| 10,000 transactions of a year | 15 ms | 1 ms |
| 10,000 on one day with one amount, all different | 85 ms | 40 ms |
| 10,000 that are 5,000 duplicates | 140 ms | 115 ms |
| 300 categories, 150 groups | 22 ms | 14 ms |
| 1,000 payees, groups and proposals | 330 ms (3.7 s before) | 85 ms |

**Differences from the old page.** Money out is red with a minus; it was green without one.
Categories show their parent. Descriptions are not cut after 60 characters. The newest
duplicates come first. The success messages can be read, because the page no longer reloads.
Badge and buttons look as on `/payees`; on a phone the fields have a line each.
