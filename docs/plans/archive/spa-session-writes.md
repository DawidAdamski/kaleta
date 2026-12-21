---
plan_id: spa-session-writes
title: Browser sessions can write through the API
area: security
effort: medium
status: archived
archived_at: 2026-12-21
roadmap_ref: ../../roadmap.md#leave-nicegui
---

# Browser sessions can write through the API

Parent: [leave-nicegui](../leave-nicegui.md). Decision: [ADR-42](../../adr/042-vue-spa-replaces-nicegui.md).

Reviewed on 2026-12-21 by an independent agent that read the code; its
findings are worked into this text.

## Intent

`get_current_user_id` in `src/kaleta/api/deps.py` accepts a session cookie for
safe methods only; a write needs a bearer token. An SPA should not hold a bearer
token, so the cookie has to be allowed to write, safely.

## Scope

**Order of checks for a cookie request:** expiry and revocation, family status,
password change pending, origin, CSRF token, then record activity and bind the
data key. The origin and token checks apply to `POST`, `PUT`, `PATCH` and
`DELETE`; the rest applies to every method.

**Family status.** A cookie request, reads included, is refused with 401 unless
the family is `ACTIVE`, the rule bearer requests already follow.

**Origin.**
- `Sec-Fetch-Site` present: only `same-origin` passes. `same-site`, `cross-site`
  and `none` are refused, whatever `Origin` says.
- `Sec-Fetch-Site` absent: `Origin` must equal the origin of `KALETA_PUBLIC_URL`,
  or its host and port must equal the `Host` header. The scheme is not compared
  with the request, because behind a proxy the app may see `http`.
- Both absent, or `Origin: null`: refused.
- `X-Forwarded-Host` is never read.

The second case is the normal one for plain-HTTP installs on a home network.

**CSRF token.** `X-Kaleta-CSRF` carries an HMAC-SHA256 of the session's storage
id, under a key derived from `KALETA_SECRET_KEY` with its own label. Nothing is
stored, so it works on every replica and for sessions already open, and it
changes whenever the session id rotates. Compare bytes in constant time. A
missing, repeated, non-ASCII or wrong value is refused, never a 500.

**Refusals.** A failed origin or token check answers 403 with the code
`cross_origin` or `csrf_failed`, through a new `KaletaError` subclass. Expired,
revoked, inactive family and password pending stay 401; locked stays 423. A
refused write does not count as activity.

**`GET /api/v1/session`**, `Cache-Control: no-store`:
- member id, user name, family id, language, dark mode, sidebar state and the
  CSRF token;
- for cookie sessions only: a bearer request is refused and never gets a token;
- while the family is locked it answers with `locked: true` instead of 423, so
  the shell can show its language; no field needs the data key.

**The rule it replaces.** KAL-AUTH-010 says cookie access is read-only, and tests
pin it. Rewrite it as "a cookie write without the CSRF proof is refused". Update
its tests, the docstring of `get_current_user_id`, and add a dated note to
`docs/security/assessment-2026-10-12.md`, which counts bearer-only writes as the
CSRF defence.

**Unchanged:** a request with a bearer token is judged by that token alone, with
no fallback to the cookie.

Not in scope: a session store without NiceGUI ([spa-session-store](../spa-session-store.md)),
signing in through the API, CORS, a general API rate limit.

## Rule for the SPA client

On `csrf_failed` the client reads `/session` again. If the member or the family
changed, it reloads the page and does **not** repeat the write: a tab left open
across another sign-in must not save its old form into the other family.

## Acceptance criteria

- `uv run pytest tests/integration -q -k "session_writes"`
- `uv run pytest tests/integration/test_api_cookie_auth.py -q`
- `uv run pytest tests/e2e -q -k "session_writes"`
- `grep -q "KAL-SPA-014" docs/bdd.md`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`

## Tests

The present cookie fixture replaces `authenticated_user_id`, so it proves nothing
about cookies. These tests use the real `SessionMiddleware` and
`RequestTrackingMiddleware`, as `tests/unit/auth/test_session_rotation.py` does,
and live in `tests/integration`.

- Every refusal asserts the status, the code **and that no row was written**.
- `Sec-Fetch-Site`: `same-site`, `cross-site` and `none`, each with a valid token,
  and `cross-site` with a matching `Origin`.
- Without it: a matching `Origin`, a wrong port, `null`, and none.
- Token: from before sign-in, from before a rotation, another session's, non-ASCII.
- An invalid bearer with a valid cookie and token gives 401. A valid bearer with
  another family's cookie writes to the bearer's family.
- `PUT`, `PATCH` and `DELETE` as well as `POST`.
- One e2e: sign in, read `/session`, write with `fetch`.

## BDD (reserved ids)

- KAL-SPA-001: a same-origin write with the token succeeds.
- KAL-SPA-002: a write without the session's own token is refused.
- KAL-SPA-003: a cross-site write is refused even with a valid cookie and token.
- KAL-SPA-004: an expired or revoked session cannot write.
- KAL-SPA-011: a locked family cannot write, and `/session` says it is locked.
- KAL-SPA-012: a member who must change their password cannot write.
- KAL-SPA-013: a session of a family that is not active is refused.
- KAL-SPA-014: a refused write does not keep the session alive.

## Touchpoints

- `src/kaleta/api/deps.py`, `src/kaleta/api/errors.py`, `src/kaleta/exceptions.py`,
  `src/kaleta/auth/session.py`, a new route under `src/kaleta/api/v1/`
- `tests/integration/test_api_cookie_auth.py`,
  `tests/unit/auth/test_session_ttl.py` (`TestApiCookieTouch`)
- `docs/bdd.md`, `docs/security/`

## Risks to record in `docs/security/`

- A sibling subdomain can plant a `kaleta_session` cookie, because the name has no
  `__Host-` prefix. Worth its own plan.
- On plain HTTP a network attacker can take the cookie; CSRF checks do not help.
- A revocation made by another process is seen after up to 60 seconds, now for
  writes too.
- With Redis the whole session is written at once, so two replicas can overwrite
  each other's change. `spa-session-store` has to solve it.

## Open questions

None.

`src/kaleta/auth/*` is a high-risk path: run `security-auditor` before the PR.

## Implementation notes

- **KAL-AUTH-010 rewritten.** It said a cookie is read-only; this plan replaces
  that rule, so its POST now expects 403 `csrf_failed` and no account. The
  tests in `test_api_cookie_auth.py` moved from a replaced
  `authenticated_user_id` to a real session (`tests/integration/browser_sessions.py`),
  and `TestApiCookieTouch` gained the accepted write.
- **Where the pieces live.** `auth/csrf.py` decides over header values, with no
  request and no session. `_require_own_page` in `api/deps.py` applies it.
  `ForbiddenError` (403) is the new exception; `errors.py` needed no change,
  because the status map is in `exceptions.py`.
- **Family status before revocation.** The plan lists expiry and revocation
  first. The revocation watermark is in the family's own schema, which a deleted
  family no longer has, so the status is read between the two. All three answer
  the same 401. It costs one registry read per cookie request, as for a token.
- **The data key before activity.** The plan lists them the other way round, and
  also says a refused write is not activity. A 423 is a refusal, so the key is
  bound first. The same now holds for a read refused with 423.
- **`/session` counts as activity**, like every accepted read, also while locked.
  A page that polls it keeps its session alive.
- **`member_user_id`, not `member_id`.** The value is the user id inside the
  family, the one other API resources carry. The household service already uses
  `member_id` for the registry's row. Compare it together with `family_id`:
  user ids start from 1 in every family.
- **Ports.** A `Host` without a port gets the default port of the `Origin`'s
  scheme, so `https://x` matches `x` and `x:443`, not `x:80`.
- **Repeated headers.** `Sec-Fetch-Site`, `Origin`, `Host` or the token sent
  twice is refused.
- **The session route is mounted beside `v1_router`**, whose dependency answers
  423 for a locked family. It has its own, `get_browser_user_id`.
- **The tests can fail.** With the origin check off 15 tests fail, with the token
  check off 13, with the family status check off 5, with activity recorded
  before the checks 3.
- Audited before the pull request: no way past the two checks was found. Its one
  finding in this change is fixed: a `Host` header must be `host[:port]` exactly.

## Implementation

Landed on 2026-12-21 (PR #553).

| SHA | Author | Date | Message |
|---|---|---|---|
| `59c64235` | Dawid Adamski | 2026-12-21 | Merge pull request #553 from DawidAdamski/plan/spa-session-writes |

**Files changed:**
- docs/bdd.md
- docs/plans/README.md
- docs/plans/leave-nicegui.md
- docs/plans/nicegui-removal.md
- docs/plans/spa-api-gaps.md
- docs/plans/spa-screens-ledger.md
- docs/plans/spa-session-store.md
- docs/plans/spa-session-writes.md
- docs/review-checklist.md
- docs/security/assessment-2026-10-12.md
- src/kaleta/api/__init__.py
- src/kaleta/api/deps.py
- src/kaleta/api/v1/session.py
- src/kaleta/auth/csrf.py
- src/kaleta/auth/session.py
- src/kaleta/exceptions.py
- src/kaleta/schemas/auth.py
- tests/e2e/test_session_writes.py
- tests/integration/browser_sessions.py
- tests/integration/conftest.py
- tests/integration/test_api_cookie_auth.py
- tests/integration/test_session_writes.py
- tests/unit/auth/test_csrf.py
- tests/unit/auth/test_session_ttl.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
