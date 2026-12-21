---
plan_id: spa-pilot-tags
title: Pilot — the Tags screen in the SPA
area: frontend
effort: medium
status: archived
archived_at: 2026-12-21
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# Pilot — the Tags screen in the SPA

Parent: [leave-nicegui](../leave-nicegui.md). Decision: [ADR-42](../../adr/042-vue-spa-replaces-nicegui.md).


## Intent

Port one small, complete screen and measure what it costs, before committing to
the other pages. Tags has a list, a form, validation, a delete with a
confirmation, and an API that already covers it (`src/kaleta/api/v1/tags.py`).

## Scope

- `/tags` served by the SPA, with the behaviour of `src/kaleta/views/tags.py`.
- KAL-TAG-001 to 008, `@manual` today, become `@automated`. The tests are
  written against the **NiceGUI** screen first and must pass there, then pass
  against the SPA with only their selectors changed.
- The accessibility check in `tests/e2e/test_accessibility.py` covers the new
  screen.
- A porting guide, `docs/architecture/porting-a-screen.md`, written from what
  the pilot taught.
- The old view stays in the repository, unrouted, until the decision. A "go"
  deletes it in this plan's last commit.
- Needed by the first ported screen, because the shell cannot do without them:
  - signing out through the API (`DELETE /api/v1/session`), with the steps of the
    NiceGUI menu, wired into the account menu;
  - saving the dark mode and the collapsed sidebar of this browser
    (`PATCH /api/v1/session`), under the keys NiceGUI reads.

Not in scope: new tag features.

## Exit criteria for "go"

Record the numbers in Implementation notes; the owner decides.

- Every KAL-TAG scenario passes, and none was weakened.
- No business rule was rewritten in TypeScript.
- The first visit and a repeat visit to `/tags` are no slower than NiceGUI's,
  measured on the same machine.
- `verify.sh --e2e` takes at most 10% longer than before the pilot.
- The porting guide is enough for a fresh agent to plan a second screen without
  asking questions.

## Acceptance criteria

- `uv run pytest tests/e2e -q -k "tags"`
- `grep -q "KAL-SPA-008" docs/bdd.md`
- `test -f docs/architecture/porting-a-screen.md`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- `[manual]` The owner recorded "go" or "no-go", and ADR-42 is `accepted` or
  `rejected` accordingly.

## BDD (reserved ids)

- KAL-SPA-008: moving from a ported screen to one that is not, and back, keeps
  the session.
- KAL-SPA-015: signing out from a ported screen.
- KAL-SPA-016: dark mode and the collapsed sidebar are kept from a ported screen.

## Touchpoints

- `web/src/`, `src/kaleta/views/tags.py`, `src/kaleta/main.py`,
  `tests/e2e/`, `docs/bdd.md`

## Open questions

- The icon picker's long list. Default: keep the same icons.

## Implementation notes

### Measurements

NiceGUI and SPA, taken on 2026-12-21 on one Mac, from the same commit: two apps
side by side, one with the old view registered, each with 30 made-up tags. Chromium
through Playwright, 1280x800, signed in, no SQL logging, encryption off, gzip on.
Runs alternate between the two, a new browser context each time; the first round is
thrown away. "Visible" is the first animation frame with all 30 cards in the page,
counted from the start of the navigation. A repeat visit is a full page load with a
filled HTTP cache. Transferred bytes include headers and websocket frames.

Median (middle half) in milliseconds:

| Conditions | Visit | NiceGUI | SPA | Runs each |
|---|---|---|---|---|
| This machine | first | 221 (220–222) | 157 (154–160) | 20 |
| This machine | repeat | 222 (221–223) | 136 (128–143) | 20 |
| 4x slower CPU, 10 Mbit/s, 40 ms | first | 890 (882–897) | 644 (640–647) | 20 |
| 4x slower CPU, 10 Mbit/s, 40 ms | repeat | 613 (611–614) | 358 (355–361) | 20 |
| 4x slower CPU, 10 Mbit/s, 150 ms | first | 1467 (1464–1470) | 1296 (1294–1303) | 12 |
| 4x slower CPU, 10 Mbit/s, 150 ms | repeat | 816 (813–817) | 683 (679–688) | 12 |

| Transferred | NiceGUI | SPA |
|---|---|---|
| First visit | 756 kB, 24 requests | 468 kB, 13 requests |
| Repeat visit | 78 kB, 1 request | 6 kB, 5 requests |

From "Save" to the new card on this machine, 20 runs: NiceGUI 40 ms (37–42), SPA
32 ms (30–33).

What speaks against the SPA:

- The lead shrinks as the server gets further away: 42% at 40 ms, 16% at 150 ms on
  a repeat visit. The SPA asks three times in a row (page, session, tags) and
  NiceGUI sends the list with the page.
- Saving feels the same: 8 ms less is not something a member can see.
- The two halves share no cache. A member who goes from a NiceGUI page to `/tags`
  for the first time downloads both. All screens ported, that cost is gone.
- The Mac did other work at the time, so the absolute numbers are not a benchmark. The runs alternated, so the comparison holds.

Not measured: a real phone, Safari and Firefox, and encryption on, which adds the
same work to both.

### Exit criteria

| Criterion | Result |
|---|---|
| Every KAL-TAG scenario passes, none weakened | Yes. The tests needed no new selector. One changed: KAL-TAG-007 now also asserts the error, which the old page never showed. |
| No business rule in TypeScript | Yes. Two display values are there: the colour and the icon of a tag that has none, from `schemas/tag.py`. |
| No slower than NiceGUI | Yes, in all six comparisons. |
| `verify.sh --e2e` at most 10% longer | Yes, just: 324 s against 297 s on `main`, 9% longer, one run each on the same machine. The browser tests grew from 187 s to 208 s. |
| The guide is enough for a fresh agent | Partly. A reviewer followed it on paper for `/payees`, an L screen, and found four contradictions and about ten open points. The contradictions and what could be answered are fixed. It fits a small screen; tables, inline editing and merging have no pattern yet. No screen has been ported with it. |

### The owner's decision

**Go**, on 2026-12-21, after trying the page on example data. One change was asked for:
a tag without a colour was grey in the list and blue in its form.

### Decisions

- **A tag without a colour is blue (`#42A5F5`) everywhere**: in the list, in its form and
  on the ledger's chips. The old page showed grey outside the form. The value is
  `DEFAULT_TAG_COLOR` in `schemas/tag.py`; nothing is written to the tag.

- **The defaults are for display.** `#42A5F5` and `label` are what a new form shows. As
  defaults of the request schema they would colour every tag an API client creates without a colour.
  Editing a tag without a colour still fills them in, as before.
- **Icon names** have only letters, digits, `_` and `-`. The page's icon component reads
  `img:` and `svguse:` as an address, which the page's policy stops today.
- **A sign-out that cannot be recorded still signs out.** The failure is logged.
- **Colour format**: `#rgb` or `#rrggbb`, and an opacity after it is cut off. A stored
  value that breaks the rule is still shown; saving its form asks for a valid one.
- **Refusals carry `field`, `message_key` and `params`** (`api/errors.py`). The message
  stays English for every other client. The SPA shows a refusal at the field of the
  open form, or as a toast.
- **The end-to-end suite builds the frontend** (`tests/e2e/frontend.py`), once for all
  workers and only when its sources changed.

### Differences from the old page

- The icon picker is a grid. The old code meant one and drew a single column.
- A duplicate name, a colour that is no colour and a text that is too long are
  refused at their field. The old page accepted most wrong colours and said nothing
  about the other two.
- "Tag name is required" is at the field instead of in a toast.
- The colour button has a name for screen readers.
- The icon search has no "filter…" placeholder, which was English in every language
  and overlapped the label. It is empty each time it opens.
- The drawer lacks "API Docs" and "Administration", and starts with Setup closed. See
  the list in the [guide](../../architecture/porting-a-screen.md).

### Harder than expected

- **The shell, not the screen.** Signing out, saved preferences and error texts took
  more work than the tag form. The next small screens do not pay that again.
- **Errors.** The API had no way to say which field is wrong, or to say it in Polish.
  Services raise many errors without a `message_key`; each screen has to add its own.
- **Layout without Tailwind.** Comparing coordinates by script found what the eye
  missed. For a page with an artboard this has to be routine.
- **What it says about the large screens: little.** Tags has no money, table, chart,
  filter or live update. `/transactions` lists 10 API gaps and 17 rules, against 0
  and 3 here. The first screen with a table will be a second pilot in effect.

## Implementation

Landed on 2026-12-21 (PR #559).

| SHA | Author | Date | Message |
|---|---|---|---|
| `0a94d763` | Dawid Adamski | 2026-12-21 | Merge pull request #559 from DawidAdamski/plan/spa-pilot-tags |

**Files changed:**
- .github/workflows/ci.yml
- AGENTS.md
- docs/adr/001-nicegui-as-ui-framework.md
- docs/adr/042-vue-spa-replaces-nicegui.md
- docs/architecture.md
- docs/architecture/porting-a-screen.md
- docs/architecture/screen-inventory.md
- docs/bdd.md
- docs/plans/README.md
- docs/plans/chores.md
- docs/plans/leave-nicegui.md
- docs/plans/spa-pilot-tags.md
- docs/roadmap.md
- docs/security/assessment-2026-10-12.md
- scripts/export_web.py
- scripts/screen_inventory.py
- src/kaleta/api/deps.py
- src/kaleta/api/errors.py
- src/kaleta/api/v1/session.py
- src/kaleta/api/v1/tags.py
- src/kaleta/auth/session.py
- src/kaleta/exceptions.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/main.py
- src/kaleta/schemas/auth.py
- src/kaleta/schemas/fields.py
- src/kaleta/schemas/tag.py
- src/kaleta/services/tag_service.py
- src/kaleta/services/transaction_service.py
- src/kaleta/spa.py
- src/kaleta/views/tags.py
- tests/e2e/conftest.py
- tests/e2e/frontend.py
- tests/e2e/seed_helpers.py
- tests/e2e/test_accessibility.py
- tests/e2e/test_navigation.py
- tests/e2e/test_spa_shell.py
- tests/e2e/test_tags.py
- tests/integration/test_api_rules_tags.py
- tests/integration/test_ledger_rows.py
- tests/integration/test_session_shell.py
- tests/unit/harness/test_screen_inventory.py
- tests/unit/schemas/test_tag_schema.py
- tests/unit/services/test_tag_service.py
- web/src/BootError.vue
- web/src/api/list.ts
- web/src/api/session.ts
- web/src/components/ColorField.vue
- web/src/components/ConfirmDialog.vue
- web/src/components/EmptyList.vue
- web/src/components/FormDialog.vue
- web/src/components/IconButton.vue
- web/src/components/IconPicker.vue
- web/src/components/LoadFailed.vue
- web/src/components/PageTitle.vue
- web/src/components/fieldErrors.ts
- web/src/components/pickableIcons.ts
- web/src/generated/api.d.ts
- web/src/generated/shared.ts
- web/src/i18n.ts
- web/src/report.ts
- web/src/screens.ts
- web/src/screens/tags/TagCard.vue
- web/src/screens/tags/TagForm.vue
- web/src/screens/tags/TagsScreen.vue
- web/src/shell/AccountMenu.vue
- web/src/shell/NotificationBell.vue
- web/src/shell/ShellHeader.vue
- web/src/shell/shell.css
- web/tests/app.test.ts
- web/tests/list.test.ts
- web/tests/tags.test.ts

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
