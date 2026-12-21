---
plan_id: spa-session-store
title: A session store that does not need NiceGUI
area: security
effort: large
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# A session store that does not need NiceGUI

Parent: [leave-nicegui](leave-nicegui.md). Decision: [ADR-42](../adr/042-vue-spa-replaces-nicegui.md).

## Intent

Sessions live in NiceGUI's `app.storage.user`. The dependency cannot be removed
while `auth/` reads and writes it directly, most of all `auth/session.py`. This
was one line of `spa-session-writes`; the review showed it is a plan of its own.

## Scope

- A `SessionStore` protocol that covers what the code uses: reading and writing
  fields, creating and rotating a session, clearing it, and finding the session
  of the current request.
- First NiceGUI's storage behind the protocol, with no change in behaviour. Then
  a second implementation over Redis/Valkey or files, tested against the same
  suite. `nicegui-removal` makes the switch.
- Writes change single fields. Two replicas must not undo each other's change; a
  sign-out must never be overwritten by a slower write.
- Navigation calls (`ui.navigate.to`) leave `auth/session.py`; callers redirect.
- `i18n` sits below `auth` in the import contract and must not import it. It gets
  a language resolver installed from above, like `install_tenant_resolver`.
- `tests/unit/auth/test_session_contents.py`, which reads the source for direct
  storage writes, checks the protocol instead. It must still fail when somebody
  puts a secret into a session.
- What NiceGUI's file store guarantees today stays: directory `0700`, files
  `0600`, and sweeping of old sessions.

Not in scope: the 143 uses in `views/`, which go away with the views; a new cookie
name; signing people out.

## Acceptance criteria

- `uv run pytest tests/unit/auth -q`
- `uv run pytest tests/integration -q -k "session"`
- `uv run lint-imports`
- `./scripts/verify.sh --e2e`

## BDD

No new ids. Every session scenario keeps its meaning and passes with both
implementations.

## Touchpoints

- `src/kaleta/auth/session.py`, `src/kaleta/auth/key_share.py`,
  `src/kaleta/auth/unlock.py`, `src/kaleta/auth/admin.py`,
  `src/kaleta/auth/middleware.py`, `src/kaleta/i18n/__init__.py`,
  `src/kaleta/services/nicegui_storage_service.py`, `tests/unit/auth/`

## Open questions

- Preferences and session data share one record today. Default: keep them together
  here, and let the settings port move preferences to the database.

`src/kaleta/auth/*` is a high-risk path: run `security-auditor` before the PR.

## Implementation notes

(filled in as work progresses)
