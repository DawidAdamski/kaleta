---
plan_id: leave-nicegui
title: Leave NiceGUI — overall plan
area: architecture
effort: large
status: in-progress
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Leave NiceGUI — overall plan

Decision: [ADR-42](../adr/042-vue-spa-replaces-nicegui.md). This is
the parent plan. It sets the order, the rules and the end condition; the work
happens in the plans below. Do not arm it with `/implement-plan`.

## Intent

Replace the NiceGUI views with a Vue SPA over `/api/v1`, one screen at a time,
with a releasable app after every pull request. Then refactor the services and
the API with parallel agents, when no code that is about to be deleted is left.

## Order

1. [spa-screen-inventory](archive/spa-screen-inventory.md) and
   [spa-session-writes](archive/spa-session-writes.md), in parallel.
2. [spa-foundation](archive/spa-foundation.md), then
   [spa-gate-checks](archive/spa-gate-checks.md).
3. [spa-pilot-tags](archive/spa-pilot-tags.md), which ends in a **go or no-go
   decision by the owner**. The owner said "go" on 2026-12-21.
4. One screen with a table, alone. It sets the pattern for tables, paging and
   filters and adds it to the
   [porting guide](../architecture/porting-a-screen.md). No other screen starts
   before it is merged.
5. For each group, its wave of [spa-api-gaps](spa-api-gaps.md) and then its
   screens: [spa-screens-ledger](spa-screens-ledger.md),
   [spa-screens-planning](spa-screens-planning.md),
   [spa-screens-insight](spa-screens-insight.md),
   [spa-screens-import](spa-screens-import.md),
   [spa-screens-identity](spa-screens-identity.md).
6. [spa-session-store](spa-session-store.md), which may start any time after the
   "go", then [nicegui-removal](nicegui-removal.md).
7. [swarm-refactor](swarm-refactor.md).

Release 0.13 covers steps 1 to 3. The rest follows in later releases.

## Rules while both stacks exist

- NiceGUI views get bug fixes only: no refactoring to meet size limits.
- A new feature goes into a service and the API first. A screen that has not
  been ported gets the thinnest view that works.
- Porting a screen: move its rules into a service, fill the API, build the
  screen, delete the old view, all under the same `KAL-` scenarios.
- One screen is one plan, one branch and one pull request. The group plans are
  parents: `spa-screen-inventory` decides the final list, and each screen gets
  its own `spa-screen-<name>` plan when its group starts.
- The appearance does not change. Artboards in `docs/design/restyle/artboards/`
  stay the spec (Working Agreement §12).

## The plans drafted on 2026-12-17

They sit on the unmerged branch `plan/self-hosted-check-2026-12-17`.

- Do now, because the work is mostly in services: `net-worth-chart-negative-liabilities`
  and `subscription-charge-matching`.
- Do the service part now and leave the screen part to the port:
  `credit-card-existing-account` and `dashboard-first-load-speed`.
- Fold into the port of its screen, because the work is almost all in the view:
  `net-worth-investments-placement` and `wizard-action-items-explained`.

## Scope

- In: the order, the rules above and the end condition.
- Not in scope: any code; end-to-end encryption; native clients; a redesign.

## Acceptance criteria

- `test ! -d src/kaleta/views`
- `uv run python -c "import pathlib,sys; sys.exit(any('nicegui' in p.read_text().lower() for p in pathlib.Path('src/kaleta').rglob('*.py')))"`
- `./scripts/verify.sh --e2e`

## Touchpoints

- `docs/plans/README.md`, `docs/roadmap.md`

## Risks

- **The migration stalls half-way.** The groups are ordered so that the app is
  coherent after each one, and the pilot can stop the project early.
- **Rules get lost with a view.** Characterisation tests come before each port.
- **A check that a view applies is missing in the API.** `spa-api-gaps`
  requires a refusal test for every new write.

## Open questions

None. The owner settled these on 2026-12-21: the SPA lives in `web/`, 0.13 ends
with the pilot, the appearance stays, and the 2026-12-17 plans are split as above.

## Implementation notes

(filled in as work progresses)
