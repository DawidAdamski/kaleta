---
plan_id: spa-import-wave-a
title: Prepare the import screen for the port, wave A (tests and rules)
area: backend
effort: large
status: archived
archived_at: 2026-12-30
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# Prepare the import screen for the port, wave A (tests and rules)

Parent: [spa-screens-import](../spa-screens-import.md). Decision:
[ADR-42](../../adr/042-vue-spa-replaces-nicegui.md). Method:
`docs/architecture/porting-a-screen.md`. Inventory:
`docs/architecture/screens/import.md#page-import`.

## Intent

The import page (`/import`, artboard `2d`) is the largest view left: about 3,100
lines in `views/import_view/`, with `import_page` at a cyclomatic complexity of 147.
Its risk is in its rules, so this wave changes no screen. It pins the flow down with
tests, splits `ImportService.parse_csv`, and moves the rules the inventory lists
under "Rules to move out of the view" into services, where the API of wave B can
reach them. The NiceGUI page keeps working on top of the moved rules, and behaves
as before.

Wave B ports the page: the API, the Vue wizard from artboard `2d`, and the deletion
of `views/import_view/`. The owner decided on 2026-12-30 that the queue of files
stays in the browser: the server parses an upload and keeps nothing, as today
(KAL-CSV-042), because a server-side queue would hold plain-text statements.

## Lanes

Three lanes in parallel, merged into the plan branch in this order:

- **W1 parse**: split `ImportService.parse_csv` into small steps with no change in
  behaviour (the chore of 2026-12-21), with tests that pin its answers first.
  Structured row errors (row number and message key) beside the text ones, so the
  mapping step stops reading `Row N:` out of an English message. A parse status
  (`ok`, `needs_mapping`, `failed`) and the detected mapping beside the current one
  on the parse result.
- **W2 pipeline**: the remaining rules move into `ImportPipeline` and
  `ImportService`, each with unit or integration tests: the order of filling a new
  file's settings (rule, inherited values, bulk account, parse, statement number);
  applying a matched rule; which files the bulk account may change; the file's
  readiness and the reason it waits; importing one file with its remembered rule
  and `last_used_at`; the explicit-account refusal; the transfer review window over
  several runs; the own-account digits of a batch; accounts sorted by activity. The
  view calls the new methods instead of its closures.
- **W3 scenarios**: automate the scenarios the group plan requires before the port:
  KAL-CSV-002, KAL-CSV-003, KAL-CSV-012 and KAL-TRF-004 (`@manual`), KAL-CSV-016
  (`@planned`); characterisation tests for what the inventory lists under "Watch
  out for" (an ambiguous mBank number on upload, settings inherited before the
  first parse, a bulk account after a statement-number match, a format changed by
  hand). A behaviour that is a bug is recorded in `docs/plans/chores.md` and its
  test pins today's behaviour with a comment, never a skip.

## Scope

- In: the tests, the split, and the rules moved into services above; the NiceGUI
  view rewired to them; the inventory's rule list updated.
- Not in scope: any API route or SPA code (wave B); a change a user can see;
  fixing the bugs the characterisation finds (chores); saved import rules in
  Settings (the identity group).

## Acceptance criteria

- `! grep -nE "KAL-(CSV-00[23]|CSV-01[26]|TRF-004) @(manual|planned)" docs/bdd.md`
- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`

## BDD

No new ids: this wave changes no behaviour. KAL-CSV-002, 003, 012, 016 and
KAL-TRF-004 become `@automated` when their tests pass.

## Open questions

- Where do the moved rules live: one new `ImportPreparation` service or methods on
  `ImportPipeline`? Default: methods on `ImportPipeline` and `ImportService`, as the
  inventory names them; a new class only if `ImportPipeline` would pass the size
  limits.
- Does the NiceGUI view have to use every moved rule? Default: yes, so each rule has
  one owner and the old page proves it in the e2e tests until wave B deletes it.

## Touchpoints

- `src/kaleta/services/import_service.py`, `import_pipeline.py`,
  `import_rule_service.py`, `account_service.py`, `src/kaleta/schemas/imports.py`
- `src/kaleta/views/import_view/`
- `tests/unit/services/`, `tests/integration/`, `tests/e2e/`, `docs/bdd.md`
- `docs/architecture/screens/import.md`

## Implementation notes

(filled in as work progresses)

### Lane W1 notes

- `parse_csv` is three steps: read the header, `mapping_problems` (the alias
  path reports only its first gap, an explicit mapping all of them), then
  `CsvRecordReader.read` per record. Pinned first by
  `tests/unit/services/test_import_parse_csv.py`, unchanged by the split.
- Row errors: `RowError(line, message_key, params, message)` on `ImportResult`
  and `ParseQueuedFileResult.row_errors`, beside the old `errors` and
  `error_rows`, which keep their values. Keys `import.row_bad_date`,
  `import.row_bad_amount` (raised by `_parse_date`/`_parse_amount`) and
  `import.row_unreadable`, in en and pl. Only `parse_csv` makes row errors, as
  only it wrote `Row N:` before: QIF, MT940 and XLSX record errors stay file
  errors, as they were prominent before. `file_errors` is `errors` minus the
  row ones. The mapping step renders `file_errors` first, then the row ones
  muted; the two never come together from one parse, so the order is as before.
  `row_error_line` and the view's `message_is_summarised` are gone.
- Status: `ParseQueuedFileResult.status` is a property over `ok` and
  `needs_mapping` (so the two cannot disagree), typed `schemas.imports.ParseStatus`.
- Detected mapping: `ParseQueuedFileResult.detected_mapping` is header
  detection on the generic path, `None` for a bank profile;
  `auto_detected_fields` moved from `mapping_section.py` to `import_service`.
  The view still decides when to take it as `auto_mapping` (only when it sent
  no mapping): that is client state, with rules and inherited mappings.
- `QueuedFile.error_rows` became `row_errors` (state.py, W2's file, 3 lines).
- Characterisation found, pinned with `# Today:` and left for chores: a short
  record raises `AttributeError`; a mapping past the last column (a rule saved
  for a wider file) raises `IndexError`; a headerless file loses its first
  record even with every column mapped.

### Lane W2 notes

- Where the rules live (open question 1): methods on `ImportPipeline` and
  `ImportService`, as the default says. `import_pipeline.py` grew from about 600
  to 900 lines; no new service class. `BatchAccountNumbers` is a small class in
  `import_pipeline.py`, because the batch learns from each `ImportOutcome`.
- The page uses every moved rule (open question 2): `prepare_file`,
  `match_statement_account`, `import_file`, `BatchAccountNumbers`,
  `merge_transfer_windows`, `bulk_account_may_change`, `file_readiness` (through
  `state.current_step` and `settings_block_reason`), `has_mapping_step` (through
  `wizard.steps_for` and the mapping card) and `list_with_activity(ACTIVITY)`.
- The order of a new file is split in two calls on purpose: `prepare_file`
  (rule, inherited values, bulk account, parse) and `match_statement_account`
  (statement number, Remember default). The page queues the file between them,
  as before, so an ambiguous number still raises after the file is in the queue
  (the "Watch out for" item W3 characterises).
- The transfer window of a run merges each done file's
  `ImportOutcome.transfer_window`, not run ids: an `ImportRun` keeps the dates of
  imported rows only, and today's window also spans skipped duplicates. One
  difference: each file's window uses the pairing days read when it was imported,
  where the page used to read them again at each refresh. They differ only if the
  setting changes in another tab between the import and a refresh.
- Accounts by activity: the page now takes `AccountOrder.ACTIVITY` from the
  service. The order is the same, except that accounts with equal dates are
  ordered by `text_key` (the app's Polish alphabet order) where the page used
  `str.lower`. Names in plain or Polish letters order the same; a name with a
  foreign accent (É) can move among accounts with the same last date.
- `prepare_file` reads the inheritance priors before its one session, where the
  page read them after the rule lookup. In a multi-file drop the handlers race
  either way; which earlier file a later one inherits from was not fixed before.
- `import_file` saves and touches the rule in the same session as the import,
  after its commit; the page used three sessions. A rule failure rolls the
  session back and is returned as `rule_error` (the page warns with it, as
  before); the log gets the exception type only, as the text can quote a pattern
  with account digits.
- Not moved, outside this lane's list: the pattern field's write-back of the
  literal file name (`settings_section.py:62`), the client queue store rules
  (new run on a terminal queue, last settings, Import all, double-click guards).

### Lane W3 notes

- Level per scenario. KAL-CSV-002, 003 and 016 are rules, so they are
  integration tests on the services (`tests/integration/test_import_scenarios.py`)
  and survive wave B. KAL-CSV-012 and KAL-TRF-004 are about the page, so they
  are e2e (`test_import_dark_mode.py`, `test_import_transfer_double_accept.py`).
  The watch-out items are e2e in `test_import_watch_out.py`, because they are
  about the order the page calls things in, which W2 moves; the ambiguous
  number also has an integration test on `ImportPipeline.resolve_account`.
- Every statement is written by hand in the test (`tests/e2e/import_wizard.py`
  for e2e), and each e2e test draws its own account number and names, so a
  rerun on the shared e2e database meets nothing from an earlier attempt.
- KAL-CSV-012 measures readability: the WCAG contrast of each banner cell and
  each stat chip against the background actually painted behind it, at least
  4.5:1, in dark and then light mode, in a browser of its own (the theme is
  per browser session). Measured: 6.35 or more.
- KAL-TRF-004 was checked against the bug: with the page's busy guard removed,
  the test fails. Without the guard the second accept does not raise a
  `ConflictError`, as the comment in `page.py` says; it succeeds as well, and
  Quasar folds the two success toasts into one with a "2" badge. The test
  therefore asserts no negative toast and no badge.
- Today's behaviour pinned with `# Today: … (chore)`:
  - an ambiguous mBank number on upload: the `ConflictError` escapes
    `handle_upload` with no message; the file is queued but not drawn until
    the next upload redraws the queue, then shows as ready with no account;
  - settings inherited before the first parse: a second statement with the
    same mBank number gets the first file's categories but not its account;
  - a bulk account after a statement-number match: a later batch choice moves
    the file off the account its own number found;
  - a format changed by hand to mBank: no account-number match, Remember this
    mapping stays ticked.

### Coordinator notes

- **Order.** W1, then W2, then W3 merged into the plan branch. W1 and W2 met in
  `page.py` (one import line each) and `state.py`: `QueuedFile` keeps W1's
  `row_errors` and W2's `transfer_window`, and W2 had dropped the
  `validate_import_readiness` import that the merge brought back (ruff removed it).
  The inventory bullets took each lane's "Moved" text.
- **Merged checks.** The import e2e files (44 tests, W3's new ones included) pass on
  the merged code, so W3's characterisation, written before W1 and W2 landed, holds
  on the moved rules.
- **Chores.** The three parse crashes W1 pinned, the four watch-out behaviours W3
  pinned, and W3's finding that a second accept of a linked transfer pair succeeds
  without the page's guard (to check before wave B drops it).
- **Inventory.** The scenarios line now says they are automated, and the stale
  `row_error_line` left the service-call list.

## Implementation

Landed on 2026-12-30 (PR #597).

| SHA | Author | Date | Message |
|---|---|---|---|
| `abbfb19f` | Dawid Adamski | 2026-12-30 | Merge pull request #597 from DawidAdamski/plan/spa-import-wave-a |

**Files changed:**
- docs/architecture/screens/import.md
- docs/bdd.md
- docs/harness/runs/spa-import-wave-a.jsonl
- docs/plans/README.md
- docs/plans/chores.md
- docs/plans/spa-import-wave-a.md
- docs/plans/spa-screens-import.md
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/schemas/imports.py
- src/kaleta/services/import_pipeline.py
- src/kaleta/services/import_service.py
- src/kaleta/views/import_view/coverage_section.py
- src/kaleta/views/import_view/mapping_section.py
- src/kaleta/views/import_view/page.py
- src/kaleta/views/import_view/state.py
- src/kaleta/views/import_view/wizard.py
- tests/e2e/import_wizard.py
- tests/e2e/test_import_dark_mode.py
- tests/e2e/test_import_transfer_double_accept.py
- tests/e2e/test_import_watch_out.py
- tests/integration/test_import_scenarios.py
- tests/unit/services/test_import_parse_csv.py
- tests/unit/services/test_import_parse_result.py
- tests/unit/services/test_import_queue_rules.py
- tests/unit/views/test_import_mapping_badges.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
