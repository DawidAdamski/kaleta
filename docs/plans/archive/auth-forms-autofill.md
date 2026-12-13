---
plan_id: auth-forms-autofill
title: Password managers and screen readers work on the sign-in pages
area: auth
effort: small
status: archived
archived_at: 2026-12-13
roadmap_ref: ../../roadmap.md#ux
---

# Password managers and screen readers work on the sign-in pages

## Intent
The sign-in pages give the browser no hint about what their fields are: no form, no
`autocomplete`, the e-mail field is plain text. Password managers have to guess, phones
show the wrong keyboard, and a failed login is silent to a screen reader. Findings F13 and
F14 of the [audit](../../ux/modern-web-audit.md).

## Scope
1. **A form component.** New `src/kaleta/views/components/submit_form.py`:
   `submit_form(on_submit) -> ui.element`. It is `ui.element("form")` with `novalidate`,
   classes `w-full flex flex-col gap-4`, and `form.on("submit.prevent", on_submit)`.
   `novalidate` keeps Kaleta's own translated messages instead of the browser's.
2. **`auth_common.py`.**
   - `auth_field` takes two optional keywords, `autocomplete` and `input_type`. When
     `autocomplete` is given it sets that attribute and `name` (the last part of
     `label_key`, so it is stable); `input_type` sets `type`.
   - `auth_submit(label_key, on_click=None)`: without a handler it is `type=submit`, with
     one it is `type=button` as today.
   - The error strip gets `role="alert"`. It is always in the page, so a change of its
     text is what gets announced.
3. **Pages.** On each page below the fields, the error strip and the submit button go
   inside a `submit_form`, and the button loses its handler:

   | Page | Field | `autocomplete` | Also |
   |---|---|---|---|
   | `login.py`, `create_account.py`, `reset_password.py` (request) | e-mail | `username` | `type=email` |
   | `login.py` | password | `current-password` | |
   | `create_account.py`, `join.py`, `reset_password.py` (new), `change_password.py` | password and its repeat | `new-password` | |
   | `login_mfa.py` | six-digit code | `one-time-code` | keeps `inputmode=numeric` |
   | `login_mfa.py` | recovery code | `off` | |

4. **Enter.** The form submits on Enter, so every `keydown.enter` handler on these pages
   goes, including the empty one on the login password. Otherwise one Enter would submit
   twice and count two failures against the rate limiter.
5. **Which account.** `join.py` and `change_password.py` have no e-mail field, so the new
   password could be saved for the wrong account. Add inside their form
   `<input type="text" name="username" autocomplete="username" readonly tabindex="-1"
   aria-hidden="true">` holding the e-mail, hidden visually (a 1px box,
   `clip-path:inset(50%)`). Not `type="hidden"`: password managers skip those.

Not in scope: **`unlock.py`**, which keeps its handlers unchanged. A password manager that
saved the data passphrase under this site could overwrite the login password with it, and a
form there would also wrap the panel that shows the recovery code once. Also out: passkeys,
the password fields in Settings, posting the form over HTTP, texts and layout.

## Acceptance criteria

- `uv run pytest tests/e2e/test_auth.py tests/e2e/test_mfa.py tests/e2e/test_encryption_unlock.py tests/e2e/test_household.py tests/e2e/test_instance_admin.py -q`
- `uv run python scripts/shots_unchanged.py 3f`
- `uv run python scripts/spec_coverage.py`

`shots_unchanged.py` photographs the login page before and after the branch, at both widths,
and fails if a pixel changed. It replaced `restyle_fidelity.py check 3f` on the owner's
decision; see Implementation notes.

Tests to write in `tests/e2e/test_auth.py`:

- KAL-AUTH-043: the login fields sit in a `<form>` and have `autocomplete` `username` and
  `current-password`; the e-mail field's type is `email`.
- KAL-AUTH-044: on a server of the test's own (`restartable_server`), submit a wrong
  password with Enter four times, waiting for the alert each time. The element with role
  `alert` still shows the wrong-password text the fourth time, not the rate-limit text. The
  lock comes at five failures, so a double submit would have locked by the third.

## BDD
KAL-AUTH-043 and KAL-AUTH-044 as above, under "Authentication".

## Touchpoints
Depends on: [page-shell-semantics](page-shell-semantics.md); stop if it is not merged.
`src/kaleta/views/components/submit_form.py` (new) and, in `src/kaleta/views/`,
`auth_common.py`, `login.py`, `login_mfa.py`, `create_account.py`, `reset_password.py`,
`join.py`, `change_password.py`; `tests/e2e/test_auth.py`, `docs/bdd.md`, fidelity report
`3f`, `scripts/shots_unchanged.py` and its unit test (new), and the acceptance criteria of
[navigation-real-links](../navigation-real-links.md) and
[pointer-only-controls](../pointer-only-controls.md). Touches sign-in code: read
`docs/security/` first and run the `security-auditor` subagent after.

## Open questions
None.

## Implementation notes

- **Focus stays in the field.** When Enter submits, Quasar moves the focus to the submit
  button, so someone who mistyped would have to go back. The old `keydown.enter` handlers
  did not do that. `submit_form` sets the flag Quasar offers against it (`qAvoidFocus`).
- **Enter now submits from every field**, the e-mail among them; before, only from the
  last one. That is what a form does.
- **The "resend confirmation" button sits inside the login form**, between the strip and
  the submit button, where it was. It is `type=button`, so Enter does not press it.
- **The submit event carries no data** (`args=[]`); the handler reads the fields, as before.
- **`unlock.py` is not changed**, but its error strip comes from `auth_error_slot` and so is
  announced too.
- **KAL-AUTH-044 counts announcements**, because the text is the same every time. Checked
  that it fails with a second Enter handler put back, and with the focus flag removed.
- **KAL-AUTH-043 is also covered** in `test_household.py` (join), `test_instance_admin.py`
  (change password), `test_mfa.py` (code and recovery code) and `test_tenant_signup.py`
  (sign-up and both steps of the password reset).
- **Security review** (`security-auditor` subagent, after the change): no findings. It
  looked at native submission, event data, the rate limiter, the account hint and
  `unlock.py`.
- **The `3f` criterion was changed, by the owner, on 2026-12-13.** The fresh critique has four
  `open` rows: the side panel's width (37 % against 46 %), the wordmark icon's shade, the
  fields' height (56 px against about 44 px) and the panel text's colour. None comes from
  this plan: the measured differences equal those of the 2026-11-09 report to within 0.01.
  `check 3f` could not pass without changing the layout, which "Not in scope" excludes. The
  criterion is now that the page looks as it did: 0 % of pixels changed at 1360 and at 390.
  The rows stay `open` in the report and are listed in `chores.md` for a plan of their own.
- **`scripts/shots_unchanged.py` is a new script** and not a command of
  `restyle_fidelity.py`, because that file belongs to the protected harness.
- **The same criterion was wrong in two later plans** (`navigation-real-links`,
  `pointer-only-controls`), so it is changed there too. Tried on their screens: `1c`, `1f`,
  `2d`, `3c`, `3d` and `3e` gave 0 %. `2a` differs between two runs of the same commit,
  because a transaction's tags have no fixed order; both plans now ask for that fix first.

## Implementation

Landed on 2026-12-13 (PR #494).

| SHA | Author | Date | Message |
|---|---|---|---|
| `dadfab85` | Dawid Adamski | 2026-12-14 | Merge pull request #494 from DawidAdamski/plan/auth-forms-autofill |

**Files changed:**
- docs/bdd.md
- docs/design/restyle/fidelity/3f.md
- docs/harness/runs/auth-forms-autofill.jsonl
- docs/plans/auth-forms-autofill.md
- docs/plans/chores.md
- docs/plans/navigation-real-links.md
- docs/plans/pointer-only-controls.md
- scripts/shots_unchanged.py
- src/kaleta/views/auth_common.py
- src/kaleta/views/change_password.py
- src/kaleta/views/components/submit_form.py
- src/kaleta/views/create_account.py
- src/kaleta/views/join.py
- src/kaleta/views/login.py
- src/kaleta/views/login_mfa.py
- src/kaleta/views/reset_password.py
- tests/e2e/test_auth.py
- tests/e2e/test_household.py
- tests/e2e/test_instance_admin.py
- tests/e2e/test_mfa.py
- tests/e2e/test_tenant_signup.py
- tests/unit/harness/test_shots_unchanged.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
