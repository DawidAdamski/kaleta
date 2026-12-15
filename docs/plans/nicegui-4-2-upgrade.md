---
plan_id: nicegui-4-2-upgrade
title: Upgrade NiceGUI 4.1 → 4.2 (number fields round with precision, orjson goes)
area: platform (dependencies, views)
effort: medium
status: draft
depends_on: chore/deps-2026-12-15 (the lockfile bump that holds nicegui at 4.1.0)
roadmap_ref: ../roadmap.md#5-engineering-hygiene
---

# Upgrade NiceGUI 4.1 → 4.2 (number fields round with precision, orjson goes)

## Intent

The dependency update of 2026-12-15 (`chore/deps-2026-12-15`) had to hold NiceGUI at 4.1.0.
With 4.2.0, three cases in `tests/e2e/test_dialog_enter.py` fail: the user types 12.346 into
an amount, presses Enter, and the dialog stays open, because the schema refuses an amount with
three decimals (`decimal_max_places`). A user would see the same error toast.

The cause is a breaking change in 4.2.0 (#6548, #6550, #6582): `ui.number(format=...)` no
longer rounds the stored value, it only formats the displayed one. The release notes say:
"Apps that relied on it for rounding need `precision` in addition, e.g.
`format='%.2f', precision=2`." 41 of Kaleta's 69 `ui.number` fields rely on it.

Staying on 4.1 has a price. 4.2.0 replaces `orjson` with its patched fork `meteorjson`.
`orjson` "has unpatched vulnerabilities reachable through every socket message"
(GHSA-v8r2-w4jh-4x2g, severity high). Every page, the login page included, parses socket
messages from the browser. While Kaleta is held at 4.1, it ships that parser. So this plan
should go first in the queue.

Confirmed on 2026-12-15:
- On a clean `main`, upgrading only `nicegui` in the lock reproduces the three failures.
- The e2e app server starts with `uv run kaleta`, which syncs to `uv.lock`. Installing packages
  with `uv pip install` changes only the test process, so bisect through the lock.
- The rest of the 4.2 lock passed: 343 of 346 e2e, the whole unit and integration suite, and
  mypy (including the new observable-collection annotations).

## Scope

1. **Bump.** Set `"nicegui>=4.2.0,<5"` in `pyproject.toml` and run
   `uv lock --upgrade-package nicegui`. The lock drops `orjson` and adds `meteorjson`. Record in
   Implementation notes every other package the lock moves.
2. **Give every formatted number field a `precision`.** Each `ui.number(..., format=...)`
   without `precision` gets the precision its format implies:

   | format | precision | sites |
   |---|---|---|
   | `%.2f` | 2 | 31 |
   | `%.0f` | 0 | 3 |
   | `%d` | 0 | 5 |
   | `%.6f` | 6 | 2 |

   The sites, as of `main` at `424c8cbe` (line numbers drift, so re-run the survey):

   | File | Sites | Lines and format |
   |---|---|---|
   | `src/kaleta/views/accounts.py` | 2 | 174 %.2f, 252 %.2f |
   | `src/kaleta/views/annual_review.py` | 1 | 298 %.2f |
   | `src/kaleta/views/budget_builder.py` | 3 | 105 %.2f, 167 %.2f, 245 %.2f |
   | `src/kaleta/views/budget_plan/dialogs.py` | 3 | 38 %.2f, 51 %.2f, 62 %.2f |
   | `src/kaleta/views/budgets/dialogs.py` | 2 | 50 %.2f, 86 %.2f |
   | `src/kaleta/views/credit.py` | 9 | 91 %.2f, 96 %.2f, 107 %d, 118 %d, 130 %.2f, 141 %.2f, 272 %.2f, 277 %.2f, 283 %d |
   | `src/kaleta/views/credit_calculator.py` | 4 | 154 %.0f, 161 %.2f, 169 %.0f, 182 %.0f |
   | `src/kaleta/views/forecast.py` | 1 | 468 %.2f |
   | `src/kaleta/views/gifts.py` | 1 | 225 %.2f |
   | `src/kaleta/views/irregular_fund.py` | 2 | 139 %.2f, 250 %.2f |
   | `src/kaleta/views/personal_loans/dialogs.py` | 2 | 76 %.2f, 142 %.2f |
   | `src/kaleta/views/safety_funds.py` | 3 | 191 %d, 203 %.2f, 450 %.2f |
   | `src/kaleta/views/settings/data_tab.py` | 1 | 147 %.6f |
   | `src/kaleta/views/settings/features_tab.py` | 1 | 196 %.2f |
   | `src/kaleta/views/subscriptions/dialogs.py` | 2 | 54 %.2f, 64 %d |
   | `src/kaleta/views/transactions/add_dialog.py` | 2 | 123 %.6f, 126 %.2f |
   | `src/kaleta/views/wizard_salary.py` | 1 | 203 %.2f |
   | `src/kaleta/views/wizard_unplanned_radar.py` | 1 | 253 %.2f |

3. **Guard against a relapse.** Add a unit test,
   `tests/unit/views/test_number_fields_round.py`, that parses every module under
   `src/kaleta/views` with `ast`. It fails on any `ui.number` call that passes `format` but
   not `precision`, and on one whose `precision` disagrees with its format. Put the
   format-to-precision mapping in one place in the test. The next field someone copies without
   `precision` then fails in the fast tier, not in a user's dialog.
4. **Check the other breaking changes of 4.2 against Kaleta.** Record the result in
   Implementation notes:
   - Bounded elements now clamp the value, whether it comes from the constructor, an
     assignment or a binding. Kaleta has one, the auto-merge threshold slider in
     `views/settings/payee_automerge.py`. Confirm that a stored threshold outside
     `[AUTO_MERGE_THRESHOLD_MIN, AUTO_MERGE_THRESHOLD_MAX]` cannot silently change what
     `_save_threshold` saves.
   - In `add-unique` mode, typing an existing option's label now selects that option.
     `views/transactions/payee_field.py` uses this mode, and its comments describe the old
     key-by-typed-text behaviour. Re-read them and correct whichever is now wrong, the comments
     or the code. The e2e payee tests must stay green.
   - `ui.number` with `NaN` or infinity no longer crashes, and the typed text survives a
     validation change. Nothing to do; note it.
5. **BDD.** Extend `KAL-UIX-006` with the rounding promise. The existing
   `test_enter_rounds_*` cases already cover it:
   "When I type an amount with more decimals than the field shows and press Enter, then it is
   saved rounded to the field's decimals". Keep the tag `@automated`.

Out of scope:
- The 28 `ui.number` fields without a `format`. They never rounded, on 4.1 or 4.2, so this
  upgrade does not change them. One is the transaction amount in
  `views/transactions/add_dialog.py:69`. Whether they should round is a separate question;
  note any that can reach a `decimal_places` schema in `docs/plans/chores.md`.
- A shared "money field" component. Adding `precision` in place keeps the diff mechanical, and
  the guard test covers the risk. A helper can come later if the restyle wants one.
- The major upgrades held back on 2026-12-15 (cryptography 51, sentry-sdk 3, …).

## Acceptance criteria

- `uv run python -c "import importlib.metadata as m, sys; sys.exit(not m.version('nicegui').startswith('4.2'))"`
- `uv run python -c "import importlib.util, sys; sys.exit(importlib.util.find_spec('orjson') is not None)"`
- `uv run pytest tests/unit/views/test_number_fields_round.py -q`
- `uv run pytest tests/e2e/test_dialog_enter.py -q`
- `uv run pytest tests/e2e/test_transactions.py tests/e2e/test_payee_identities.py -q`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`

## Touchpoints

- `pyproject.toml`, `uv.lock`
- The 18 view files listed in Scope 2
- `src/kaleta/views/settings/payee_automerge.py`, `src/kaleta/views/transactions/payee_field.py`
  (review; change only if the check finds something)
- `tests/unit/views/test_number_fields_round.py` (new)
- `docs/bdd.md` (`KAL-UIX-006`)

## Open questions

- **`%d` fields:** on 4.1, `float("%d" % 3.7)` truncated to 3. `precision=0` rounds to 4.
  The five fields hold whole numbers: the statement day and the payment due day of a card
  (1–28), a loan term in months, a safety-fund multiplier and a subscription cadence in days.
  None sets `step`, so a fraction comes only from typing one. Default: round, as NiceGUI does,
  and note the change.
- **Order with the dependency PR:** default is to start after `chore/deps-2026-12-15` merges,
  so this plan's lock diff is only NiceGUI and its own dependencies. If that PR is still open,
  branch from it and say so in the PR.
- **An existing test that relied on the truncation of `%d`:** if one appears, fix the test only
  if it asserted the old behaviour by accident. Explain it in Implementation notes (Working
  Agreement §4).

## Implementation notes

## Implementation (filled by plan-archiver)
