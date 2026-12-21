---
plan_id: spa-api-gaps
title: The API covers what the screens do
area: api
effort: large
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# The API covers what the screens do

Parent: [leave-nicegui](leave-nicegui.md). Decision: [ADR-42](../adr/042-vue-spa-replaces-nicegui.md).


## Intent

Views call 53 service classes and 30 of them are not named anywhere in
`src/kaleta/api/`. A screen cannot be ported before its API exists.

This is a parent plan. Each wave becomes its own plan (`spa-api-<group>`) when
its group starts, sized by `spa-screen-inventory`.

## Waves

- **Ledger:** `CurrencyRateService`, `MemberNameService`, `DedupeService`,
  `CategoryTemplateService`.
- **Planning:** `WizardProjectionService`, `PlannedPriceDriftService`,
  `YearlyPlanService`, `WizardMentorService`, `WizardActionService`,
  `ScenarioService`, `UnplannedRadarService`, `AnnualReviewService`,
  `SalaryService`, `MonthlyReadinessService`, `GiftService`.
- **Insight:** `SavedReportService`, `AssetService`, `CreditService`.
- **Import:** `ImportService`.
- **Identity:** `AuditService`, `AuthService`, `BackupService`,
  `BugReportService`, `DataService`, `HostedMfaService`, `HouseholdService`,
  `KeyService`, `LocalIdentityService`, `NbpRateService`,
  `InstanceAdminService`.

The list compares class names. A service in the API may still lack a method a
screen needs, and one on the list may not need an endpoint; the inventory settles
both.

## Rules for every endpoint

- Routes stay thin; the rule lives in the service.
- Pydantic schemas in and out, amounts as strings, `KaletaError` for failures.
- Every write has a test that another family's member is refused, and one for
  the role check where a role applies.
- One request per screen load where practical. No endpoint that returns a whole
  table when the screen shows a page of it.
- Confirmation steps that only a view applies today move too, such as the MFA
  step before a household changes its owner (`views/settings/household_tab.py`).
- Additive changes only: self-hosters already script against `/api/v1`.

Not in scope: endpoints no screen needs; GraphQL.

## Acceptance criteria

- `uv run python scripts/screen_inventory.py check --api`
- `uv run pytest tests/integration -q -k "api"`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh`

The `--api` mode, added by the first wave, fails while the inventory lists a
missing endpoint.

## Touchpoints

- `src/kaleta/api/v1/`, `src/kaleta/schemas/`, `src/kaleta/services/`,
  `docs/bdd.md`

## Open questions

- Long work such as a forecast or a backup. Default: a normal request while it
  stays under a few seconds; otherwise start it and poll.

## Implementation notes

(filled in as work progresses)
