---
plan_id: ship-prophet-in-image
title: Ship Prophet in the default container image
area: deploy
effort: small
status: archived
archived_at: 2026-12-10
roadmap_ref: ../../roadmap.md
---

# Ship Prophet in the default container image

## Intent
The default container image (`Containerfile`) is built with
`uv sync --frozen --no-dev`, which omits the optional `forecast` extra, so
Prophet is absent from the shipped image. Account-balance forecasting then
silently falls back to the naive "simple projection" path
(`is_prophet_available()` returns False). The maintainer wants the DEFAULT
image to include Prophet so Prophet-backed forecasting works out of the box.

## Scope
- Add `--extra forecast` to BOTH `uv sync` invocations in `Containerfile`
  (the `--no-install-project` layer-cache step and the project step).
- Keep everything else intact: `python:3.13-slim` base, non-root `app` user,
  `HOME=/home/app`, `KALETA_VERSION` build arg, `UV_NO_SYNC=1`.
- Prove the image builds and Prophet imports + `is_prophet_available()` is
  True inside it.

Explicitly NOT in scope:
- Regenerating `uv.lock` (it already resolves prophet + cmdstanpy + holidays).
- Any application-behaviour change — the app already degrades gracefully with
  or without Prophet; this only changes what the image ships.

## Acceptance criteria
- `podman build -t kaleta-prophet-test -f Containerfile .` succeeds.
- `podman run --rm kaleta-prophet-test uv run python -c "import prophet; from kaleta.services.forecasters import is_prophet_available; print('PROPHET_OK', is_prophet_available())"`
  prints `PROPHET_OK True`.

## Touchpoints
- `Containerfile`

## Open questions
- Does prophet ship a cp313 wheel (no compiler needed at build time), or must
  it build from source (needs a C/C++ toolchain / multi-stage split)?
  **Resolved: cp313 wheels exist** — see Implementation notes. No build-deps,
  no multi-stage split, the single slim stage is kept.

## Implementation notes
- **Build result (podman):** `prophet==1.4.0` + `cmdstanpy==1.3.0` install from
  cp313 wheels — no source build, no `build-essential`, no Stan compilation at
  runtime (the wheel bundles the compiled model). So `python:3.13-slim` stays
  the base with a single-stage build; no multi-stage split was needed.
- **Proof inside the image:** `podman run --rm -e KALETA_DEBUG=true <img> uv run
  python -c "import prophet; from kaleta.services.forecasters import
  is_prophet_available; print('PROPHET_OK', is_prophet_available())"` →
  `PROPHET_OK True`. (`KALETA_DEBUG=true` only bypasses the prod secret-key
  check on import; unrelated to Prophet.)
- **Image size:** ~1.36 GB with Prophet (the `forecast` extra adds ~300 MB of
  Prophet + Stan, consistent with getting-started.md).
- BDD (Working Agreement rule 5): no `KAL-*` scenario added. This is a
  packaging change; there is no user-facing app behaviour that pytest/e2e can
  assert, because the app already behaves correctly with and without Prophet.
  Acceptance is the image build + in-image import check above.
- `uv.lock` already contains `prophet`, `cmdstanpy` and `holidays` (dev
  installs `--extra forecast`), so `uv sync --frozen --extra forecast`
  resolves without touching the lock.

## Implementation

Landed on 2026-12-10 (PR #336).

| SHA | Author | Date | Message |
|---|---|---|---|
| `78ba4014` | Dawid Adamski | 2026-10-21 | Merge pull request #336 from DawidAdamski/build/ship-prophet-in-image |

**Files changed:**
- Containerfile
- docs/plans/ship-prophet-in-image.md

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Criteria re-run by hand at archive time (2026-12-10): the Containerfile builds and the image prints PROPHET_OK True. The run needs -e KALETA_DEBUG=true today, because importing settings now refuses a missing KALETA_SECRET_KEY outside debug.
