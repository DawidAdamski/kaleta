---
plan_id: verify-parallel-e2e
title: Run the gate's e2e and harness tests on four workers
area: harness / verify
effort: small
status: archived
archived_at: 2026-12-15
harness: true
roadmap_ref: ../../roadmap.md#5-engineering-hygiene
---

# Run the gate's e2e and harness tests on four workers

## Intent
The DoD gate runs `./scripts/verify.sh` on every attempt and adds `--e2e`
when the diff touches `src/kaleta/views/` (`scripts/harness/gate.py`). With
e2e, an attempt takes about 20 minutes, which is two thirds of the Stop
hook's 30-minute limit. Measured on 2026-12-15 (18 cores, 128 GB):

| Step | Today | Measured alternative |
|---|---|---|
| ruff, mypy, import-linter, docs checks | ~1 min | — |
| unit + integration, fast tier, `-n auto` | 77 s | — |
| unit + integration, slow tier, serial | 153 s | — (holds a timing budget) |
| harness tests, serial | 60–125 s | 23 s with `-n 4`, 167/167 passed |
| e2e, serial | 720–930 s | 225 s with `-n 4 --dist loadfile` |

Result:
- A plan that touches views: about 20 min becomes about 9 min per attempt.
- Any other plan: only the harness step shrinks, saving 1–2 min of about 7.

Every test still runs, and the slow tier stays serial.

## Scope
Covers:
- `scripts/verify.sh`, e2e step:
  ```bash
  e2e_workers="${KALETA_E2E_WORKERS:-4}"
  e2e_par=()
  if [[ "$e2e_workers" != 0 ]]; then
    e2e_par=(-n "$e2e_workers" --dist loadfile)
  fi
  uv run pytest tests/e2e/ -q -rfE "${e2e_par[@]+"${e2e_par[@]}"}"
  ```
  - `0` gives the serial run, for debugging and small machines.
  - Any other value goes to `-n` as is, including `auto`.
  - `loadfile` keeps a file's tests on one worker. The files whose tests run
    in order or share a module-scoped app need that. Under the default
    `load` distribution, six of their tests failed.
  - Serial runs use the database `<db>_e2e`. Parallel runs use
    `<db>_gw<N>_e2e`.
- `scripts/verify.sh`, harness step: `-n 4`. Every harness test works in
  `tmp_path`, and none writes to the repo.
- `tests/e2e/conftest.py`: when a test fails under xdist, the terminal
  summary lists the files that ran earlier on its worker. An order bug is
  then readable from the gate's block message without a second run.
- `docs/goal-mode.md`:
  - "Before the gate" checklist: the per-folder `-n 1` item covers
    `tests/unit` and `tests/integration`. For `tests/e2e`, run only the
    changed files with `-n 1`, not the whole folder.
  - The fallback `KALETA_E2E_WORKERS=0`.
  - What to do when a new order failure blocks the gate: diagnose it as in
    `e2e-order-independence`, or add a chore. Never widen `only_rerun`.
  - Fix the stale WAL note: `test_db.sh` caps the WAL at 256 MB.
- Docs that describe the e2e run:
  - `AGENTS.md` Commands block: add the e2e command and
    `KALETA_E2E_WORKERS`. Fix the database name under xdist
    (`<db>_gw<N>_e2e`).
  - `docs/tech-stack.md`: the sentence about verify.
  - The docstring of `tests/e2e/conftest.py`, which says the e2e tier runs
    serially.
  - `.github/workflows/ci.yml`: harness tests with `-n 4`.

Does not cover (from the 2026-12-15 critical-mirror and egm reviews):
- **Running harness tests only when harness files change.** Rejected on
  cost and benefit. With `-n 4` the step takes 23 s. A path filter would
  have to list every repo file the tests read
  (`docs/harness/critic-questions.toml`, `profile.toml` and others). That
  list can drift silently, and the most it could save is 23 s.
- **Reusing a passing verify for an unchanged tree.** Parked.
  - A result the implementer can write would be a new way to fake a pass.
  - Once e2e takes about 4 minutes, the saving is small.
  - Revisit if the gate log shows many attempts on one unchanged tree.
- **`--dist loadgroup`.** It would save about 40 s, but it needs marks in
  several files and spreads a file's tests over four apps.
- **Speeding up the slow tier (153 s).** It is the next target, as its own
  plan.
- Running e2e only for touched files, or skipping the slow tier. Both drop
  checks.

## Acceptance criteria
- `test -f docs/plans/archive/e2e-order-independence.md`
- `grep -q 'KALETA_E2E_WORKERS:-4' scripts/verify.sh`
- `grep -qE '^ *uv run pytest scripts/harness/tests .*-n 4' scripts/verify.sh`
- `grep -qE '^ *e2e_par=\(-n "\$e2e_workers" --dist loadfile\)' scripts/verify.sh`
- `./scripts/verify.sh --e2e`
- `[manual]` One serial run, `KALETA_E2E_WORKERS=0 ./scripts/verify.sh --e2e`,
  passes. Record its result in Implementation notes.
- `[manual]` Before and after timings, recorded in Implementation notes:
  - each run's `checks[].seconds` from
    `docs/harness/runs/verify-parallel-e2e.jsonl`;
  - the tmpfs peak at the end of a full `verify.sh --e2e`, sampled with
    `podman exec kaleta-testpg df -h /var/lib/postgresql`.

Gate budget:
- This plan changes no view, so the gate's own verify runs without e2e:
  about 6 min.
- The `verify.sh --e2e` criterion takes about 9 min.
- Together that is about 15 min, inside the Stop hook's 30 min.
- The serial fallback (about 20 min) is `[manual]` so that an attempt stays
  well inside the limit.

## Touchpoints
- Modify `scripts/verify.sh` (protected; needs a maintainer session)
- Modify `tests/e2e/conftest.py` (summary of earlier files per worker)
- Modify `.github/workflows/ci.yml` (harness tests `-n 4`)
- Modify `docs/goal-mode.md`, `docs/tech-stack.md`, `AGENTS.md`
- Modify `docs/plans/README.md` (plans index)

## Dependencies
- `e2e-order-independence` must be merged and archived first. The first
  acceptance criterion checks this. Without it, four e2e tests fail on four
  workers, and hidden order dependence would turn into red gates.

## Open questions
- Four workers or `auto`? Default: 4. Only 4 has been measured. On this
  machine, `auto` would start 18 browsers and 18 app servers.

## Implementation notes
- **Workers: 4** (the open question's default). `auto` stays unmeasured; on
  this machine it would start 18 apps and 18 browsers.
- `verify.sh` takes the Scope's snippet as is, plus `-rfE`, and prints the
  worker count in the step header. The harness step gains `-n 4`; CI's
  harness step does the same.
- **Order summary.** `tests/e2e/conftest.py` has a `_WorkerFileOrder` record
  fed by `pytest_runtest_logreport` on the xdist controller (a report carries
  its worker as `report.node.gateway.id` there only). `pytest_terminal_summary`
  prints, per failed test, the files that ran before it on its worker. A
  serial run and a green run print nothing; a rerun outcome is not a failure.
  Checked by `tests/unit/test_e2e_worker_file_order.py` (3 tests) and by hand:
  a temporary failing file run after a passing one on `-n 1` printed
  `test_zz_probe_order.py::test_probe_fails (gw0), after:
  tests/e2e/test_zz_probe_first.py`. Both probe files were deleted.
- **Docs.** `AGENTS.md` names the database of each kind of e2e app: the shared
  app `<db>_gw<N>_e2e` (`<db>_e2e` when serial) and a test's own app
  `<db>[_gw<N>]_e2e_*` (`fresh_database_url` appends to the worker's
  database). The old line said `<db>_e2e_*` for every e2e app.

### Timings (18 cores, 128 GB; fresh test database before each run)

| Run | Source | Total | E2e step |
|---|---|---|---|
| Before: gate `verify.sh --e2e`, planned-update-payee-target, attempts 1–5 | `docs/harness/runs/planned-update-payee-target.jsonl` `checks[].seconds` | 1094.85, 735.18, 744.85, 758.10, 758.36 s | serial |
| Before: gate `verify.sh --e2e`, e2e-order-independence, attempt 1 | `docs/harness/runs/e2e-order-independence.jsonl` | 604.60 s | serial |
| After: `./scripts/verify.sh --e2e` | timed by hand | 272 s | 351 passed in 178.52 s, 0 reruns |
| After: `KALETA_E2E_WORKERS=0 ./scripts/verify.sh --e2e` (serial fallback) | timed by hand | 568 s, VERIFY OK | 351 passed in 476.23 s |
| Harness tests, `-n 4` | timed by hand | 14.3–14.6 s, 167 passed | — |

The gate's own records for this plan go to
`docs/harness/runs/verify-parallel-e2e.jsonl` after the gate runs.

**tmpfs peak** during the parallel `verify.sh --e2e`, sampled every 10 s with
`podman exec kaleta-testpg df -m /var/lib/postgresql`: 959 MB of 1.8 GB
(about 53 %), starting from 46 MB. Four e2e databases plus the suite's own
fit, but a second run on the same container starts above the 50 % line of
the "Before the gate" checklist, which then asks for a fresh database.

## Implementation (filled by plan-archiver)

## Implementation

Landed on 2026-12-15 (PR #528).

| SHA | Author | Date | Message |
|---|---|---|---|
| `08410783` | Dawid Adamski | 2026-12-16 | Merge pull request #528 from DawidAdamski/plan/verify-parallel-e2e |

**Files changed:**
- .github/workflows/ci.yml
- AGENTS.md
- docs/goal-mode.md
- docs/harness/runs/verify-parallel-e2e.jsonl
- docs/plans/README.md
- docs/plans/verify-parallel-e2e.md
- docs/tech-stack.md
- scripts/verify.sh
- tests/e2e/conftest.py
- tests/unit/test_e2e_worker_file_order.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
