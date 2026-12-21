# Kaleta - AI Assistant Context

## What is Kaleta?
Kaleta (Polish: leather money pouch) is a personal budget & finance management app.
It handles budgeting, transactions, financial planning, savings, and investments.

## Tech Stack
- **Language**: Python 3.13+
- **Package Manager**: uv (NOT pip)
- **UI**: moving from NiceGUI 4.x to a Vue 3 + Quasar SPA in `web/`, screen by screen (ADR-42)
- **API**: FastAPI (exposed via NiceGUI, also standalone)
- **ORM**: SQLAlchemy 2.0 (async-ready)
- **Validation**: Pydantic v2 (schemas separate from models)
- **Database**: PostgreSQL 16+ only (ADR-38) — a `public` registry, one schema per family
- **Migrations**: Alembic
- **Forecasting**: Prophet (time-series forecasting for budget trends)
- **Deployment**: Docker / Podman

## Architecture: MVC + Service Layer

```
Views (NiceGUI) + API (FastAPI)
        ↓
   Services (business logic)
        ↓
   Models (SQLAlchemy) + Schemas (Pydantic)
        ↓
   Database (PostgreSQL)
```

## Project Layout
```
src/kaleta/
├── main.py              # Entrypoint
├── config/              # Settings via pydantic-settings (env vars)
├── core/                # Dependency-free helpers shared by every layer
├── db/                  # Engine, session factory, base model, schema routing
├── models/              # SQLAlchemy ORM models
├── schemas/             # Pydantic request/response schemas
├── services/            # Business logic (no HTTP concerns)
├── api/                 # REST API routes (versioned under api/v1/)
├── views/               # NiceGUI UI pages not ported yet (frozen)
├── auth/                # Identity backends, sessions, MFA
├── crypto/              # Field encryption and key handling
├── seeders/             # Example data
├── i18n/                # Translations (en.json, pl.json)
├── observability/       # Error-event context, redaction, version info
└── cli/                 # kaleta-admin (instance administration)
web/                     # Vue SPA (ADR-42); builds into src/kaleta/web_dist/
alembic/                 # Per-family schema migrations
alembic_public/          # Registry (public schema) migrations
tests/
├── unit/
├── integration/
├── e2e/                 # pytest-playwright against a live app
└── harness/             # Critic calibration cases (goal mode)
scripts/                 # verify.sh, test_db.sh, harness, security scans
docs/                    # Architecture, ADRs, plans, BDD, product docs
```

The authoritative layer order is the `layers` contract in
`[tool.importlinter]` in `pyproject.toml`.

## Coding Conventions

### Style
- **Object-oriented, class-based** code — no loose functions for features
- Ruff for linting + formatting (line length 100); the `S` family is the
  security lint (bandit's checks) and `RUF100` rejects a `# noqa` that
  silences nothing
- mypy strict mode for type checking, with the pydantic plugin
- No `assert` in `src/` — it vanishes under `python -O`; narrow with an
  explicit `if … is None: raise`
- pytest for testing

### Patterns
- Services contain business logic; views and API routes stay thin
- NiceGUI views (`src/kaleta/views/`) are frozen: bug fixes only, no refactoring. A new
  feature goes into a service and the API first. To port a screen, follow
  `docs/architecture/porting-a-screen.md`
- Pydantic schemas are separate from SQLAlchemy models (never use ORM models in API responses)
- Use dependency injection for database sessions
- All database operations go through services, never directly in views or API routes
- PostgreSQL 16+ only (ADR-38) — no dialect branches; a family's tables live in its
  own schema through `schema_translate_map`, which raw `text()` SQL does not get —
  use Core/ORM statements

### Domain errors and logging
- Services raise typed exceptions from `kaleta.exceptions` (`ValidationError`,
  `NotFoundError`, `ConflictError`, `ImportError_`, `ForecastUnavailableError`) —
  never bare `ValueError` / `RuntimeError`.
- Views catch `KaletaError` and call `views.error_handling.notify_kaleta_error`
  (negative toast). Do not branch on exception type in views unless the UX
  differs (e.g. inline field error vs toast).
- API routes rely on `kaleta.api.errors.register_error_handlers`; all error
  responses use `{"error": {"code", "message"}}`.
- Use `logging.getLogger(__name__)` per module; configure via
  `kaleta.logging_config.configure_logging()` (honours `KALETA_DEBUG`). No
  `print()` in `src/`.

### Commits
- Conventional Commits: `type(scope): description`, up to about 72
  characters, imperative, no full stop. release-please builds
  `CHANGELOG.md` and the next version from these headers, so do not edit
  `CHANGELOG.md` by hand, and mark a breaking change with `!` or a
  `BREAKING CHANGE:` footer.
- One logical change per commit. The body says what changed and why; the
  diff shows how.
- When a decision is not obvious, add rationale trailers before
  `Co-Authored-By:`, so the next session knows why:
  - `Constraint:` what forced the solution
  - `Rejected:` an alternative and why it lost
  - `Tested:` what was run, with its result
  - `Not-tested:` what was not run. Never claim a test you did not run.
  - `Directive:` guidance for the next change in this place

  ```
  chore(deps): hold nicegui at 4.1.0

  With 4.2.0, ui.number's format no longer rounds the stored value, so
  Enter saves 12.346 and the amount schema refuses it.

  Constraint: 41 number fields rely on format rounding
  Rejected: bumping now and fixing the fields here, which is view work
    that needs its own plan
  Tested: tests/e2e/test_dialog_enter.py, 18 passed on 4.1.0, 3 failed on 4.2.0
  Directive: lift the hold through plan nicegui-4-2-upgrade
  ```

### Language
- Code, identifiers, commit messages, plans and docs: English.
- Conversation with the user: the user's language.
- Example data in code, tests, plans, commits and PRs is made up: the
  repository is public.

### Migrations
- Never edit an applied migration under `alembic/versions/` or
  `alembic_public/versions/`; add a new revision (the `migration-creator`
  subagent does this).

### Naming
- Files: `snake_case.py`
- Classes: `PascalCase`
- Models: singular noun (`Transaction`, `Budget`, `Account`)
- Schemas: suffixed with purpose (`TransactionCreate`, `TransactionResponse`)
- Services: suffixed with `Service` (`TransactionService`)

## Commands
```bash
uv sync                      # Install dependencies
uv sync --group dev          # Install with dev tools
uv sync --extra hosted       # Redis + Supabase Auth client (hosted layout)
uv run kaleta                # Run the app (web mode)
./scripts/test_db.sh up      # The tests' PostgreSQL (podman/docker, :55432, tmpfs) — the only test DB
uv run pytest tests/unit tests/integration -n auto -m "not slow"  # Fast tier, parallel (pre-push)
uv run pytest tests/unit tests/integration -m slow                # Slow tier, serial (verify.sh, main/nightly CI)
uv run pytest tests/e2e -n 4 --dist loadfile                      # E2e as verify.sh --e2e runs it (KALETA_E2E_WORKERS=0: serial)
uv run python scripts/test_cost_report.py  # Where the suite spends its time
# Another server: KALETA_DB_URL=postgresql+asyncpg://… (role needs CREATEDB: each
# xdist worker uses <db>_gw<N>; the shared e2e app <db>_gw<N>_e2e, or <db>_e2e when
# serial; a test's own app <db>[_gw<N>]_e2e_*); one pytest session per server.
uv run ruff check .          # Lint
uv run ruff format .         # Format
uv run mypy src/             # Type check
uv run pre-commit install --hook-type pre-commit --hook-type pre-push  # once per clone
```

## Runtime Modes
Set via `KALETA_MODE` environment variable:
- `web` (default) — browser-accessible web app (installable as a PWA)
- `api` — headless REST API only

## Environment Variables
```
KALETA_DB_URL=postgresql://kaleta:<password>@localhost:5432/kaleta
KALETA_HOST=0.0.0.0
KALETA_PORT=8080
KALETA_MODE=web
KALETA_SECRET_KEY=<change-me>
KALETA_DEBUG=false
KALETA_SESSION_TTL_HOURS=72
KALETA_SESSION_IDLE_HOURS=12
```

## Key Documents
- `docs/architecture.md` — Architecture overview and ADR index
- `docs/adr/` — Architecture Decision Records (one file per ADR)
- `docs/tech-stack.md` — Technology choices and config reference
- `docs/bdd.md` — BDD scenarios in Gherkin, tagged `KAL-<AREA>-<NNN>` + `@automated`/`@manual`
- `docs/roadmap.md` — quarterly roadmap (open-core direction)
- `docs/plans/` — one plan per unit of work; see `docs/plans/README.md` for lifecycle
- `README.md` — Project overview and quick start

### Business and non-functional requirements

Read these when a change touches what they govern; they outrank a plan's
prose if the two disagree (stop and ask).

- `.ai/prd.md` and `docs/product/` — the problem, the audience and the
  product's shape. Read before adding a feature or changing a flow a user
  sees.
- `docs/privacy.md` — what is encrypted, what the operator can see and
  store. Read before touching user data, the data model of a family,
  exports, logs or error events.
- `docs/security/` and `SECURITY.md` — the security assessment and how
  vulnerabilities are reported (the threat model of hosted families is in
  ADR-35). Read before changing
  auth, sessions, MFA, crypto, API exposure or anything that handles
  uploads or external input.
- `.ai/mvp.md` is historical (the March 2026 MVP plan); do not build from it.

## Feature delivery cycle

Every feature — human or agent — follows the same closed loop. **Do not
start implementation without step 1; do not mark work done without step 4.**

```
GitHub issue (@planned) → plan in docs/plans/ → branch → PR → BDD retag → archive plan
```

1. **Plan first.** Before writing feature code, have an active plan in
   `docs/plans/` (create one from the template in `docs/plans/README.md`
   if missing). Set `status: in-progress` when you start. The plan is the
   scope contract — see Working Agreement §1.
2. **One issue = one branch = one PR.** Pick up exactly one GitHub issue
   (or one plan when no issue exists yet). Create a dedicated branch from
   `main`. Open one PR that closes that issue. Do not mix unrelated
   features, plans, or issues in the same branch — triage and review
   depend on this 1:1:1 mapping.
3. **Implement and verify.** Follow the Working Agreement below;
   `./scripts/verify.sh` (with `--e2e` when views change) must pass.
4. **Retag BDD.** Before the PR is ready to merge, update every affected
   `KAL-*` scenario in `docs/bdd.md`: `@planned` → `@automated` (when a
   test covers it) or `@manual` (when verified by hand). Add or update
   tests with `Covers: KAL-*` docstrings. `scripts/spec_coverage.py`
   must stay green.
5. **Archive the plan.** After merge, hand the plan to `plan-archiver`.

### Small findings — the Chore inbox

Not everything deserves the full cycle. Dead code, naming nits, missing
guards, tiny refactors spotted mid-task:

- **If it belongs to the branch you already have open** (same file/area,
  trivially small): fix it there, in its own commit.
- **Otherwise**: add a one-line checkbox to **`docs/plans/chores.md`**,
  in the same commit as the work you were doing. Do not create a
  dedicated issue or plan for it, and do not fix it as a drive-by on an
  unrelated branch (the Working Agreement forbids that). The maintainer
  triages the file periodically: tick it off, or promote it to a plan.

  The inbox lives in the repo, not in GitHub, so that it is versioned
  with the code it describes and reviewable in the PR that noticed it.
  (It used to be issue #20, which is now a pointer to this file.)

Rule of thumb: a plan is for work that spans layers or needs design
decisions; an issue is for work that waits its turn; the inbox is for
one-liners that must not be forgotten.

## Working Agreement (Definition of Done)

Every task, no exceptions:

1. **Scope comes from a plan.** If the task references a file in
   `docs/plans/`, implement ONLY what that plan (or the named section)
   covers. "Not in scope" sections are binding. If work outside scope
   seems necessary, STOP and explain instead of doing it.
2. **Verify before claiming done.** Run `./scripts/verify.sh` (requires
   `uv sync --group dev` first) and include its full output in your final
   report. A task with failing verification is not done — report it as
   blocked with the error.
3. **No silent production changes.** Test-only tasks must not modify
   `src/` except explicitly justified minimal hooks; call out every
   production file you touch and why.
4. **No green-washing.** Never add `skip`/`xfail`, loosen an
   assertion, raise a timeout, or add an `ignore_imports` entry to
   make checks pass without explaining the root cause first.
5. **New behaviour = new scenario.** If you add user-facing behaviour,
   add/update the `KAL-` scenario in `docs/bdd.md` (tag `@automated`
   only when a test covers it) and reference it in test docstrings
   (`Covers: KAL-XXX-NNN`).
6. **Architecture contracts are law.** `lint-imports` failures mean
   your design is wrong, not that the contract needs another ignore.
   `ignore_imports` in `pyproject.toml` holds one entry today
   (`kaleta.db.audit -> kaleta.models.audit_log`, registering a model at
   import time). A new entry needs a comment with the reason and the
   plan's agreement; never add one to make a check pass.
7. **Record decisions.** Non-obvious findings and resolved open
   questions go into the plan's `## Implementation notes`.
8. **E2e is mandatory for view changes.** Any change under
   `src/kaleta/views/` or `web/` requires `./scripts/verify.sh --e2e`,
   not the short gate.
9. **Keep diffs single-purpose.** Repo-wide formatting, lint fixes in
   unrelated files, or drive-by refactors go in a separate commit (or
   are reported for the user to commit separately) — never mixed into
   the task's diff.
10. **Satisfy contracts by design, not by type erosion.** Never
    replace a real type with `Any`, an enum with a bare string, or a
    typed API with a looser one to get past import-linter or mypy.
    Typing-only imports go under `if TYPE_CHECKING:`
    (import-linter excludes them); enums/schemas may be imported from
    `kaleta.schemas` in any layer above it.
11. **Verification tests use BDD literals.** In verification tests,
    expected values must be literals taken from the BDD scenario — never
    computed by calling the service under test.
12. **A screen with an artboard is built from the artboard, and looked at.**
    When a plan names an artboard in `docs/design/restyle/artboards/`, that
    file's markup is the spec — element order, nesting and every inline
    value — and prose about it is commentary. Read it whole before writing
    view code. The plan's criterion is
    `uv run python scripts/restyle_fidelity.py check <id>`, never
    `[manual]`: `shoot <id>`, open both pictures, then `critique <id>` — an
    independent critic session writes the comparison in
    `docs/design/restyle/fidelity/<id>.md`; the implementer never writes or
    edits that report. Fix what is `open`, shoot and critique again.
    `deviation` needs a reason that is not "close enough", and `check`
    requires the tiles that differ most to be named by one.

## Available Subagents

Use the `Agent` tool to delegate to these specialists. Trigger them proactively when the task matches their description — don't wait for the user to ask.

Every subagent ends with the same **return report** (the last section of each
file in `.claude/agents/`): a bottom line with `STATUS: done | partial |
blocked`, then facts with their sources, kept apart from its own assessment,
the decisions it made, what it did not do, and how it verified. When a report
comes back, restate its bottom line in one sentence and compare it with the
task you gave. Check the facts you relay (a re-run, a file read), and treat
`partial` and `blocked` as open work, never as done.

| Agent | When to use |
|---|---|
| `test-runner` | After any code change — verify tests pass; write unit tests for new services, schemas, or input fields |
| `docs-writer` | After features, bug fixes, or architectural changes — keep `docs/architecture.md`, `docs/tech-stack.md`, `README.md` in sync |
| `migration-creator` | After adding or changing any SQLAlchemy model in `src/kaleta/models/` — creates the Alembic migration file |
| `seed-updater` | After adding a new model — adds a per-feature seeder under `src/kaleta/seeders/` with realistic Polish-language example data |
| `i18n-verifier` | After adding or modifying a NiceGUI view — checks all user-facing strings use `t()` and all keys exist in `en.json` / `pl.json` |
| `view-scaffolder` | When adding a completely new page — creates the view file, registers it in `main.py`, adds nav entry, wires service layer, adds i18n keys |
| `scenario-runner` | When implementing or running BDD end-to-end tests from `docs/bdd.md` using pytest-playwright against a live app instance (`http://localhost:8080`) |
| `ux-designer` | When evaluating UI flows, reviewing view files, or auditing UX against BDD scenarios — provides high-level recommendations based on Nielsen heuristics and Kaleta brand guidelines |
| `security-auditor` | After adding API endpoints, services, or any code handling user input/file uploads — runs ruff's bandit-derived `S` rules, reviews suppressions, and reports findings with remediation advice |
| `deps-updater` | Periodically or before releases — checks all packages for available updates, assesses upgrade risk, and applies safe updates to `pyproject.toml` + `uv.lock` |
| `reviewer` | Before claiming a plan done, after a large change, or when asked for a review — read-only, answers the critic questions in `docs/harness/critic-questions.toml` about the branch diff, predicting the DoD gate |
| `plan-archiver` | After the PR that completes a plan is merged — stamps the plan with commit references, flips its status and moves it to `docs/plans/archive/` |

## Goal mode (Claude Code)

`/implement-plan <plan_id>` implements one plan under a deterministic
Definition-of-Done judge: a `Stop` hook that runs the plan's executable
acceptance criteria, `./scripts/verify.sh`, a green-washing check and an
independent review (`scripts/review_gate.sh`) before the session may end.
Headless equivalent: `scripts/plan_runner.sh`. Details, limits and the
Cursor hybrid setup: `docs/goal-mode.md`. While a plan is armed
(`scripts/plan_goal.sh status`), do not ask the user questions — take
plan defaults and record them in Implementation notes; if truly blocked,
`scripts/plan_goal.sh block "<reason>"`.

Before ending a turn while a plan is armed, and again after its PR merges,
go through the two DO-CONFIRM lists in `docs/goal-mode.md` ("Checklists")
and write each item out with its result.
