---
plan_id: spa-ledger-setup
title: Port accounts, institutions, categories, rules and housekeeping
area: frontend
effort: large
status: archived
archived_at: 2026-12-22
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# Port accounts, institutions, categories, rules and housekeeping

Parent: [spa-screens-ledger](../spa-screens-ledger.md). Decision:
[ADR-42](../../adr/042-vue-spa-replaces-nicegui.md). Method:
[porting-a-screen](../../architecture/porting-a-screen.md). What each page does today:
[screens/ledger](../../architecture/screens/ledger.md).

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

### How it was built

Five agents built the screens side by side, one worktree and one database each, and the
branches were merged here. Two independent reviews (correctness and security) followed
before the trial. The correctness review reproduced ten defects in the merges, several
older than this plan; all are fixed with a test that failed first, apart from the three
in `chores.md`. The merge of categories now takes the tree lock of `CategoryService`, so
that a subcategory added meanwhile cannot become a third level.

- A logo that was opened at its own address ran under the page's policy, because the
  middleware replaced the policy of the route. A response with a policy of its own keeps
  it now (`security_headers.py`).
- On a phone the last column of a table, with its buttons, stays in sight
  (`DataTable`), which also settles the chore about `/payees`.
- The owner decided on 2026-12-22: when two merged categories have a budget in the same
  month, the kept category's budget stays, as before. A member may leave a row out of a
  group of duplicate transactions (KAL-DUP-014). The API gives the balance change for
  each number of rows that go (`balance_changes`), so the page computes no money.
- The browser tests of `./scripts/verify.sh --e2e` grew from 402 in 3 min 22 s (the
  payees screen) to 454 in 3 min 50 s, about 14% longer for five screens.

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
  categorisation rules go with it. The question says so now.
- **At the same moment.** Every change of the tree takes `lock_category_tree` first: an
  advisory lock of the family, then the category rows by id, which is what a merge of
  categories locks too.
- **The root of the subscriptions** stays an expense category at the top level. Under a
  parent it went when that parent was deleted.
- **Differences for the owner.** Refusals are shown at their field (the old page showed
  nothing for a taken name). A changed type clears the parent in the edit form too. The
  same name can be added twice in a row under two parents; the old form refused the
  second as blank. Names sort by the Polish alphabet. Rows a template has already are
  muted instead of half transparent. "Load template" uses the accent text colour.

### Rules notes

- The order matters: an import takes the first active rule that matches, by the highest
  priority and then the oldest. The list has the same order. It can be changed only
  through the priority, as before. Two rules may share a pattern.
- A pattern is plain text that is looked for without regard to case. There are no regular
  expressions.
- `GET /api/v1/categories/options` has one line per category, in the order of a picker.
  A label on `CategoryResponse` was the alternative. It lost: that list nests the children,
  so it has each of them twice, and not in the order of a picker. `CategoryService.build_option_labels` stays the one source,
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
  This holds for payees too; `POST /payees/merge` used to skip such ids.
- Transactions that belong to different transfers, planned payments, loans or holdings are
  different payments. They are not listed as duplicates and a merge refuses them (409).
  KAL-DUP-002 said that the kept row's link wins; KAL-DUP-011 replaces it.
- Descriptions are alike when more than half of the significant words of the shorter one are
  shared. Every pair of a group must match, so an empty description cannot join two rows that
  differ, and one general word ("Przelew") is not enough.
- A row shows account, payee and category. The question says that these may be separate
  payments and by how much the balance changes. A row cannot be left out of a group yet.
- "Not the same" goes to the kept payee in a merge. An automatic merge records it in its JSON
  snapshot (no migration), and undo gives it back. Older records can still be undone.
- A payee that took another one in automatically is not merged away automatically while that
  can be undone (7 days), by the same or another scan. A member may still do it by hand.
- Lock order for payees: payees by id, all at once and with those marked as different, then
  the record of the merge. Whoever waited looks again.
- A test compares the foreign keys to transactions and categories with a list, so a new table
  cannot be forgotten.
- Undo is lost once the kept payee is merged or deleted. The merge leaves the list then, and a
  page that still has it says why.

**Numbers**, on the service and an M-series laptop. "Pause" is the longest time in which the
server answered nobody.

| What | Time | Pause |
|---|---|---|
| 10,000 transactions of a year | 30 ms | 2 ms |
| 10,000 on one day with one amount, all different | 89 ms | 38 ms |
| 10,000 on one day with one amount, all alike | 178 ms | 39 ms |
| 10,000 that are 5,000 duplicates | 164 ms | 89 ms |
| 300 categories, 150 groups | 31 ms | 20 ms |
| 1,000 payees, groups and proposals | 427 ms (3.7 s before) | 99 ms |

**Differences from the old page.** Money out is red with a minus; it was green without one.
Categories show their parent. Descriptions are not cut after 60 characters. The newest
duplicates come first. The success messages can be read, because the page no longer reloads.
Badge and buttons look as on `/payees`; on a phone the fields have a line each.

## Implementation

Landed on 2026-12-22 (PR #565).

| SHA | Author | Date | Message |
|---|---|---|---|
| `2564b0c6` | Dawid Adamski | 2026-12-22 | Merge pull request #565 from DawidAdamski/plan/spa-ledger-setup |

**Files changed:**
- .claude/agents/i18n-verifier.md
- docs/architecture.md
- docs/architecture/porting-a-screen.md
- docs/architecture/screen-inventory.md
- docs/architecture/screens/identity.md
- docs/bdd.md
- docs/plans/README.md
- docs/plans/chores.md
- docs/plans/spa-ledger-setup.md
- docs/plans/spa-screens-ledger.md
- docs/tech-stack.md
- scripts/export_web.py
- src/kaleta/api/body.py
- src/kaleta/api/deps.py
- src/kaleta/api/errors.py
- src/kaleta/api/v1/__init__.py
- src/kaleta/api/v1/accounts.py
- src/kaleta/api/v1/categories.py
- src/kaleta/api/v1/categorisation_rules.py
- src/kaleta/api/v1/category_templates.py
- src/kaleta/api/v1/housekeeping.py
- src/kaleta/api/v1/imports.py
- src/kaleta/api/v1/institutions.py
- src/kaleta/api/v1/payees.py
- src/kaleta/api/v1/session.py
- src/kaleta/auth/session.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/main.py
- src/kaleta/models/institution.py
- src/kaleta/models/payee_merge.py
- src/kaleta/schemas/account.py
- src/kaleta/schemas/auth.py
- src/kaleta/schemas/categorisation_rule.py
- src/kaleta/schemas/category.py
- src/kaleta/schemas/category_template.py
- src/kaleta/schemas/fields.py
- src/kaleta/schemas/housekeeping.py
- src/kaleta/schemas/institution.py
- src/kaleta/schemas/payee_identity.py
- src/kaleta/security_headers.py
- src/kaleta/services/account_service.py
- src/kaleta/services/category_service.py
- src/kaleta/services/category_template_service.py
- src/kaleta/services/dedupe_service.py
- src/kaleta/services/duplicate_merge.py
- src/kaleta/services/institution_service.py
- src/kaleta/services/payee_merge_service.py
- src/kaleta/services/payee_service.py
- src/kaleta/services/rule_service.py
- src/kaleta/spa.py
- src/kaleta/views/__init__.py
- src/kaleta/views/accounts.py
- src/kaleta/views/categories.py
- src/kaleta/views/components/payee_merge.py
- src/kaleta/views/housekeeping.py
- src/kaleta/views/institution_avatar.py
- src/kaleta/views/institutions.py
- src/kaleta/views/rules.py
- src/kaleta/views/settings/data_tab.py
- src/kaleta/views/settings/general_tab.py
- src/kaleta/views/settings/user_prefs.py
- tests/e2e/accounts_page.py
- tests/e2e/seed_helpers.py
- tests/e2e/test_accessibility.py
- tests/e2e/test_account_balances.py
- tests/e2e/test_accounts.py
- tests/e2e/test_categories.py
- tests/e2e/test_categories_add.py
- tests/e2e/test_category_templates.py
- tests/e2e/test_dialog_enter.py
- tests/e2e/test_housekeeping.py
- tests/e2e/test_icon_button_names.py
- tests/e2e/test_institutions.py
- tests/e2e/test_payees.py
- tests/e2e/test_rules.py
- tests/e2e/test_spa_shell.py
- tests/integration/test_accounts.py
- tests/integration/test_api_rules_tags.py
- tests/integration/test_categories_screen_api.py
- tests/integration/test_category_tree_races.py
- tests/integration/test_dedupe_merge_links.py
- tests/integration/test_dedupe_merges.py
- tests/integration/test_error_i18n_core_cohort.py
- tests/integration/test_housekeeping_api.py
- tests/integration/test_institution_logo.py
- tests/integration/test_institutions.py
- tests/integration/test_payee_merge_safety.py
- tests/integration/test_payees_screen_api.py
- tests/integration/test_rules_screen_api.py
- tests/integration/test_session_shell.py
- tests/integration/test_session_writes.py
- tests/integration/test_tenant_isolation.py
- tests/unit/schemas/test_institution_schemas.py
- tests/unit/services/test_account_balances.py
- tests/unit/services/test_dedupe_service.py
- tests/unit/services/test_institution_service.py
- tests/unit/services/test_payee_merge_service.py
- tests/unit/services/test_payee_service.py
- tests/unit/services/test_wizard_mentor_service.py
- tests/unit/views/test_number_fields_round.py
- web/src/api/client.ts
- web/src/api/list.ts
- web/src/components/AmountField.vue
- web/src/components/CategoryPicker.vue
- web/src/components/ColorField.vue
- web/src/components/ConfirmDialog.vue
- web/src/components/DataTable.vue
- web/src/components/FileField.vue
- web/src/components/FormDialog.vue
- web/src/components/IconPicker.vue
- web/src/components/InstitutionAvatar.vue
- web/src/components/PageTitle.vue
- web/src/components/PayeeMergeSuggestion.vue
- web/src/components/institutionLogo.ts
- web/src/generated/api.d.ts
- web/src/generated/shared.ts
- web/src/i18n.ts
- web/src/money.ts
- web/src/screens.ts
- web/src/screens/accounts/AccountForm.vue
- web/src/screens/accounts/AccountGroup.vue
- web/src/screens/accounts/AccountRow.vue
- web/src/screens/accounts/AccountsScreen.vue
- web/src/screens/accounts/accountGroups.ts
- web/src/screens/categories/CategoriesScreen.vue
- web/src/screens/categories/CategoryForm.vue
- web/src/screens/categories/CategoryGroup.vue
- web/src/screens/categories/CategoryRow.vue
- web/src/screens/categories/TemplatePicker.vue
- web/src/screens/categories/tree.ts
- web/src/screens/housekeeping/DuplicateRow.vue
- web/src/screens/housekeeping/HousekeepingScreen.vue
- web/src/screens/housekeeping/HousekeepingSection.vue
- web/src/screens/housekeeping/MergeGroup.vue
- web/src/screens/housekeeping/RecentMerges.vue
- web/src/screens/housekeeping/percent.ts
- web/src/screens/institutions/InstitutionCard.vue
- web/src/screens/institutions/InstitutionForm.vue
- web/src/screens/institutions/InstitutionsScreen.vue
- web/src/screens/payees/MergeDialog.vue
- web/src/screens/rules/RuleForm.vue
- web/src/screens/rules/RuleRow.vue
- web/src/screens/rules/RulesScreen.vue
- web/src/screens/tags/TagForm.vue
- web/src/shell/ShellHeader.vue
- web/src/stores/session.ts
- web/tests/accounts.test.ts
- web/tests/categories.test.ts
- web/tests/categoryPicker.test.ts
- web/tests/housekeeping.test.ts
- web/tests/institutions.test.ts
- web/tests/money.test.ts
- web/tests/rules.test.ts
- web/tests/support.ts

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
