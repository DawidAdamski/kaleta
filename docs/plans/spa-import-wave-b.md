---
plan_id: spa-import-wave-b
title: Port the import screen, wave B (the API and the Vue wizard)
area: frontend
effort: large
status: in-progress
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Port the import screen, wave B (the API and the Vue wizard)

Parent: [spa-screens-import](spa-screens-import.md). Decision:
[ADR-42](../adr/042-vue-spa-replaces-nicegui.md). Method:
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
  chores of wave A, except the transfer pair below.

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
