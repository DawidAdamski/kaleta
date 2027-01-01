---
plan_id: spa-identity-wave-b
title: Port Settings, wave B (Security, Household, account deletion)
area: frontend
effort: large
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Port Settings, wave B (Security, Household, account deletion)

Parent: [spa-screens-identity](spa-screens-identity.md). Decision:
[ADR-42](../adr/042-vue-spa-replaces-nicegui.md). Method:
`docs/architecture/porting-a-screen.md`. Inventory:
`docs/architecture/screens/identity.md#page-settings`. Previous wave:
[spa-identity-wave-a](archive/spa-identity-wave-a.md).

## Intent

Wave A moved nine of the eleven Settings tabs to the Vue SPA. This wave moves
the last two, Security and Household, and account deletion. With it,
`/settings` itself becomes the SPA's, and `src/kaleta/views/settings/` goes.

These tabs take secrets: the login password, two-factor codes, the data
passphrase and its recovery code. Today they cross the NiceGUI websocket; from
here they are in request bodies. The parent plan's points to watch apply in
full: a secret never in a log, an error event or a URL; an attempt limit on
every prompt; a fresh proof (step-up) checked by the API, not only by the
screen; `security-auditor` on every lane.

## Lanes

Five lanes, each in its own worktree with its own PostgreSQL, as in wave A.
L1 lands first: it builds the guard and the step-up that the other lanes use.
L2 to L4 build their API meanwhile and rebase on L1 before they wire the
guard. L5 comes last: it removes the NiceGUI page once the others are merged.

Every route here takes the cookie session with its CSRF token. A bearer token
cannot change a passphrase, a factor, a token, a member or the account: each
such route has a refusal test for a bearer token, for no session, and for
another family's id where the route takes one.

- **L1 The guard and step-up** (and the panel shells):
  - One attempt guard in `kaleta.auth` for every route that takes a secret.
    It checks the lock first, fails closed when the counter store is down,
    clears on success, and keys the counter by `tenant_member_ref`, so that
    two families' members never share a count. It answers 429 with the seconds
    left. The guard is built on `LoginRateLimiter` and a store of its own.
  - `POST /session/step-up`: takes a code (and the login password when the
    factor is hosted). It checks the code on `mfa_rate_limiter`, refuses when
    the factor was turned off meanwhile, and stamps `mfa_verified_at`.
  - `GET /auth/mfa` gains `reenrolment_required`, `step_up_due` and `factor`
    (`local` or `hosted`). The factor decides which dialogs also ask for the
    password.
  - `GET /session` gains `encryption` and `household_max_members`, which the
    tabs read from `settings` today.
  - The SPA's Security and Household panels as empty shells in
    `web/src/screens/settings/panels.ts`, and a step-up dialog the other lanes
    reuse.
  - `security` and `household` join `SETTINGS_PORTED_TABS`: from here the SPA
    serves both tabs on the plan branch, and the other lanes fill the panels.
    Nothing ships before the whole wave merges.
- **L2 Two-factor** (Security, part one): set up, confirm, abandon, new
  recovery codes and turn off, for a local factor (`MfaService`) and a hosted
  one (`HostedMfaService`). The provider is chosen by one factory, not by
  branches in the routes. Confirming counts as a fresh step-up. Confirming,
  new codes and turning off keep the acting session signed in. Recovery codes
  and the setup secret come back once, with `Cache-Control: no-store`.
- **L3 Passphrase, sessions and API tokens** (Security, part two):
  - `GET /session/keys` (whether a recovery code exists, and whether
    encryption is on).
  - `POST /session/passphrase`: the current passphrase, the new one, at least 12
    characters, and its confirmation, checked in the client only. The new passphrase
    must not equal a local login's password. Separate error codes for a wrong
    current passphrase and for a new one that is too short or reused; today the view
    turns every service error into "current passphrase is wrong".
  - `POST /session/recovery-code`: a new recovery code, returned once with
    `no-store`.
  - `POST /session/sign-out-everywhere`: needs a fresh step-up. It revokes every
    session, fills the revocation cache, locks the member's keys on every
    worker and signs the caller out.
  - `GET`, `POST` and `DELETE /auth/tokens`: list, create (the token shown
    once, `no-store`) and revoke the member's own API tokens.
- **L4 Household**:
  - `GET /household`: my member id, whether I am the owner, the members (role,
    status, joined, key fingerprint, has keys, and the actions allowed on
    each, so that the SPA does not repeat the rules) and, for the owner, the
    open invitations.
  - `POST /household/invitations`: returns the finished link (from
    `public_url`, or from the request's base URL when that is unset) and its
    expiry, with `no-store`. `DELETE /household/invitations/{email}`:
    `PendingInvitation` has no id.
  - Approve: takes the owner's passphrase and the fingerprint the owner saw,
    through the browser session's key ring. Decline, remove (re-key on by
    default, as in the service), hand over ownership (needs a fresh step-up),
    rename yourself, leave (ends the session and drops the member's cached
    key and watermark).
  - The member limit comes from `GET /session` (L1).
- **L5 Account deletion and the end of NiceGUI Settings**:
  - `GET /account/deletion` (whether I may delete, and the members that go
    with the family) and `POST /account/delete` (the passphrase, with the guard;
    a wrong passphrase has its own error code; a success signs the browser out).
    The Danger zone goes on the Household panel, where wave A put it.
  - `/settings` joins `PORTED_PATHS`. `src/kaleta/views/settings/` and the
    `data_passphrase_card` go. `/settings?tab=<name>` keeps a 302 to
    `/settings/<name>` for old links in e-mails and toasts.
  - The navigation and instance-admin e2e tests stop opening
    `/settings?tab=security` as a NiceGUI page.

Each lane, for its part: the panel in `web/src/screens/settings/`, the
end-to-end tests of those controls ported, the scenario wording updated where
it names a NiceGUI control, and its view code deleted where nothing else
uses it. The unlock page (`views/unlock.py`) stays on NiceGUI until wave C; a
helper it shares with the passphrase card stays in that file.

## Scope

- In: the API above with integration tests and refusal tests; the Security and
  Household tabs and account deletion in the SPA; `/settings` served by the SPA;
  `src/kaleta/views/settings/` deleted; their e2e tests ported; the inventory
  updated.
- Not in scope: sign-in, registration, joining, password pages and unlock
  (wave C); the admin page (wave D); moving preferences to the database
  (`spa-session-store`); re-keying in a background job; new features; a new look
  (Settings has no artboard: the panels follow wave A's components and the
  `spa-text-*` sizes).

## Acceptance criteria

- `test ! -e src/kaleta/views/settings`
- `uv run python scripts/screen_inventory.py check`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`
- [manual] `security-auditor` reports no open high or medium finding on any lane.
- [manual] The owner tries Security, Household and account deletion on the trial app and accepts their look and behaviour.

## BDD

The scenarios whose tests open these tabs move to the SPA with them: those of
`tests/e2e/test_mfa.py` (KAL-AUTH-013, -014, -015, -016, -019, -020, -022,
-026), `test_household.py` (KAL-HHS-013 to -016, -018), the Settings steps of
`test_encryption_unlock.py` (KAL-ENC-002 to -008), KAL-TEN-009 (account
deletion) and KAL-AUTH-043. Each lane lists the ones it moved in its notes. New ids, `@automated` by integration tests:

- A secret prompt locks after too many wrong tries, for this member only, and
  stays shut while the counter store is down.
- Sign out everywhere, handing over ownership and turning two-factor off
  refuse without a fresh step-up.
- A bearer token cannot change a passphrase, a factor, a token, a member or
  the account.

## Open questions

- Account deletion shows on every instance, while KAL-TEN-009 speaks of hosted
  accounts only. Default: keep today's behaviour (every instance) and reword
  the scenario; on a local instance an administrator's login is kept, as now.
- Removing a member with encryption on re-keys the family inside the request
  (up to about 30 s in e2e). Default: keep it synchronous, with a spinner and a
  longer client timeout; a background job is its own plan.
- Old `/settings?tab=` links. Default: keep the 302 for good; it costs one
  route and saves broken links in old e-mails.
- The guard's limits. Default: those `mfa_rate_limiter` uses today, for every
  secret.

## Touchpoints

- `src/kaleta/auth/` (new guard module, step-up, `session.py`, `household.py`,
  `account_deletion.py`), `src/kaleta/api/v1/` (`session.py`, `auth.py`, new
  `household.py`, `account.py`, `tokens.py`), `src/kaleta/schemas/`,
  `src/kaleta/services/` (`mfa_service.py`, `household_service.py`,
  `key_service.py`, `api_token_service.py`)
- `web/src/screens/settings/`, `src/kaleta/spa.py`, `src/kaleta/views/settings/`,
  `src/kaleta/views/unlock.py` (only if a shared helper moves)
- `tests/integration/`, `tests/e2e/` (`test_mfa.py`, `test_household.py`,
  `test_encryption_unlock.py`, `test_tenant_signup.py`, `test_navigation.py`,
  `test_instance_admin.py`), `docs/bdd.md`, `docs/privacy.md`,
  `docs/architecture/screens/identity.md`, `docs/architecture/screen-inventory.md`

Read `docs/privacy.md`, `docs/security/` and ADR-35 before starting. Every lane
gets `reviewer` and `security-auditor` before its merge.

## Implementation notes


### Lane L1 notes

- **Rebase point for L2 to L4: `0fdc7951`** (branch `lane/wave-b-guard`): the guard,
  the step-up, the new fields and the panel shells.
- The guard: `kaleta.auth.secret_guard`. `secret_guard` (its own store, namespace
  `secret`) for passphrases, passwords and recovery codes; `step_up_guard`
  (`mfa_rate_limiter`) for second-factor codes. The whole API for the other lanes:
  `key = guard.session_key()` (the session's `tenant_member_ref`) and
  `passed = await guard.attempt(key, proof)`; raise your own "wrong secret" error
  when it returns false. Decide outcomes that must cost nothing before `attempt`,
  or raise them from `proof` as a type listed in `free=(...)`, which gives the try
  back. Limits: five tries, fifteen minutes (the open question's default).
- Security review fixes (after `92013af8`): `attempt` reserves the try with the
  store's atomic increment *before* `proof` runs and refuses unchecked once the
  count is over the limit, so parallel requests on any number of replicas get at
  most five secrets checked per window; a store that cannot be read or written
  answers 503 `attempts_unavailable` and checks nothing (a read-only store
  included); a right secret clears the count. `check` / `fail` / `succeed` are
  gone. `AttemptStore` gained `take_back` (Redis `DECR`). The step-up's recovery
  code search runs off the event loop, as `disable` did.
- One refusal for a missing fresh step-up, for every lane:
  `kaleta.exceptions.StepUpRequiredError`, HTTP 403, code `step_up_required`
  (403, not 401: the caller is known, and the SPA would read 401 as a lost
  session; not 422: the request is well formed). Raise it through
  `await StepUp(session, user_id).require()` (`kaleta.auth.step_up`), or take
  `Depends(require_fresh_step_up)` from `kaleta.api.deps`, which also asks for a
  cookie session and the unlocked data and returns the member's user id. With the
  factor off nothing is required.
- 429 is `TooManyAttemptsError` (`too_many_attempts`, `params.seconds`, a
  `Retry-After` header); `errors.session.*` holds the texts.
- `POST /session/step-up`: 204; 422 `step_up_failed` (field `code` for a local
  factor); 422 `password_required` (field `password`) when the factor is hosted
  and no password came; 409 `mfa_off` when the factor was turned off meanwhile
  (costs no try); 409 `mfa_unreadable` for a secret this install cannot decrypt
  (costs no try). The code and password are `SecretStr` in the schema.
- `GET /auth/mfa`: `factor` comes from `kaleta.auth.step_up.mfa_factor()` (the
  provider's name). L2's `factor_kind()` does the same; the coordinator unifies
  them. With a bearer token `step_up_due` equals `enabled`: a token has no
  session a code could be fresh in.
- The SPA: `web/src/screens/settings/StepUpDialog.vue`. Keep a template ref and
  send the guarded request through
  `stepUp.value?.run((middleware) => api.POST(path, { body, middleware }))`: it asks
  for a code first when one is due, hides a `step_up_required` refusal, asks, and
  sends the request once more; `null` when the member cancels.
- The panels: `security/SecurityPanel.vue` and `household/HouseholdPanel.vue`, each
  an empty `div` with `data-testid="security-panel"` / `"household-panel"`; add one
  line per section.
- With `security` and `household` in `SETTINGS_PORTED_TABS`, the e2e tests that open
  the NiceGUI Security and Household tabs (`test_mfa.py`, `test_household.py`, the
  Settings steps of `test_encryption_unlock.py`) fail on this branch until the lanes
  that own them port them. These also expect the NiceGUI tabs and are assigned to
  L5: `tests/e2e/test_spa_shell.py:187` and `:207` (KAL-SPA-008),
  `tests/e2e/test_page_shell.py:77` (KAL-UIX-005), `tests/e2e/test_navigation.py:276`
  (KAL-NAV-010) and `tests/e2e/test_tenant_signup.py:407`.
- A hosted provider's `ExternalServiceError` during a step-up costs a try (503
  `external_service`; the sixth answer is 429), decided after the code review. It
  is not made free: a caller can provoke the provider's errors (GoTrue's own rate
  limit on `/token` is answered as one), and one raised after the password was
  accepted (the challenge step, an incomplete answer) would turn free tries into
  an unlimited password oracle. The cost: an outage of five requests locks the
  member out of step-up for fifteen minutes. Only `EncryptionError` is free.
- BDD: KAL-AUTH-045 (the guard) and KAL-AUTH-046 (the step-up), both `@automated`
  by `tests/integration/test_session_step_up.py`. KAL-API-005 names the new
  fields. The plan's other two new scenarios (routes refusing without a step-up;
  a bearer token refused) need L2 to L4's routes and are theirs to add.

### Lane L4 notes

- Routes: `GET /household`; `POST /household/invitations` (201, `no-store`, the finished
  link from `public_url` or the request's base URL); `DELETE /household/invitations/{email}`;
  `POST /household/members/{id}/approve` (`passphrase`, `fingerprint`);
  `POST /household/members/{id}/decline`; `DELETE /household/members/{id}?rekey=true`;
  `POST /household/members/{id}/owner`; `PUT /household/me`; `POST /household/leave`. All on
  the authenticated v1 router (423 while locked) and `get_browser_user_id` (a bearer token
  gets 401), cookie writes with CSRF.
- `HouseholdService` now raises `ForbiddenError` (403) for "only the owner" and "membership
  pending". It raised `UnauthorizedError`, a 401, which the SPA reads as a lost session and
  answers by leaving for the sign-in page.
- The allowed actions per member come from `HouseholdService.actions_on` (approve only for a
  pending member with keys, or with encryption off; make-owner and remove for other active
  members; nothing for a member who is not the owner).
- Handing over: the route takes L1's `require_fresh_step_up`, so `StepUp.require` is the one
  rule (403 `step_up_required`); the service no longer checks it itself.
- Approve's passphrase goes through `secret_guard`, keyed by `session_key()`: checked before
  the key service opens, counted on a wrong one, cleared on a right one. Five wrong tries
  answer 429; a counter store that is down answers 503 and seals nothing.
- Approve: with encryption on the fingerprint is required (422 `fingerprint_required`); a
  wrong passphrase is 422 `wrong_passphrase` on the field `passphrase`; another fingerprint
  than the member's key has now is 409.
- Remove keeps re-keying synchronous (open question default); the SPA waits with a spinner.
- Leave: the service re-keys and revokes, `forget_revoked_member` drops the cached watermark,
  then `sign_out_request` ends the session, forgets this browser's key and rotates the id.
- Approve uses `secret_guard.attempt(session_key(), proof)` only (L1's race fix); a wrong
  passphrase is the proof's `False`, so nothing of it is free.
- The SPA: `household/HouseholdPanel.vue` loads `GET /household` and shows `MembersCard`
  (rows, approve/decline/make-owner/remove dialogs, `StepUpDialog` for the hand-over),
  `MeCard` (name, leave, which signs out like the account menu) and, for the owner,
  `InviteCard` (the link dialog keeps the link only while open). `encryption` and
  `household_max_members` are read from the session store inside `MembersCard`, which is
  drawn only after the household loaded (the settings shell test mounts the panel without
  Pinia).
- E2e: `tests/e2e/test_household.py` opens `/settings/household`; KAL-HHS-013, -014, -015,
  -016 and -018 moved with it. `views/settings/household_tab.py` is deleted; page.py keeps
  `render_delete_account_section` under the Household tab panel for L5.
  Account deletion is unreachable until L5 ports it (every `?tab=` goes to the SPA).
  For L5: `tests/e2e/test_tenant_signup.py:407` and `scripts/hosted_smoke.py:224-225` still
  open `?tab=household` and click "Delete my account".
- After review: cancel moved to `POST /household/invitations/cancel {email}` (the address
  stays out of URLs and access logs, and an address with `/` can be cancelled); the approve
  passphrase is a `SecretStr`; `HouseholdService.check_approvable` refuses a non-owner,
  another family's member, a member not waiting and a changed key (409
  `member_key_changed`) before the passphrase, so none of them costs a try; `can_leave`
  comes from the service's overview. The approve dialog forgets the passphrase on close and
  reloads the list on a 409; removing reloads it after a refusal too.
- New scenarios: KAL-HHS-019 (only the owner's browser session changes the household; the
  bearer/no-session/CSRF/foreign-id refusals) and KAL-HHS-020 (handing over needs a fresh
  step-up), `@automated` by `tests/integration/test_household_api.py`.

### Lane L2 notes
- Routes under `/api/v1/auth/mfa`: `POST /enrolment` (201, key and QR once,
  `no-store`; hosted: the login password), `DELETE /enrolment` (abandon; a
  confirmed factor is left alone), `POST /enrolment/confirm` (ten recovery codes
  once, `no-store`; stamps `mfa_verified_at` and keeps this session past the
  revocation), `POST /recovery-codes` (fresh step-up, else 403 `step_up_required`),
  `POST /disable`. They sit in the authenticated v1 router (423 while the family
  is locked) behind `get_browser_user_id`, so a bearer token gets 401 and a write
  without the CSRF token 403.
- One factory, `kaleta.auth.two_factor.two_factor_for`, returns `LocalTwoFactor`
  or `HostedTwoFactor`, chosen by L1's `kaleta.auth.step_up.mfa_factor()`: one
  answer for the step-up, `GET /auth/mfa` and these routes.
- The guards, through `SecretGuard.attempt` only: setup codes on `step_up_guard`,
  the hosted setup's password on `secret_guard`, a turn-off on both (one answer
  for a wrong password and a wrong code, so both count). A setup that is gone and
  a factor already on or off are decided before the guard and cost no try.
- `POST /recovery-codes` takes `require_fresh_step_up` (403 `step_up_required`).
- Turning the factor off drops `mfa_verified_at` from the acting session (audit
  F4): the stamp proved the factor that went, and must not count as a step-up of
  one set up within its ten minutes. Confirming a new factor stamps it again, on
  purpose: the code that confirmed it is that proof.
- A hosted setup spans two requests and the provider's `aal1` token must outlive
  the first. As with the login's code prompt, it waits in process memory
  (`hosted_enrolments`, 15 minutes) and the session holds only a random
  reference, bound to the member; it never reaches the session store. Replicas
  need sticky sessions for it, as they already do for the login prompt.
- Turning the factor off takes the login password and a code in the same request
  and does not also ask for a step-up: that pair is a stronger proof than a
  step-up, and a second code prompt would only repeat it. "Refused without a fresh
  proof" is tested as a wrong password or code being refused with one message.
- Distinct error codes on the services' raises, for the SPA to word:
  `mfa_code_wrong`, `mfa_password_wrong`, `mfa_disable_failed`,
  `password_required`; a setup gone stale is a 409 `conflict`.
- The guard's `attempt` is called with `free=(KaletaError,)`: a domain error other
  than the wrong secret gives the try back. A turn-off nests the two guards; when
  the inner one refuses, the outer gives its try back.
- Moved: `tests/e2e/test_mfa.py` opens `/settings/security`, so KAL-AUTH-013,
  -014, -015, -016, -019, -020, -022 and -026 stay `@automated` against the SPA.
  The wrong-answer message of the turn-off dialog now stands at its code field,
  and the locking fifth try is a toast. New: KAL-AUTH-047 (the factor's routes need
  a fresh proof and a browser session), `@automated` by
  `tests/integration/test_api_two_factor.py`.
- Removed: the NiceGUI two-factor card in `views/settings/security_tab.py` and the
  key `settings.mfa_password_required` it alone used. `mfa_step_up` and its dialog
  stay there for the sessions and token cards and the Household tab (L3, L4, L5).
- After the audit and review:
  - A hosted setup lives in `kaleta.auth.session.hosted_enrolments`, bound to the
    member's `tenant_member_ref` and to the session's reference, one per member
    (a new one unenrols the old), dropped at sign-out (`_AUTH_KEYS`) and pruned on
    every two-factor request. Confirming takes it out before its first await and
    puts it back only on a wrong code or a provider that is down, so an abandon
    during a confirm removes nothing. `FormDialog` cannot be closed while it saves.
  - Free errors of the guard are only `ConflictError`, `ExternalServiceError` and
    `EncryptionError`. In a turn-off a try the secret was judged on counts on both
    guards, also when the inner one locks on it; a refusal of the inner one before
    judging gives the outer try back.
  - A factor this install cannot decrypt answers 409 `mfa_unreadable` on confirm,
    new codes and turn-off, as the step-up does. The services' conflicts carry
    `settings.mfa_stale`. Codes are stripped before validation; a blank one costs
    no try. Passwords and codes are `SecretStr`; `MfaEnrolment` keeps its secrets out
    of its `repr`.
  - `tests/e2e/test_mfa.py` stops one wrong turn-off short of the lock and ends
    with a right one, which clears both counters, so the shared e2e user leaves no
    count for other tests (the counters live in the app process, and a teardown
    cannot reach them). The fifth try's 429 is covered by the integration tests.

### Lane L3 notes
- `POST /session/lock` was added beside the plan's routes: "Lock now" on the
  passphrase card (KAL-ENC-007) had no route, and the SPA panel needs one.
- The passphrase and token routes take both `get_browser_user_id` (no bearer
  token) and `get_current_user_id` (423 while locked), as Settings was never
  reachable while locked. `POST /session/lock` takes only the first.
- Error codes: `wrong_passphrase` (field `current_passphrase`, or `passphrase`
  for a new recovery code), `passphrase_too_short` and
  `passphrase_is_login_password` (field `new_passphrase`). The login-password
  check runs only after the current passphrase opened the key, so the route
  cannot be used to test password guesses.
- The guard (`kaleta.auth.session_security._guarded`): one `secret_guard.attempt`
  per request. A wrong passphrase and a reused login password cost a try (the
  second checks a password); a too-short new passphrase is refused before the
  attempt and costs none; `NotFoundError`, `ConflictError` and
  `UnauthorizedError` are `free`.
- Passphrase changes past a right current passphrase also take a place of
  `passphrase_change_quota` (three an hour per `tenant_member_ref`, a
  `WindowQuota`), which no success gives back and which fails closed (503): a
  wrong login-password guess is a successful change, and a success clears the
  guard, so the guard alone did not bound guesses of the login password. Its
  refusal is a 429 `too_many_attempts` naming the whole window (the store does
  not keep when it ends). With encryption off both passphrase routes answer 404.
- Step-up: sign out everywhere and creating or revoking a token take
  `require_fresh_step_up` (403 `step_up_required`). `ApiTokenService` still asks
  `MfaService` itself for callers that are not routes; a route never reaches that
  check without a fresh proof, so every route answers 403 `step_up_required`.
- The SPA sections reuse `../data/DataCard.vue` for their frame rather than a new
  card component. `passphraseMinLength` joined `generated/shared.ts`.
- BDD: KAL-AUTH-049 (API tokens in Settings) is new too. KAL-AUTH-048 (a bearer token is refused; L2 and L4 may add their routes to
  its test in `tests/integration/test_session_security_api.py`) and KAL-ENC-017
  (replacing the recovery code) are new; KAL-ENC-006 gained the refusals.
- Ported e2e: the Settings steps of `test_encryption_unlock.py` and
  `test_auth.py::test_sign_out_everywhere_ends_every_browser` open
  `/settings/security`.

### Lane L5 notes
- Routes: `GET /account/deletion` (`allowed`, and the `members` who lose access, owner
  first; empty when not allowed) and `POST /account/delete` (204; the passphrase a
  `SecretStr`). Both on the authenticated v1 router (423 while locked) behind
  `get_browser_user_id` (a bearer token gets 401); the write needs the CSRF token.
- `delete_signed_in_account` checks the owner before the passphrase, so a non-owner gets
  403 `forbidden` (it was a 401, which the SPA reads as a lost session) and spends no try.
  The passphrase goes through `secret_guard.attempt(session_key(), proof,
  free=(NotFoundError, ConflictError))`: a wrong one is 422 `wrong_passphrase` on the field
  `passphrase`, the fifth 429; no key block or a re-key in progress gives the try back.
  The owner check runs again after the passphrase, before anything is deleted. A success
  locks every member's key and `sign_out_request` ends the session with a new id.
- Open question: the deletion shows on every instance, as before; KAL-TEN-009 now says so,
  with the administrator's login kept on a self-hosted instance.
- With encryption off there is no key block to check, so the route answers 404 as the
  NiceGUI dialog did; put in `chores.md` for the owner to decide.
- The SPA: `household/DangerZoneCard.vue`, one line in `HouseholdPanel.vue`. One
  `FormDialog` in two steps (members, then the passphrase); the passphrase is cleared when
  the dialog closes and after every answer; `FormDialog` sends it once.
- `/settings` joined `PORTED_PATHS`: bare, the SPA opens `/settings/general`; with
  `?tab=<name>` it answers a 302 to `/settings/<name>` for good. `SETTINGS_PORTED_TABS`,
  `settings_tab_path` and `settingsTabs[].ported` are gone (every tab is the SPA's), and so
  is `SettingsScreen.vue`'s branch that left for NiceGUI. `MFA_REENROL_TARGET` is
  `/settings/security`. `src/kaleta/views/settings/` is deleted; no i18n key went with it,
  since the Danger zone reuses `settings.delete_account_*`.
- E2e: the NiceGUI page the shell, drawer and first-paint tests open (KAL-SPA-008,
  KAL-UIX-005, KAL-NAV-010) is now `/admin`, reached from the SPA drawer's Administration
  entry; the e2e login runs the instance. `test_tenant_signup.py` and
  `scripts/hosted_smoke.py` delete the account from `/settings/household`.
- After review (coordinator decision): with two-factor on, `POST /account/delete` takes
  `require_fresh_step_up` (403 `step_up_required`), and the Danger zone sends it through
  `StepUpDialog.run`. The route closes the request's database session before deleting: the
  step-up read the family's schema on it, and the open transaction made `DROP SCHEMA` wait
  for ever.
- Locking the members' unlocks after the delete is best-effort: a shared store that is down
  (`SharedUnlocksUnavailableError`) is logged, and the owner still gets 204 and is signed out.
- With encryption off `GET /account/deletion` answers `allowed: false`, so the zone hides.
- The Danger zone reads `/account/deletion` again on every change of the household and when
  its dialog opens. It and `MeCard`'s leave take `holdForSignOut` only after a success: taken
  before, it swallowed the redirect of a 401 or 423.
- `views/layout.py`'s page imports moved to module scope: the cycle through `views.settings`
  they avoided is gone. The import step links to `/settings/import`.
