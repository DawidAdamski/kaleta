---
plan_id: spa-api-payees
title: The API covers the payees screen
area: api
effort: medium
status: in-progress
roadmap_ref: ../roadmap.md#leave-nicegui
---

# The API covers the payees screen

Parent: [spa-api-gaps](spa-api-gaps.md). Followed by
[spa-screen-payees](spa-screen-payees.md). Decision:
[ADR-42](../adr/042-vue-spa-replaces-nicegui.md).

## Intent

`/payees` is the first screen with a table to leave NiceGUI. Its page calls services
the API does not offer, and holds rules an API client gets around. Close both gaps
first, while the NiceGUI page keeps working.

## Scope

- `GET /api/v1/payees/` also returns each payee's `transaction_count` and `identities`,
  in a fixed number of queries. The other routes that return a payee stay as they are.
- `GET /api/v1/payees/look-alikes?max_distance=` returns the groups of
  `DedupeService.similar_payees`, each with its suggested `keeper_id`: the payee with
  the most transactions, the lowest id on a tie. `max_distance` is 1 to 5, default 2.
  The NiceGUI component uses the same suggestion instead of working it out itself.
- `GET /api/v1/session` also returns `payee_dedupe_max_distance`, cleaned up as
  `views/settings/user_prefs.py` does. One function holds that rule.
- A name that is taken: 409 with `field: "name"` and a translation, from `PayeeService`,
  on create and update. Today it is a 500.
- `PayeeCreate` and `PayeeUpdate` strip text; blank optional text becomes null; a blank
  name is refused at its field. `PayeeResponse` gets no new rule, so old rows stay
  readable: it no longer inherits from the request schema.
- An identity's pattern has its inner whitespace collapsed by the schema.
- Refusals of the payee routes carry `message_key`, and `field` where one input is to
  blame. `last_identity` keeps its code.
- `POST /api/v1/payees/merge` is the one merge for the page. Make sure it and
  `DedupeService.merge_payees` move the same references, and that a keeper that does
  not exist is a 404 which changes nothing.

Not in scope: any page; paging or search on the server (names are encrypted, so the
server reads all of them either way); undo for a manual merge; hiding look-alikes that
were dismissed in Housekeeping (goes to `chores.md`).

## Acceptance criteria

- `uv run pytest tests/integration tests/unit -q -k "payee"`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`

## BDD

- KAL-PAY-011: an API client reads the payees with their counts and identities.
- KAL-PAY-012: an API client reads the look-alike payees and the suggested keeper.

## Touchpoints

- `src/kaleta/api/v1/payees.py`, `src/kaleta/api/v1/session.py`,
  `src/kaleta/schemas/payee.py`, `src/kaleta/schemas/payee_identity.py`,
  `src/kaleta/services/payee_service.py`, `src/kaleta/services/dedupe_service.py`,
  `src/kaleta/views/components/payee_merge.py`,
  `src/kaleta/views/settings/user_prefs.py`, `src/kaleta/i18n/locales/`,
  `web/src/generated/`, `docs/bdd.md`

## Open questions

- Can a taken name be refused in a race? Default: the check in the service is enough;
  the unique index still protects the data.

## Implementation notes

(filled in as work progresses)
