# Porting a screen to the SPA

How a page moves from NiceGUI to `web/`
([ADR-42](../adr/042-vue-spa-replaces-nicegui.md)). Written after the first one,
`/tags`; read `web/src/screens/tags/` beside it. One screen is one plan, one branch
and one pull request, with these steps as its scope.

## 1. Find out what the page does

1. Read its section in [screens/](screen-inventory.md): service calls, API gaps,
   rules to move, browser state and scenarios.
2. Read the view whole, and run it. The code and the page differ: the icon picker
   of `/tags` was written as a grid and drew one icon per row.
3. Try what the inventory cannot show: a refused save, an empty list, a phone
   width, the dark mode, Enter, Escape.
4. Decide what happens to anything broken. The appearance does not change, so
   every difference you make on purpose goes into the plan.

## 2. Tests on the old page first

- Write end-to-end tests for every `KAL-` scenario of the screen. They must pass
  on the NiceGUI page. Commit them alone.
- Put all selectors in one class (`TagsPage` in `tests/e2e/test_tags.py`). Use
  roles, labels and visible text, and only then Quasar classes, which both halves
  share. Avoid `.nicegui-*` classes and element order. The tag tests needed no new
  selector at all.
- When the old page does not do what a scenario promises, leave the scenario
  `@manual`, assert what holds, and add the missing assertion with the port.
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
3. Remove the view's `register()` from `src/kaleta/main.py`, and delete the view.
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
- All texts come from `t()`. NiceGUI's own hard-coded texts need a key.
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
