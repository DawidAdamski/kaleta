---
plan_id: stale-family-session
title: A session whose family is gone signs out instead of failing
area: auth
effort: small
status: archived
archived_at: 2026-12-29
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# A session whose family is gone signs out instead of failing

## Intent

A browser that still holds a session cookie of a family the registry no longer
has as it was (deleted, or the registry rebuilt so that its id now names another
schema) gets `{"error":{"code":"internal_error"}}` on every page, `/logout`
included: the guards read `<old schema>.users` for the revocation watermark, and
that table is gone. The member cannot get out without clearing cookies. The owner
met it twice while trying trial builds (chore inbox, 2026-12-22). Such a session
should count as signed out: a page goes to `/login`, the API answers 401.

## Scope

- One check of the session's family against the registry: present, `ACTIVE`, and
  in the schema the session names. In `kaleta.auth.session`, used by both guards.
- `AuthMiddleware` (page loads): a session that fails the check is signed out and
  sent to `/login?redirect_to=…`, before the revocation check reads its schema.
- The API cookie path (`_require_active_session_family` in `api/deps.py`): it
  already refuses a missing or inactive family; it also refuses a schema that
  does not match, with 401.
- A KAL scenario and tests (integration, through the real guards).
- Tick the chore inbox entry.

Not in scope: caching the registry read (one primary-key read a page load), the
`app_events` write of the error capture into a missing schema (it only happens
because of the 500 this removes), bearer tokens (they name their family and
already go through the registry).

## Acceptance criteria

- `uv run pytest tests/integration/test_session_writes.py tests/integration/test_session_revocation_guards.py -q`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh`

## BDD

- KAL-TEN-027 (new): a session of a family that is gone or moved signs out.

## Open questions

- Where does a page go? Default: `/login?redirect_to=<path>`, as the guard does for
  a session without a family; no reason text, the member just signs in again.
- What does the API answer? Default: 401 `unauthorized`, as for a deleted family,
  so the SPA goes to sign-in as it does for any ended session.

## Implementation notes

- **One check, two guards.** `session_family_current` in `auth/session.py` reads
  the registry row by id and compares status and schema. `AuthMiddleware` asks it
  right after resolving the session's family and before the expiry, revocation and
  unlock checks, all of which may read the family's schema. `api/deps.py` already
  read the registry row (missing or inactive refused); it now uses the same check,
  which adds the schema comparison. Nothing else in the API path changed.
- **Why the schema.** The owner's case: the trial database was rebuilt, the new
  family got the same id 1 in a new schema, so the API's id-and-status check passed
  and the revocation read hit `<old schema>.users`. Comparing the schema closes it.
- **Cost.** One primary-key read of `public.tenants` per page load in the UI guard;
  the API path read it already. Not cached (plan: not in scope).
- **Open questions** took their defaults: a page goes to `/login?redirect_to=<path>`
  with no reason text; the API answers 401 `unauthorized`.
- **Tests.** `test_session_writes.py::test_a_session_whose_family_moved_is_refused`
  (API reads and a write, 401) and
  `test_session_revocation_guards.py::test_a_page_load_of_a_family_that_is_gone_goes_to_login`
  (another schema, then an id the registry lacks; a fresh session still loads). Both
  failed before the fix with 500 / the missing-table error.

## Implementation

Landed on 2026-12-29 (PR #589).

| SHA | Author | Date | Message |
|---|---|---|---|
| `45b3afc9` | Dawid Adamski | 2026-12-29 | Merge pull request #589 from DawidAdamski/plan/stale-family-session |

**Files changed:**
- docs/bdd.md
- docs/harness/runs/stale-family-session.jsonl
- docs/plans/chores.md
- docs/plans/stale-family-session.md
- src/kaleta/api/deps.py
- src/kaleta/auth/middleware.py
- src/kaleta/auth/session.py
- tests/integration/test_session_revocation_guards.py
- tests/integration/test_session_writes.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
