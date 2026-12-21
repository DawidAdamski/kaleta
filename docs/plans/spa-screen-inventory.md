---
plan_id: spa-screen-inventory
title: Screen inventory — what to port, merge or drop
area: architecture
effort: small
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Screen inventory — what to port, merge or drop

Parent: [leave-nicegui](leave-nicegui.md). Decision: [ADR-42](../adr/042-vue-spa-replaces-nicegui.md).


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

(filled in as work progresses)
