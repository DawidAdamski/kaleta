---
plan_id: spa-pilot-tags
title: Pilot — the Tags screen in the SPA
area: frontend
effort: medium
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Pilot — the Tags screen in the SPA

Parent: [leave-nicegui](leave-nicegui.md). Decision: [ADR-42](../adr/042-vue-spa-replaces-nicegui.md).


## Intent

Port one small, complete screen and measure what it costs, before committing to
the other pages. Tags has a list, a form, validation, a delete with a
confirmation, and an API that already covers it (`src/kaleta/api/v1/tags.py`).

## Scope

- `/tags` served by the SPA, with the behaviour of `src/kaleta/views/tags.py`.
- KAL-TAG-001 to 008, `@manual` today, become `@automated`. The tests are
  written against the **NiceGUI** screen first and must pass there, then pass
  against the SPA with only their selectors changed.
- The accessibility check in `tests/e2e/test_accessibility.py` covers the new
  screen.
- A porting guide, `docs/architecture/porting-a-screen.md`, written from what
  the pilot taught.
- The old view stays in the repository, unrouted, until the decision. A "go"
  deletes it in this plan's last commit.

Not in scope: new tag features.

## Exit criteria for "go"

Record the numbers in Implementation notes; the owner decides.

- Every KAL-TAG scenario passes, and none was weakened.
- No business rule was rewritten in TypeScript.
- The first visit and a repeat visit to `/tags` are no slower than NiceGUI's,
  measured on the same machine.
- `verify.sh --e2e` takes at most 10% longer than before the pilot.
- The porting guide is enough for a fresh agent to plan a second screen without
  asking questions.

## Acceptance criteria

- `uv run pytest tests/e2e -q -k "tags"`
- `grep -q "KAL-SPA-008" docs/bdd.md`
- `test -f docs/architecture/porting-a-screen.md`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- `[manual]` The owner recorded "go" or "no-go", and ADR-42 is `accepted` or
  `rejected` accordingly.

## BDD (reserved ids)

- KAL-SPA-008: moving from a ported screen to one that is not, and back, keeps
  the session.

## Touchpoints

- `web/src/`, `src/kaleta/views/tags.py`, `src/kaleta/main.py`,
  `tests/e2e/`, `docs/bdd.md`

## Open questions

- The icon picker's long list. Default: keep the same icons.

## Implementation notes

(filled in as work progresses)
