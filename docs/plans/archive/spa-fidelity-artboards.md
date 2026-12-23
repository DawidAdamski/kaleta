---
plan_id: spa-fidelity-artboards
title: The fidelity check knows the SPA side of every remaining artboard
area: harness
effort: small
status: archived
archived_at: 2026-12-23
harness: true
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# The fidelity check knows the SPA side of every remaining artboard

Parent: [leave-nicegui](../leave-nicegui.md). Follows
[spa-fidelity-sources](spa-fidelity-sources.md) and
[spa-fidelity-drawer](spa-fidelity-drawer.md).

## Intent

`scripts/restyle_fidelity.py` stops with a `FidelityError` when an artboard's
route is served by the SPA and the artboard has no `spa_sources`. Only `2a`
has them. Each later wave (planning, insight, import, identity, dashboard)
ports a screen with an artboard, and each would need its own maintainer run.
This plan gives every remaining artboard its SPA side at once, so that the
waves can run without waiting on the harness.

Nothing changes for a route still on NiceGUI: `is_ported()` decides, as it
does today.

## Scope

For each artboard below, set `spa_sources` and `spa_prepare`. A prepare hook
that only uses roles, labels, `data-*` attributes and theme classes from
`web/src/generated/theme.css` can serve both sides; reuse it where it does.
The selectors below are the contract each SPA screen must keep.

- `1c`, `1d`, `1f` (dashboard, `/`): sources `web/src/screens/dashboard`.
  No prepare hook beyond the pointer rest.
- `2b` (`/budgets`, Realization): sources `web/src/screens/budgets`; a tab
  named `Realization`.
- `2c` (Budget Plan): the owner merged `/budget-plan` into `/budgets`
  (2026-12-23), so on the SPA side the route is `/budgets` and the hook clicks
  a tab named `Plan`. Sources `web/src/screens/budgets`. The artboard keeps
  its id; give `Artboard` an optional `spa_route` for this case.
- `2d` (`/import`, step 3): sources `web/src/screens/import`; the existing
  hook's contract stays: an `input[type=file]`, the eyebrow
  `[data-page-eyebrow]` naming the file, `[data-step="3"]` and
  `[data-step-panel="3"]`.
- `3a` (`/forecast`): sources `web/src/screens/forecast`; pointer rest; keep
  the 6 s settle.
- `3b` (`/net-worth`): sources `web/src/screens/net-worth`.
- `3c` (`/payment-calendar`): sources `web/src/screens/payment-calendar`;
  the existing hook's contract stays: `[data-day$="-14"]`, then
  `.k-day-panel .k-day-item`.
- `3d` (`/wizard`): sources `web/src/screens/wizard`; the existing hook's
  contract stays: `[data-setup-step]` and `[data-section="setup"]`.
- `3e` (`/reports/builder`): sources `web/src/screens/reports`; a button
  named `Run`, then `.k-report-bar-row`.
- `3f` (`/login`): sources `web/src/screens/login`; labels `E-mail` and
  `Password`, a button named `Log in`.

## Not in scope

- The screens themselves, the critic, the report format, the tile threshold.
- `2a`, which is done.

## Acceptance criteria

- `uv run pytest tests/unit/harness -q`
- `./scripts/verify.sh`

## Tests

- A unit test that every artboard in `ARTBOARDS` has `spa_sources`, so no
  ported route can stop the check for want of them.
- A unit test that `2c`, once its SPA route is ported, is shot at `/budgets`
  with the `Plan` tab hook.

## BDD

None: tooling.

## Open questions

- Folder names under `web/src/screens/` follow the routes, as `transactions`
  did. A wave that names a folder otherwise changes the path here in its own
  harness plan. Default: the names above.

## Implementation notes

- Folder names: the default was taken; they follow the routes as listed in Scope.
- `Artboard.spa_route` decides both whether the screen is ported and where it
  is shot. `2c` therefore moves to the SPA side when `/budgets` is ported, not
  when `/budget-plan` is. `active_route()` also feeds the critic's prompt, the
  index page and the error message.
- Hooks reused on both sides: `realization_tab`, `import_mapping`,
  `calendar_day`, `report_run`, `login_error`, `rest_pointer`. The first action
  of each but `rest_pointer` waits for its element, so a late SPA draw does not
  matter there. `rest_pointer` waits for no element: its screens (`1c`, `1d`,
  `1f`, `3a`, `3b`) rely on the `networkidle` and `settle_ms` waits in
  `_shoot_one`, and `1f` has no drawer to wait for either.
- `3d` has its own hook, `wizard_setup_open_spa`, with the contract unchanged.
  The NiceGUI hook asks `is_visible()` once, without waiting. Before the SPA has
  drawn the section the answer is no, and the click then closes a section that
  opened by itself. Seen in Chromium on a mock page that draws after 900 ms: the
  NiceGUI hook ended in a timeout with the cards hidden, the SPA one with the
  cards visible, whether the section started open or closed.
- `2c`'s hook asks for the tab named exactly `Plan`: Playwright matches names by
  substring otherwise, and `Planned` would match too.
- `3b` uses `rest_pointer`: Scope names no state for it, but asks for a hook on
  every artboard.
- `web/src/components` is not a source of the new artboards, because Scope
  lists only the screen folders. A change to a shared component therefore makes
  only `2a`'s report stale.
- On the NiceGUI side nothing changed: `views_hash`, route and active hook of
  all 13 artboards are identical before and after.
- Not tested: the hooks against the real SPA screens, which do not exist yet.
- Local `main` was behind `origin/main` (a29eb2d3), so the gate would have
  judged merged pull requests as part of this diff. It was fast-forwarded to
  360130a5, as in `spa-fidelity-drawer`.

## Implementation

Landed on 2026-12-23 (PR #576).

| SHA | Author | Date | Message |
|---|---|---|---|
| `22072b63` | Dawid Adamski | 2026-12-23 | Merge pull request #576 from DawidAdamski/plan/spa-fidelity-artboards |

**Files changed:**
- docs/harness/runs/spa-fidelity-artboards.jsonl
- docs/plans/README.md
- docs/plans/spa-fidelity-artboards.md
- scripts/restyle_fidelity.py
- tests/unit/harness/test_fidelity_spa_artboards.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
