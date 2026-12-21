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

- **Order.** `GET /accounts/` keeps its order by name for other clients and takes
  `order=activity` for this page. It now also has the newest transaction date and the
  last import, which `/import` needs too. The number of queries does not grow.
- **The balance on an edit** is compared to the grosz with the one the form opened with,
  and left out when it is the same or the field is empty, as before.
- **Money in the SPA** is `web/src/money.ts`. Amounts stay strings;
  `Intl.NumberFormat` formats the string itself, so nothing becomes a float. Lists show
  `1,234.50 PLN` in every language, as all pages do. A field shows the decimal sign of
  the member's language, as the browser's number field did for a Polish browser.
- **What a member may type** (`AmountField`): `1 234,50`, `1.234,50`, `1,234.50` and
  `1234,5` are one amount. One comma before three digits (`1,234`) is decimal in Polish
  and refused in English, where it may mean two amounts. One dot is always decimal, as
  before. What is no amount goes to the API as typed, which refuses it at the field.
- **Amounts on the server:** `MoneyAmount` in `schemas/fields.py` rounds half up and
  refuses what `Numeric(15, 2)` cannot hold. An edit checks the opening balance too,
  because that is what is stored.
- **Stricter for API clients:** a blank name, an amount that is too large, and an
  institution that does not exist (the last two were a 500). More than two decimals are
  rounded now, not refused. A null type or currency changes nothing (was a 500).
- **Browser state** is `accounts_group_by` and `accounts_collapsed` in
  `/api/v1/session`, with keys such as `type:cash` and `institution:12`. Folds kept by
  the old page under a label are dropped when they are read, so those groups open once.
- **Currencies.** The form offers the 11 of today, from Python; `/settings` uses the same
  list. An account in another currency keeps it: the old form turned it into PLN.
- **Differences from the old page:** on a phone a row has the name on a line of its own,
  in place of a name cut to five letters; a long name wraps; groups and names follow the
  Polish alphabet; refusals are at their field; arrow keys no longer change the balance.
- **Double click.** `ConfirmDialog` sent the deletion twice; it answers once now.

### Institutions notes

- **The upload pattern.** The body is the file itself, not multipart. `read_body`
  (`api/body.py`, shared with `POST /imports`) stops at the limit. In the SPA,
  `FileField` lets a member choose or drop a file and refuses what its name or size
  rules out; `sendFile` puts it into a call of the shared client, so the CSRF proof
  and the handling of refusals are those of every call.
- **What a logo is** comes from its first bytes, not from a name or a declared type.
  A JPEG called `logo.png` works and is stored as a JPEG.
- **Two requests, one form.** The logo is sent after the rest. When it is refused, the
  form stays open as an edit of the saved institution.
- **Stricter for API clients:** a blank name, a name that exists (exact match, as the
  unique index has it), a colour that is not hex, a null type. Blank texts become null.
- **Differences from the old page:** one column on a phone instead of three that
  overlap; a long name wraps; an institution without a colour is `#1976d2` in the list
  too, as in its form (it was grey); the upload is a button with the formats and the
  limit under it, in place of NiceGUI's upload box; "Remove logo" is there only with a
  logo; the website has the accent colour, because the light blue was too pale.
- The website stays text. It may hold anything, so it must not become a link without a
  check for `http` and `https`.

### Categories notes

(filled in as work progresses)

### Rules notes

- The order matters: an import takes the first active rule that matches, by the highest
  priority and then the oldest. The list has the same order. It can be changed only
  through the priority, as before. Two rules may share a pattern.
- A pattern is plain text that is looked for without regard to case. There are no regular
  expressions.
- `GET /api/v1/categories/options` has one line per category, in the order of a picker.
  A field on `CategoryResponse` lost: that list nests the children and so has each of them
  twice, in no picker order. `CategoryService.build_option_labels` stays the one source,
  and now sorts by the Polish alphabet, on the NiceGUI pages that use it too.
- Stricter requests: a priority is a whole number with at most nine digits, and an id
  fits its column. Both were a 500 before. A blank pattern and a missing category are
  refused by the schema.
- A missing category and a missing rule are both a 404. Only the first names a field, and
  the form stays open on it.
- `CategoryPicker` takes the options from the screen, so that a form with several pickers
  reads them once. The filter ignores case but not accents, as NiceGUI's did.

For the owner, what differs from the old page:

- The category is found by typing. A long label does not wrap in the closed field.
- Enter saves the form.
- Refusals stand at their field instead of in a toast.
- A rule that was deleted meanwhile is reported, where the old page said "Rule deleted.".
- The title and the headings of the table look as on `/payees`.

### Housekeeping notes

(filled in as work progresses)
