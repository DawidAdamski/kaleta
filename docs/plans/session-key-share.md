---
plan_id: session-key-share
title: Session key share — seamless pod failover without an operator-held key
area: security
effort: large
status: draft
roadmap_ref: ../roadmap.md#strategic-direction-open-core
---

# Session key share

## Intent

With more than one replica, a member whose pod dies must type their data
passphrase again, every affected member queues behind one Argon2id derivation
at a time, and locking or re-keying a household reaches only the pod that holds
the key. The [encryption posture study](../security/encryption-posture.md)
found a design that removes all three without giving the operator a key: a
random share held in the member's browser cookie wraps the household's data key
(DEK), which is cached in Valkey for the length of the session. Any pod can
rebuild the DEK while the member's browser presents the share; nobody can after
the session ends.

## Scope

1. **Spike first (decides whether the rest goes ahead).** Two app pods behind
   the chart's ingress, a member signed in and unlocked on pod A, pod A killed
   mid-session. Answer, with a test or a recorded run: does the NiceGUI
   websocket that reconnects to pod B present the `__Host-` cookie, and does
   the member's session and page state survive the move? If not, stop and
   record why; Posture 2 is the study's fallback and needs its own plan.
2. **The share.** At unlock the server makes 32 random bytes and sets them in
   a `__Host-` cookie (HttpOnly, Secure, SameSite=Strict, path `/`, session
   lifetime). A wrapping key is derived with HKDF from the share, bound to the
   tenant, member and session. The share is never logged, stored or sent back.
3. **The cache.** The DEK, wrapped with AES-GCM under that key (associated
   data: tenant, member, session, expiry), is written to Valkey with a TTL no
   longer than `KALETA_SESSION_IDLE_HOURS`, refreshed on activity. A
   `KeyRing` miss on any pod rebuilds the DEK from the cookie and Valkey.
4. **Revocation on every pod.** Logout, lock, member lock-out, freeze and
   re-key delete or replace the Valkey entries, so they reach every pod, not
   only the in-process `KeyRing`.
5. **The remaining unlock path.** A bounded pool for Argon2id derivations
   instead of one process-wide lock, with per-user and per-IP limits.
6. **Operations.** Valkey: a dedicated ACL user limited to the key prefix,
   TLS, no RDB/AOF persistence for that prefix. Ingress: `Cookie` and
   `Set-Cookie` headers kept out of access logs, documented in the chart.
7. **Docs.** ADR-35 addendum replacing the 2026-10 addendum's "no key material
   is ever written to Valkey" with what is written and why the operator
   cannot open it; `docs/privacy.md` and the posture study updated.

## Not in scope

- WebAuthn PRF unlock (a later, separate plan).
- Posture 2 or any operator-held key.
- Changing Argon2id parameters.
- Bearer-token unlocks (`api/deps.py` `_bind_bearer_data_key` keeps riding on
  a member's live unlock).

## Acceptance criteria

To be written when the plan leaves draft; they must include the spike's
result, a regression test that a DEK rebuilt on another pod equals the
original, and a test that revocation on one pod denies the rebuild on
another.

## Touchpoints

- `src/kaleta/crypto/keyring.py`, `src/kaleta/crypto/keys.py`
- `src/kaleta/services/key_service.py`
- `src/kaleta/auth/unlock.py`, `src/kaleta/auth/session.py`,
  `src/kaleta/auth/revocation_cache.py`
- `src/kaleta/config/settings.py` (`redis_url`, session limits)
- `deploy/k3s` chart (Valkey ACL and persistence, ingress logging)
- `docs/adr/035-hosted-multi-tenancy-and-user-held-encryption.md`,
  `docs/privacy.md`, `docs/security/encryption-posture.md`
- `docs/bdd.md` (`KAL-ENC-*`)

## Open questions

1. *Server-side pepper in the derivation?* Default: yes, from an existing
   cluster secret; it helps only when Valkey and logs leak without the pods,
   and costs nothing.
2. *What happens when the cookie is missing but the Valkey entry exists?*
   Default: treat as locked and ask for the passphrase; never fall back to
   anything the operator holds.
3. *Pool size for Argon2id?* Default: 4 derivations per pod (256 MiB), tuned
   after a benchmark on the production node type.

## Implementation notes

_Filled in as work progresses._
