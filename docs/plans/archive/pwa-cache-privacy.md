---
plan_id: pwa-cache-privacy
title: The service worker keeps no page of the user's, and offline works
area: pwa
effort: small
status: archived
archived_at: 2026-12-13
roadmap_ref: ../../roadmap.md#ux
---

# The service worker keeps no page of the user's, and offline works

## Intent
Kaleta's service worker stores the page `/` on the device. If it installs or updates
while the browser is signed in, that copy holds the account's e-mail and stays after
logout. If it installs signed out, the copy is a redirect that browsers refuse to show
offline. Store one small static page instead, and nothing else. Findings F1–F5 of the
[audit](../../ux/modern-web-audit.md).

## Scope
1. **Offline page.** New `src/kaleta/static/offline.html`: self-contained (inline
   CSS, no script, no external file), `lang="en"`, one English sentence, the same
   sentence in Polish in an element with `lang="pl"`, and `<a href="/">` to try again.
   Light and dark through `prefers-color-scheme`.
2. **`static/sw.js` handles navigations only.**
   - `CACHE_NAME` is `'kaleta-v3'`. The existing `activate` handler deletes every other
     cache, which removes the stored `/` from devices that have it today.
   - On install, store only `/static/offline.html`, fetched with
     `new Request(url, {cache: 'reload'})` so the browser's own cache cannot answer with
     an old copy. A comment says: bump `CACHE_NAME` when `offline.html` changes.
   - A navigation goes to the network; when that fails, answer with the offline page.
     Nothing fetched is ever stored.
   - Delete the branch that caches `/static/` and `/_nicegui/`. The browser's HTTP cache
     already does that job (NiceGUI's files are `immutable` for a year, `/static/` is
     kept for an hour), and the branch is what kept old and broken files for good.
   - With no such branch, the early returns for `/api/` and for other origins have
     nothing left to guard; a request that is not a navigation is left alone.
3. **`pwa.py`.** `/sw.js` and `/manifest.json` are sent `Cache-Control: no-cache`.
   `apple-touch-icon` points at `/static/icons/icon-180.png`.
4. **Icons.** Add `icon-180.png`, `icon-192.png`, `icon-512.png` and
   `icon-maskable-512.png` (the glyph inside the central 80 % on a `#F3EFE7` ground)
   under `static/icons/`: one render of `icon.svg` with the Playwright Chromium the repo
   already uses. Commit the pictures, not the script. The manifest lists the SVG (purpose
   `any`), 192, 512, and the maskable file as the only one with `"purpose": "maskable"`.
5. **No shared caching of responses that carry the session cookie.** The cookie cannot
   be taken off in Kaleta's middleware, because NiceGUI adds `SessionMiddleware` outside
   it. Change the cache header, in the two places that set it:
   - `SecurityHeadersMiddleware` replaces the word `public` in `Cache-Control` with
     `private`. This covers `/static/`.
   - `run_web` passes `cache_control_directives="private, max-age=31536000, immutable,
     stale-while-revalidate=31536000"` to `ui.run`. This covers NiceGUI's own files,
     whose header is set by a middleware outside Kaleta's.
   - Correct the two comments that call Kaleta's middleware the outermost one
     (`main.py` in `run_web`, the docstring of `security_headers.py`).

Not in scope: using the app offline, push notifications, an install prompt,
`Clear-Site-Data` on logout (nothing personal is stored any more).

## Acceptance criteria

- `uv run pytest tests/unit/test_pwa.py tests/integration/test_security_headers.py -q`
- `uv run pytest tests/e2e/test_pwa_offline.py -q`
- `uv run python scripts/spec_coverage.py`

Tests to write:

- Unit: each manifest icon exists and has the size it claims, read from the PNG header
  (Pillow is not a direct dependency). `test_sw_guards_api_calls` is replaced by one that
  checks the worker returns early unless `request.mode` is `navigate`: the guard goes
  because the code it guarded goes.
- Integration: `public, max-age=3600` leaves the middleware as `private, max-age=3600`;
  `no-store` is unchanged.
- E2e: `Cache-Control` of `/static/icons/icon.svg` and of
  `/_nicegui/<version>/static/nicegui.js` has no `public`.
- E2e KAL-PWA-001: signed in, wait for `navigator.serviceWorker.controller`, open `/` and
  `/transactions`, then list every entry of every cache. The only entry is
  `/static/offline.html`.
- E2e KAL-PWA-002: with the worker in control, go offline with
  `context.set_offline(True)` and navigate; the offline page is shown. Try first whether
  `set_offline` also cuts off the worker's own requests in the installed Playwright. If
  it does not, use a server of the test's own (`_RestartableServer` in `test_auth.py`)
  and stop it.

## BDD
New feature "Installed app" in `docs/bdd.md`: KAL-PWA-001 "Nothing of mine stays in the
browser's app cache" and KAL-PWA-002 "Without a connection the app says so".

## Touchpoints
Depends on: nothing. `src/kaleta/static/sw.js`, `src/kaleta/static/offline.html` (new),
`src/kaleta/static/manifest.json`, `src/kaleta/static/icons/*.png` (four new),
`src/kaleta/pwa.py`, `src/kaleta/main.py`, `src/kaleta/security_headers.py`,
`tests/unit/test_pwa.py`, `tests/integration/test_security_headers.py`,
`tests/e2e/test_pwa_offline.py` (new), `docs/bdd.md`, and the sentences that describe the
worker in `docs/adr/017-progressive-web-app-pwa-support.md`, `docs/architecture.md` and
`docs/tech-stack.md`.

## Open questions
None.

## Implementation notes

- **`set_offline` is enough.** In the installed Playwright it cuts off the worker's own
  requests too, so KAL-PWA-002 needs no server of its own.
- **KAL-PWA-001 also covers the upgrade.** The test first stores a signed-in `/` in a
  `kaleta-v2` cache, as the old worker did, and checks that it is gone afterwards.
- **`test_sw_guards_api_calls` is removed**, as the plan says: the branch it looked for no
  longer exists. Its replacement checks that the worker returns before `respondWith`
  unless the request is a navigation.
- **The maskable icon is at 62 %, not 80 %.** A mask may be a circle 80 % wide, and the
  corners of a rounded tile that fills an 80 % square stick out of it. At 62 % the whole
  tile fits inside the circle.
- **`icon-180.png` is opaque.** iOS paints transparent corners black, so they carry the
  ground colour; the iOS mask cuts them off anyway.
- **KAL-SEC-006 gains a line** about `Cache-Control`, and the e2e header test covers it
  there: the header is a security header, not part of the installed app.
- **With `KALETA_SECURITY_HEADERS_ENABLED=false`** `/static/` is `public` again, because
  the middleware is not registered. NiceGUI's files stay `private`.

## Implementation

Landed on 2026-12-13 (PR #489).

| SHA | Author | Date | Message |
|---|---|---|---|
| `0b25324d` | Dawid Adamski | 2026-12-13 | Merge pull request #489 from DawidAdamski/plan/pwa-cache-privacy |

**Files changed:**
- docs/adr/017-progressive-web-app-pwa-support.md
- docs/architecture.md
- docs/bdd.md
- docs/harness/runs/pwa-cache-privacy.jsonl
- docs/plans/pwa-cache-privacy.md
- docs/tech-stack.md
- src/kaleta/main.py
- src/kaleta/pwa.py
- src/kaleta/security_headers.py
- src/kaleta/static/icons/icon-180.png
- src/kaleta/static/icons/icon-192.png
- src/kaleta/static/icons/icon-512.png
- src/kaleta/static/icons/icon-maskable-512.png
- src/kaleta/static/manifest.json
- src/kaleta/static/offline.html
- src/kaleta/static/sw.js
- tests/e2e/test_pwa_offline.py
- tests/integration/test_security_headers.py
- tests/unit/test_pwa.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
