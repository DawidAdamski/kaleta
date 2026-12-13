---
plan_id: axe-accessibility-gate
title: An automated accessibility check on the main pages
area: testing
effort: small
status: archived
archived_at: 2026-12-13
roadmap_ref: ../../roadmap.md#ux
---

# An automated accessibility check on the main pages

## Intent
The [audit](../../ux/modern-web-audit.md) was made from source, not in a browser. Run
axe, the standard accessibility checker, on the main pages in the e2e suite first:
it shows what the audit missed, and the plans after it remove their own entries from
its list of known problems.

What it will not catch: an element that only reacts to a click, or a missing heading.
The plans that fix those carry their own tests.

## Scope
1. Add `axe-playwright-python` to the `dev` group. Before anything else confirm that
   it bundles axe-core, so the test needs no network, and what licence that copy has.
   If it downloads axe, stop and report.
2. New `tests/e2e/test_accessibility.py`, parametrised by `(path, width, ready)`,
   where `ready` is the locator of one element that only the finished page has. Pages:
   `/`, `/transactions`, `/budgets`, `/payment-calendar`, `/reports`, `/net-worth`,
   `/accounts`, `/categories`, `/settings`, `/import`, `/wizard` at 1360 pixels, and
   `/`, `/transactions` at 390. Before axe runs, wait for
   `window.did_handshake === true` and for `ready` to be visible; otherwise the check
   passes on an empty page. `/login` is a second test using `page_no_auth`.
3. It runs the rules tagged `wcag2a`, `wcag2aa`, `wcag21a` and `wcag21aa` and fails on
   a violation of impact `serious` or `critical`, printing rule, count and first
   selector.
4. `KNOWN` maps `(path, width, rule id)` to the plan or chore that will fix it. A case
   fails on a violation that is not in `KNOWN`, and on a `KNOWN` entry of its own that
   axe did not report. The list can therefore only shrink, and each case decides alone.
5. Fix the `text-slate-400` contrast chore here (one line in `theme.py`) and tick it
   off.

Not in scope: fixing anything else axe finds, Core Web Vitals, dark mode, the other
pages.

## Acceptance criteria

- `uv run pytest tests/e2e/test_accessibility.py -q`
- `uv run pytest tests/unit/views/test_theme.py -q`
- `uv run python scripts/spec_coverage.py`

## BDD
KAL-UIX-002 "The main pages pass an automated accessibility check", under
"Interaction feedback".

## Touchpoints
Depends on: nothing. `pyproject.toml`, `uv.lock`, `src/kaleta/views/theme.py`,
`tests/e2e/test_accessibility.py` (new), `docs/bdd.md`, `docs/plans/chores.md`,
`docs/tech-stack.md`.

## Open questions
None.

## Implementation notes

- **Scope 1, the condition.** `axe-playwright-python` 0.1.10 carries axe-core 4.14.1 as
  a file in the wheel and injects it from disk: no network. That copy is MPL-2.0. It is a
  `dev` dependency, so it is not shipped with Kaleta.
- **The test seeds a small ledger** (account, transaction, budget, planned payment) and
  removes it afterwards. On empty tables axe missed two of the rules now in `KNOWN`, and
  an entry that depends on data must not depend on which tests ran before.
- **Two additions to "ready".** The dashboard's widgets arrive one by one, so its locator
  is the chart in the last widget; waiting for any widget measured 140 of 353 elements.
  The test also waits for Quasar's loading bar to go, because it is an unnamed
  `progressbar` while it shows.
- **`preload: False`.** By default axe fetches the stylesheets again, which turns that
  loading bar on during the run and made the result depend on timing. Two
  rules use preloaded files: `css-orientation-lock`, which is experimental and not run
  here, and `no-autoplay-audio`, which is only `moderate` and needs an `<audio>` or
  `<video>` that Kaleta does not have.
- **What axe found beyond the audit:** pale inactive tabs, accent text on the page
  ground, split bar segments with a label and no role, the ledger's unnamed row checkbox,
  and the unnamed loading bar. None is fixed here ("Not in scope"); each is a line in
  `chores.md`, and all but the loading bar have a `KNOWN` entry.
- **Checked that the test can fail.** With an entry taken out of `KNOWN` the case fails on
  the new problem; with a made-up entry it fails on the missing one.
- **`text-slate-400`.** None of the checked pages showed text in that class, so axe does
  not guard the fix; a unit test in `test_theme.py` does. No fidelity report is refreshed:
  no artboard is restyled here, but their hashes go stale because `theme.py` changed.

## Implementation

Landed on 2026-12-13 (PR #486).

| SHA | Author | Date | Message |
|---|---|---|---|
| `5996d991` | Dawid Adamski | 2026-12-13 | Merge pull request #486 from DawidAdamski/plan/axe-accessibility-gate |

**Files changed:**
- docs/bdd.md
- docs/harness/runs/axe-accessibility-gate.jsonl
- docs/plans/axe-accessibility-gate.md
- docs/plans/chores.md
- docs/tech-stack.md
- pyproject.toml
- src/kaleta/views/theme.py
- tests/e2e/test_accessibility.py
- tests/unit/views/test_theme.py
- uv.lock

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
