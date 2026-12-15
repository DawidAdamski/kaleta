---
plan_id: e2e-order-independence
title: E2e tests pass in any file order and on four workers
area: tests / e2e
effort: medium
status: draft
roadmap_ref: ../roadmap.md#5-engineering-hygiene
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
Filled in as work progresses.

## Implementation (filled by plan-archiver)
