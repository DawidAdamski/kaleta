---
plan_id: spa-insight-wave-d
title: Port the insight screens, wave D (the report builder)
area: frontend
effort: large
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Port the insight screens, wave D (the report builder)

Parent: [spa-screens-insight](spa-screens-insight.md). Decision:
[ADR-42](../adr/042-vue-spa-replaces-nicegui.md). Method:
`docs/architecture/porting-a-screen.md`. Inventory:
`docs/architecture/screens/insight.md#page-reports-builder`.

## Intent

The report builder (`/reports/builder`, artboard `3e`) moves to the Vue SPA over
`/api/v1`: the clickable query sentence (measure, grouping, second dimension, types,
period, top N, derived columns), the account and category filters, the result as
ranked rows, line, pie, donut, table or pivot, and the saved reports of the left
rail (save, open, delete). Its rules move into a typed `ReportConfig` schema and
`SavedReportService`; the NiceGUI view package `views/reports/` is deleted, and its
end-to-end tests are ported. This is the last insight screen.

## Lanes

Two lanes, one after the other, because the page is built on the API's contract:

- **W1 API**: a Pydantic `ReportConfig` schema with the defaults and every rule the
  inventory lists under "Rules to move out of the view" (non-blank trimmed name,
  at least one type, top N 0 to 100, the second dimension unlike the grouping, the
  chart's fallback to bar, the time axis that change and moving average need, the
  `all periods` rule of a trend); `POST /api/v1/reports/builder/run` (a config in,
  a typed result out: rows with typed labels instead of the NUL sentinels, shares,
  a nullable total, a pivot's grand total, the derived columns, and the options
  metadata the page draws from: which charts and columns the query allows);
  `GET/POST /api/v1/reports/saved`, `GET/DELETE /api/v1/reports/saved/{id}` (404 on
  an unknown id). Saved configs written by older versions still load (KAL-RPT-007).
  Integration tests for each route, a refused config, another family's id and no
  session.
- **W2 page**: the Vue page built from artboard `3e`, on W1's API. The sentence keeps
  its menus, drag and keyboard paths (KAL-RPT-001, KAL-UIX-011); the result keeps
  the config that ran, so an unrun edit never relabels it. The old view is deleted
  and `tests/e2e/test_reports_builder.py` and `test_pointer_only_controls.py` are
  ported. KAL-RPT-012's coverage, today an integration test of the view
  (`tests/integration/test_reports_i18n_display.py`), is rebuilt on the SPA.

W2 starts when W1 is merged into the plan branch.

## Scope

- In: the page and its API above; the rules moved into schemas and services; the
  view deleted; its tests ported; characterisation e2e tests first where the
  inventory found none (real amounts of a run, not only labels).
- Not in scope: editing a saved report in place (the page never had it); new
  measures, groupings or charts; the canned reports (wave A).

## Acceptance criteria

- `test ! -e src/kaleta/views/reports`
- `uv run python scripts/restyle_fidelity.py check 3e`
- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- [manual] The owner tries the report builder on the trial app and accepts its look
  and behaviour.

## BDD

KAL-RPT-001 to 012 and KAL-UIX-011 keep their ids and meaning. New scenarios start
at KAL-RPT-017: a refused config is shown at its part of the sentence; deleting a
saved report another tab deleted first; a result keeps the query that ran. Each is
tagged `@automated` when its test passes.

## Open questions

- Run on every edit or on the Run button? Default: the Run button, as today; opening
  a saved report runs it at once.
- Amounts: Default: the member's currency from `GET /session`, through `money.ts`.
- Labels: Default: the run response gives each label a kind (`category`,
  `uncategorised`, `no_institution`, `other`, `weekday`, `type`, `text`) and a value;
  the page translates the kinds.
- A run error: Default: the API error envelope, shown at the part of the sentence its
  `field` names; never the raw exception text.
- The category filter offers expense categories only, whatever types are chosen.
  Default: kept, from `GET /categories/?type=expense`, with the "Parent → Child"
  labels built by the API (an `option_label` field) rather than in the page.
- A custom period with an invalid date: Default: refused by the schema with 422.

## Implementation notes

(each lane writes under its own heading)
