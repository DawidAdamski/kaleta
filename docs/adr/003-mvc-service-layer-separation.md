---
adr_id: "003"
title: "MVC + Service Layer Separation"
status: superseded
---

# ADR-3: MVC + Service Layer Separation

- **Decision**: Strict separation between Models, Views, Controllers, and Services.
- **Rationale**: Clean separation of concerns enables independent testing, reuse
  of business logic across UI and API, and easier future changes.
- **Consequence**: Slightly more files/boilerplate, but much better maintainability.

> **Superseded** by [ADR-32](032-retire-the-controller-layer-views-call-services-directly.md):
> there is no controller layer; views and API routes call services directly.
> The service-layer separation itself stands.
