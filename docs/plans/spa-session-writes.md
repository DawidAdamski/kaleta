---
plan_id: spa-session-writes
title: Browser sessions can write through the API
area: security
effort: medium
status: draft
roadmap_ref: ../roadmap.md#leave-nicegui
---

# Browser sessions can write through the API

Parent: [leave-nicegui](leave-nicegui.md). Decision: [ADR-42](../adr/042-vue-spa-replaces-nicegui.md).


## Intent

`get_current_user_id` in `src/kaleta/api/deps.py` accepts a session cookie for
safe methods only; a write needs a bearer token. An SPA should not hold a bearer
token, so the cookie has to be allowed to write, safely.

## Scope

- Cookie-authenticated `POST`, `PUT`, `PATCH` and `DELETE` are accepted only
  when both hold:
  - the request is same-origin: `Sec-Fetch-Site: same-origin`, or, when that
    header is absent, an `Origin` that matches the host;
  - an `X-Kaleta-CSRF` header matches a random token kept in the session.
- `GET /api/v1/session`: the member, language, preferences the shell needs and
  the CSRF token, with `Cache-Control: no-store`.
- The token is replaced at sign-in and when the session id rotates.
- Expiry, revocation, the forced password change and the locked state answer
  exactly as they do for reads today.
- A `SessionStore` protocol in `src/kaleta/auth/`, with NiceGUI's storage as its
  only implementation. Code in `auth/` and `i18n/` goes through it, so
  `nicegui-removal` can swap the implementation.
- Bearer behaviour does not change.

Not in scope: signing in through the API, a new session format, CORS.

## Acceptance criteria

- `uv run pytest tests/integration -q -k "session_writes"`
- `uv run pytest tests/unit/auth -q -k "session_store"`
- `grep -q "KAL-SPA-004" docs/bdd.md`
- `uv run python scripts/spec_coverage.py`
- `./scripts/verify.sh --e2e`

## BDD (reserved ids)

- KAL-SPA-001: a same-origin write with the token succeeds.
- KAL-SPA-002: a write without the token, or with another session's, is refused.
- KAL-SPA-003: a cross-site write is refused even with a valid token.
- KAL-SPA-004: an expired, revoked or locked session cannot write.

## Touchpoints

- `src/kaleta/api/deps.py`, `src/kaleta/auth/session.py`,
  `src/kaleta/auth/unlock.py`, `src/kaleta/auth/key_share.py`,
  `src/kaleta/i18n/__init__.py`, `docs/security/`

## Open questions

- Behind a proxy the host may differ from `Origin`. Default: use the forwarded
  host only when the app already trusts the proxy; otherwise refuse.

`src/kaleta/auth/*` is a high-risk path: run `security-auditor` before the PR.

## Implementation notes

(filled in as work progresses)
