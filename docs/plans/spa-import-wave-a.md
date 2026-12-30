---
plan_id: spa-import-wave-a
title: Prepare the import screen for the port, wave A (tests and rules)
area: backend
effort: large
status: in-progress
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Prepare the import screen for the port, wave A (tests and rules)

Parent: [spa-screens-import](spa-screens-import.md). Decision:
[ADR-42](../adr/042-vue-spa-replaces-nicegui.md). Method:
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
