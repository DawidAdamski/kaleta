---
plan_id: axe-accessibility-gate
title: An automated accessibility check on the main pages
area: testing
effort: small
status: draft
roadmap_ref: ../roadmap.md#ux
---

# An automated accessibility check on the main pages

## Intent
The [audit](../ux/modern-web-audit.md) was made from source, not in a browser. Run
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
