---
plan_id: nicegui-removal
title: Remove NiceGUI
area: architecture
effort: medium
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Remove NiceGUI

Parent: [leave-nicegui](leave-nicegui.md). Decision: [ADR-42](../adr/042-vue-spa-replaces-nicegui.md).


## Intent

When the last screen is ported, NiceGUI still runs the app, stores the sessions
and mounts the PWA. Remove it, so that one UI stack is left.

## Scope

- A `SessionStore` implementation without NiceGUI, over Redis/Valkey or files,
  behind the protocol from `spa-session-writes`. It keeps what the current one
  guarantees: file permissions, sweeping, and no secrets in the session.
- `main.py` builds a plain FastAPI app. `KALETA_MODE=api` keeps working.
- `pwa.py`, `i18n/`, `debug_info.py` and `auth/` lose their NiceGUI imports.
- The SPA answers every UI path, and the list of ported paths goes.
- The strict content security policy applies everywhere.
- Delete `src/kaleta/views/` and what only it used, the `nicegui` dependency and
  `NICEGUI_*` settings, with a note for self-hosters.
- Import-linter contracts, `AGENTS.md`, `docs/architecture.md`,
  `docs/tech-stack.md` and the subagents that mention NiceGUI are updated.

Not in scope: refactoring services; that is `swarm-refactor`.

## Acceptance criteria

- `test ! -d src/kaleta/views`
- `uv run python -c "import importlib.util,sys; sys.exit(importlib.util.find_spec('nicegui') is not None)"`
- `grep -q "KAL-SPA-010" docs/bdd.md`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`

## BDD (reserved ids)

- KAL-SPA-009: after the upgrade a member signs in and finds their preferences.
- KAL-SPA-010: no page requests a NiceGUI asset or opens a websocket.

## Touchpoints

- `src/kaleta/main.py`, `src/kaleta/auth/`, `src/kaleta/pwa.py`,
  `src/kaleta/i18n/__init__.py`, `src/kaleta/security_headers.py`,
  `src/kaleta/services/nicegui_storage_service.py`, `pyproject.toml`

## Open questions

- Existing sessions. Default: everybody signs in once more after the upgrade.
  Preferences that live only in NiceGUI's storage are moved first.
- Agents under `.claude/agents/` that describe NiceGUI are harness files.
  Default: a separate `harness: true` commit by the owner.

## Implementation notes

(filled in as work progresses)
