---
adr_id: "017"
title: "Progressive Web App (PWA) Support"
status: accepted
---

# ADR-17: Progressive Web App (PWA) Support

- **Decision**: Add PWA support via `src/kaleta/pwa.py`, which registers `/manifest.json`, `/sw.js`, and `/static` endpoints on the NiceGUI/FastAPI app. `PWA_HEAD` (meta tags + service worker registration script) is injected via `ui.add_head_html()` in every page. `pwa.setup()` runs in `main.py` before views register, for both `web` and `app` modes.
- **Rationale**: PWA support allows Kaleta to be installed on mobile and desktop as a standalone app without a separate native build. The service worker handles navigations only: a page comes from the network, and when that fails the worker shows `offline.html`, the one file it stores. Static files are left to the browser's HTTP cache, and nothing of the user's stays in the app cache.
- **Consequence**: Static files live in `src/kaleta/static/` (manifest, service worker, offline page, icons). The `pwa` module owns all PWA-related routes and keeps them out of `main.py` and individual views.
