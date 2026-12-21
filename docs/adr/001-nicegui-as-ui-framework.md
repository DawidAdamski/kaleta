---
adr_id: "001"
title: "NiceGUI as UI Framework"
status: superseded
---

# ADR-1: NiceGUI as UI Framework

- **Decision**: Use NiceGUI for the web frontend.
- **Rationale**: Python-native, builds on FastAPI/Starlette, supports both web and
  desktop (app) mode, no need for separate JS frontend.
- **Consequence**: API layer comes "for free" since NiceGUI wraps FastAPI.

> **Amended** by [ADR-38](038-postgresql-only-one-tenancy-layout.md) §7: the
> desktop (app) mode is removed; Kaleta installs as the PWA of
> [ADR-17](017-progressive-web-app-pwa-support.md).

> **Superseded** by [ADR-42](042-vue-spa-replaces-nicegui.md): screens move one by
> one to a Vue app in `web/`. NiceGUI draws the rest until the last one has moved.
