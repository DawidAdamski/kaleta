---
plan_id: spa-screen-inventory
title: Screen inventory — what to port, merge or drop
area: architecture
effort: small
status: archived
archived_at: 2026-12-21
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# Screen inventory — what to port, merge or drop

Parent: [leave-nicegui](../leave-nicegui.md). Decision: [ADR-42](../../adr/042-vue-spa-replaces-nicegui.md).


## Intent

Porting 54 pages blindly would copy screens nobody needs and miss rules hidden
in views. One table decides the order and the size of every later plan.

## Scope

- `docs/architecture/screen-inventory.md`: one row per `@ui.page` path with its
  view file and size, the service methods it calls, the missing endpoints, the
  rules that must move into a service, live or long-running behaviour, its
  artboard, its `KAL-` scenarios and its e2e files.
- A verdict per screen: port, merge into another screen, or drop. The owner
  confirms every merge and drop.
- The parts shared by all pages: `layout.py`, the notification bell,
  `auto_post.py`, `bug_report_dialog.py`, `theme.py` and `components/`.
- `scripts/screen_inventory.py` with a `check` command that fails when a page in
  the code has no row, or a row has no page and no ported entry.
- An updated screen list in each group plan.

Not in scope: changes under `src/`.

## Method

A read-only sweep: one agent per screen, 20 to 50 at a time, each returning the
same structured row. A second agent per group checks the rows against the code.
Only the coordinator writes the table.

## Acceptance criteria

- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/check_doc_links.py`
- `./scripts/verify.sh`
- `[manual]` The owner confirmed each merge and drop.

## Touchpoints

- `docs/architecture/screen-inventory.md`, `scripts/screen_inventory.py`,
  `docs/plans/spa-screens-*.md`, `docs/plans/spa-api-gaps.md`

## Open questions

- Where a rule belongs when two views disagree. Default: record both and let the
  screen's plan decide.

## Implementation notes

- Read at `c075dfbb` by 30 agents, one per screen or bundle of small screens, and
  checked by 6 more. The checkers corrected 43 entries and added 65; all are
  worked into the text.
- The table is in `screen-inventory.md`, the details per group in `screens/`. The
  group plans were not given their own lists: one source is enough.
- 50 pages are to be ported. Four are proposed merges: `/budget-plan`,
  `/reports/cash-flow`, `/reports/net-worth-statement` and
  `/reports/budget-variance`. None is dropped. **The owner has not confirmed the
  merges yet.**
- Two screens that apply different rules to the same data are listed under
  "Overlaps" in each group except identity. The screen's own plan decides which rule wins.
- Bugs found on the way are in `chores.md`.
- `tests/unit/harness/test_screen_inventory.py` runs the check, so a new page
  without a row fails the suite.

## Implementation

Landed on 2026-12-21 (PR #549).

| SHA | Author | Date | Message |
|---|---|---|---|
| `e71dfbe8` | Dawid Adamski | 2026-12-21 | Merge pull request #549 from DawidAdamski/plan/spa-screen-inventory |

**Files changed:**
- docs/architecture/screen-inventory.md
- docs/architecture/screens/identity.md
- docs/architecture/screens/import.md
- docs/architecture/screens/insight.md
- docs/architecture/screens/ledger.md
- docs/architecture/screens/planning.md
- docs/architecture/screens/shared.md
- docs/plans/chores.md
- docs/plans/spa-screen-inventory.md
- scripts/screen_inventory.py
- tests/unit/harness/test_screen_inventory.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
