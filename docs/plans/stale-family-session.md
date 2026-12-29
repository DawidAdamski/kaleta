---
plan_id: stale-family-session
title: A session whose family is gone signs out instead of failing
area: auth
effort: small
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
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

(filled in as work progresses)
