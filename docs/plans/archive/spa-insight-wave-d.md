---
plan_id: spa-insight-wave-d
title: Port the insight screens, wave D (the report builder)
area: frontend
effort: large
status: archived
archived_at: 2026-12-30
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# Port the insight screens, wave D (the report builder)

Parent: [spa-screens-insight](../spa-screens-insight.md). Decision:
[ADR-42](../../adr/042-vue-spa-replaces-nicegui.md). Method:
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

### Lane W1 notes

- Routes in `api/v1/report_builder.py`: `POST /reports/builder/run`,
  `POST /reports/builder/options`, `GET/POST /reports/saved`,
  `GET/DELETE /reports/saved/{id}` (404 with `reports.err_not_found`).
- `ReportConfigSchema` (`schemas/report.py`) is the request and the stored form. The
  engine still runs on the `ReportConfig` dataclass, built from the schema's JSON dump;
  replacing it would have broken the NiceGUI view and the engine tests that build
  configs the schema refuses. The chart and column rules and the query's vocabulary
  now live in `schemas/report.py`; the service re-exports the names its callers read.
- Options metadata also has its own route, `/builder/options`, because the page must
  grey out charts and columns, and read "all periods", before a run. It takes a draft:
  choosing the grouping the second dimension had clears the second dimension there,
  where run and save refuse it at `series` (`reports.err_series_same`).
- Labels: kinds as the open question's default. `category` is a category's name;
  account and institution names, months and years are `text`; a missing account
  stays `text` "—", a missing weekday `text` "?", as before.
- Amounts are strings to the grosz (count too, as "3.00"); shares and percent changes
  are numbers. One-dimensional rows always carry `share`; pivot cells carry share and
  rank only when the column was asked for.
- Old stored configs are read leniently (`SavedReportService.stored_config`): unknown
  values get their defaults, no type means every type (what the engine did), `top_n`
  null means 0 and above 100 means 100, an invalid date is dropped, the series equal
  to the grouping is dropped, broken JSON is a new report's query.
- Not added: a refusal for `date_from` after `date_to` (it runs and finds nothing,
  as before). The two other gaps of the inventory were closed earlier:
  `GET /categories/options?type=expense` gives the `Parent → Child` labels, and
  `GET /transactions/?page_size=1` gives the ledger's count in `total`.

### Lane W2 notes

- The page is `web/src/screens/reports/builder/`. The query being edited and the
  answer are kept apart: each edit asks `POST /builder/options` (the sentence shows the
  change at once, a refusal takes it back and stands under the sentence at its part);
  only Run calls `/builder/run`, and the result keeps the query that ran, with a line
  when the sentence has moved on (KAL-RPT-021). The chart picked redraws the last
  result when the query that ran allows it, as the old page did.
- Run stays a button (the plan's default), at the end of the chart row under the rule:
  the artboard's title row has Export CSV and Save report only. Export CSV writes the
  last result (KAL-RPT-024); the artboard draws it and the old page had none.
- Refusals the page can now meet: unticking the only type, a typed limit over 100. The
  old page kept the last type silently and clamped the limit.
- API added: the run answers with `date_from`/`date_to` (the days it covered, for the
  title "Expenses by category, January – December 2026") and `transactions` (how many it
  took in, for the eyebrow "… transactions in scope"; before the first run the eyebrow
  still counts the ledger, KAL-RPT-003).
- Words from the artboard: the sentence reads "Sum of amount", "expenses", "this year";
  the rail "Sum" and "Type"; the filters "Filter accounts"; "Save report". The two
  unused optional parts wait beside the filters as "+ Breakdown" and "+ Columns" and move
  into the sentence once used, so a new report's sentence keeps to one line at 1360px.
- Type: the sentence (15px/2), the limit (14px mono) and the rail rows set their type in
  theme classes (`k-sentence`, `k-slot--figure`, `k-rail-row`), beside the builder's
  other classes in `views/theme.py`; no component sets type.
- On a phone the rail goes above the sentence, its fields in rows; the old page was
  318px wider than a 390px screen. Bars keep a narrower track there.
- A saved report another tab deleted: the 404's message is shown and the rail read
  again (KAL-RPT-022). A double click deletes once.
- KAL-RPT-012 is rebuilt on the SPA in a Polish browser (measure header, weekday, type,
  "Pozostałe"); the uncategorised bucket's word is checked in `web/tests/reportBuilder.test.ts`.
- The line chart's dashed moving average and the stacked bars are asserted on the chart's
  options in the web tests; the e2e tests see that a chart is drawn.

### Coordinator notes

- **Order.** W1 (API) merged first, then W2 (page) on top, both fast-forward; no
  conflicts. W2 added `date_from`, `date_to` and `transactions` to the run's answer,
  with integration tests, for the result title and the eyebrow.
- **Lint.** Four lines of W1's `test_api_report_builder.py` were over 100 characters;
  `ruff format` wrapped them.
- **Leftovers removed.** The helpers only the NiceGUI builder used
  (`chart_type_icon`, `report_config_from_builder_state`, `build_report_table_data`,
  `ReportTableData`) and their three unit tests went; the engine's own tests stay.
  `views/reports_canned/` (only `scaffold.py`, read by one unit test of its own
  helper) went with that test, and three keys nobody reads
  (`reports_lib.net_worth_statement`, `_desc`, `reports.chart_title`) left both
  locales; the wave B chore that waited for this wave is ticked.
- **Chores.** The builder's theme constants, a stale docstring and two calibration
  cases under `tests/harness/` that name the deleted view (protected), and the
  unrefused `date_from` after `date_to`.
- **Rewritten e2e assertions.** `tests/e2e/test_reports_builder.py` lost its
  NiceGUI checks: `_slot_text` against the old copy ("Total Amount", "by …",
  "Expense", "This Year", "with …"), `.nicegui-echart`, and `_slots(...).nth()`.
  Each one has a successor on the SPA, found by `data-slot`: the artboard's copy
  ("Sum of amount", "Breakdown", "expenses", "this year", "Columns"), `.spa-chart`
  for the chart (absent before a run, visible after; the moving average named in
  its `aria-label`), and new checks on the result rows, the total and the eyebrow.
  The chart's options (dashed average, stacked bars) are asserted in vitest.
- **KAL-RPT-012.** Its coverage moved from the deleted
  `tests/integration/test_reports_i18n_display.py`, which read labels out of the
  NiceGUI view, to the SPA test in `test_reports_builder.py` (the section "The page
  on the API"), which reads them on the page.
- **MFA test.** The gate's first run failed `test_mfa.py`: clearing cookies under
  the live SPA dashboard made its widgets answer 401 and the page left for
  `/login?redirect_to=/` by itself, aborting the next goto. The test now leaves for
  `about:blank` first.

## Implementation

Landed on 2026-12-30 (PR #595).

| SHA | Author | Date | Message |
|---|---|---|---|
| `572abcf1` | Dawid Adamski | 2026-12-30 | Merge pull request #595 from DawidAdamski/plan/spa-insight-wave-d |

**Files changed:**
- docs/architecture/screen-inventory.md
- docs/bdd.md
- docs/design/restyle/fidelity/3e.md
- docs/harness/runs/spa-insight-wave-d.jsonl
- docs/plans/README.md
- docs/plans/chores.md
- docs/plans/spa-insight-wave-d.md
- src/kaleta/api/v1/__init__.py
- src/kaleta/api/v1/report_builder.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/main.py
- src/kaleta/schemas/report.py
- src/kaleta/services/report_answer.py
- src/kaleta/services/saved_report_service.py
- src/kaleta/spa.py
- src/kaleta/views/reports/__init__.py
- src/kaleta/views/reports/chart_options.py
- src/kaleta/views/reports/chart_zone.py
- src/kaleta/views/reports/config_zone.py
- src/kaleta/views/reports/constants.py
- src/kaleta/views/reports/page.py
- src/kaleta/views/reports/palette.py
- src/kaleta/views/reports/sentence.py
- src/kaleta/views/reports_canned/__init__.py
- src/kaleta/views/reports_canned/scaffold.py
- src/kaleta/views/theme.py
- tests/e2e/seed_helpers.py
- tests/e2e/test_accessibility.py
- tests/e2e/test_mfa.py
- tests/e2e/test_pointer_only_controls.py
- tests/e2e/test_reports_builder.py
- tests/integration/test_api_report_builder.py
- tests/integration/test_reports_i18n_display.py
- tests/unit/services/test_report_answer.py
- tests/unit/services/test_saved_report_service.py
- tests/unit/views/test_canned_report_dates.py
- tests/unit/views/test_reports_chart_options.py
- tests/unit/views/test_reports_sentence.py
- web/src/generated/api.d.ts
- web/src/generated/shared.ts
- web/src/generated/theme.css
- web/src/screens.ts
- web/src/screens/reports/builder/BuilderRail.vue
- web/src/screens/reports/builder/BuilderResult.vue
- web/src/screens/reports/builder/ListFilter.vue
- web/src/screens/reports/builder/QuerySentence.vue
- web/src/screens/reports/builder/ReportBuilderScreen.vue
- web/src/screens/reports/builder/SaveReportDialog.vue
- web/src/screens/reports/builder/SentenceSlot.vue
- web/src/screens/reports/builder/builderChart.ts
- web/src/screens/reports/builder/builderText.ts
- web/src/screens/reports/builder/dragField.ts
- web/tests/reportBuilder.test.ts

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
