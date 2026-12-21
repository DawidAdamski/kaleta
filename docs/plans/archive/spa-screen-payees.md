---
plan_id: spa-screen-payees
title: Port the payees screen
area: frontend
effort: large
status: archived
archived_at: 2026-12-21
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# Port the payees screen

Parent: [spa-screens-ledger](../spa-screens-ledger.md). Needs
[spa-api-payees](../spa-api-payees.md). Decision:
[ADR-42](../../adr/042-vue-spa-replaces-nicegui.md).

## Intent

The first screen with a table. It sets the pattern for a table, inline editing,
selection and merging, and tells whether the large screens are worth porting. No other
screen starts before it is merged.

## Scope

- `/payees` as a page of the SPA, following
  [porting-a-screen](../../architecture/porting-a-screen.md): the table with sorting,
  selection and a row that opens to its identities; the add and edit form; the delete
  question; merging a selection; the look-alike suggestions.
- The table shows all payees, as today, and stays quick with 1,000 of them.
- Reusable parts where the next screens need them: the table, the row that opens, the
  inline text editor and the merge suggestion, which `/housekeeping` will use.
- KAL-PAY-001 to 010 are automated, on the NiceGUI page first where it does what the
  scenario says.
- `views/payees.py` is deleted. `views/components/payee_merge.py` stays while
  `views/housekeeping.py` uses it.
- `_navigated` in `tests/e2e/test_navigation.py` learns about a click from one SPA page
  to another.
- `IconPicker` and `ColorField` are not touched: this screen does not use them.
- The porting guide gains the patterns, and every place where it was wrong or silent.

Not in scope: new features, a new look, other screens. A small improvement the port
cannot avoid is listed in the notes for the owner.

## Acceptance criteria

- `test ! -e src/kaleta/views/payees.py`
- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- `[manual]` The owner clicked through the page on example data.

## Measured, and recorded in the notes

- First and repeat visit, NiceGUI against SPA, with 40 and with 1,000 payees.
- Opening a row, and sorting, with 1,000 payees.
- The time of `verify.sh --e2e` before and after.
- What the port cost: lines written and deleted, and what took longest.

## BDD

- KAL-PAY-001 to 010, KAL-PID-001, 002, 004, 008 and 013, KAL-TXN-011, KAL-UIX-006 and
  012 keep their meaning.

## Touchpoints

- `web/src/`, `src/kaleta/spa.py`, `src/kaleta/main.py`, `src/kaleta/views/payees.py`,
  `tests/e2e/`, `docs/bdd.md`, `docs/architecture/`

## Open questions

- An error code that needs an action instead of a toast (`last_identity`). Default: a
  call can name the codes it handles itself; the shared handler leaves those alone.

## Implementation notes

### Measurements

NiceGUI and SPA, taken on 2026-12-21 on one Mac: two apps side by side on the same
database, the old one from the commit before the port. Both have the server code of
`spa-api-payees`. Chromium through Playwright, 1280x800, signed in, no SQL logging,
encryption off, gzip on. Runs alternate, a new browser context each time, first round
thrown away. A time ends after the first frame that shows the result: all rows, the
opened row, the new order. "Slow" is a 4x slower CPU, 10 Mbit/s and 40 ms.

Median (middle half) in milliseconds, 40 payees:

| What | NiceGUI | SPA | NiceGUI, slow | SPA, slow |
|---|---|---|---|---|
| First visit | 241 (241–242) | 171 (170–175) | 1030 (1026–1037) | 725 (719–729) |
| Repeat visit | 134 (133–135) | 127 (121–130) | 431 (428–434) | 245 (233–255) |
| Open a row | 58 (56–59) | 49 (48–52) | 111 (108–112) | 57 (55–58) |
| Select a row | 33 (32–34) | 10 (8–11) | 93 (91–95) | 14 (13–15) |
| Sort | 38 (37–39) | 10 (9–13) | 58 (58–60) | 15 (14–16) |
| Save in the form | 71 (69–76) | 33 (32–33) | 293 (241–301) | 114 (113–114) |

1,000 payees:

| What | NiceGUI | SPA | NiceGUI, slow | SPA, slow |
|---|---|---|---|---|
| First visit | 813 (806–854) | 705 (699–737) | 3143 (3111–3154) | 1905 (1900–1949) |
| Repeat visit | 722 (717–726) | **760 (753–764)** | 2819 (1803–2840) | 1424 (1390–1842) |
| Open a row | 318 (316–320) | 92 (91–95) | 1277 (1276–1287) | 312 (310–313) |
| Select a row | 474 (472–476) | 62 (61–63) | 2259 (2248–2286) | 258 (234–259) |
| Select all | 559 (556–564) | 155 (154–156) | 2179 (2157–2194) | 723 (718–742) |
| Sort | 269 (268–274) | 100 (99–100) | 1341 (1330–1384) | 383 (380–385) |
| Open the form | 547, 2 runs | 44, 2 runs | 2372 (2291–3949) | 137 (136–139) |
| Save in the form | 1160 (1144–1171) | 427 (419–451) | 4738 (4402–4938) | 788 (772–839) |

Runs each: 20 with 40 payees; with 1,000, 12 here and 8 slow. In 3 of the 8 slow runs the
NiceGUI page loaded itself again in the middle of the save; those have no time and are
not in the median. The SPA never did.

At 150 ms instead of 40 ms, with 40 payees and 12 runs: first visit 1885 against 1374,
repeat visit 531 against 471, save **296 against 332**.

| Transferred | NiceGUI, 40 | SPA, 40 | NiceGUI, 1,000 | SPA, 1,000 |
|---|---|---|---|---|
| First visit | 743 kB | 483 kB | 1196 kB | 525 kB |
| Repeat visit | 28 kB | 8 kB | 481 kB | 49 kB |

What speaks against the SPA:

- **A repeat visit with 1,000 payees is 38 ms slower** on a fast machine. About 360 ms of
  both visits is the server comparing names for the suggestions. It answers nothing else
  meanwhile, and the SPA's list waits in the same queue. Drawing the table takes about
  200 ms.
- **The network makes it slower, not faster.** A save asks twice in a row, the write and
  then the list, so it costs two trips; at 150 ms it lost to NiceGUI. The comparison
  flatters NiceGUI here: Chromium's slow network does not slow down a websocket, over
  which NiceGUI saves. In truth its save costs one trip and the SPA's two.
- **After every save the whole list is read again**: 456 kB before compression with 1,000
  payees. For the ledger that is out of the question; it needs paging.
- With 40 payees on this machine nobody can see most of the differences.

The look-alike search took 3.1 s with 1,000 payees before `spa-api-payees`, on every visit.
Both halves gained that, so it is not counted for the SPA here.

Not measured: a real phone, Safari and Firefox, encryption on, and `verify.sh --e2e` before
and after, which belongs to the final gate. The port adds 14 end-to-end tests: ten for the
page (23 s on their own, start of the app included) and four for accessibility.

### What it cost

| | Lines |
|---|---|
| Deleted: `views/payees.py` | 556 |
| The screen, `web/src/screens/payees/` | 617 |
| New shared parts: table, toggle, inline editor, merge suggestion | 280 |
| Changed shared parts: dialogs, title, session, language | about 115 added |
| Component tests | 229 |
| End-to-end tests, written against the old page first | 306, and about 75 in other files |

The API needed another 1,000 lines, 420 of them tests and 160 generated.

- **What took longest was the look**: dialogs and titles in two styles, and the spacing of
  the popup editor. Comparing pictures and computed styles found every one of them.
- Next came the inline editor. Quasar's `q-popup-edit` closes before a save has an answer.
- The table itself was the cheap part. Quasar draws it in both halves.

What the next screens save: the table, the toggle, the editor, the dialogs' variants, the
refusal that needs an action, Quasar's language, and the navigation test. `/housekeeping`
has its suggestions already.

What it says about the large screens: a table with selection, inline editing and dialogs
is worth porting, and more so the more rows there are. Paging, filters, amounts, charts and
live updates are still unproven; `/transactions` has all of them.

### Decisions

- **`onRefusal(code, act)`** is the answer to the open question. It is a middleware of one
  call, and the shared handler leaves alone what it has dealt with.
- **The table shows all rows** and has no paging footer, as before. No virtual scrolling: it
  would break the browser's search, and 1,000 rows did not need it.
- **The suggestions and the table appear together**, once both are read. If the suggestions
  fail to load, the table comes without them.
- **`InlineEdit` is a menu of its own** with the old editor's look.
- **Touched outside the touchpoints:** `en.json` and `pl.json` (three texts for the table's
  checkboxes and its footer; `payees.merge_keep_required` is gone, because a payee to keep
  is always chosen).

### Differences from the old page

- **Refused saves are at their field**: a blank, taken or too long name, a contact field
  that is too long, a taken spelling, a taken new name when merging. The old form
  said nothing about a taken name or a text that was too long. A refusal in the
  folded contact details unfolds them.
- **Open rows and the selection survive a save.** The old page folded every row and left
  the bar with a count that was no longer true.
- **The "N candidates" badge** has the theme's warning colour instead of amber. White on
  amber fails the contrast check, which now covers this page.
- **Notes longer than 80 characters end with "…"**. They were cut off without a sign.
- **The number of selected rows** under the table is in the member's language. It was
  English in every language.
- **Enter in the merge dialog merges.** It did nothing.
- Contact details are folded each time the form opens.
- The checkboxes, the toggle and the inline editor have names for screen readers.
- The drawer is the SPA's, with the gaps listed in the
  [guide](../../architecture/porting-a-screen.md).

After the owner's try ("the font looks odd, it is not always the same"):

- **One scale of text sizes for the new screens** (`spa-text-*` in `shell.css`), with a test
  that no component sets its own. The font was one, but this page used it in eight sizes: the
  row toggle and the merge buttons at 10px next to text of 13.5px. The title of `/tags` is
  now like the others, its dialogs too, and its colour codes use the app's own monospace font.
- The font is preloaded, so that no text is drawn in another one first.
- On a phone the fields of a merge suggestion take a line each; they were too narrow to read.

- Sorting follows the Polish alphabet, and both ways to merge say that contact details and
  notes are lost. The server's half is in `spa-api-payees`.

Kept as they were, and in [`chores.md`](../chores.md): buttons out of sight beside long notes,
and "1 transactions".

### Existing tests that changed

- `test_navigation.py` knows a click that stays in the SPA. It then checks that no new
  document was loaded.
- `test_spa_shell.py` leaves for `/categories`, because `/payees` is ported.
- `test_accessibility.py` also checks `/payees` and its dialogs.
- KAL-PAY-010 is automated: the test now also asserts the message, which the old page
  never showed.

## Implementation

Landed on 2026-12-21 (PR #562).

| SHA | Author | Date | Message |
|---|---|---|---|
| `f8d5d75d` | Dawid Adamski | 2026-12-21 | Merge pull request #562 from DawidAdamski/plan/spa-screen-payees |

**Files changed:**
- docs/architecture/porting-a-screen.md
- docs/architecture/screen-inventory.md
- docs/bdd.md
- docs/plans/README.md
- docs/plans/chores.md
- docs/plans/leave-nicegui.md
- docs/plans/spa-screen-payees.md
- docs/roadmap.md
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/main.py
- src/kaleta/spa.py
- src/kaleta/views/payees.py
- tests/e2e/seed_helpers.py
- tests/e2e/test_accessibility.py
- tests/e2e/test_navigation.py
- tests/e2e/test_payees.py
- tests/e2e/test_spa_shell.py
- web/index.html
- web/src/api/session.ts
- web/src/app.ts
- web/src/components/ConfirmDialog.vue
- web/src/components/DataTable.vue
- web/src/components/EmptyList.vue
- web/src/components/FormDialog.vue
- web/src/components/IconPicker.vue
- web/src/components/InlineEdit.vue
- web/src/components/PageTitle.vue
- web/src/components/PayeeMergeSuggestion.vue
- web/src/components/RowToggle.vue
- web/src/generated/shared.ts
- web/src/i18n.ts
- web/src/screens.ts
- web/src/screens/payees/MergeDialog.vue
- web/src/screens/payees/MergeSuggestions.vue
- web/src/screens/payees/PayeeForm.vue
- web/src/screens/payees/PayeeIdentities.vue
- web/src/screens/payees/PayeeRow.vue
- web/src/screens/payees/PayeesScreen.vue
- web/src/screens/tags/TagCard.vue
- web/src/screens/tags/TagForm.vue
- web/src/shell/shell.css
- web/tests/payees.test.ts
- web/tests/setup.ts
- web/tests/support.ts
- web/tests/type.test.ts

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
