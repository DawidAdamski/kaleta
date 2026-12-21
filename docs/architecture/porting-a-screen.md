# Porting a screen to the SPA

How a page moves from NiceGUI to `web/`
([ADR-42](../adr/042-vue-spa-replaces-nicegui.md)). Written after `/tags` and
`/payees`, extended after the other pages of the Setup menu. Read `web/src/screens/tags/` beside it for a list with a form, and
`web/src/screens/payees/` for a table. One screen is one plan, one branch
and one pull request, with these steps as its scope. The delivery cycle of
`AGENTS.md` (retag the scenarios, archive the plan) applies as to any other plan.

This guide is enough for a small screen with a list and a form. For a screen the
[inventory](screen-inventory.md) calls L, or one with a pattern that is missing in
[the last section](#what-the-shell-still-lacks), the plan first says how that
pattern looks, and splits the work: API gaps and rules in one pull request, the
screen in the next. The old page keeps working in between.

## 1. Find out what the page does

1. Read its section in [screens/](screen-inventory.md): service calls, API gaps,
   rules to move, browser state and scenarios.
2. Read the view whole, and run it. The code and the page differ: the icon picker
   of `/tags` was written as a grid and drew one icon per row.
3. Try what the inventory cannot show: a refused save, an empty list, a phone
   width, the dark mode, Enter, Escape.
4. Check who else imports the view, its components and its constants
   (`rg 'views.accounts' src`, and `views/__init__.py`). What another NiceGUI page still
   uses stays until that page is ported.
5. Decide what happens to anything broken. The appearance does not change, so
   every difference you make on purpose goes into the plan.

## 2. Tests on the old page first

- Write end-to-end tests for every `KAL-` scenario of the screen. They must pass
  on the NiceGUI page. Commit them alone.
- Put all selectors in one class (`TagsPage` in `tests/e2e/test_tags.py`). Use
  roles, labels and visible text, and only then Quasar classes, which both halves
  share. Avoid `.nicegui-*` classes and element order. The tag tests needed no new
  selector at all.
- When the old page does not do what a scenario promises, leave the scenario
  `@manual`, assert what holds, and add the missing assertion with the port. Then it
  becomes `@automated`.
- Existing tests may find things by a data attribute. Keep that attribute on the new
  page, so the test does not change; do not add new ones where a role or label works.
- `scripts/spec_coverage.py` counts tests in `tests/integration` and `tests/e2e` only.
- Before you write a test, look whether another file covers the scenario already
  (`rg 'KAL-PAY-003' tests`). The full run may grow by about 10% per screen at most.
- The suite shares one family per worker. Put back what you delete.

## 3. Rules into the service, gaps into the API

- Cleaning up input belongs in the request schema. `schemas/fields.py` has
  `StrippedText`, `OptionalText` and `HexColor`. A response schema has no such rules:
  old rows must stay readable.
- A rule that needs the database belongs in the service. Raise a `KaletaError`
  with `message_key` and `params` (the member's language) and `field` (the input
  it is about). The answer is
  `{"error": {"code", "message", "message_key", "params", "field"}}`; the last
  three only when they are known.
- In a schema validator, raise `PydanticCustomError` with a `message_key` in its
  context. `_VALIDATION_KEYS` in `api/errors.py` translates Pydantic's own errors.
- A stricter request schema binds every API client. That is right when the old form
  had the rule already, or when the value could only do harm. Say so in the plan. Do
  not make a response schema stricter.
- For the length of a stripped text use `StringConstraints(strip_whitespace=True,
  max_length=…)`, or `OptionalText`. A `Field(max_length=…)` on `StrippedText | None`
  is reported as the length of a list.
- Money in a request is `MoneyAmount`. It rounds to two places and knows the largest
  amount the column holds.
- A list that can be long is `{total, groups}` with a limit, and the page says what it
  leaves out.
- A merge or a delete that touches several rows locks them in one query, lowest id
  first, checks them again after the lock, and refuses as a whole.
- A field the page needs and the response lacks (a count, a list of look-alikes) is an
  addition to the response or a new route, with a service method and a test. Counts come
  with the list, never one request per row.
- The inventory lists gaps as of the day it was written. Check each against the code: the
  lost `message_key` of refusals, for one, was fixed with `/tags`.
- What a page kept in `app.storage.user` needs a route. `PATCH /api/v1/session` takes
  what belongs to this browser: add the key to `DisplayPreferencesUpdate`,
  `save_display_preferences` and the answer of `GET`. The rest belongs in the user
  preferences.
- Totals, labels that depend on rules, and permissions come from the API. If you
  are about to write an `if` about money or dates in TypeScript, the API lacks
  something.
- Every handler under `api/v1` depends on `get_session`; a test checks it.

A value that only decides how something looks may stay in the component. When a NiceGUI
page shows the same thing, keep it in Python and export it through
`scripts/export_web.py`, as `tagDefaults` does. Say so in the plan.

## 4. The screen

1. `web/src/screens/<name>/<Name>Screen.vue`, with one component for a row or card
   and one for each dialog.
2. Its path, title and loader in `web/src/screens.ts`, and its path in
   `PORTED_PATHS` in `src/kaleta/spa.py`, both written `/funds/{fund_id}`.
3. Remove the view's `register()` from `src/kaleta/main.py`. Delete the view in the
   last commit, after step 5, which still needs it.
4. `npm run generate`, then mark the row `ported` in the
   [inventory](screen-inventory.md).

What is there already:

| Need | Use |
|---|---|
| Read a list, again after a save | `useList` in `api/list.ts` |
| Title with the main action beside it | `PageTitle` |
| Dialog with a form: Enter saves once, closes only on success | `FormDialog` |
| The API's refusal at its field | `useFieldErrors` in `components/fieldErrors.ts` |
| Question before a delete | `ConfirmDialog` |
| Nothing there yet, or it did not load | `EmptyList`, `LoadFailed` |
| Button with only a picture | `IconButton`; its name is required |
| Colour, icon | `ColorField`, `IconPicker` |
| Table: all rows, sorting, selection, a row that opens | `DataTable`, see [below](#a-table) |
| In a table row, the button that opens it | `RowToggle` |
| One line of text edited where it stands | `InlineEdit` |
| A question that is not about deleting | `ConfirmDialog` with `title` and `action` |
| A form whose button does not say "Save" | `FormDialog` with `action` |
| One answer that is not a list | `useAnswer` in `api/list.ts` |
| Category, found by typing | `CategoryPicker`, with `GET /categories/options` |
| Amount in a form; amount to read | `AmountField`; `moneyText` in `money.ts` |
| File to upload | `FileField` and `sendFile`; `read_body` on the server |
| Institution's logo or initial | `InstitutionAvatar` |
| What a page keeps for this browser | `useSessionStore().keep()` |
| Payees that look alike, with the merge | `PayeeMergeSuggestion`, also for `/housekeeping` |
| A refusal that needs an action, not a message | `onRefusal` in `api/session.ts` |
| Success message | `Notify.create({ type: 'positive', message })` |

- Do not show errors yourself. A call never throws; look at `response.ok` or
  `data`. `reportFailure` has shown the refusal by then, at a field or as a toast,
  and a 401 or 423 has left the page.
- When a refusal needs more than a message, pass
  `middleware: [onRefusal('<code>', act)]` to that one call. `act` runs instead of the
  message; every other refusal of the call is shown as usual. `PayeeIdentities.vue`
  opens the delete question this way when the last spelling cannot go.
- A refusal at a field that is folded away is invisible. Unfold the section when one of
  its fields gets an error, as `PayeeForm.vue` does.
- When a card stands over a list and both come from the API, show them together, so that
  the list does not jump (`ready` in `PayeesScreen.vue`). If the card fails to load,
  show the list without it.
- A selection holds ids. After a reload, count only those that still exist.
- A 404 on a save means the item is gone: close the form and read the list again, as
  `TagForm.vue` does. When a field claimed the refusal, something the item refers to is
  gone, and the form stays open (`CategoryForm.vue`).
- After a save of two calls, keep what the server returned in the form, so that saving
  again changes the item and does not create a second one (`InstitutionForm.vue`).
- All texts come from `t()`, with keys in `src/kaleta/i18n/locales/en.json` and
  `pl.json`. A key missing in `en.json` is a compile error. Add the lines by hand: a
  script that rewrites the file changes all of it. NiceGUI's own hard-coded texts need
  a key.
- Layout goes into `<style scoped>`, colours and type into the theme's `k-` classes.
  There is no Tailwind: `gap-3` is `12px`, `p-4` is `16px`, and a NiceGUI card or
  column adds a 16px gap of its own.
- `:error` of a Quasar field must be `true` or `null`. `false` keeps an empty line
  under the field.
- Text comes in the sizes of `shell.css`: `spa-text-title`, `-heading`, `-subheading`,
  `-body`, `-small`, and `-cell` in a table row. A component sets no font, size or weight
  of its own; `web/tests/type.test.ts` checks it. The old pages differ among themselves
  here (a title of 24px bold or 32px light, 10px buttons in a row of 13.5px). Do not copy
  that. Figures and codes use `k-mono`.
- A component built on a Quasar one that says something itself (rows selected, a
  checkbox's name) speaks the member's language only when it is told to.
  `quasarLanguage` in `i18n.ts` loads Quasar's own texts; the name of the row and the
  count come from `common.`.
- The page's policy allows no inline script or style. `:style` bindings are fine.
- Links to other pages use `AppLink`, which knows whether a page is ported.

### Money and files

- Money is text all the way, as the API sends it. Nothing is added up in TypeScript.
- On an edit, send an amount only when `sameAmount` says that the member changed it.
  Otherwise a balance that moved meanwhile is written back.
- A preview of a file is a `data:` address; the page's policy blocks `blob:`. What a
  file is gets read from its first bytes, on the server.

### A table

`DataTable` shows every row and leaves paging out, like the old pages that call
`ui.table` without a page size. The screen gives it the rows, the columns and a `row`
slot, and draws the row with a component of its own.

- Rows need an `id`. A column sorts when it has `sortable: true`, by its `field`.
- Pass the row component plain values and the row itself, never the slot's whole scope,
  and declare every event with `defineEmits`. Vue then draws only the rows that
  changed. With 1,000 rows a checkbox answers in about 60 ms.
- What is under an open row is a second `<q-tr>` in the same component, mounted only
  while the row is open.
- An open row and the selection survive a reload of the list, because the rows are known
  by their id. The old pages lost both after every save.
- Try it with 1,000 rows. `docs/plans/spa-screen-payees.md` (in `archive/` once merged) has
  the numbers to compare with.

## 5. Compare

- Run both versions with the same data, at 1280x800 and 390x844, light and dark, and
  every dialog open. For the old version, `git archive` the commit before the port into a
  folder of your own and start it with `PYTHONPATH=<folder>/src`, another port, another
  `HOME` and the same database.
- Do not only look. Read the position, size, weight and colour of every text from
  both pages and print the differences: that found a header 3.5px too high and
  dialogs 4px too small, which nobody saw.
- With an artboard, the checks of Working Agreement §12 apply as before.

## 6. Tests on the new page

- Run the tests of step 2 again. Change selectors only; list any other change.
- `tests/e2e/test_navigation.py` reads `PORTED_PATHS` and needs no change.
  `test_from_a_ported_screen_to_one_that_is_not_and_back` in `test_spa_shell.py` needs
  another example when you port the page it visits, `/settings`.
- Look for other tests that visit the path (`rg '/tags' tests/e2e`), and for loops
  over all pages. A page of the SPA never sets `window.did_handshake`; wait for
  `[data-testid="spa-shell"]` or for the content.
- Add the page to `PAGES` in `tests/e2e/test_accessibility.py`, desktop and phone,
  and check its dialogs.
- In a component test, spy on `Notify.create` after mounting. A toast does not show up
  in the document there.
- Component tests (`web/tests/`) are for what the browser tests cannot reach
  easily: a list that fails to load, a held key, a form opened twice. Answers that
  arrive in another order are a `Promise` in `mockFetch`.
- The end-to-end suite builds the frontend itself when it is out of date
  (`tests/e2e/frontend.py`). It needs Node.

## 7. Before the pull request

```bash
cd web && npm run generate:check && npm run typecheck && npm run lint \
  && npm run format:check && npm test && cd ..
uv run python scripts/screen_inventory.py check
uv run python scripts/spec_coverage.py
./scripts/verify.sh --e2e
```

## What the shell still lacks

The first screen that needs one of these has to bring it, or its plan has to say why
it can wait:

- the closed navigation groups are not saved, and Setup starts closed;
- the drawer has no "API Docs" and "Administration", and there is no demo banner:
  `/session` does not say whether they apply;
- planned payments that are due are posted when a session opens a NiceGUI page, not
  when it opens a page of the SPA;
- a problem report can only become a GitHub issue.

There is no pattern yet for a table with paging or filters, charts, or a page that
several members edit at once. The first screen
of each kind sets it, and adds it here.
