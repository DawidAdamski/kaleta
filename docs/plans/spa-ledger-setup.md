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

- **Language.** The server reads the language of the browser session, where the pages
  read theirs (`get_member_language` in `api/deps.py`). A bearer token has no session
  and gets English, as `t()` does. No request carries a language.
- **New routes.** `GET /categories/tree` (each category once, both levels by the Polish
  alphabet), `GET /category-templates/`, `POST /category-templates/preview` and
  `/apply`. `GET /categories/` keeps its shape. The wizard only calls
  `CategoryService.list`, which did not change.
- **Two levels.** The service refuses a category as its own parent, a third level from
  either side, and two types in one branch. That rules out loops. The NiceGUI form let a
  root change its type while its subcategories kept theirs; this is refused now.
- **Older data.** Merging a category into its own subcategory left rows that are their
  own parent, or a third level, and both answered with a 500. A rule is now asked only
  about what changes, and the tree is built from `parent_id` alone. A loop is shown as a
  root and comes apart when it is saved or deleted.
- **Templates.** Applying is one transaction under an advisory lock per family, because
  root names have no unique constraint. A copy's name has at most 60 characters, so that
  the category's name fits its 100.
- **KAL-CAT-013.** The form takes the parents from the tree on the page, so there is no
  second load to race with. A parent deleted meanwhile is a 404 at `parent_id`: the form
  stays open, and nothing is added as a root.
- **Deleting, unchanged.** Transactions stay without a category; budgets and
  categorisation rules go with it, which the question does not say.
- **Differences for the owner.** Refusals are shown at their field (the old page showed
  nothing for a taken name). A changed type clears the parent in the edit form too. The
  same name can be added twice in a row under two parents; the old form refused the
  second as blank. Names sort by the Polish alphabet. Rows a template has already are
  muted instead of half transparent. "Load template" uses the accent text colour.

### Rules notes

(filled in as work progresses)

### Housekeeping notes

(filled in as work progresses)
