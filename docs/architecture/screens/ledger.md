# Screens: ledger

Details behind the [screen inventory](../screen-inventory.md). Read from the code at
`c075dfbb` on 2026-12-21 by one agent per screen, then checked by another.

## `/accounts` {#page-accounts}

Lists accounts grouped by type or institution with derived balance and last activity, and adds, edits (including setting the current balance) and deletes them.

**Verdict:** port, size M. It is the only page that creates, edits and deletes accounts, and both the sidebar and the setup wizard link to it.

**View files**

- `src/kaleta/views/accounts.py`
- `src/kaleta/views/institution_avatar.py`
- `src/kaleta/views/components/submit_form.py`
- `src/kaleta/views/components/icon_button.py`

**Service calls**

- read: `AccountService.list_with_activity`, `InstitutionService.list`, `AccountService.get_activity_row`, `AccountService.edited_balance`
- write: `AccountService.create`, `AccountService.update`, `AccountService.delete`

**API gaps**

- `AccountService.list_with_activity`: GET /accounts/ returns AccountResponse through list_responses; no route returns AccountActivityResponse, so newest_transaction_date (the Last activity column and the sort key) is missing. /import calls the same method and needs it too.
- `AccountService.get_activity_row`: POST and PUT /accounts return AccountResponse without activity fields. The balance is there, so the SPA can keep the old activity values or refetch the list; no separate endpoint is needed if the list gains those fields.
- `AccountService.edited_balance`: A pure static helper with no endpoint. PUT treats any balance sent as an instruction to move the opening balance, so the client must omit it when the user did not change it.

**Rules to move out of the view**

- The name is trimmed and a whitespace-only name is refused; the schema has only min_length=1 and accepts spaces. (`src/kaleta/views/accounts.py:135 (add), 192 (edit)` → schemas/account.py: AccountCreate, AccountUpdate (strip whitespace))
- The balance is sent on edit only if it differs from the one the form opened with, so a transaction posted meanwhile is not overwritten. (`src/kaleta/views/accounts.py:202-206 (rule in src/kaleta/services/account_service.py:128)` → AccountService.update / AccountUpdate, for example an expected or opened balance field; otherwise the client repeats it)
- The balance is rounded to two decimals before validation (sanitize on add, quantize through edited_balance on edit); the schema rejects more than two decimals instead of rounding. (`src/kaleta/views/accounts.py:134, 202` → schemas/account.py, or the shared SPA amount field)
- Only 11 listed currencies can be chosen, with PLN as the default; the schema checks only a length of three. (`src/kaleta/views/accounts.py:42-54, 143, 199` → schemas/account.py or a shared currency list exposed by the API)
- Within a group, accounts with no transactions come first, then the oldest last activity first, then by name. (`src/kaleta/views/accounts.py:34-39, 357` → AccountService.list_with_activity (ordering))

**Live behaviour**

- none

**Browser state**

- accounts_group_by: read and written; chosen grouping, type (default) or institution
- accounts_collapsed: read and written; list of collapsed groups keyed "{group_by}:{group_name}"

**Watch out for**

- Deleting an account also deletes its transactions (ORM cascade "all, delete-orphan" in src/kaleta/models/account.py). The confirmation text says so: 'Delete account "{name}"? All its transactions will be permanently deleted.' (key accounts.delete_confirm). The SPA must keep that sentence.
- Collapsed keys contain the translated type label or the institution name, so changing language or renaming an institution loses the state; use type or institution id as the key in the SPA.
- The page catches no KaletaError or Pydantic error: a name over 100 characters raises inside the handler with no message on the field.
- API writes accept only a bearer token today; add, edit and delete depend on the plan spa-session-writes.
- e2e tests find rows with .nicegui-row and .q-card, so they need new selectors. KAL-ACC-001 to 004 are covered only through the API in tests/integration/test_accounts.py.

**Scenarios:** KAL-ACC-001, KAL-ACC-002, KAL-ACC-003, KAL-ACC-004, KAL-ACC-005, KAL-ACC-006, KAL-ACC-007, KAL-ACC-008, KAL-ACC-009, KAL-ACC-010, KAL-ACC-011, KAL-CSV-009, KAL-UIX-002, KAL-UIX-006, KAL-UIX-007

**End-to-end tests:** `tests/e2e/test_account_balances.py`, `tests/e2e/test_accounts_group_by.py`, `tests/e2e/test_csv_import.py`, `tests/e2e/test_dialog_enter.py`, `tests/e2e/test_icon_button_names.py`, `tests/e2e/test_accessibility.py`, `tests/e2e/test_navigation.py`, `tests/e2e/test_setup_wizard.py`, `tests/e2e/test_settings_data_safety.py`

## `/institutions` {#page-institutions}

Shows banks and other providers as cards with logo or letter badge, and adds, edits and deletes them, including brand colour and logo upload.

**Verdict:** port, size M. It is the only page that manages institutions and logos, and the sidebar, the setup wizard and a wizard-mentor action link to it.

**View files**

- `src/kaleta/views/institutions.py`
- `src/kaleta/views/institution_avatar.py`
- `src/kaleta/views/components/submit_form.py`
- `src/kaleta/views/components/icon_button.py`

**Service calls**

- read: `InstitutionService.list`
- write: `InstitutionService.create`, `InstitutionService.update`, `InstitutionService.set_logo`, `InstitutionService.clear_logo`, `InstitutionService.delete`

**API gaps**

- `InstitutionService.set_logo`: The router has only GET /institutions/{id}/logo; there is no route to upload or replace a logo. imports.py already sets a raw-body, non-multipart upload pattern to follow.
- `InstitutionService.clear_logo`: There is no DELETE /institutions/{id}/logo, and InstitutionUpdate has no logo field, so a logo cannot be removed through the API.
- `InstitutionService.create`: The endpoint exists, but a duplicate name hits the unique constraint uq_institutions_name_bidx as an IntegrityError, which the API maps to a 500 instead of a 409. PUT has the same problem.

**Rules to move out of the view**

- The name is trimmed and a whitespace-only name is refused; the schema has only min_length=1 and accepts spaces. (`src/kaleta/views/institutions.py:110-114 (add), 220-224 (edit)` → schemas/institution.py: InstitutionCreate, InstitutionUpdate)
- Blank colour, website and description are trimmed and stored as null; the schema would store an empty string. (`src/kaleta/views/institutions.py:116-118, 226-228` → schemas/institution.py validators)
- Adding with a logo is a multi-step write: create commits, then set_logo commits. The logo is checked first so that a refused file does not leave a row without its logo. (`src/kaleta/views/institutions.py:121-130, 177-189` → InstitutionService: one create-with-logo operation, or a documented create-then-upload sequence)
- Editing saves the fields, then replaces the logo if a new one was picked, or clears it if it was removed, in separate commits. (`src/kaleta/views/institutions.py:231-242` → InstitutionService / logo PUT and DELETE endpoints)
- Opening the edit dialog fills a missing colour with #1976d2, so saving without touching it gives a colourless institution that blue. (`src/kaleta/views/institutions.py:371 (add default at 147, 358)` → schemas/institution.py default, or drop the substitution in the SPA form)

**Live behaviour**

- none

**Browser state**

- None.

**Watch out for**

- KAL-INS-007 (duplicate name shows an error) is @manual and the code does not appear to meet it: neither the service nor the view turns the IntegrityError into a message.
- KAL-INS-002, 005, 007 and 008 are @manual and must be automated before the port. KAL-INS-001, 003, 004 and 006 are covered only through the API in tests/integration/test_institutions.py.
- Logos may be SVG and the serving route relies on a sandbox CSP and private caching; the SPA should keep loading them through an img tag, never inline.
- The logo URL needs the ?v=updated_at stamp to refresh after a replacement because the response is cached for 300 seconds.
- InstitutionService.set_logo enforces the logo format and the 2 MB limit. Expose both limits through the API, so that TypeScript does not hard-code them.
- API writes accept only a bearer token today; every write here depends on the plan spa-session-writes.
- The colour needs a hex format check in schemas/institution.py.

**Scenarios:** KAL-INS-001, KAL-INS-002, KAL-INS-003, KAL-INS-004, KAL-INS-005, KAL-INS-006, KAL-INS-007, KAL-INS-008, KAL-INS-009, KAL-INS-010, KAL-UIX-006

**End-to-end tests:** `tests/e2e/test_institutions.py`, `tests/e2e/test_dialog_enter.py`, `tests/e2e/test_navigation.py`, `tests/e2e/test_setup_wizard.py`, `tests/e2e/test_dashboard_desktop.py`

## `/categories` {#page-categories}

Shows the income and expense category trees (root plus one level of children) with add, edit, move and delete. A template picker with a preview merges ready-made category sets into the tree.

**Verdict:** port, size M. It is the page for managing the category tree and the only view that uses CategoryTemplateService. The sidebar, the setup wizard and the subscriptions page link to it.

**View files**

- `src/kaleta/views/categories.py`
- `src/kaleta/views/components/submit_form.py`
- `src/kaleta/views/components/icon_button.py`

**Service calls**

- read: `CategoryService.list_tree`, `CategoryTemplateService.list`, `CategoryTemplateService.preview`
- write: `CategoryService.create`, `CategoryService.update`, `CategoryService.delete`, `CategoryTemplateService.apply`

**API gaps**

- `CategoryTemplateService.list`: No route exposes the template catalogue; nothing under src/kaleta/api/ references category templates. The picker needs key, name, name_en, order and repeatable.
- `CategoryTemplateService.preview`: No route. TemplatePreviewResult.to_add is a plain @property, so a response model would omit it unless it becomes a computed field; the page uses it for the count and to disable Apply.
- `CategoryTemplateService.apply`: No route for applying a list of TemplateSelection. The endpoint also needs the language, which the view takes from app.storage.user.
- `CategoryService.list_tree`: GET /api/v1/categories/ calls CategoryService.list, so children appear both nested and as top-level items; there is no roots-only or tree option. An SPA can work around it by keeping rows with parent_id null.
- `CategoryService.create / update / delete`: The endpoints cover the writes, but src/kaleta/api/errors.py returns only code and message, not the exception's message_key and params. The translated conflict texts (duplicate name, type mismatch, protected root) are therefore not available to an SPA.

**Rules to move out of the view**

- A category is not offered as its own parent. CategoryService.update does not reject a self-parent or a cycle, so the API accepts what the view prevents. (`src/kaleta/views/categories.py:157` → CategoryService.update)
- Only root categories are offered as a parent, which keeps new entries at two levels. Neither the service nor the schema enforces the depth, and the page renders only two levels. (`src/kaleta/views/categories.py:66` → CategoryService.create and CategoryService.update)
- The name is stripped and a blank name is refused. CategoryCreate and CategoryUpdate only have min_length=1, so a whitespace-only name passes the API. (`src/kaleta/views/categories.py:28` → schemas/category.py (CategoryCreate, CategoryUpdate); same check at categories.py:110)
- At least one template must be picked before a preview or apply, and an empty copy name becomes null. The service accepts an empty selection list. (`src/kaleta/views/categories.py:359` → new request schema for template preview and apply (min one selection))
- The template language is taken from the session (default "en") and passed to preview and apply, while the service default is "pl". An endpoint must settle one source, or names in two languages can mix in one tree. (`src/kaleta/views/categories.py:302` → CategoryTemplateService / new template API request schema)

**Live behaviour**

- none

**Browser state**

- language: read directly to pick template names and passed to preview and apply; also read by t() for all texts

**Watch out for**

- Changing the type in the edit dialog does not reload the parent list (only the add dialog has that handler), so a subcategory's type change is refused by the service unless its parent is cleared. The port must decide whether to fix this.
- CategoryService.update checks a category's type against its parent but not against its children, so changing a root's type can leave a mixed-type subtree.
- Moving a root that has children under another root creates a third level, which this page does not show.
- Deleting a category cascades to its children and, through the model, to its budgets. The dialog warns only about subcategories.
- The add dialog guards against a race between the preset parent and the type-change reload (KAL-CAT-013); an SPA form with an async parent list can bring it back.
- Add, edit, delete and template apply do not catch KaletaError. A duplicate name or a type mismatch raises ConflictError inside the handler, and the page shows no message. KAL-CAT-010 is @manual.
- CategoryService.delete refuses to delete the subscriptions root. CategoryResponse exposes is_subscriptions_root, so the SPA reads the flag and hides the delete button.
- 18 of the 21 KAL-CAT and KAL-CTP scenarios have no e2e cover. Seven are @manual (KAL-CAT-002, 004, 005, 006, 008, 009, 010). Eleven are covered only by integration tests (KAL-CAT-001, 003, 007, 012, 014 and KAL-CTP-001 to 006). Only KAL-CAT-011, KAL-CAT-013 and KAL-CTP-007 have e2e tests, so edit, move, promote and delete need browser tests before the port.
- test_dialog_enter.py finds rows by the .k-cat-row class and button position, and /categories has a known color-contrast exception in test_accessibility.py.

**Scenarios:** KAL-CAT-001, KAL-CAT-002, KAL-CAT-003, KAL-CAT-004, KAL-CAT-005, KAL-CAT-006, KAL-CAT-007, KAL-CAT-008, KAL-CAT-009, KAL-CAT-010, KAL-CAT-011, KAL-CAT-012, KAL-CAT-013, KAL-CAT-014, KAL-CTP-001, KAL-CTP-002, KAL-CTP-003, KAL-CTP-004, KAL-CTP-005, KAL-CTP-006, KAL-CTP-007, KAL-UIX-002, KAL-UIX-006

**End-to-end tests:** `tests/e2e/test_categories.py`, `tests/e2e/test_categories_add.py`, `tests/e2e/test_category_templates.py`, `tests/e2e/test_dialog_enter.py`, `tests/e2e/test_accessibility.py`, `tests/e2e/test_navigation.py`, `tests/e2e/test_setup_wizard.py`

## `/tags` {#page-tags}

Shows all tags as cards and lets the user add, edit and delete them, with a name, colour, icon and description. The icon comes from free text or a searchable picker.

**Verdict:** port, size S. It is the page for managing tags, linked from the sidebar and from the filter bar. docs/plans/spa-pilot-tags.md already names it as the pilot screen.

**View files**

- `src/kaleta/views/tags.py`
- `src/kaleta/views/components/submit_form.py`
- `src/kaleta/views/components/icon_button.py`

**Service calls**

- read: `TagService.list`
- write: `TagService.create`, `TagService.update`, `TagService.delete`

**API gaps**

- None.

**Rules to move out of the view**

- The colour is trimmed to its first 7 characters when it starts with "#" (dropping an alpha part), and an empty colour becomes null. The schemas need the same clean-up and a hex format check. (`src/kaleta/views/tags.py:198` → schemas/tag.py (TagCreate, TagUpdate))
- Icon and description are stripped and an empty string becomes null; through the API an empty string is stored as is. (`src/kaleta/views/tags.py:202` → schemas/tag.py (TagCreate, TagUpdate))
- A new tag starts with colour #42A5F5 and icon "label", and editing a tag without them fills these defaults in, so saving writes them to the tag. The list shows #9E9E9E for a tag without a colour. (`src/kaleta/views/tags.py:350` → schemas/tag.py defaults, or a recorded decision to keep them as display defaults)

**Live behaviour**

- none

**Browser state**

- language: read by t() for all texts; the page itself reads and writes no key

**Watch out for**

- All eight KAL-TAG scenarios are @manual; e2e cover is limited to Enter-to-save, the submit button and navigation. The pilot plan has to write the tests against the NiceGUI page first.
- The file is 420 lines, but about 158 of them are the icon list, so S reflects the logic. That list has to move to the SPA and needs those Material icons in its icon font.
- Any icon name is accepted without a check, so a typo is stored and shown as broken text.
- TagService raises its blank-name and duplicate-name errors without a message_key, and the API returns only code and message, so an SPA must map the 409 and 422 to translated text itself.
- The save dialog does not catch KaletaError, so a duplicate tag name surfaces as an unhandled ConflictError. This is an open entry in docs/plans/chores.md. KAL-TAG-007 is @manual.
- The delete dialog does not say that the tag is removed from its transactions, which the API description does state.

**Scenarios:** KAL-TAG-001, KAL-TAG-002, KAL-TAG-003, KAL-TAG-004, KAL-TAG-005, KAL-TAG-006, KAL-TAG-007, KAL-TAG-008, KAL-UIX-006

**End-to-end tests:** `tests/e2e/test_dialog_enter.py`, `tests/e2e/test_navigation.py`

## `/payees` {#page-payees}

Manage payees: list with transaction counts, add, edit and delete with contact details, and edit identities (bank spellings) inline. Duplicates are merged by selecting rows or by accepting look-alike suggestions.

**Verdict:** port, size L. It is the only page for payee create, edit, delete and identities, and it is in the navigation (layout.py:122). Only its suggestions card overlaps: /housekeeping calls the same DedupeService.similar_payees and shares the PayeeMergeSuggestion component, so the owner may want to keep that card in one place.

**View files**

- `src/kaleta/views/payees.py`
- `src/kaleta/views/components/payee_merge.py`
- `src/kaleta/views/components/submit_form.py`
- `src/kaleta/views/error_handling.py`
- `src/kaleta/views/settings/user_prefs.py`

**Service calls**

- read: `PayeeService.list_with_counts`, `PayeeService.identities_by_payee`, `PayeeService.list_identities`, `DedupeService.similar_payees`
- write: `PayeeService.create`, `PayeeService.update`, `PayeeService.delete`, `PayeeService.merge`, `PayeeService.add_identity`, `PayeeService.update_identity`, `PayeeService.delete_identity`, `DedupeService.merge_payees`

**API gaps**

- `PayeeService.list_with_counts`: GET /payees/ calls PayeeService.list and PayeeResponse has no transaction count, so the tx_count column cannot be filled. The endpoint also has no paging or search.
- `PayeeService.identities_by_payee`: Identities are only served per payee by GET /payees/{id}/identities. The list needs every payee's identities (or at least a count) in one request, otherwise it is one request per row.
- `DedupeService.similar_payees`: No endpoint returns the look-alike groups or accepts the max-distance setting. GET /payees/merges/proposals is a different detector (scored pairs from PayeeMergeService) and its response has no transaction counts, so it is not a substitute.
- `PayeeService.create / PayeeService.update`: The routes exist, but a duplicate name is not checked in the service, so the unique constraint on name_bidx should surface as a generic 500 instead of a 409 the form can show (read from code, not run).
- `PayeeService.add_identity / PayeeService.update_identity`: The routes exist, but the error envelope carries only code and the English message. It drops message_key and params, which the current toast uses to show the translated 'spelling already taken' text.

**Rules to move out of the view**

- A payee name is trimmed and must not be blank. PayeeCreate and PayeeUpdate only set min_length=1, so a name of spaces passes the API. (`src/kaleta/views/payees.py:54` → schemas.payee (PayeeBase and PayeeUpdate validator))
- Contact fields and notes are trimmed, and an empty value is stored as null. (`src/kaleta/views/payees.py:60` → schemas.payee (PayeeBase and PayeeUpdate validator))
- The default keeper of a suggested group is the payee with the most transactions, and the lowest id on a tie. (`src/kaleta/views/components/payee_merge.py:81` → DedupeService.similar_payees, as a suggested keeper_id on PayeeGroup and its response schema)
- The look-alike distance is clamped to 1-5 and defaults to 2 when the stored value is invalid. (`src/kaleta/views/settings/user_prefs.py:114` → Query schema of the similar-payees endpoint, or a server-side user preferences schema)
- The keeper is removed from the ids to merge before the call. DedupeService.merge_payees does this itself, but PayeeService.merge does not and the route answers 400. (`src/kaleta/views/payees.py:163` → PayeeService.merge)

**Live behaviour**

- none

**Browser state**

- payee_dedupe_max_distance: read, the edit-distance limit for merge suggestions; written in Settings, Features
- events_enabled: read by the shared error handler when a domain error is shown
- user id under SESSION_USER_ID: read by the shared error handler to attribute the error event

**Watch out for**

- Two merge implementations exist: the selection bar uses PayeeService.merge and suggestions use DedupeService.merge_payees. POST /payees/merge exposes only the first, so the port should settle on one.
- Merges here are permanent, unlike auto-merges, which can be undone for 7 days. The merged payees' contact details and notes are deleted without being copied or mentioned in the dialog.
- Saving the add or edit form has no error handling: a duplicate name, or a field over its schema length (inputs set no maxlength), raises an uncaught exception. KAL-PAY-010 expects a duplicate name error and is only @manual.
- Suggestions here ignore dismissed merge proposals, because similar_payees does not read them; a pair marked 'Not the same' in Housekeeping can still be suggested on this page.
- PayeeService.delete_identity refuses to remove the last identity (code last_identity), and the page turns that into an offer to delete the payee. The code reaches the API envelope, so the SPA only has to branch on it.
- Names are encrypted in the database, so sorting happens in Python after loading every payee. Server-side paging or search needs a design decision, and similar_payees compares names pairwise on each load.
- The page has no artboard in docs/design/restyle/artboards that is named for it, and e2e tests depend on Quasar classes and data attributes such as data-identity-panel and data-merge-suggestion.

**Scenarios:** KAL-PAY-001, KAL-PAY-002, KAL-PAY-003, KAL-PAY-004, KAL-PAY-005, KAL-PAY-006, KAL-PAY-007, KAL-PAY-008, KAL-PAY-009, KAL-PAY-010, KAL-PID-001, KAL-PID-002, KAL-PID-004, KAL-PID-008, KAL-PID-013, KAL-TXN-011, KAL-UIX-006, KAL-UIX-012

**End-to-end tests:** `tests/e2e/test_payee_identities.py`, `tests/e2e/test_pointer_only_controls.py`, `tests/e2e/test_dialog_enter.py`, `tests/e2e/test_household.py`, `tests/e2e/test_transactions.py`, `tests/e2e/test_navigation.py`

## `/rules` {#page-rules}

List, add, edit and delete the pattern-to-category rules that an import applies to payee names and descriptions. 262 lines: one table and two dialogs.

**Verdict:** port, size S. It is in the sidebar (views/layout.py:123), and no other page found manages these rules. /api/v1/import-rules is a different thing (statement filename to account).

**View files**

- `src/kaleta/views/rules.py`

**Service calls**

- read: `CategoryService.list`, `CategoryService.build_option_labels`, `RuleService.list`
- write: `RuleService.create`, `RuleService.update`, `RuleService.delete`

**API gaps**

- `CategoryService.build_option_labels`: GET /api/v1/categories/ returns name, parent_id and nested children, but no 'Root → Child' label or picker order. The data is sufficient, and the service labels only roots and direct children. This is a missing convenience field (or a shared client helper), not a blocker; rule list, create, update and delete are fully covered by /api/v1/categorisation-rules.

**Rules to move out of the view**

- None.

**Live behaviour**

- none

**Browser state**

- events_enabled: read by the shared error handler when a domain error is shown
- user id under SESSION_USER_ID: read by the shared error handler to attribute the error event

**Watch out for**

- Delete behaves differently: the view ignores RuleService.delete returning False and always toasts success (rules.py:119-122), while the API answers 404 for a rule already gone.
- docs/plans/chores.md:969 still says rules have no REST API; that part is out of date, since api/v1/categorisation_rules.py exists. Its other point, that rules never re-apply to existing transactions, is a feature gap outside a like-for-like port.
- The e2e tests seen cover adding a rule and the category picker; no edit or delete coverage was confirmed, so the port needs its own.

**Scenarios:** KAL-RUL-001, KAL-RUL-005, KAL-RUL-002 (import applies the rules; not this page's UI), KAL-RUL-003 (suggestion offered outside this page), KAL-RUL-004 (manual category wins; not this page's UI)

**End-to-end tests:** `tests/e2e/test_rules.py`, `tests/e2e/test_navigation.py`

## `/housekeeping` {#page-housekeeping}

Show duplicate transactions, look-alike payees, scored merge proposals and redundant categories, and merge each group into a chosen keeper. It also lists automatic payee merges from the last 7 days with an undo.

**Verdict:** port, size M. It is in the sidebar and is the only page found with duplicate transactions, redundant categories, scored proposals and undo. Its similar-payees section does overlap /payees, which runs the same detector with the same PayeeMergeSuggestion component (views/payees.py:260-282), so the owner could keep that section in one place.

**View files**

- `src/kaleta/views/housekeeping.py`
- `src/kaleta/views/components/payee_merge.py`
- `src/kaleta/views/settings/user_prefs.py`

**Service calls**

- read: `DedupeService.duplicate_transactions`, `DedupeService.similar_payees`, `DedupeService.redundant_categories`, `PayeeMergeService.propose_merges`, `PayeeMergeService.recent_auto_merges`
- write: `DedupeService.merge_transactions`, `DedupeService.merge_payees`, `DedupeService.merge_categories`, `PayeeMergeService.dismiss`, `PayeeMergeService.undo`

**API gaps**

- `DedupeService.duplicate_transactions`: No endpoint returns duplicate-transaction groups. It needs a window_days parameter and a response schema, since TxGroup is a plain dataclass.
- `DedupeService.merge_transactions`: No endpoint. A client that deleted the duplicates through the transactions API would skip the service's carrying of fund, planned-occurrence, gift and holding-purchase links.
- `DedupeService.similar_payees`: No endpoint returns look-alike payee groups with transaction counts or takes the maximum name distance. /payees also needs this.
- `DedupeService.redundant_categories`: No endpoint and no schema for the groups.
- `DedupeService.merge_categories`: No endpoint; the categories router has only CRUD.
- `PayeeMergeService.propose_merges`: GET /payees/merges/proposals exists, but it cannot leave out pairs already in a similar-payee group (the 'grouped' argument), and its response lacks left_tx_count and right_tx_count, which the page shows.
- `PayeeMergeService.recent_auto_merges`: No endpoint lists the automatic merges still inside the undo window.
- `PayeeMergeService.undo`: No endpoint undoes an automatic merge.

**Rules to move out of the view**

- The default keeper of a duplicate-transaction group is its first item, which is the oldest only because the service sorts each bucket by date. (`src/kaleta/views/housekeeping.py:234` → DedupeService: suggested_keeper_id on the group response)
- The default keeper of a category group is the one with most transactions, lowest id on a tie. (`src/kaleta/views/housekeeping.py:287` → DedupeService: suggested_keeper_id on the group response)
- The default keeper of a payee group is the one with most transactions, lowest id on a tie. PayeeMergeService ranks proposals differently: most used, then oldest created_at, then id. (`src/kaleta/views/components/payee_merge.py:81` → DedupeService: suggested_keeper_id, with one ranking shared with PayeeMergeService)
- Proposals leave out pairs already inside a similar-payee group, so the page loads the groups first and passes their ids to propose_merges. (`src/kaleta/views/housekeeping.py:60` → DedupeService or PayeeMergeService behind one housekeeping overview endpoint)
- The duplicate scan window comes from a user preference; zero or unset means the service default of 365 days. (`src/kaleta/views/housekeeping.py:48` → server-side user preferences, read by the endpoint)
- The maximum payee name distance is clamped to 1-5, falling back to 2 when invalid. (`src/kaleta/views/settings/user_prefs.py:114` → server-side user preferences schema)
- The merged ids are every group member except the keeper. The merge requests need server-side validation of the keeper and the ids. (`src/kaleta/views/housekeeping.py:268` → merge request schemas and DedupeService)

**Live behaviour**

- No timers or background tasks of its own. All five reads run before the page renders, including O(n²) payee pair scoring and duplicate clustering, and each merge, dismiss or undo reloads the whole page.

**Browser state**

- housekeeping_duplicate_days: read, duplicate scan window in days (written in Settings → Features)
- payee_dedupe_max_distance: read, maximum edit distance for similar payees (written in Settings → Features)
- events_enabled: read by the shared error handler when a domain error is shown
- user id under SESSION_USER_ID: read by the shared error handler to attribute the error event

**Watch out for**

- Every merge endpoint needs a role check, validation of the keeper and the merged ids, and refusal tests.
- POST /payees/merge already covers the payee merge, but through PayeeService.merge, while this page and automatic merges use DedupeService.merge_payees. By reading, both do the same work for valid input. Two differences remain: only DedupeService drops the keeper from the ids (the route answers 400), and DedupeService returns the number of ids requested, while PayeeService counts the rows deleted. Keep one.
- Merging categories silently deletes the categorisation rules of the merged categories. merge_categories does not reassign CategorisationRule.category_id, and that foreign key is ON DELETE CASCADE (src/kaleta/models/categorisation_rule.py:32). Fix it before exposing the endpoint. Read from the code, not run.
- merge_categories can delete the subscriptions root, which CategoryService.delete refuses to do. If the keeper is a child of a merged category, the re-parent update sets the keeper's parent_id to its own id (src/kaleta/services/dedupe_service.py:577-579). The endpoint also needs a check that all categories share one type. Read from the code, not run.
- Merging transactions, categories or payees by hand has no undo; only automatic payee merges can be undone, for 7 days.
- The category picker shows only name and count, so same-named categories under different parents look alike, although CategoryGroupItem carries parent_id.
- The only e2e coverage found is navigation. The payee merge e2e tests run on /payees, and the merge logic is covered by integration tests, so the port needs new e2e tests.
- The two preferences live in app.storage.user and no preferences endpoint was found in the API, so this page depends on where user preferences move.

**Scenarios:** KAL-DUP-001, KAL-DUP-002, KAL-DUP-003, KAL-PID-007, KAL-PID-010, KAL-PID-011, KAL-PID-012, KAL-PID-014 (@manual), KAL-PID-015 (@manual)

**End-to-end tests:** `tests/e2e/test_navigation.py`

## `/transactions` {#page-transactions}

The ledger: a filtered, paged and grouped list of transactions headed by upcoming planned rows. It has add and edit dialogs (splits, transfers, FX, payee autofill) and bulk pair, recategorise and delete; ?new=1 opens the add dialog.

**Verdict:** port, size XL. This is the main ledger, reached from the sidebar, the mobile tab bar and the global Alt+N shortcut, and no other page duplicates it. It has about 3,100 lines of view code, artboard 2a and more than 40 scenarios.

**View files**

- `src/kaleta/views/transactions/__init__.py`
- `src/kaleta/views/transactions/page.py`
- `src/kaleta/views/transactions/add_dialog.py`
- `src/kaleta/views/transactions/edit_dialog.py`
- `src/kaleta/views/transactions/split_editor.py`
- `src/kaleta/views/transactions/payee_field.py`
- `src/kaleta/views/transactions/quick_entry.py`
- `src/kaleta/views/transactions/bulk_category_dialog.py`
- `src/kaleta/views/transactions/delete_dialog.py`
- `src/kaleta/views/transactions/planned_dialog.py`
- `src/kaleta/views/transactions/table_actions.py`
- `src/kaleta/views/components/transaction_table.py`
- `src/kaleta/views/components/filter_bar.py`
- `src/kaleta/views/components/amount_label.py`
- `src/kaleta/views/settings/user_prefs.py`
- `src/kaleta/views/planned_transactions.py (freq_label only)`

**Service calls**

- read: `AccountService.list`, `CategoryService.list`, `CategoryService.build_option_labels`, `TagService.list`, `PayeeService.list`, `PayeeService.last_used_for`, `MemberNameService.names`, `MemberNameService.is_household`, `TransactionService.count`, `TransactionService.list`, `TransactionService.get`, `TransactionService.build_table_rows`, `TransactionService.merge_upcoming_rows`, `TransactionService.net_of_rows`, `TransactionService.format_net`, `TransactionService.format_signed_amount`, `TransactionService.split_balance`, `PlannedTransactionService.upcoming_window`, `PlannedTransactionService.upcoming_for_ledger`, `PlannedTransactionService.build_upcoming_rows`, `PlannedTransactionService.parse_planned_row_key`, `PlannedTransactionService.get`, `RuleService.suggest_from_corrections`
- write: `TransactionService.create`, `TransactionService.create_transfer`, `TransactionService.update`, `TransactionService.delete`, `TransactionService.set_category_bulk`, `TransactionService.pair_selected_as_transfer`, `CurrencyRateService.record_transfer_rate`, `RuleService.create`

**API gaps**

- `TransactionService.list`: GET /transactions/ has no tag_ids or user_ids ("Added by") filter, though the service accepts both. page_size is capped at 200 (api/deps.py PaginationParams) while the ledger offers 500.
- `TransactionService.count`: The same tag_ids and user_ids filters are missing, so the paged total cannot match those chips.
- `TransactionService.get`: TransactionResponse has no tags (neither ids nor name, colour and icon), so the edit dialog cannot load or safely resend them and the tags column cannot be drawn. The list response has the same gap.
- `TransactionService.build_table_rows`: TransactionResponse has no user_id, so "Added by" cannot be shown. No route returns signed amounts, group boundaries or group nets; account and category names must be joined on the client.
- `MemberNameService.names`: No route in api/v1 returns member names, which the "Added by" column, its filter and the household check need.
- `PlannedTransactionService.upcoming_for_ledger`: Occurrences exist only per plan (GET /planned-transactions/{id}/occurrences). No route lists them across plans with the ledger filters and already-posted ones left out; PlannedOccurrenceResponse also lacks plan id and name.
- `TransactionService.delete`: Only single-row DELETE exists. Deleting a selection takes N requests and there is no all-or-none bulk delete.
- `TransactionService.update`: PUT accepts expected_updated_at and returns 409 stale_write, but the error envelope carries only code and message. changed_by appears only inside the English message, and message_key and params are dropped.
- `All writes from a browser session`: get_current_user_id accepts the session cookie only for safe methods; every POST, PUT and DELETE needs a bearer token. Covered by the spa-session-writes plan.
- `Preferences (user_prefs getters, QuickEntryMemory)`: No route reads or writes page size, grouping, upcoming days, week start, default account or the quick-entry context, all of which live in app.storage.user.

**Rules to move out of the view**

- Upcoming planned rows appear only on the first page and only without a tag or "Added by" filter, in a window built from the preference and the date filter. (`src/kaleta/views/transactions/page.py:280` → TransactionService or PlannedTransactionService: one ledger-page query)
- The ledger feed is composed in the view: list and count, build rows, merge upcoming rows, then recompute group separators and page-scoped nets. The helpers are static service methods that no route exposes. (`src/kaleta/views/transactions/page.py:347` → TransactionService, with a ledger row or page response schema)
- If an edit or a pairing leaves the current page past the end, move to the last real page and query again. (`src/kaleta/views/transactions/page.py:338` → Paged ledger endpoint (clamp the page), or a shared SPA paging helper)
- Rate and destination amount derive from each other (amount × rate to 2 places, destination ÷ amount to 6 places), computed in floats. (`src/kaleta/views/transactions/add_dialog.py:186` → TransactionService as the one definition of rounding; the live preview stays in the SPA)
- The amount must be greater than zero. TransactionBase and TransactionUpdate set no lower bound, so POST and PUT accept zero and negative amounts. (`src/kaleta/views/transactions/add_dialog.py:299` → TransactionCreate and TransactionUpdate schemas, after deciding how to treat stored 0.00 rows (KAL-TXN-017))
- The same amount check on edit. (`src/kaleta/views/transactions/edit_dialog.py:221` → TransactionUpdate schema)
- An income or expense row takes only a category of its own type; the pickers enforce it by offering one list. TransactionService.create and update do not check it; only the bulk paths do. (`src/kaleta/views/transactions/add_dialog.py:205` → TransactionService.create and update, for split lines too)
- The same type and category match on edit, including the split lines' picker. (`src/kaleta/views/transactions/edit_dialog.py:190` → TransactionService.update)
- A plain income or expense needs a category on edit. The service refuses this only when a split row is being unsplit, so PUT can clear the category of a plain row. (`src/kaleta/views/transactions/edit_dialog.py:294` → TransactionService.update)
- Picking a payee fills category and tags from its last booking, but only into empty fields and only when the category fits the current type. (`src/kaleta/views/transactions/add_dialog.py:249` → PayeeService.last_used_for with a type argument; the "only if empty" part stays in the SPA)
- The default account is the last used one if it still exists, else the preferred one, else the first. The last date is reused only on the day it was saved. (`src/kaleta/views/transactions/add_dialog.py:500` → A per-user preferences service, or one SPA module)
- Expiry and fallback of the remembered account and date. (`src/kaleta/views/transactions/quick_entry.py:28` → A per-user preferences service, or one SPA module)
- A rule suggestion is requested only when a non-split save changed the category, using the payee name as it stood at save time. (`src/kaleta/views/transactions/edit_dialog.py:301` → TransactionService.update or RuleService, returning the suggestion with the update)
- Editing a transfer omits payee fields so the stored payee survives, while category_id is sent as null. (`src/kaleta/views/transactions/edit_dialog.py:246` → TransactionService.update)
- Deleting a selection loops over single deletes, each with its own commit, so a failure half-way leaves a partial result. (`src/kaleta/views/transactions/delete_dialog.py:28` → New TransactionService.delete_many, all or none)
- The selection total leaves out transfers and planned rows, via TransactionService.net_of_rows on the rows on screen. (`src/kaleta/views/transactions/table_actions.py:43` → One ledger row schema with a signed amount and a counts-in-net flag, so the SPA only sums)
- Week bands take number, start and end from the week-start preference, in step with the service's group boundaries. (`src/kaleta/views/components/transaction_table.py:120` → Ledger page response (group key, start and end), from kaleta.core.weeks)

**Live behaviour**

- No polling, background task or push. Table, selection bar and dialogs round-trip over the websocket; search queries on every keystroke without debounce, guarded by a render token against stale results, and two 0.05 s one-shot timers move focus in the split editor.

**Browser state**

- quick_entry_context: account, date and day of the last save; read when the add dialog opens, written after each save
- default_account_id: account preselected when no remembered one is valid; read
- transactions_page_size: initial rows per page; read (written in Settings)
- transactions_grouping: initial grouping none, week or month; read (written in Settings)
- transactions_upcoming_days: look-ahead window for planned rows, 0 is off; read (written in Settings)
- week_start_mode: how days are cut into weeks for grouping; read
- events_enabled: read by the shared error handler when a domain error is shown
- user id under SESSION_USER_ID: read by the shared error handler to attribute the error event

**Watch out for**

- PUT replaces tags when tag_ids is sent, and responses do not carry them: an SPA that sends an empty list would silently wipe tags. Add tags to the response first.
- POST /transactions/ fills an empty tag_ids from the payee's last booking, so tags the user removed after autofill come back on save. The current page behaves the same way.
- Deleting one leg of a linked transfer looks unsafe: linked_transaction_id is a foreign key with no ondelete, delete() does not clear the partner, and the dialog catches no error. Read from the code, not run; write a characterisation test before porting.
- The view parses an invalid or empty date as today and saves it without a warning (add_dialog.py:304, edit_dialog.py:224). Decide whether to keep that.
- Search decrypts and scans descriptions on the server, up to SEARCH_SCAN_LIMIT rows, on every keystroke; the SPA should debounce and cancel stale requests (KAL-TXN-020).
- KAL-PAG-001 and KAL-PAG-004 use a page size of 25, but the ledger offers 50, 100, 200 and 500. KAL-TXN-001 to 004 and 007 say Ctrl+N, while the page binds Alt+N. Correct the scenarios before using them as the spec.
- transaction_table.space_amounts is also imported by import_view/preview_section.py, so the component cannot be deleted with this page.
- Add dialog saves do not catch KaletaError, unlike edit, pair and bulk category, so the SPA has no existing error behaviour to copy there.
- Keyboard flows (Alt+N, Enter, Ctrl+Enter, Tab adding a split line, PageUp and PageDown, notes focus) and scroll and page retention after an edit are covered by scenarios and easy to lose.

**Scenarios:** KAL-TXN-001, KAL-TXN-002, KAL-TXN-003, KAL-TXN-004, KAL-TXN-005, KAL-TXN-006, KAL-TXN-007, KAL-TXN-008, KAL-TXN-009, KAL-TXN-010, KAL-TXN-011, KAL-TXN-012, KAL-TXN-013, KAL-TXN-014, KAL-TXN-015, KAL-TXN-016, KAL-TXN-017, KAL-TXN-018, KAL-TXN-019, KAL-TXN-020, KAL-TXN-021, KAL-TXN-022, KAL-TXN-023, KAL-QIK-001, KAL-QIK-002, KAL-QIK-003, KAL-SPL-001, KAL-SPL-002, KAL-SPL-004, KAL-SPL-005, KAL-SPL-006, KAL-PAG-001, KAL-PAG-002, KAL-PAG-003, KAL-PAG-004, KAL-PAG-005, KAL-TRF-001, KAL-TRF-003, KAL-TRF-005, KAL-PLN-011, KAL-PLN-012, KAL-PLN-021, KAL-PLN-022, KAL-PLN-023, KAL-PLN-024, KAL-PLN-025, KAL-RUL-003, KAL-INV-004, KAL-SET-032, KAL-HHS-016, KAL-HHS-017, KAL-UIX-002, KAL-UIX-004, KAL-UIX-010

**End-to-end tests:** `tests/e2e/test_transactions.py`, `tests/e2e/test_transaction_form.py`, `tests/e2e/test_transactions_ledger.py`, `tests/e2e/test_quick_entry.py`, `tests/e2e/test_transactions_search_race.py`, `tests/e2e/test_transactions_bulk_category.py`, `tests/e2e/test_transactions_keep_place.py`, `tests/e2e/test_transaction_cell_tooltip.py`, `tests/e2e/test_settings_ledger_defaults.py`, `tests/e2e/test_planned_transactions.py`, `tests/e2e/test_household.py`, `tests/e2e/test_investments.py`, `tests/e2e/test_rules.py`, `tests/e2e/test_transfer_detection.py`, `tests/e2e/test_csv_import.py`, `tests/e2e/test_pointer_only_controls.py`, `tests/e2e/test_accessibility.py`, `tests/e2e/test_page_shell.py`, `tests/e2e/test_dashboard_mobile.py`, `tests/e2e/test_dashboard_desktop.py`, `tests/e2e/test_navigation.py`, `tests/e2e/test_pwa_offline.py`, `tests/e2e/test_encryption_unlock.py`, `tests/e2e/test_auth.py`, `tests/e2e/test_mfa.py`, `tests/e2e/test_demo_banner.py`, `tests/e2e/test_instance_admin.py`

## Overlaps {#overlaps}

- Payee suggestions appear on two screens: /payees and /housekeeping both load DedupeService.similar_payees and render PayeeMergeSuggestion (views/payees.py:265-280, views/housekeeping.py:62 and 143). Only /housekeeping also shows scored proposals, dismiss and undo, so the section could live in one place.
- Payee merge has two implementations: the /payees selection bar calls PayeeService.merge (views/payees.py:167), while suggestions on both screens call DedupeService.merge_payees (views/components/payee_merge.py:160). They do the same reassignment; keep one behind POST /payees/merge.
- The payee to keep is chosen in three ways: /payees selection bar has the user pick; look-alike groups default to most transactions, then lowest id (views/components/payee_merge.py:81); scored proposals use most transactions, then oldest created_at, then id (services/payee_merge_service.py:126-128).
- Dismissing a pair works for only one of the two detectors: propose_merges leaves out dismissed pairs, similar_payees does not read them (services/payee_merge_service.py:153-161, services/dedupe_service.py:346-420). A pair marked 'Not the same' on /housekeeping can still be suggested on /payees.
- Removing a category follows different rules on two screens: /categories refuses to delete the subscriptions root (services/category_service.py:199-209), while a /housekeeping category merge has no such check (services/dedupe_service.py:518-587).
- A duplicate name is handled in three ways: tags and categories check it in the service and raise ConflictError (services/tag_service.py:26-39, services/category_service.py:119-145); institutions and payees rely on the unique constraint, which the API answers with a 500 (services/institution_service.py:58-63, services/payee_service.py:63-68, api/errors.py:138-149); accounts have no unique constraint on the name.
- A blank name is handled in two ways: tags and rules strip and refuse it in the service (services/tag_service.py:32-34, services/rule_service.py:55-60); accounts, institutions, categories and payees do so only in the view, so the API accepts a name of spaces. One shared schema type would cover all of them.
- Category choices are built in two ways: /rules and /transactions use CategoryService.build_option_labels ('Root → Child'), while /housekeeping shows only name and count, so same-named categories under different parents look alike (views/rules.py:45, views/transactions/page.py:80-86, views/housekeeping.py:289-291).
- Matching a category's type to the row's type is enforced for bulk create and bulk recategorise, but not for a single create or update from the ledger dialogs (services/transaction_service.py:469-479 and 884-889, compared with 351-372 and 978-1055).
- Creating a transfer has two code paths: the ledger add dialog builds both legs itself (views/transactions/add_dialog.py:354-408), and TransactionService.create_transfer_between repeats it for POST /transactions/transfers. Only the service rounds amount × rate to the cent, half up (services/transaction_service.py:529-531); the dialog's fallback at add_dialog.py:371 does not round. The SPA should use the route and drop the view copy.
- /tags, /institutions and /accounts share one shape: a list plus add, edit and delete dialogs, with a name check and a submit form. /rules has the same shape but no submit form. One SPA list-and-dialog component could serve all four.
