# Porting a screen to the SPA

How a page moves from NiceGUI to `web/`
([ADR-42](../adr/042-vue-spa-replaces-nicegui.md)). Written after the first one,
`/tags`; read `web/src/screens/tags/` beside it. One screen is one plan, one branch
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
4. Check who else imports the view and its components (`rg 'payee_merge' src`). What
   another NiceGUI page still uses stays until that page is ported.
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

A value that only decides how something looks (the grey of a tag without a colour,
the colour a new form starts with) may stay in the component. Say so in the plan.

## 4. The screen

1. `web/src/screens/<name>/<Name>Screen.vue`, with one component for a row or card
   and one for each dialog.
2. Its path, title and loader in `web/src/screens.ts`, and its path in
   `PORTED_PATHS` in `src/kaleta/spa.py`, both written `/funds/{fund_id}`.
3. Remove the view's `register()` from `src/kaleta/main.py`. Delete the view in the
   last commit, after step 5, which still needs it. (`/tags` is the exception: its
   view waits for the owner's decision, in `KEPT_VIEWS` of
   `scripts/screen_inventory.py`. No other screen uses that list.)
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
| Success message | `Notify.create({ type: 'positive', message })` |

- Do not show errors yourself. A call never throws; look at `response.ok` or
  `data`. `reportFailure` has shown the refusal by then, at a field or as a toast,
  and a 401 or 423 has left the page.
- When a refusal needs more than a message (an offer to delete instead, say), read
  `error.error.code` of the answer and act on it. The toast is shown as well; a call
  that must do without it needs a new option in `api/client.ts`, which nobody has
  needed yet.
- A 404 on a save means the item is gone: close the form and read the list again, as
  `TagForm.vue` does.
- All texts come from `t()`, with keys in `src/kaleta/i18n/locales/en.json` and
  `pl.json`. A key missing in `en.json` is a compile error. Add the lines by hand: a
  script that rewrites the file changes all of it. NiceGUI's own hard-coded texts need
  a key. `IconPicker` and `ColorField` still use keys under `tags.`; the second
  screen that uses them moves those to `common.`.
- Layout goes into `<style scoped>`, colours and type into the theme's `k-` classes.
  There is no Tailwind: `gap-3` is `12px`, `p-4` is `16px`, and a NiceGUI card or
  column adds a 16px gap of its own.
- `:error` of a Quasar field must be `true` or `null`. `false` keeps an empty line
  under the field.
- The page's policy allows no inline script or style. `:style` bindings are fine.
- Links to other pages use `AppLink`, which knows whether a page is ported.

## 5. Compare

- Run both versions with the same data, at 1280x800 and 390x844, light and dark, and
  every dialog open. The old version comes back with `PORTED_PATHS = ()` and the
  view's `register()` in a script of your own.
- Do not only look. Read the position, size, weight and colour of every text from
  both pages and print the differences: that found a header 3.5px too high and
  dialogs 4px too small, which nobody saw.
- With an artboard, the checks of Working Agreement §12 apply as before.

## 6. Tests on the new page

- Run the tests of step 2 again. Change selectors only; list any other change.
- With the second ported screen, `_navigated` in `tests/e2e/test_navigation.py` needs a
  change: it waits for a new document, and a click from one SPA page to another
  loads none.
- Look for other tests that visit the path (`rg '/tags' tests/e2e`), and for loops
  over all pages. A page of the SPA never sets `window.did_handshake`; wait for
  `[data-testid="spa-shell"]` or for the content.
- Add the page to `PAGES` in `tests/e2e/test_accessibility.py`, desktop and phone,
  and check its dialogs.
- Component tests (`web/tests/`) are for what the browser tests cannot reach
  easily: a list that fails to load, a held key, a form opened twice.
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

There is no pattern yet for tables with paging and filters, charts, uploads,
amounts in a form, or a page that several members edit at once. The first screen
of each kind sets it, and adds it here.
