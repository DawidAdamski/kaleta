---
plan_id: spa-import-wave-b
title: Port the import screen, wave B (the API and the Vue wizard)
area: frontend
effort: large
status: archived
archived_at: 2026-12-31
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# Port the import screen, wave B (the API and the Vue wizard)

Parent: [spa-screens-import](../spa-screens-import.md). Decision:
[ADR-42](../../adr/042-vue-spa-replaces-nicegui.md). Method:
`docs/architecture/porting-a-screen.md`. Inventory:
`docs/architecture/screens/import.md#page-import`. Wave A:
[spa-import-wave-a](spa-import-wave-a.md).

## Intent

Wave A pinned the import flow with tests and moved its rules into
`ImportPipeline` and `ImportService`. This wave moves the page: the API the
inventory lists under "API gaps", the six-step wizard in the Vue SPA from
artboard `2d`, the deletion of `views/import_view/`, and its end-to-end tests
ported. The screen and `POST /api/v1/imports` end on one pipeline.

The owner decided on 2026-12-30 that the queue of files stays in the browser.
The server parses each upload and keeps nothing (KAL-CSV-042); a change of format
or mapping sends the file again.

## Lanes

Two lanes, each in its own worktree with its own PostgreSQL, as in
`spa-insight-wave-d`. W1 pushes its schemas and route signatures first, so W2
builds against generated types; the coordinator merges W1, then W2.

- **W1 API** (`src/kaleta/api/v1/`, `schemas/imports.py`, services):
  - `POST /imports/parse`: one file with its format, mapping and chosen account;
    answers the parse result of wave A (status, headers, sample rows, mapping and
    detected mapping, total rows, encoding, statement metadata, row and file
    errors), the preview's first rows and counts, the matched rule and the
    suggested pattern, the statement-number match and the Remember default, the
    file's readiness and the currency warning. It writes nothing.
  - `POST /imports` takes the format, the mapping, an explicit account, Skip
    duplicates, the pairing days and the rule to remember, and runs
    `ImportPipeline.import_file` (rule upsert by pattern, `last_used_at`). The
    response lists skipped rows with date, amount and description.
  - `GET /imports/runs` (the last 20 runs), `GET /imports/profiles` (bank
    profiles, accepted extensions, the upload size cap, the file limit).
  - Accounts with activity, in the order of `AccountOrder.ACTIVITY`, with the
    stale flag.
  - Transfer pairs: suggestions over the run's window with 0 to 30 days, accept
    with the user's amount tolerance, accept-all, legs with the account name.
  - The three import preferences (Skip duplicates default, pairing days, amount
    tolerance) in `GET /session`, read only; Settings still writes them.
  - Uploads stay checked on the server: size (KAL-SEC-004), type, the file limit.
- **W2 page** (`web/src/screens/import/`): the wizard from artboard `2d`
  (Format, Upload, Mapping, Settings, Preview, Confirm), the queue in a store in
  the browser with the leave guard, Import all, the summary, the transfer review,
  coverage and history. Keeps the hooks the tests use (`data-step-panel`,
  `data-queue-row`, `data-transfer-pair`). Then `check 2d`, the path in
  `PORTED_PATHS` and `web/src/screens.ts`, `register()` removed, the e2e tests
  ported, `views/import_view/` deleted, the inventory row `ported`.

## Scope

- In: the API above with integration tests; the page; the old view deleted; its
  e2e tests ported; the inventory updated.
- Not in scope: Settings, Import tab and the writing of the import preferences
  (identity group); new features; a new look beyond artboard `2d`; fixing the
  chores of wave A, except the transfer pair below and the two parse crashes
  the new routes would answer with a 500.

## Acceptance criteria

- `test ! -e src/kaleta/views/import_view`
- `uv run python scripts/restyle_fidelity.py check 2d`
- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- [manual] The owner tries the import on the trial app and accepts its look and behaviour.

## BDD

No new ids. KAL-CSV-012 and KAL-TRF-004 move from the NiceGUI page to the SPA
with their tests. A scenario whose wording names a NiceGUI control keeps its
meaning and gets the new control's name.

## Open questions

- The API caps a file at `KALETA_API_IMPORT_MAX_ROWS` (5000) and refuses a file
  already imported for the account (409); the page has neither. Default: one rule
  for both: the cap stays, and the page shows the 409 with an "Import again"
  action (`allow_reimport`).
- A second accept of a linked transfer pair succeeds (chore of wave A).
  `TransactionService.pair_selected_as_transfer` returns the existing link on purpose
  (`transaction_service.py`, "already linked"). Default: accept stays
  idempotent, the page keeps its busy guard, a double `POST` test pins it, and
  the chore is ticked.
- `inherit_queue_settings` runs before the first parse today, so the mBank and
  Wise account inheritance never fires on upload. Default: keep today's order;
  the client calls parse after it, as the page does.
- Version number after NiceGUI: leaving NiceGUI is a large jump, so maybe 1.0.0
  instead of 0.13. Default: build as 0.13 and decide at release (#552); a
  `Release-As: 1.0.0` footer is enough to switch.

## Touchpoints

- `src/kaleta/api/v1/imports.py`, `transfer_pairs.py`, `accounts.py`,
  `session.py`; `src/kaleta/schemas/imports.py`; `src/kaleta/services/`
- `web/src/screens/import/`, `web/src/screens.ts`, `src/kaleta/spa.py`,
  `src/kaleta/main.py`
- `tests/integration/`, `tests/e2e/`, `docs/bdd.md`,
  `docs/architecture/screens/import.md`, `docs/architecture/screen-inventory.md`

## Implementation notes

### Lane W1 notes

- Routes: `POST /imports/parse`, `GET /imports/runs`, `GET /imports/profiles`
  (formats, accepted extensions, byte cap, row cap, `max_files` 20), and on
  `POST /imports` the query parameters `profile`, the mapping fields, `pairing_days`
  (0 to 30), `remember` and `filename_pattern`. `POST /transfer-pairs/accept-all`,
  `amount_tolerance` (0 to 100) on `POST /transfer-pairs`, `account_name` on each leg,
  suggestions with 0 to 30 days. `stale` on `GET /accounts` (with `order=activity`).
  `import_skip_duplicates_default`, `transfer_pairing_days` and
  `transfer_amount_tolerance` in `GET /session`, read through
  `services/import_preferences.py` with the clamps of `user_prefs.py`.
- A mapping travels as query parameters of its own (`date=0&amount=1&...`, the
  `ImportColumnMapping` names), and counts as sent when it names a column; the body
  stays the raw file, as before. The response names it the same way, so a client
  spreads `column_mapping` back into the query.
- Parse, new file vs re-parse: `new_file=true` is the upload. The filename rule's
  account and usable mapping win over what was sent (the page sends values it
  inherited from earlier files, or the bulk account: `prepare_file`'s order, with the
  inheritance itself in the client, open question 3), then the statement number may
  name the account (`match_statement_account`). `new_file=false` takes the settings
  sent as they are, as `_parse_file` did. `auto_mapping` is the rule's mapping when it
  was applied, the detected one when none was sent, null when the sent one was used;
  a mapping the client inherited is the client's to mark auto.
- An ambiguous statement number (two accounts carry it) is answered, not raised:
  `statement_match.ambiguous=true`, `account_id` null, the parse still there. Today's
  page queued the file and lost the error (wave A watch-out); the answer is the same
  state, now with a reason the page can show.
- Row cap and 409 (open question 1): one rule for both, the default. The page imports
  through `POST /imports`, so the 5000-row cap, the duplicate-file `409` and the
  account lock now hold for it too. The `409` carries `message_key`
  `import.duplicate_file` and `params.import_run_id`; the page offers "Import again"
  with `allow_reimport=true`. The `413` of the cap carries `import.too_many_rows`
  (`count`, `limit`); the parse does not refuse a long file, it reports `row_count`,
  and `GET /imports/profiles` gives `max_rows`, so the page can say so before Import.
- Second accept of a linked pair (open question 2): idempotent, the default.
  `pair_selected_as_transfer` (now with `amount_tolerance`) returns two rows already
  linked to each other unchanged. `TestAcceptOnTheImportPage::
  test_a_second_accept_of_the_same_pair_answers_the_pair_again` pins it with the
  user's tolerance: 200 twice, the same body, nothing written. The chore in
  `chores.md` can be ticked (this lane does not edit that file).
- Upload checks on the server: the name must end in an accepted extension
  (`unsupported_file_type`, 422, before the body is read), the byte cap (413 with
  `import.file_too_large` and `limit_mb`), an empty body 422. One file per request is
  the server's file limit; the queue's 20 is the page's (the server never sees the
  queue). An `account_id` the family does not have is 404 on parse and import
  (it was a 422 "select an account" on `POST /imports` before).
- `POST /imports` now marks the rule its filename matches as used (`last_used_at`),
  as the page did; `remember=true` upserts by pattern with the account and the
  mapping the parse used, and the delimiter read. A rule failure is `rule_error`.
- The suggestion span went from 92 to 800 days (KAL-API-009 reworded): a run of the
  page spans every done file's rows plus the pairing days, and a year's statement
  passed 92.
- `ImportFileStage` moved to `schemas/imports.py` (the parse response names it);
  `import_service` re-exports it. `preview_parsed_rows` gives the preview typed
  (signed amount, `ImportRowKind`); `build_preview_table_rows` is left for the
  NiceGUI view (it outlived the view: a chore, see Coordinator notes).
- Preview kinds use the accounts' numbers as stored at parse time; the old page also
  learnt numbers saved by earlier files of the same batch (`BatchAccountNumbers`).
  A file parsed before another's import is not re-classified; the import itself
  reads the numbers again (KAL-CSV-039 holds for what is stored).

### Lane W2 notes

- The page: `web/src/screens/import/` (`ImportScreen.vue`, one component per step,
  `StepLine`, `WizardFooter`, `TransferReview`, `CoveragePanel`, `QueueRow`). The
  queue is the class `ImportQueue` in `queue.ts`, with one file's calls in
  `queuedFile.ts` and the step rules (`wizard.py` ported) in `wizard.ts`. It lives in
  the screen, not in Pinia: leaving the page drops it (KAL-CSV-042).
- Every change that decides readiness sends the file to `POST /imports/parse` again:
  format, mapping, account and both categories (Skip duplicates, Remember and the
  pattern stay local). The readiness, its reason and the currency warning are the
  server's, so no `validate_import_readiness` in TypeScript. An older answer that
  arrives after a newer one is dropped. A 50 MB statement is sent once per change.
- Inheritance (open question 3, default kept): the client copies an earlier file's
  categories, Skip duplicates and mapping before the first parse, the third branch of
  `inherit_queue_settings`; the account is never inherited, as today. The bulk
  account goes as `account_id` on the upload, and the rule or the statement number
  win over it on the server. A file counts as bulk-filled only when its answer kept
  the bulk account, so a later batch choice no longer moves a file off the account
  its number found (watch-out item; `test_import_watch_out.py` now pins the new
  behaviour).
- An ambiguous mBank number: a warning toast ("More than one account matches that
  account number.") and the file queued without an account (watch-out item; pinned).
- Row cap and 409 (open question 1): Preview shows `import.too_many_rows` when
  `row_count` passes `max_rows`; a `409 duplicate_file` fails the file with the
  server's message and an "Import again" button on its queue row, which sends it with
  `allow_reimport=true`. Any other refusal fails the file with the server's words.
- KAL-TRF-004: `TransferReview.vue` runs one accept, dismiss or accept-all at a time;
  the e2e test of the double click passes against it.
- The transfer review window of a run is the earliest start and the latest end of
  the done files' `transfer_window` (ISO dates compared as text), as
  `merge_transfer_windows` did.
- What the pattern field shows is what Remember saves: the suggestion, else the
  file's own name (the old page wrote the name back on the next settings change).
- The page is drawn once its five lists are in. Before, a file dropped while the
  limits were still loading was lost, and axe saw the coverage panel half drawn.
- The upload routes read a raw body their OpenAPI document does not declare, so
  `queuedFile.ts` hands `sendFile(file)` to the typed client as an untyped `object`.
  Declaring the body (`openapi_extra`, as the institution logo does) would remove it.
- Leaving: a sidebar link is a route change in the SPA, so `onBeforeRouteLeave` asks
  with the page's own dialog; reload and close keep the browser's `beforeunload`
  prompt, armed as `window.__kaletaImportLeaveGuard`. KAL-CSV-042 reworded for the
  two questions.
- Artboard `2d`: the step on screen is the accent disc and the rules behind it are
  ink; the step the work waits on, when the reader stands behind it, keeps the
  `k-step--now` class but is drawn as a step ahead. The last step is named Confirm
  (`import.step_confirm`, was Import). Unset pickers read "Not mapped", the checkbox
  "Negative amounts are expenses", the hint counts the detected fields, the chips
  name their kind. The 12.5px, 11.5px and 12px sizes the artboard draws are theme
  classes (`k-import-text`, `k-import-caption`, `k-field-select--chip`), as the other
  artboard screens' sizes are. The per-row parse messages under the strip are gone
  (the strip counts and names the rows); file errors stay. `check 2d` passes.
- Ported tests, assertions that changed: the switcher no longer waits for a new
  NiceGUI element id; the banner's cells are its spans; the leave guard and the two
  watch-out items above; `Not mapped` as the unset option. `test_navigation` and
  `test_spa_shell` take `/settings` as the page NiceGUI still draws. The view's unit
  tests moved to `web/tests/importQueue.test.ts`; `test_upload_byte_cap` tests
  `upload_exceeds_limit` directly (the view's `upload_guard` is gone). `/import` is in
  the accessibility check at phone width too.
- Preview kinds and KAL-CSV-039: the ported `test_transfer_detection.py` passes with
  the numbers stored at parse time; no test depends on a batch learning a number.

- Follow-up on the critic's findings: a file sent to be imported (`sentToImport`),
  importing or done is never parsed again, so a change after a run cannot import
  it into a second account; a file the importer failed to read still parses again
  under a new format or mapping. An import bumps the file's question counter, so a
  parse sent before it is dropped when it answers, and Import is not offered while
  a parse of a ready file is on its way (`parsing`).
- A drop is parsed one file after another, in drop order, so a later file inherits
  from the earlier ones of the same drop; the files still being parsed count
  against `max_files`. A large drop takes longer than the parallel parse did.
- The transfer review shows the server's words in the panel when it refuses the
  suggestions or Link all (the 800-day span).
- KAL-CSV-045 (row cap, the test reads `max_rows` from GET /imports/profiles) and
  KAL-CSV-046 (an mBank number two accounts match) are new; the watch-out test
  covers KAL-CSV-046.

### Coordinator notes

- 2026-12-30: the API makes two parse crashes of wave A reachable from any upload, as a
  500. They are fixed here: a mapping that names a column past the last one is a file
  error that asks for the mapping again, and the missing fields of a short record read
  as empty cells (a record without an amount is skipped, like an empty amount cell).
  Their `# Today:` tests now pin the fixed answers; the chores are ticked, with the
  transfer pair one (W1 pinned the idempotent accept).
- 2026-12-30: both upload routes now declare their raw body (`openapi_extra`, as the
  institution logo does), so `queuedFile.ts` passes `sendFile` to the typed client
  without the untyped `object` W2 noted. Two chores of wave A are ticked, as the SPA
  page fixes them (W2 notes): the ambiguous mBank number warns, and a bulk account no
  longer moves a file off the account its number found. Two new chores: the preview
  helper left without a caller, and harness files that still name the deleted view
  (protected, for a maintainer session).
- 2026-12-30, walking the page on the trial app: a file refused as already imported
  showed "Import again" only on its queue row in Upload, while the run ends on the
  summary. The summary now offers it beside the failed file too. The refusal is new on
  the page (open question 1), so it gets a scenario, KAL-CSV-044, with an e2e test.
- 2026-12-30, assertions the gate saw removed from existing tests (rule 4), and why:
  - `tests/unit/views/test_import_mapping_badges.py` tested `mapping_section.py`, deleted
    with the view. Its claims moved to `web/tests/importColumns.test.ts` against the same
    rules, now in `web/src/screens/import/columns.ts`: a short cell trimmed, a long one cut
    to 32 characters with an ellipsis, "1: Data", "3: Column 3" for a blank header, "1
    row" and "1 245 rows". The picker and the sample share `columnLabel`, which replaces
    the test that they agree.
  - `tests/integration/test_upload_byte_cap.py` called the view's `upload_exceeds_cap`
    through a fake NiceGUI upload. The same five assertions now call the service's
    `upload_exceeds_limit` with the size, with the same literals.
  - `tests/e2e/test_csv_import.py`: the check that the format switcher was redrawn waited
    for a new NiceGUI element id, which a Vue page does not change; the test now waits
    until the Target account picker holds the account chosen.
  - `tests/e2e/test_import_leave_guard.py`: a sidebar link is now a route change, so the
    test asserts the page's own dialog for it and the browser's prompt for a reload; the
    URL and the two queued files are still asserted after Cancel (KAL-CSV-042 reworded).
- 2026-12-30: the gate failed twice on `test_page_shell`'s language test: Quasar's
  English pack sets `<html lang="en-US">` on install, over the server's "en", in some
  runs only. Not import work, but it blocked the plan, so `web/src/app.ts` now tells
  Quasar to leave the attribute alone (`lang.noHtmlAttrs`), in a commit of its own.
- 2026-12-31: `web/tests/app.test.ts` now pins the page-language fix: the app starts
  on an English session and `<html lang>` stays "en". The test fails with
  `noHtmlAttrs` removed (Quasar writes "en-US") and passes with it. The batch-account
  rule W2 changed gets its scenario, KAL-CSV-047, covered by
  `test_bulk_account_change_after_a_statement_number_match`.
- 2026-12-31: two more scenario lines the critic asked for. KAL-SEC-004 now says a file
  without an accepted extension is refused before it is parsed (the 422
  `unsupported_file_type` both upload routes answer, tested in
  `test_parse_refuses_what_the_server_does_not_read`). KAL-CSV-046 says a batch account
  sent with an ambiguous statement stays the file's account, pinned in
  `test_parse_reports_a_number_two_accounts_carry`.

## Implementation

Landed on 2026-12-31 (PR #599).

| SHA | Author | Date | Message |
|---|---|---|---|
| `3479d34d` | Dawid Adamski | 2026-12-31 | Merge pull request #599 from DawidAdamski/plan/spa-import-wave-b |

**Files changed:**
- docs/architecture/screen-inventory.md
- docs/architecture/screens/import.md
- docs/bdd.md
- docs/design/restyle/fidelity/2d.md
- docs/harness/runs/spa-import-wave-b.jsonl
- docs/plans/README.md
- docs/plans/chores.md
- docs/plans/spa-import-wave-b.md
- scripts/export_web.py
- src/kaleta/api/v1/imports.py
- src/kaleta/api/v1/transfer_pairs.py
- src/kaleta/auth/session.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/main.py
- src/kaleta/schemas/account.py
- src/kaleta/schemas/auth.py
- src/kaleta/schemas/imports.py
- src/kaleta/schemas/transfer_pair.py
- src/kaleta/services/account_service.py
- src/kaleta/services/import_pipeline.py
- src/kaleta/services/import_preferences.py
- src/kaleta/services/import_profiles.py
- src/kaleta/services/import_service.py
- src/kaleta/services/transaction_service.py
- src/kaleta/spa.py
- src/kaleta/views/__init__.py
- src/kaleta/views/import_view/__init__.py
- src/kaleta/views/import_view/constants.py
- src/kaleta/views/import_view/coverage_section.py
- src/kaleta/views/import_view/mapping_section.py
- src/kaleta/views/import_view/metadata_section.py
- src/kaleta/views/import_view/page.py
- src/kaleta/views/import_view/preview_section.py
- src/kaleta/views/import_view/profile_section.py
- src/kaleta/views/import_view/queue_section.py
- src/kaleta/views/import_view/settings_section.py
- src/kaleta/views/import_view/state.py
- src/kaleta/views/import_view/step_indicator.py
- src/kaleta/views/import_view/summary_section.py
- src/kaleta/views/import_view/transfer_section.py
- src/kaleta/views/import_view/upload_guard.py
- src/kaleta/views/import_view/upload_section.py
- src/kaleta/views/import_view/wizard.py
- src/kaleta/views/theme.py
- tests/e2e/test_accessibility.py
- tests/e2e/test_csv_import.py
- tests/e2e/test_import_dark_mode.py
- tests/e2e/test_import_leave_guard.py
- tests/e2e/test_import_watch_out.py
- tests/e2e/test_navigation.py
- tests/e2e/test_spa_shell.py
- tests/integration/test_api_import_page.py
- tests/integration/test_api_imports.py
- tests/integration/test_api_transfer_pairs.py
- tests/integration/test_session_writes.py
- tests/integration/test_upload_byte_cap.py
- tests/unit/schemas/test_import_schemas.py
- tests/unit/services/test_import_parse_csv.py
- tests/unit/views/test_import_mapping_badges.py
- tests/unit/views/test_import_preview_amounts.py
- tests/unit/views/test_import_queue_state.py
- tests/unit/views/test_import_wizard_step.py
- web/src/app.ts
- web/src/generated/api.d.ts
- web/src/generated/shared.ts
- web/src/generated/theme.css
- web/src/screens.ts
- web/src/screens/import/ConfirmStep.vue
- web/src/screens/import/CoveragePanel.vue
- web/src/screens/import/FormatStep.vue
- web/src/screens/import/ImportScreen.vue
- web/src/screens/import/MappingStep.vue
- web/src/screens/import/PreviewStep.vue
- web/src/screens/import/QueueRow.vue
- web/src/screens/import/SettingsStep.vue
- web/src/screens/import/StepLine.vue
- web/src/screens/import/TransferReview.vue
- web/src/screens/import/UploadStep.vue
- web/src/screens/import/WizardFooter.vue
- web/src/screens/import/columns.ts
- web/src/screens/import/options.ts
- web/src/screens/import/queue.ts
- web/src/screens/import/queuedFile.ts
- web/src/screens/import/wizard.ts
- web/tests/accounts.test.ts
- web/tests/app.test.ts
- web/tests/dashboardActivity.test.ts
- web/tests/importColumns.test.ts
- web/tests/importQueue.test.ts
- web/tests/importTransfers.test.ts
- web/tests/support.ts

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
