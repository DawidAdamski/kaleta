---
plan_id: e2e-order-independence
title: E2e tests pass in any file order and on four workers
area: tests / e2e
effort: medium
status: archived
archived_at: 2026-12-15
roadmap_ref: ../../roadmap.md#5-engineering-hygiene
---

# E2e tests pass in any file order and on four workers

## Intent
The e2e suite is the slowest part of `./scripts/verify.sh --e2e`, which the
DoD gate runs on every attempt of a plan that touches `src/kaleta/views/`:
12–15 min of about 20 (348 tests, one worker). It already runs under
pytest-xdist without code changes, one app and one database per worker. On
2026-12-15 one run of `pytest tests/e2e -n 4 --dist loadfile` took 3 min 45 s
and peaked at 22 % of the test database's tmpfs. Four tests failed, and each
passed when its file ran alone. Some depend on data other files left in the
shared family; a fixed alphabetical order hides that today. One may be a
product bug the order hides (see `/import` below). This plan makes the suite
independent of file order, so `verify-parallel-e2e` can switch the gate to
four workers without trading a faster gate for a flakier one.

## Scope
Covers:
- **Diagnosis first, for each failure.** Run
  `uv run pytest tests/e2e -n 4 --dist loadfile -v -rfE` and, for each
  failing test, record in Implementation notes: the failure message, and the
  files that ran before it on the same `[gwN]` worker. Replay that worker's
  file sequence serially (`-p no:xdist -p no:rerunfailures`) and bisect to the
  culprit file. If the serial replay passes, it is a load or timing failure,
  not an order failure: record it and treat it separately (a timeout raised
  without a reason is green-washing, Working Agreement §4).
- **`/import` accessibility** (`test_accessibility.py::test_main_page_has_no_new_accessibility_problem[/import]`):
  the orange "Needs attention" badge appears for any stale account or an
  account with no transactions (`views/import_view/coverage_section.py`).
  Many files leave such accounts behind, so cleaning up one file cannot make
  the test order-independent, and the axe baseline is checked both ways, so
  an allowlist entry fails whenever the badge is absent. Fix the badge's
  contrast (the `.props(...)` of the badge in `coverage_section.py`), which
  `docs/plans/chores.md` already calls a real contrast problem. Then the test
  passes with or without the badge. Cleanup in `test_import_leave_guard.py`
  is optional hygiene.
- **`test_dashboard_mobile.py`** (two tests): the reviewers point at shared
  NiceGUI user storage (the hero checkbox) and at `rows.first` picking
  another file's row. Confirm by the diagnosis above. A page that scrolls
  sideways at 390 px may be a real overflow: name the overflowing element in
  the notes before changing any assertion, and if the overflow is in the
  product, fix the view and keep the assertion.
- **`test_categories.py::test_categories_page_renders_subscription_tree`**:
  it seeds nothing and asserts the "Monthly" and "Yearly" children, which
  `CategoryService` now prunes when nothing references them (new trees get
  the purpose children). Decide what KAL-CAT-011 should assert today
  (likely the Subscriptions root and its purpose children), update the
  scenario in `docs/bdd.md`, and record the decision. Do not seed "Monthly"
  or "Yearly" only to make the old assertion pass.
- **Isolation for whole-page tests.** Tests that inspect the whole page
  (axe, layout, user storage, the default category tree) get an opt-in,
  module-scoped `fresh_family` fixture in `tests/e2e/conftest.py`: its own
  family and login in the worker's app. Tests that assert on rows keep using
  their own names in the shared family. Record the cost of creating a family
  (seconds per module) in the notes.
- **The Wise QIF rerun.** The rerun of
  `test_csv_import.py::test_wise_qif_currency_from_name_blocks_the_wrong_account`
  died on `seed_category` with 409, which hid the first error; its
  `seed_account("Wise PLN Guard")` would also create a second account of the
  same name, and `count_transactions(account_id)` would check the wrong one.
  Give the account and both categories a per-attempt suffix (the uuid
  pattern of `test_import_leave_guard.py`). Only this test is in scope; the
  other fixed-name seeds stay as they are. Reruns still happen only for the
  flake signatures in `tests/e2e/conftest.py` (`only_rerun`); this plan does
  not widen them.
- Source changes are allowed only for the badge contrast and for an overflow
  the diagnosis proves to be in the product. Anything else under `src/`:
  `scripts/plan_goal.sh block`.

Does not cover:
- `scripts/verify.sh` and the gate (protected; plan `verify-parallel-e2e`).
- Modules whose tests run in order inside one file or share a module-scoped
  app (`test_tenant_signup.py`, `test_encryption_unlock.py`,
  `test_self_hosted_first_run.py`, `test_auth.py`, `test_household.py`,
  `test_instance_admin.py`, `test_demo_banner.py`): `--dist loadfile` keeps a
  file on one worker, which they need. No change.
- Other fixed-name seeds (about 146 `seed_category` calls in 40 files).
- Running the full e2e suite in CI.

## Acceptance criteria
- `uv run pytest tests/e2e -n 4 --dist loadfile -q -rR`
- `[manual]` One culprit-first reproduction per order failure, found by the
  diagnosis, that fails on `main` and passes after the fix (for example
  `uv run pytest tests/e2e/<culprit>.py tests/e2e/<victim>.py -q -p no:rerunfailures`).
  Paste each command and both results into Implementation notes.
- `[manual]` Three consecutive green runs of
  `uv run pytest tests/e2e -n 4 --dist loadfile -q -rR`, each with its
  rerun count, recorded in Implementation notes.
- `[manual]` One serial run in reverse file order passes:
  `uv run pytest $(ls tests/e2e/test_*.py | sort -r) -q`. Record it.

Gate budget: the gate runs the criterion above (about 4 min) and its own
`verify.sh --e2e`, serial until `verify-parallel-e2e` lands (about 20 min,
because the badge fix changes a view). That is about 24 min against the
Stop hook's 30 min. The serial and reverse-order runs are `[manual]` for
that reason.

## Touchpoints
- Modify `src/kaleta/views/import_view/coverage_section.py` (badge contrast)
- Modify `tests/e2e/conftest.py` (`fresh_family` fixture)
- Modify `tests/e2e/test_accessibility.py`, `tests/e2e/test_dashboard_mobile.py`,
  `tests/e2e/test_categories.py`, `tests/e2e/test_csv_import.py`
- Modify the culprit files the diagnosis names (list them here when known)
- Modify `docs/bdd.md` (KAL-CAT-011)
- Modify `docs/plans/chores.md`: tick the `/import` accessibility entry
  (badge and leave-guard) and the Wise QIF entry
- Modify `docs/plans/README.md` (plans index)

## Open questions
- Is a `fresh_family` per module too slow? Default: use it only in the
  whole-page tests listed above; if creating a family costs more than about
  5 s, record it and use it in fewer modules.

## Implementation notes
**Diagnosis.** A first run on this branch
(`uv run pytest tests/e2e -n 4 --dist loadfile -v -rfE -p no:rerunfailures`,
214 s) failed four tests. A different set from the 2026-12-15 measurement:
`test_navigation.py` failed instead of `test_dashboard_mobile.py`. Each
failure was mapped to the files that ran before it on its `[gwN]` worker,
then reproduced culprit-first in one serial run. All five were order failures;
none was a load or timing failure.

| Victim | Culprit (ran earlier) | Cause | Fix | Reproduction: before → after |
|---|---|---|---|---|
| `test_accessibility.py` `/import` | `test_planned_transactions.py` (any file leaving an account without recent transactions) | The "Needs attention" badge, Quasar orange, fails AA contrast (axe `color-contrast`). | Product: the badge wears the theme's warning token (`STALE_BADGE`, `--k-warning`). | `uv run pytest tests/e2e/test_planned_transactions.py tests/e2e/test_accessibility.py -q -p no:rerunfailures -k 'not upcoming and not post_due and not drift and not sheet and not overdue and not subscription'`: 1 failed → 23 passed |
| `test_navigation.py` (rail names, keyboard group) | `test_transactions.py::test_a_rows_actions_are_in_reach_without_scrolling_sideways` | The drawer width (`sidebar_mini`) is a stored preference of the login the suite shares. The reach test narrowed it and never put it back. | Tests: navigation tests open the drawer wide first, and the reach test restores the width in a `finally`. | `uv run pytest tests/e2e/test_transactions.py::test_a_rows_actions_are_in_reach_without_scrolling_sideways tests/e2e/test_navigation.py -q -p no:rerunfailures`: 1 failed → 10 passed (also 10 passed with the navigation fix alone) |
| `test_categories.py` (KAL-CAT-011) | `test_subscriptions.py` (any visit to `/wizard/subscriptions`) | That page files the purpose children and retires "Monthly" and "Yearly", which the test asserted. | Test and scenario: open the Subscriptions page first, then assert the root, "Streaming", "Other", and that "Monthly" is gone. Nothing seeded to keep the old assertion. | `uv run pytest tests/e2e/test_subscriptions.py tests/e2e/test_categories.py -q -p no:rerunfailures`: 1 failed → 9 passed. The new test also passes alone. |
| `test_dashboard_mobile.py` (stacks into bands, redraws widgets) | `test_transactions.py` (seeds "Mieszkanie, media, czynsz i inne oplaty stale miesieczne Reach E2E") | Product overflow, named before any change. A probe found the overflowing element, `.k-tx-meta.truncate` in the phone's Latest rows (right edge 410 px): `ui.column` sizes children to their content, so `truncate` never applied. | Product: the labels take `w-full`. A new KAL-DSH-007 test seeds a long category name itself; it fails without the fix and passes with it. | `uv run pytest tests/e2e/test_transactions.py tests/e2e/test_dashboard_mobile.py -q -p no:rerunfailures`: 2 failed → 24 passed |
| Wise QIF rerun (`test_csv_import.py`) | its own first attempt | 409 on `seed_category`, and a second same-named account. | Tests: per-attempt uuid suffix on the account and both categories. | Not reproduced: pytest deduplicates a repeated node id, and `pytest-repeat` is not installed. |

**Isolation fixture not built (decision).** The Scope offered an opt-in
`fresh_family` fixture for whole-page tests. The diagnosis did not need it:
- two of the whole-page failures were product bugs (badge contrast, phone
  overflow), which a fresh family would have hidden;
- the third was a stale assumption about the default tree;
- the fourth was a preference a test left behind.

An unused fixture would be dead code, so none was added. The Open question
("too slow?") is moot.

**Leave-guard cleanup not done.** The Scope called it optional. Many files
leave stale accounts behind, so cleaning up one would not have made the test
independent of file order. The badge fix does.

**Second round: reverse order.** The `[manual]` serial run in reverse file
order (one app, so every file before a test shares its family) failed 7 tests
that four workers had not shown. Reproduced through the reverse-order subset
that ends at each victim, with `-p no:rerunfailures`:

| Victim | Cause | Fix |
|---|---|---|
| `test_csv_import.py`: three Wise tests | `pick_open_menu_option` gave up after 40 scroll steps (about 180 options), and after the whole suite the account select holds more. | Tests: the helper scans until the list stops moving, capped at 1000 steps. |
| `test_forecast.py::test_run_forecast_all_accounts` | A remembered account opens the menu scrolled to it, so the virtual list had not rendered "All Accounts" at the top. | Tests: `_choose` goes through `pick_open_menu_option`, which starts from the top. |
| `test_planned_transactions.py::test_post_due_from_planned_list` | The ledger pages by 50 rows; with 516 rows the 5-day-old posted row was not on page one. | Tests: search the ledger for it. |
| `test_subscriptions.py::test_track_detected_recurring_payment_as_subscription` | The 409 in the log came from the rerun. The first error was a strict-mode violation: `.q-card` with the payee's text is the card around every detected candidate, and it held four Track buttons. | Tests: click Track in the candidate's own row. Subset ending at it: 1 failed → 55 passed. |
| `test_accessibility.py` `/` | Product: the actions banner's "+N more", faded to 80 % on the accent, fails AA contrast. It shows only past twelve actions. | Product: the banner's ink (`ON_ACCENT`). |

**Regression tests for the two contrast fixes.** Two tests in
`test_accessibility.py` seed what the element needs and clean up after
themselves, so neither check depends on what other files left:
- an account with no transactions, for the "Needs attention" badge;
- thirteen overdue loans, for "+N more".

Each fails on the old code (axe `color-contrast`) and passes on the new.

**Final evidence, on the last commit:**

| Run | Result | Time | Reruns | tmpfs before the run |
|---|---|---|---|---|
| Reverse file order, serial, `-rfER`, fresh database | 351 passed | 479 s | 0 | — |
| `-n 4 --dist loadfile -rfER`, run 1, fresh database | 351 passed | 195 s | 0 | 3 % |
| `-n 4 --dist loadfile -rfER`, run 2 | 351 passed | 177 s | 0 | 17 % |
| `-n 4 --dist loadfile -rfER`, run 3 | 351 passed | 176 s | 0 | 21 % |

Before the dashboard and second-round fixes, three earlier runs on four
workers had also passed (348 passed in 230 s, 204 s and 207 s, no reruns).
The dashboard pair had not landed on the culprit's worker in those runs.

## Implementation (filled by plan-archiver)

## Implementation

Landed on 2026-12-15 (PR #526).

| SHA | Author | Date | Message |
|---|---|---|---|
| `cdf6386c` | Dawid Adamski | 2026-12-15 | Merge pull request #526 from DawidAdamski/plan/e2e-order-independence |

**Files changed:**
- docs/bdd.md
- docs/harness/runs/e2e-order-independence.jsonl
- docs/plans/chores.md
- docs/plans/e2e-order-independence.md
- src/kaleta/views/dashboard_widgets/recent_transactions.py
- src/kaleta/views/dashboard_widgets/wizard_actions.py
- src/kaleta/views/import_view/coverage_section.py
- src/kaleta/views/theme.py
- tests/e2e/ledger.py
- tests/e2e/test_accessibility.py
- tests/e2e/test_categories.py
- tests/e2e/test_csv_import.py
- tests/e2e/test_dashboard_mobile.py
- tests/e2e/test_forecast.py
- tests/e2e/test_navigation.py
- tests/e2e/test_planned_transactions.py
- tests/e2e/test_subscriptions.py
- tests/e2e/test_transactions.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
