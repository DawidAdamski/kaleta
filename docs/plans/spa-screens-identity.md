---
plan_id: spa-screens-identity
title: Port sign-in, unlock, settings and admin
area: frontend
effort: large
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Port sign-in, unlock, settings and admin

Parent: [leave-nicegui](leave-nicegui.md). Decision: [ADR-42](../adr/042-vue-spa-replaces-nicegui.md).


## Intent

The security-sensitive screens, last on purpose: by then the patterns are settled, and a mistake here costs the most.

This is a parent plan: one `spa-screen-<name>` plan and one pull request per
screen, following `docs/architecture/porting-a-screen.md`. The inventory may
merge or drop entries.

## Screens

- Settings (`settings/`), one plan per few tabs
- Sign-in, MFA, magic link, registration, joining, password reset and change
- Unlock with the data passphrase (`unlock.py`)
- Instance admin (`admin.py`)

## Points to watch

- A data passphrase reaches the server in a request body instead of over the websocket. It must never appear in a log, an error event or a URL.
- Password managers must keep working: same field names and `autocomplete` values.
- Rate limits and the single error message for a wrong account or password stay as they are.
- MFA enrolment, backup and restore, and account deletion need a fresh authentication check in the API, not only in the screen.
- Run `security-auditor` on every pull request in this group, and read `docs/privacy.md` and `docs/security/` first.

## Scope

- In: the screens above, the rules they hide moved into services, the old views
  deleted, their end-to-end tests ported.
- Not in scope: new features, a new look, screens of other groups.

## Acceptance criteria

- `test ! -e src/kaleta/views/settings`
- `test ! -e src/kaleta/views/login.py`
- `test ! -e src/kaleta/views/unlock.py`
- `test ! -e src/kaleta/views/admin.py`
- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`

## BDD

No new ids. The existing scenarios of these screens keep their ids and their
meaning; a scenario that is still `@manual` is automated before its screen is
ported.

## Touchpoints

- `web/src/`, `src/kaleta/views/`, `src/kaleta/services/`, `tests/e2e/`,
  `docs/bdd.md`

## Open questions

- Order inside the group. Default: smallest first, so the shared components
  exist before the largest screen needs them.

## Implementation notes

(filled in as work progresses)
