---
adr_id: "042"
title: "A Vue SPA Replaces NiceGUI, Screen by Screen"
status: accepted
---

# ADR-42: A Vue SPA Replaces NiceGUI, Screen by Screen

- **Context**: ADR-1 chose NiceGUI so that one Python codebase could serve
  the UI. It got Kaleta this far, and it now costs more than it saves:
  - `src/kaleta/views/` holds about 39,500 lines in 181 files and 54 pages.
    Page functions grow into closures of hundreds of lines (`import_page` is
    over 1,000), because state lives in the page function.
  - The server renders every screen and holds its state, so the server has to
    see every value in the clear. That rules out end-to-end encryption
    whatever else changes ([encryption posture](../security/encryption-posture.md)).
  - Every open tab keeps a websocket and server memory.
  - The content security policy must allow `unsafe-inline` and `unsafe-eval`
    for scripts (`src/kaleta/security_headers.py`).
  - Views call services directly (ADR-32), so the REST API lags behind the
    UI: 30 of the 53 service classes that views name appear nowhere in
    `src/kaleta/api/`.

- **Decision**:
  - **Vue 3, Quasar and TypeScript**, in `web/` in this repository. NiceGUI
    is itself built on Vue and Quasar, so the look, the components and the
    design tokens carry over.
  - **Screen by screen, on the same FastAPI app.** A ported screen keeps its
    URL: the server answers that path with the SPA shell instead of a NiceGUI
    page. There is one list of ported paths. Links between the two halves are
    ordinary page loads.
  - **The browser talks to `/api/v1` only.** The TypeScript client is
    generated from the OpenAPI document. No private endpoints for the UI.
  - **The session stays a server session in an HttpOnly cookie.** The SPA
    never holds a bearer token. Cookie-authenticated writes, refused today,
    are allowed with a same-origin check and a CSRF token.
  - **Business rules move to services before a screen is ported.** They are
    not rewritten in TypeScript.
  - **The old view is deleted in the pull request that ports it.** Rollback
    is a revert. The pilot is the one exception: its old view stays until the
    go or no-go decision.
  - **NiceGUI views are frozen**: bug fixes only, no refactoring and no new
    screens, once the pilot is accepted.
  - **An SPA is not end-to-end encryption.** The server still decrypts, and
    it still delivers the code that would do the encrypting. Kaleta does not
    call the result "end-to-end" or "zero-knowledge".

- **Rationale**: Porting one screen at a time keeps the app releasable
  throughout and lets the pilot stop the project cheaply. Keeping URLs means
  bookmarks, the PWA start page and the end-to-end tests' navigation survive.
  Generating the client makes a mismatch between the API and the UI a compile
  error.

- **Alternatives considered**:
  - *Stay on NiceGUI and refactor the views.* Improves the code, removes none
    of the other costs, and spends the effort on code this ADR would delete.
  - *Rewrite everything, then switch.* A long time with nothing to release,
    and two versions of every screen drifting apart.
  - *A separate path such as `/app` for ported screens.* Every URL would
    change twice, and both versions of a screen would stay reachable.
  - *React or Svelte.* Workable, but the Quasar components and styling already
    in use would have to be replaced as well.
  - *Server-rendered HTML with htmx.* Lighter, but the server still renders
    every value, which is the constraint this ADR wants to remove.

- **Consequences**:
  - A second toolchain (Node, TypeScript, ESLint) in development, CI and the
    container build. The runtime image stays Python only.
  - Two UI stacks live side by side until the last screen is ported.
  - 55 of the 86 files in `tests/e2e/` mention NiceGUI or Quasar class names
    and need new selectors when their screen moves.
  - The API becomes the full contract of the product, so it needs the access
    checks that views apply today.
  - `auth/`, `i18n/`, `pwa.py` and `main.py` import NiceGUI and have to be
    freed from it before the dependency can go.
  - This ADR supersedes ADR-1 and amends ADR-9 (per-user
    settings), ADR-17 (PWA) and ADR-32 (views call services directly).

- **Accepted** by the owner on 2026-12-21, after the pilot
  ([spa-pilot-tags](../plans/archive/spa-pilot-tags.md)). It met its exit criteria but one,
  in part: the porting guide is enough for a small screen, not yet for one with a
  table. So the first screen with a table is ported alone, before the others.

- **What would reverse it**: that first screen with a table shows that the large
  screens cost far more than they give.
  Then the shell and the pilot screen are removed; the API and session work
  stays useful on its own.

Plan: [leave-nicegui](../plans/leave-nicegui.md).
