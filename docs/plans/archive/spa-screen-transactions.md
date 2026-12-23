---
plan_id: spa-screen-transactions
title: Port the transactions screen
area: frontend
effort: large
status: archived
archived_at: 2026-12-23
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# Port the transactions screen

Parent: [spa-screens-ledger](../spa-screens-ledger.md). Decision: [ADR-42](../../adr/042-vue-spa-replaces-nicegui.md).
API: [spa-api-transactions](spa-api-transactions.md) (merged). Fidelity
tooling: [spa-fidelity-sources](spa-fidelity-sources.md) (harness, run by the
maintainer before this plan's fidelity criterion can pass).

## Intent

`/transactions` is the last NiceGUI screen of the ledger wave and the biggest
one: the ledger table, its filters, paging and grouping, upcoming planned rows,
the selection bar with its bulk actions, and the add and edit dialogs with
splits, transfers, exchange rates and payee autofill. It moves to the Vue SPA
over `/api/v1`, following `docs/architecture/porting-a-screen.md`. Its inventory
entry is `docs/architecture/screens/ledger.md#page-transactions`.

Artboard `2a` is the spec of the screen (Working Agreement §12).

## Scope

### Server: one net per currency

The ledger sums PLN and EUR rows as one number in week and month bands and in
the selection total (chore of 2026-12-22). Fix it before the screen shows them.

- `LedgerGroup.net` becomes `nets: list[CurrencyNet]` (`currency`, `net`),
  one entry per currency present in the group, sorted by currency code;
  an empty list where the group has nothing that counts.
- `POST /ledger/net` answers `{count, nets: list[CurrencyNet]}`.
- The NiceGUI page is deleted by this plan, so it is not adapted.
- No conversion: a net is never computed across currencies.

### Screen (`web/src/screens/transactions/`)

Built from artboard `2a`: its markup is the spec of the element order, the
nesting and the inline values. Read it whole before writing view code.

- Ledger table over `GET /ledger`: date, description, payee, account, category,
  tags, "Added by" (household only), signed amount; upcoming planned rows first
  on page one; week or month bands with their nets per currency.
- Filters: search (debounced, stale answers dropped, KAL-TXN-020), date range,
  type, account, category, tags, "Added by". The query string carries the
  filters, so the links into the ledger from other screens keep working
  (`?account_id=`, `?category_id=`, `?new=1`).
- Paging: page sizes 50, 100, 200 and 500 from `/session`; PageUp and PageDown;
  the page and scroll position survive an edit (KAL-PAG-*,
  `test_transactions_keep_place`).
- Selection bar: count, net per currency (`POST /ledger/net`), pair as
  transfer, change category, delete (all or none,
  `POST /transactions/bulk/delete`, with the sentence that the other side of a
  transfer goes too).
- Header: the artboard's title, the Export pill and the "New transaction"
  button with its `⌥N` hint. Export downloads the whole ledger as CSV through
  `GET /transactions/export`, the file Settings offers (KAL-SET-020).
- Planned rows: post, skip and edit open the planned dialog's actions over the
  planned-transaction API.

### Transaction form (`web/src/screens/transactions/TransactionForm.vue`)

One component for add and edit, opened from the ledger, from `?new=1` and
from the shell's Alt+N.

- Types income, expense and transfer. Transfer: source and target accounts,
  exchange rate and destination amount kept in step, with the server's quote
  (`GET /transactions/transfers/quote`) as the one rounding rule.
- Splits: lines with category and amount, Tab on the last amount adds a line,
  the remainder shown, `split_balance` rules from the server's refusal.
- Payee field with autofill from `GET /payees/{id}/last-used?type=` into empty
  fields only, category of the current type only.
- Quick entry: account and date from `GET /session/new-transaction`, saved with
  `PUT` after each save; Ctrl/⌘+Enter saves and opens a fresh form.
- Edit: tags round-trip, stale write (409) shows who changed it, the rule
  suggestion of `TransactionUpdateResponse` offered after a category change.
- Errors at their field through `useFieldErrors`; amounts with `AmountField`.

### Removal and wiring

- `/transactions` added to `PORTED_PATHS`, registered in `web/src/screens.ts`,
  its `register()` removed from `main.py` and its view from
  `src/kaleta/views/__init__.py`.
- `src/kaleta/views/transactions/` deleted, with `filter_bar.py` and
  `amount_label.py` if nothing else imports them. `transaction_table.py` keeps
  `space_amounts` for `import_view/preview_section.py` (or moves it to a place
  both can import).
- The end-to-end tests listed in the inventory entry are ported to the SPA
  screen; the tests of other screens that only pass through `/transactions`
  are updated to its new markup.

## Lanes

Three agents, each in its own worktree with its own PostgreSQL.

- **A — ledger**: the server's per-currency nets, the ledger screen, filters,
  paging, bands, selection bar and bulk actions. Opens the form through the
  interface below and refreshes on its `saved` event.
- **B — form**: `TransactionForm.vue` and its parts, with vitest tests. It does
  not touch the ledger files.
- **C — tests and docs** (after A and B are merged into the plan branch): ports
  the end-to-end tests, retags scenarios, corrects KAL-TXN-001..004 and 007
  (Alt+N, not Ctrl+N) and KAL-PAG-001 and 004 (page size 50, not 25), runs the
  accessibility suite.

The interface between A and B:

```ts
// props
transactionId?: number   // edit when set, add otherwise
plannedKey?: string      // "planned:<id>:<date>": add, prefilled from that occurrence
// emits
saved: (ids: number[]) => void   // the rows written, so the ledger can keep its place
closed: () => void
```

The coordinator merges the lanes, deletes the old view, runs
`./scripts/verify.sh --e2e`, the independent reviewers, the fidelity steps of
§12 (`shoot 2a`, look at both pictures, `critique 2a`) and a Playwright walk
of every scenario in Polish and English, light and dark, desktop and phone.

## Not in scope

- New features or a new look beyond artboard `2a`.
- Converting nets between currencies.
- `/planned-transactions`, `/import` and other screens that link here.
- The harness change itself (plan `spa-fidelity-sources`).

## Acceptance criteria

- `test ! -e src/kaleta/views/transactions`
- `grep -q '"/transactions"' src/kaleta/spa.py`
- `uv run pytest tests/integration/test_ledger_page_api.py -q`
- `uv run python scripts/restyle_fidelity.py check 2a`
- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- [manual] The owner tries the screen on the trial app and accepts its look and behaviour.

## BDD

No new ids except one for the per-currency net:

- `KAL-TXN-034` — a week band and a selection with PLN and EUR rows show one
  net per currency, never one sum.

The scenarios listed in the inventory entry keep their ids and meaning; those
still `@manual` (KAL-TXN-002, 003, 004, 006 and KAL-PAG-001..003) get an
end-to-end test and become `@automated`.

## Open questions

- Should Export honour the filters on screen? Default: no, it downloads the
  whole ledger like Settings; a filtered export is a feature of its own.
- An invalid or empty date: the old page saved it as today. Default: the form
  refuses an empty date at the field, as every other SPA form does.

## Implementation notes

### Lane A notes

- Nets: a band or selection with nothing that counts (planned rows alone, transfers
  alone) has `nets: []`; the selection bar then reads `0.00` with no sign (KAL-TXN-015).
  Every net carries its currency code (`-128.74 PLN`), also when there is one currency.
- The form is mounted while it is open: the ledger renders `TransactionForm` only while
  a form is wanted and drops it on `closed`. `?new=1` leaves the address before the form
  opens, as a Quasar dialog closes when the route changes under it.
- Filters live in the address: `account_id`, `category_id`, `tag_id`, `user_id`, `type`
  (repeatable), `date_from`, `date_to`, `search`, `page`, `page_size`, `grouping`;
  values out of range are dropped. Page size and grouping changed on the page are not
  saved to the session (as on the old page); Settings' values are the defaults.
- After an edit, a pairing, a recategorisation or a delete the ledger reads the same
  page again and scrolls back; a new row goes to page 1 (as the old page did). The old
  page went to page 1 after a delete too.
- The table is `q-markup-table`, not `DataTable`: the rows come sorted and paged from the
  server, and bands sit between them.
- The ledger widens `.spa-page` to 96rem through `:has()`, the old page's
  `page_layout(wide=True)`; the shell has no wide option.
- `screen-inventory.md` keeps `/transactions` as `nicegui` until the view is deleted:
  `screen_inventory.py check` reads the view's `ui.page`.

### Lane B (form) notes

- `TransactionForm.vue` with `SplitEditor.vue` and `PayeeField.vue`. The form's first
  part used the existing API only; its second part added the server pieces listed below
  (split balance, the planned link on transfers, keyed refusals).
  Interface as planned, plus an optional `split?: boolean` (edit with the lines open,
  the row's "Split" action, KAL-SPL-006). Mount it with a `:key` per opening: it reads
  its props once, when mounted.
- `saved` comes after each save, `closed` once the form (and a rule suggestion after
  it) is gone. A 404 on an edit's save emits `saved([])` and closes.
- `FormDialog` gained an `actions` slot for "Save and add next".
- Refusals of the form now come with a key and a field: the category and split
  checks of a new row moved from `TransactionCreate` into
  `TransactionService.check_shape` (also run by `create_many` and `stage_bulk`);
  `split_sum_mismatch` names `splits` with the signed remainder; the error mapper keys
  Pydantic's missing, date and ge/gt errors, and an id below 1 is "choose one"; a
  transfer refuses the same account at `to_account_id` and a missing rate at
  `exchange_rate`; the transaction 404s carry `errors.transaction.not_found`.
- `TransferCreate.planned_transaction_id`: the outgoing leg settles the occurrence.
  Create and transfer refuse a plan that is not there (404) and an occurrence already
  recorded (409); the second used to reach the unique constraint as a 500.
- `POST /transactions/split-balance` works out the remainder and what the last line
  needs ("Fill last"); the form asks it debounced and Save waits while unbalanced.
- One field order for add and edit (the add dialog's); the edit dialog had payee and
  category above the amount.

### Lane C (tests and docs) notes

- `tests/e2e/ledger.py` holds the SPA ledger selectors shared across files (`test_transactions_ledger.py` keeps a small page object of its own): `filter_chip` and
  `open_filter` (a chip is a button named by its words, "Account" or "Account: PKO"), `search_ledger`,
  `filter_ledger_by_account`, `ledger_row(s)`, and `TransactionForm` for the add and edit
  form. `labelled_select` and `pick_open_menu_option` stay for the other screens.
- Ported on purpose to a documented decision: a net carries its currency code
  (`+9 111.26 PLN`, lane A); the form opens with Alt+N or "New transaction" (KAL-TXN-001..004,
  007); the page size is 50 (KAL-PAG-001, 004); the transfer edit has no payee or category
  field at all rather than a hidden one; the planned dialog opens and closes again with
  the refusal when its plan is gone (KAL-PLN-025: the old page did not open it).
- "Fill last" fills what the server last answered, which is up to ~0.3 s (debounce) and a
  round trip behind the typing. The tests wait for the remainder the member reads
  ("40.00 remaining") before they press it.
- NiceGUI pages had `window.did_handshake`; the shell tests that pass through `/transactions`
  wait for it or for `[data-testid=spa-shell]`, as `test_navigation.py` already did.
- Scenario text: KAL-TXN-002 and 003 now use the ledger's figures (`+5 000.00`,
  `-1 000.00`); KAL-PAG-003's example band reads "Week 12 · 16 – 22 March".

### Owner decisions (2026-12-22)

- A 16px gap between the amount and the tags. Artboard `2a` draws the figures and the
  tag pills touching ("AMOUNTTAGS" in the header); the owner asked for the gap after
  trying the screen. The fidelity report records it as a deviation for that reason.

### Coordinator notes

- **Shared shell changed for artboard 2a.** The fidelity pass changed two things every
  SPA screen shares, because `2a` draws them and the critic measured them on this
  screen: the page title's line height (`.spa-text-title` in `web/src/shell/shell.css`,
  48px to the artboard's 1) and the 64px mini rail (`NavDrawer.vue`, `shell.css`: 43px
  tiles 2px apart, a rule between groups, no 16px gap at the top). They are the
  shell's, not the ledger's, so they could not be scoped to `/transactions`. `/tags`
  and `/accounts` were shot before and after at 1360px and 390px: titles keep their
  descenders and stay centred on their buttons, and content moves 12px up. The full
  236px drawer is unchanged.
- **New on the ledger, with scenarios of their own:** the Export pill (KAL-TXN-035,
  the whole ledger as Settings exports it) and Record/Skip in the upcoming row's dialog
  (KAL-PLN-037); the old dialog was read-only.
- **A row that names a plan must be one of its occurrences (KAL-PLN-038).** The
  independent review of the merged lanes found that the planned link lane B added to
  transfers checked only that the plan existed and that its date was free: a transfer
  from another account, or on a day the plan never falls on, was accepted and settled
  nothing while the real occurrence stayed due. `POST /transactions/` had the same gap,
  and "Record it" (KAL-PLN-037) makes it reachable from the ledger, where the member can
  change the account or the date before saving. So `create` and
  `create_transfer_between` now refuse another account or type
  (`planned_mismatch`, at `planned_transaction_id`) and a day that is not an occurrence
  (`planned_not_an_occurrence`, at `date`), and two saves racing for one occurrence get
  409, not a 500. The plan and link ids of create and update are bounded to int32, as
  the other ids are. This went beyond the Scope's one new id; it is a correctness fix
  of an endpoint this plan added.
- The account filter narrows as a name is typed, as the category filter already did:
  a family with many accounts scrolled a long list, and the full e2e suite's helper
  sometimes found the option undrawn.
- The fidelity harness needed two maintainer plans along the way:
  `spa-fidelity-sources` (#570) and `spa-fidelity-drawer` (#572). A drawer fix first
  made on this branch was reverted, because `scripts/restyle_fidelity.py` is protected.
- **Assertions removed from existing tests, and why (rule 4).**
  `tests/integration/test_ledger_page_api.py` asserted one `net` per group and per
  selection; the field became `nets`, one per currency (KAL-TXN-034), and the same
  checks now assert the per-currency list, which is stricter. `tests/unit/views/`
  `test_bulk_category.py`, `test_transaction_type_labels.py`, `test_household_ledger.py`,
  `test_filter_chip_labels.py`, `test_transaction_split_labels.py` and
  `test_upcoming_planned_rows.py` tested helpers of the deleted NiceGUI view and went
  with it; the SPA's behaviour is covered by vitest and e2e, and the import preview's
  spacing test moved to `test_import_preview_amounts.py`.
  `tests/unit/harness/test_fidelity_check_author.py` asserted the 2a critic read
  `src/kaleta/views/transactions/`; it now asserts `web/src/screens/transactions/` and
  that the deleted path is absent.
- The gate's first attempt found `src/kaleta/views/transactions/` still on disk: only
  `__pycache__` was left after `git rm`, and it was removed.


## Implementation

Landed on 2026-12-23 (PR #574).

| SHA | Author | Date | Message |
|---|---|---|---|
| `c0e81922` | Dawid Adamski | 2026-12-23 | Merge pull request #574 from DawidAdamski/plan/spa-screen-transactions |

**Files changed:**
- docs/architecture/screen-inventory.md
- docs/architecture/screens/ledger.md
- docs/bdd.md
- docs/design/restyle/fidelity/2a.md
- docs/harness/runs/spa-screen-transactions.jsonl
- docs/plans/README.md
- docs/plans/chores.md
- docs/plans/spa-screen-transactions.md
- src/kaleta/api/errors.py
- src/kaleta/api/v1/ledger.py
- src/kaleta/api/v1/planned.py
- src/kaleta/api/v1/transactions.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/main.py
- src/kaleta/schemas/ledger.py
- src/kaleta/schemas/transaction.py
- src/kaleta/services/ledger_service.py
- src/kaleta/services/transaction_service.py
- src/kaleta/spa.py
- src/kaleta/views/__init__.py
- src/kaleta/views/components/filter_bar.py
- src/kaleta/views/components/payee_field.py
- src/kaleta/views/components/transaction_table.py
- src/kaleta/views/import_view/preview_section.py
- src/kaleta/views/planned_transactions.py
- src/kaleta/views/transactions/__init__.py
- src/kaleta/views/transactions/add_dialog.py
- src/kaleta/views/transactions/bulk_category_dialog.py
- src/kaleta/views/transactions/delete_dialog.py
- src/kaleta/views/transactions/edit_dialog.py
- src/kaleta/views/transactions/page.py
- src/kaleta/views/transactions/planned_dialog.py
- src/kaleta/views/transactions/split_editor.py
- src/kaleta/views/transactions/table_actions.py
- tests/e2e/ledger.py
- tests/e2e/test_accessibility.py
- tests/e2e/test_categories.py
- tests/e2e/test_csv_import.py
- tests/e2e/test_dashboard_desktop.py
- tests/e2e/test_dashboard_mobile.py
- tests/e2e/test_household.py
- tests/e2e/test_navigation.py
- tests/e2e/test_page_shell.py
- tests/e2e/test_planned_transactions.py
- tests/e2e/test_pwa_offline.py
- tests/e2e/test_quick_entry.py
- tests/e2e/test_rules.py
- tests/e2e/test_transaction_cell_tooltip.py
- tests/e2e/test_transaction_form.py
- tests/e2e/test_transactions.py
- tests/e2e/test_transactions_bulk_category.py
- tests/e2e/test_transactions_keep_place.py
- tests/e2e/test_transactions_ledger.py
- tests/e2e/test_transactions_search_race.py
- tests/integration/test_api_planned.py
- tests/integration/test_error_i18n_transactions.py
- tests/integration/test_ledger_page_api.py
- tests/integration/test_transaction_form_api.py
- tests/unit/harness/test_fidelity_check_author.py
- tests/unit/schemas/test_transaction_schema.py
- tests/unit/views/test_bulk_category.py
- tests/unit/views/test_filter_chip_labels.py
- tests/unit/views/test_household_ledger.py
- tests/unit/views/test_import_preview_amounts.py
- tests/unit/views/test_number_fields_round.py
- tests/unit/views/test_transaction_split_labels.py
- tests/unit/views/test_transaction_type_labels.py
- tests/unit/views/test_upcoming_planned_rows.py
- tests/unit/views/test_user_prefs.py
- web/src/components/FormDialog.vue
- web/src/generated/api.d.ts
- web/src/generated/shared.ts
- web/src/i18n.ts
- web/src/money.ts
- web/src/screens.ts
- web/src/screens/transactions/BulkCategoryDialog.vue
- web/src/screens/transactions/FilterChip.vue
- web/src/screens/transactions/LedgerFilters.vue
- web/src/screens/transactions/LedgerFoot.vue
- web/src/screens/transactions/LedgerRow.vue
- web/src/screens/transactions/PayeeField.vue
- web/src/screens/transactions/PlannedDialog.vue
- web/src/screens/transactions/SelectionBar.vue
- web/src/screens/transactions/SplitEditor.vue
- web/src/screens/transactions/TransactionForm.vue
- web/src/screens/transactions/TransactionsScreen.vue
- web/src/screens/transactions/ledgerQuery.ts
- web/src/screens/transactions/ledgerText.ts
- web/src/shell/NavDrawer.vue
- web/src/shell/shell.css
- web/tests/money.test.ts
- web/tests/transactionForm.test.ts
- web/tests/transactions.test.ts

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
