---
plan_id: session-key-share
title: Session key share — seamless pod failover without an operator-held key
area: security
effort: large
status: archived
archived_at: 2026-12-16
roadmap_ref: ../../roadmap.md#strategic-direction-open-core
---

# Session key share

## Intent

With more than one replica, a member whose pod dies must type their data
passphrase again, every affected member queues behind one Argon2id derivation
at a time (`services/key_service.py`, `_derivations`), and locking, signing out
everywhere, freezing or re-keying a household reaches only the pod that holds
the key (`crypto/keyring.py`). The
[encryption posture study](../../security/encryption-posture.md) found a design
that removes all three without giving the operator a key: a random share held
in the member's browser cookie wraps the household's data key (DEK), which is
cached in Valkey for the length of the session. Any pod can rebuild the DEK
while the member's browser presents the share; nobody can after the session
ends. The operator still holds no key that opens a DEK at rest.

## How it works

1. **Unlock stays where it is.** `/unlock` derives the key over the websocket
   and files it in this pod's `KeyRing`, as today.
2. **Binding needs an HTTP hop.** A websocket cannot set a cookie (the reason
   `finish_login` hops through `SESSION_ROTATE_PATH`). After a successful
   unlock the page navigates to a new `UNLOCK_BIND_PATH` with a one-time nonce,
   the same way. That request reads the DEK this session unlocked from the
   local `KeyRing`, makes 32 random bytes (the share), derives a wrapping key
   with HKDF-SHA256 from the share and a server pepper, bound to tenant, member
   and storage id, writes `AES-GCM(wrap_key, DEK, aad=tenant‖member‖session‖key_version‖expiry)`
   to Valkey under `kaleta:keyshare:<storage id>` with a TTL of the session's
   idle limit, sets the share as a cookie, and redirects to the page the member
   asked for. If the hop lands on a pod that does not hold the key (no sticky
   session), it binds nothing and redirects: the member is no worse off than
   today.
3. **The cookie.** `__Host-kaleta_key` when `KALETA_SESSION_COOKIE_SECURE` is
   on (the `__Host-` prefix requires `Secure`), `kaleta_key` otherwise;
   HttpOnly, SameSite=Strict, path `/`, no `Domain`, no `Max-Age` (a session
   cookie). It holds the share encoded as URL-safe base64 and nothing else.
4. **Rebuild on a miss.** Where a request today finds no unlock for its
   storage id (the page guard and the API dependency), it first tries the
   cookie and the Valkey entry; if both are there, the epochs allow it (item
   5) and the AES-GCM tag verifies, the DEK goes into this pod's `KeyRing`
   and the request proceeds. Anything else is treated as locked. NiceGUI
   reloads a tab whose websocket reconnects to another process, so a page
   load on the new pod is where failover happens.
5. **Revocation reaches every pod.** Valkey keeps two counters,
   `kaleta:keyepoch:tenant:<id>` and `kaleta:keyepoch:member:<ref>`. Lock of
   one session deletes its entry. Sign-out-everywhere bumps the member epoch;
   freeze and re-key bump the tenant epoch. Each wrapped entry records the
   epochs it was made under; a rebuild refuses an entry whose epochs are
   stale, and every request that finds an unlock in its local `KeyRing` drops
   it when the epochs moved since it was filed. After a re-key the members on
   other pods unlock again (re-key is rare and already asks them to wait).
6. **Without Valkey nothing changes.** With `KALETA_REDIS_URL` unset there is
   one process, no binding, no cookie and no rebuild; behaviour is exactly
   today's.
7. **The remaining unlock path.** The process-wide `_derivations` lock becomes
   a bounded pool (default 4 concurrent derivations), and unlock attempts are
   limited per member and per client IP with the existing
   `login_rate_limit` store, so a burst of re-unlocks or a deliberate flood
   cannot pin the CPU.

## Scope

- **Stage 1 — the two-replica test, before any production code.** Write
  `tests/replicas/test_session_key_share.py`: two app processes on two ports
  against one database and one Valkey, one browser. Sign in and unlock on A,
  open the same page on B. Run it against `main`: it must show the gap (B asks
  for the passphrase, or B does not know the session at all). Record the
  result in Implementation notes. If B does not know the *session* (sign-in
  itself does not follow the browser across processes), the premise of this
  plan is wrong: run `scripts/plan_goal.sh block` with that finding instead of
  building around it.
- **Stage 2 — the share.** A new `kaleta.crypto.session_share` module (wrap,
  unwrap, share and cookie helpers) and a store for the wrapped entries and the
  epochs that uses the Redis client the app already has (`redis_url`).
- **Stage 3 — wiring.** `UNLOCK_BIND_PATH` and its nonce; rebuild in the page
  guard and in `api/deps.py`; `lock_this_session`, `lock_member_everywhere`,
  `KeyRing.freeze` callers and re-key bump or delete as item 5 says; the
  bounded pool and the unlock limits.
- **Stage 4 — docs and deployment.** ADR-35 addendum (2027-01 or the month it
  lands): what is now written to Valkey and why the operator cannot open it;
  the 2026-10 addendum's "no key material is ever written to Valkey" is
  superseded by that addendum, not edited. `docs/privacy.md`: what the cookie
  holds and what Valkey holds. `docs/security/encryption-posture.md`: the
  Client key share option says it is built. `deploy/k3s/values.yaml` comment on
  `redis:` updated (it says the DEK is never put there). The CI `valkey` job
  runs the new replica test. A `KAL-ENC` scenario per behaviour in
  `docs/bdd.md`, its `Covers:` line on the integration test:
  `scripts/spec_coverage.py` scans `tests/integration` and `tests/e2e` only,
  not `tests/replicas`. The ADR addendum is titled
  `## Addendum (<yyyy-mm>): session key share`.
- **New test helper.** `scripts/test_valkey.sh`: `up`, `down`, and
  `run <command…>` (starts a throwaway Valkey on port 56379 if none is up,
  exports `KALETA_REDIS_URL`, runs the command). Like `test_db.sh`, podman or
  docker, no persistence.

## Not in scope

- WebAuthn PRF unlock (a later, separate plan).
- Posture 2 or any operator-held key; any fallback that opens a DEK without
  the member's share or passphrase.
- Changing Argon2id parameters.
- Bearer-token unlocks: `_bind_bearer_data_key` keeps riding on a member's
  live unlock on the same pod.
- Valkey ACL users and TLS in the bundled chart (documented for an external
  Valkey only; see open question 4).
- Ingress configuration beyond documenting that access logs must not record
  `Cookie` (k3s Traefik does not by default).

## Acceptance criteria

- `uv run pytest tests/unit/crypto/test_session_share.py -q`
- `uv run pytest tests/integration/test_session_key_share_replicas.py -q`
- `uv run pytest tests/unit/services/test_key_service_pool.py -q`
- `./scripts/test_valkey.sh run uv run pytest tests/replicas/test_session_key_share.py -q`
- `grep -q "tests/replicas/test_session_key_share.py" .github/workflows/ci.yml`
- `uv run pytest tests/unit/security/test_encryption_posture_doc.py -q`
- `grep -q "kaleta_key" docs/privacy.md`
- `grep -q "): session key share" docs/adr/035-hosted-multi-tenancy-and-user-held-encryption.md`
- `uv run python scripts/spec_coverage.py`

What the tests must show (the critic checks the tests against this list):

- In `test_session_share.py`: a wrapped DEK unwraps to the same bytes with the
  same share; a different share, tenant, member, storage id, key version or an
  expired timestamp fails the tag; the stored value contains neither the DEK
  nor the share; `repr` of every new object redacts key bytes; the cookie
  carries HttpOnly, SameSite=Strict, path `/`, no Domain, and the `__Host-`
  name exactly when the secure setting is on.
- In `test_session_key_share_replicas.py` (two `KeyRing`s, one Redis: fakeredis,
  or the server at `KALETA_REDIS_URL` when set, as
  `test_login_rate_limit_replicas.py` does): unlock bound on ring A rebuilds
  the identical DEK on ring B from the cookie; lock on A denies the rebuild on
  B; sign-out-everywhere on A drops B's in-memory unlock on its next request;
  freeze and re-key do the same for every member of the tenant; the Valkey TTL
  is at most the idle limit; with `redis_url` unset nothing is written and no
  rebuild happens.
- In `test_key_service_pool.py`: at most the pool size of derivations run at
  once; the per-member and per-IP limits refuse further attempts with the
  existing rate-limit error.
- In `tests/replicas/test_session_key_share.py`: after unlocking on A, a page on
  B opens unlocked without the passphrase; locking on B sends A to `/unlock`
  on its next page; a browser without the cookie (cleared) is asked for the
  passphrase on B.

## Touchpoints

- `src/kaleta/crypto/session_share.py` (new), `src/kaleta/crypto/keyring.py`,
  `src/kaleta/crypto/keys.py`
- `src/kaleta/services/key_service.py`
- `src/kaleta/auth/unlock.py`, `src/kaleta/auth/session.py`,
  `src/kaleta/auth/login_rate_limit.py`, `src/kaleta/api/deps.py`
- `src/kaleta/views/` (the unlock page navigates to the bind path)
- `src/kaleta/config/settings.py` (`redis_url`, session limits, pepper)
- `tests/replicas/` (new), `scripts/test_valkey.sh` (new),
  `.github/workflows/ci.yml` (`valkey` job)
- `deploy/k3s/values.yaml`
- `docs/adr/035-hosted-multi-tenancy-and-user-held-encryption.md`,
  `docs/privacy.md`, `docs/security/encryption-posture.md`, `docs/bdd.md`

## Open questions

1. *Server-side pepper in the derivation?* Default: yes, derived with HKDF from
   `KALETA_SECRET_KEY` (already a cluster secret every pod has). It helps only
   when Valkey and logs leak without the pods; it costs nothing.
2. *A cookie without a Valkey entry, or the reverse?* Default: treat as
   locked and ask for the passphrase; never fall back to anything the
   operator holds.
3. *Pool size for Argon2id?* Default: 4 per pod (256 MiB at 64 MiB each);
   unlock limits: 10 attempts per member and 30 per IP per 15 minutes,
   mirroring the login limiter's shape.
4. *The bundled Valkey persists RDB snapshots (`--save 300 1`); should the
   key-share prefix be excluded?* Default: no. Valkey cannot exclude one
   prefix; the snapshot holds only wrapped DEKs that need a share the server
   never stores, and entries expire with the session. Say so in the ADR
   addendum and `privacy.md`.
5. *Should the bind hop also run after recovery-code unlock and passphrase
   change?* Default: yes; every path that files an unlock binds it.
6. *Where do new tests live so `verify.sh --e2e` does not need Valkey?*
   Default: `tests/replicas/`, outside `tests/e2e/`; run by the acceptance
   criterion locally and by the CI `valkey` job. No skip markers.

## Implementation notes

- **Stage 1 result (before any production code).** The replica test ran
  against `main` (commit 663e6817): all three tests failed, and where the plan
  predicted — replica B knew the signed-in session (no `/login`) but sent the
  browser to `/unlock`, and no key cookie existed. Sign-in already follows the
  browser across processes through Valkey-backed NiceGUI storage, so the
  premise held and the plan went ahead. The websocket question answered
  itself: NiceGUI reloads a tab whose websocket reconnects to another process,
  so failover happens on a page load that carries the cookie.
- **A per-session lock marker, beyond the plan's item 5.** The plan said
  locking one session deletes its Valkey entry. That stops a *rebuild*, but
  the replica test showed it does not reach a replica that already rebuilt
  the key into memory. `lock()` now also writes `kaleta:keylocked:<storage
  id>` (TTL: the session TTL), read in the same `MGET` as the two epochs; a
  fresh unlock of that session clears it. Mutation-checked: removing the
  marker fails `test_locking_on_one_replica_drops_the_others_unlock_in_memory`.
- **Revocation lag.** A replica re-reads the epochs and the marker at most
  once a second per session (`epoch_cache_seconds=1.0`); a lock elsewhere
  takes up to a second to reach it. Its own locks and bumps take effect at
  once. An unreachable Valkey reads as locked (fail closed).
- **Rebuilt unlocks hold no private key, and nothing needs one.** The share
  wraps the DEK only, so a rebuilt `Unlocked` has `private_key=None`. No code
  reads `Unlocked.private_key` today: approving a member seals the DEK
  (`session_data_key()`) to the newcomer's public key, and removing or leaving
  re-keys under a new DEK sealed to the remaining public keys
  (`auth/household.py`). An owner whose session moved replicas does all of it
  without typing the passphrase again.
- **Re-key.** `freeze` bumps the tenant epoch (other replicas do not see the
  in-process freeze, so they now drop the household's unlocks for its
  duration) and `replace_data_key` bumps it again and re-stamps the unlocks
  that hold the new key on the re-keying replica. Members on other replicas
  unlock again afterwards, as the plan's item 5 says.
- **TTL.** A bound key expires after the idle limit (`KALETA_SESSION_IDLE_HOURS`,
  else the session TTL, else 24 h). It is not refreshed on every request
  (that would be a Valkey write per request); a rebuild re-binds it with a
  fresh expiry, so an active session keeps failover for the idle limit after
  its last move.
- **Open questions, defaults taken.** (1) Pepper: HKDF of `KALETA_SECRET_KEY`.
  (2) A cookie without an entry, or an entry without a cookie, reads as
  locked. (3) Pool of 4 derivations (`DERIVATION_POOL_SIZE`); limits of 10
  wrong passphrases or recovery codes per member and 30 per client address
  per 15 minutes. They count *failures*, like the login limiter: a flood of
  correct unlocks is not a guessing attack, and the pool already bounds its
  memory. The message is a new `unlock.rate_limited` key, since
  `auth.login_rate_limited` says "login attempts". (4) The bundled Valkey's
  RDB snapshots are unchanged; ADR-35's addendum and `privacy.md` say a
  snapshot holds only wrapped keys. (5) Set-up, unlock and recovery all
  navigate through the bind hop; changing the passphrase does not change the
  DEK or the unlock, so it needs none. (6) Replica tests live in
  `tests/replicas/` with a `conftest.py` that, like `tests/e2e`, replaces the
  suite's async session-pool fixture; the module raises a usage error, not a
  skip, when `KALETA_REDIS_URL` is missing.
- **Covers lines** are on `tests/integration/test_session_key_share_replicas.py`
  (KAL-ENC-012..015), which `spec_coverage.py` scans; it runs on fakeredis in
  the fast tier and on the real server under `test_valkey.sh run` and in CI.
- **Not done (out of scope or later).** Valkey ACL users and TLS in the
  bundled chart; ingress log configuration beyond the `values.yaml` comment;
  WebAuthn PRF. The replica test switches ports on one host (cookies are
  scoped to the host, as behind one ingress), not a real ingress failover.
- **Gate budget.** Another session in the same checkout ended three turns
  while this plan was armed and so spent three of the gate's six attempts;
  it changed no files.

## Implementation

Landed on 2026-12-16 (PR #540).

| SHA | Author | Date | Message |
|---|---|---|---|
| `4c535de4` | Dawid Adamski | 2026-12-16 | Merge pull request #540 from DawidAdamski/plan/session-key-share |

**Files changed:**
- .github/workflows/ci.yml
- deploy/k3s/values.yaml
- docs/adr/035-hosted-multi-tenancy-and-user-held-encryption.md
- docs/bdd.md
- docs/harness/runs/session-key-share.jsonl
- docs/plans/session-key-share.md
- docs/privacy.md
- docs/security/encryption-posture.md
- scripts/test_valkey.sh
- src/kaleta/auth/key_share.py
- src/kaleta/auth/session.py
- src/kaleta/auth/unlock.py
- src/kaleta/crypto/keyring.py
- src/kaleta/crypto/keys.py
- src/kaleta/crypto/session_share.py
- src/kaleta/i18n/locales/en.json
- src/kaleta/i18n/locales/pl.json
- src/kaleta/main.py
- src/kaleta/services/key_service.py
- src/kaleta/views/unlock.py
- tests/integration/test_session_key_share_replicas.py
- tests/integration/test_unlock_rate_limit.py
- tests/replicas/__init__.py
- tests/replicas/conftest.py
- tests/replicas/test_session_key_share.py
- tests/unit/crypto/test_session_share.py
- tests/unit/services/test_key_service_pool.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
