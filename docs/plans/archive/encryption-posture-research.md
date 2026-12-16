---
plan_id: encryption-posture-research
title: Encryption posture study — what the hosted tier can honestly promise, and what comes next
area: security
effort: medium
status: archived
archived_at: 2026-12-16
roadmap_ref: ../../roadmap.md#strategic-direction-open-core
---

# Encryption posture study

## Intent

The hosted tier promises, through
[ADR-35](../../adr/035-hosted-multi-tenancy-and-user-held-encryption.md), that
the operator cannot read user-written text at rest. Two questions were
deferred while scoping [`horizontal-scaling`](../horizontal-scaling.md):
whether to trade that promise for seamless pod failover (Posture 2), and
whether Kaleta could go further, towards end-to-end encryption. A desk study
(2026-12-16: a review of the earlier draft plus a sourced survey of the 2026
state of the art) answered both well enough to decide. This plan turns those
answers into one document in the repository, corrects the record where the
earlier draft was wrong, and hands the one direction worth building to its
own draft plan. It changes no code and no decision of ADR-35.

## What the study found

These are the inputs the document is built from. Each verdict needs its
sources in the document; the URLs below are the load-bearing ones.

1. **Today's baseline, stated correctly.** Equality on encrypted names uses a
   keyed HMAC-SHA256 **blind index** under a key derived from the household's
   DEK (`src/kaleta/db/types.py:392-427`, `src/kaleta/crypto/keys.py:207`),
   not deterministic encryption. The index is full length, so it leaks which
   encrypted values are equal within one household (frequency), not across
   households. Amounts, dates, currencies and foreign keys are plaintext by
   design (ADR-35 §4), so server-side totals never need the key. The real
   exposure is the active session: the server holds the DEK while a member is
   signed in (ADR-35 "Threat model", `docs/privacy.md` "Limits of this
   model").
2. **A client-held key share removes the need for Posture 2.** A random
   32-byte share in a `__Host-` cookie (HttpOnly, Secure, SameSite=Strict)
   derives a key that wraps the DEK cached in Valkey with a TTL no longer than
   the session's idle limit. Any pod can rebuild the DEK while the member's
   browser presents the share; nobody can after the session ends. It gives
   seamless failover, revocation on every pod, and no Argon2id re-unlock storm
   (`KeyService` serialises unlocks today: 500 sessions on a dead pod is
   roughly 30-50 s of Argon2 alone, an estimate). Production precedents:
   Proton (`persistSession` / ClientKey,
   <https://github.com/ProtonMail/WebClients/blob/main/packages/shared/lib/authentication/persistedSessionHelper.ts>),
   Nextcloud server-side encryption (key in a PHP session encrypted by a
   cookie, <https://portal.nextcloud.com/article/Security/How-does-the-server-side-encryption-mechanism-work>).
   No academic analysis of the pattern was found. It protects against
   Valkey/backup dumps and against reading households nobody is signed in to;
   it does not protect against modified server code or an ingress that logs
   cookies (OWASP Session Management Cheat Sheet).
3. **Posture 2 (operator KMS key) is feasible, cheap and a downgrade.** AWS
   KMS encryption context, GCP AAD and Vault Transit `derived` context can
   bind a wrapped DEK to a household and member; CloudTrail logs decrypts;
   cost and quotas are no obstacle at household scale. But it ends the claim
   "we cannot read this", makes user-written text producible under a legal
   order, and gains nothing over finding 2. Keep it as a fallback only.
4. **Web E2EE is blocked by code delivery.** The operator serves the
   JavaScript that would decrypt. In December 2026 no browser verifies served
   code against an operator: SRI and `Integrity-Policy` stop a compromised CDN,
   not the origin; WAICT (Mozilla, Cloudflare, Meta, FPF) is a Firefox
   Nightly prototype (<https://waict.dev>); WEBCAT is an alpha Firefox
   extension; Meta Code Verify covers Meta's sites only. Proton, Bitwarden and
   CryptPad accept the gap for their web clients. The answer to a malicious
   operator today is self-hosting or a native client.
5. **Confidential computing does not remove the Kaleta team.** Node-level
   confidential Kubernetes hides memory from the cloud, not from
   cluster-admin (exec, logs, new images). Pod-level Confidential Containers
   aim to, at a high operational price, and the managed AKS offer has
   conflicting retirement notices. Cheap physical attacks (BadRAM 2024,
   Battering RAM and WireTap 2025, TEE.fail 2025) and Heracles (CCS 2025,
   hypervisor-only) break SEV-SNP or TDX; on a self-owned k3s host the
   operator owns the RAM. Precedents that work (Apple PCC, Signal SVR3) rely on
   native clients verifying attestation, which a browser cannot do.
6. **Computing over ciphertext does not give SUM or GROUP BY.** No product
   checked (CipherStash, MongoDB Queryable Encryption, SQL Server Always
   Encrypted, AWS beacons) sums encrypted values; Paillier costs ~1-85 ms per
   operation and ~512-byte ciphertexts; deterministic and order-revealing
   schemes on amounts and dates are exactly what published attacks recover
   (Naveed-Kamara-Wright CCS 2015, Lacharité-Minaud-Paterson S&P 2018,
   Grubbs et al. CCS 2018 / S&P 2019). If amounts are ever encrypted, totals
   move into the application, per household.
7. **Browser-side label decryption and local-first are different products.**
   Decrypting only labels in the browser protects against dumps, not against
   the operator (finding 4). Local-first with encrypted sync (Actual Budget's
   opt-in E2EE, Jazz group keys) means a TypeScript client instead of
   NiceGUI. Neither has evidence of demand: no survey of budgeting-app users
   choosing or paying for E2EE was found.
8. **Wording.** ETH Zurich's analyses of "zero-knowledge" cloud storage (CCS
   2024, ePrint 2024/1616) and password managers (USENIX Security 2026, ePrint
   2026/058) show what such claims cost under a malicious server. Kaleta must
   keep claiming encryption at rest under a key the operator does not hold,
   and never "zero-knowledge" or "end-to-end".

## Scope

- **`docs/security/encryption-posture.md`** (new, English), with exactly
  these sections in this order:
  1. `## Summary` — the decision in five sentences.
  2. `## Baseline` — what ADR-35 encrypts and what it does not, the blind
     index and its within-household frequency leak, the active-session
     exposure, the single-pod lock/revoke gap of Posture 1.
  3. `## Adversaries` — a table with one row per adversary (database or
     backup leak; Valkey dump; honest-but-curious operator; operator with a
     legal order; operator who modifies server code; cloud provider; network
     attacker or ingress log; XSS in the app) and one column per option
     (today; client key share; Posture 2; web E2EE; TEE; ciphertext
     computing). Each cell says `protected`, `exposed` or `partial` with a
     few words.
  4. `## Options` — one `### <option>` subsection per option above (client
     key share, Posture 2, web E2EE, confidential computing, computing over
     ciphertext, browser-side labels and local-first), each ending in a
     `**Verdict:**` line and a `**Reopen when:**` line, with its sources.
  5. `## Wording` — what Kaleta may and may not claim, with the words to
     avoid.
  6. `## Sources` — every URL cited above.
- **`docs/privacy.md`**: one sentence in "Limits of this model" saying the
  keyed index reveals which encrypted names are equal within a household,
  and a link to the new document. No other wording changes.
- **ADR-35**: an `## Addendum (2026-12): encryption posture study`
  section that links the document and records that ADR-35's decisions stand.
  No edit to the existing text.
- **`docs/security/README.md`**: one line linking the document.
- **`docs/plans/session-key-share.md`** (new, `status: draft`): the follow-up
  plan for finding 2. Its first step is a spike: does a NiceGUI websocket
  that reconnects to another pod present the `__Host-` cookie, and does the
  session survive? It must also cover the bounded Argon2 pool with
  per-user/per-IP limits, revocation on every pod, keeping `Cookie` headers
  out of ingress logs, and a `privacy.md` update. WebAuthn PRF is named as a
  later, separate plan.
- **Not in scope**: any code, migration or configuration change; amending
  any ADR-35 decision; Posture 2, a TEE spike, browser-side decryption or
  encrypting amounts (each gets a "Reopen when" line instead); the blind-index
  sizing (it must stay full length because it carries unique constraints —
  record this, do not change it); WebAuthn PRF beyond naming it.

## Acceptance criteria

- `test -f docs/security/encryption-posture.md`
- `uv run pytest tests/unit/security/test_encryption_posture_doc.py -q`
- `grep -q "encryption-posture.md" docs/privacy.md`
- `grep -q "Addendum (2026-12): encryption posture study" docs/adr/035-hosted-multi-tenancy-and-user-held-encryption.md`
- `grep -q "encryption-posture.md" docs/security/README.md`
- `grep -q "^status: draft" docs/plans/session-key-share.md`
- `grep -q "websocket" docs/plans/session-key-share.md`

`tests/unit/security/test_encryption_posture_doc.py` (new) checks the
document, not prose quality:

- the six `##` sections exist, in the order above;
- the Adversaries table has all eight adversary rows and all six option
  columns, and no empty cell;
- every `###` under Options has one `**Verdict:**` and one
  `**Reopen when:**` line, and the six options are all present;
- every `http` link in the document also appears under Sources;
- neither the new document nor `docs/privacy.md` claims Kaleta is
  "zero-knowledge" or "end-to-end encrypted" (the phrases may appear only in
  a sentence that denies them: the test allows a line containing "not").

## Touchpoints

- `docs/security/encryption-posture.md` (new)
- `docs/security/README.md`
- `docs/privacy.md` ("Limits of this model")
- `docs/adr/035-hosted-multi-tenancy-and-user-held-encryption.md` (addendum)
- `docs/plans/session-key-share.md` (new draft)
- `tests/unit/security/test_encryption_posture_doc.py` (new)
- Read only: `src/kaleta/db/types.py`, `src/kaleta/crypto/keys.py`,
  `src/kaleta/crypto/keyring.py`, `src/kaleta/services/key_service.py`,
  `src/kaleta/api/deps.py`, `docs/plans/horizontal-scaling.md`

## Open questions

1. *Should the document recommend Posture 2 for any tier?* Default: no; it
   is the fallback if the session-key-share spike fails, and the document
   says so.
2. *Is the within-household frequency leak of the blind index worth a
   change?* Default: no change; the index carries unique constraints and
   must stay full length. Document it in `privacy.md` and the Baseline.
3. *Where do statements of the form "the study found" come from if a source
   is secondary (search summary, vendor crowd data)?* Default: keep them,
   mark them "secondary" in the document, and never base a verdict on a
   secondary source alone.
4. *Should the Argon2 parameters change?* Default: no. Lowering them weakens
   offline cracking resistance after a database leak; the key share removes
   Argon2 from failover instead.
5. *Does the plan index in `docs/plans/README.md` get an entry?* Default: no
   new section; the plan is a single item.

## Implementation notes

- **Inputs.** The findings above come from two passes on 2026-12-16: a
  review of the earlier draft by eight independent reviewers (it found the
  draft called the blind index deterministic encryption and said client-side
  crypto would kill every aggregate, both wrong) and a sourced survey in six
  threads. The survey itself is kept outside the repository; every source the
  document relies on is cited in `docs/security/encryption-posture.md`, and
  claims resting on search summaries or vendor crowd data are marked
  *(secondary)* there (open question 3).
- **Open questions, defaults taken.** (1) Posture 2 recommended for no tier,
  kept as the fallback if the session-key-share spike fails. (2) Blind index
  unchanged; its within-household frequency leak is now stated in the
  Baseline, in `privacy.md` and in the ADR-35 addendum. (3) Secondary sources
  kept and marked; no verdict rests on one alone. (4) Argon2id parameters
  unchanged. (5) No new section in the plans index.
- **The claim test reads sentences, not lines.** The plan says the test
  allows a phrase on a line containing "not". Docs are hard-wrapped, so a line
  is the wrong unit: the test joins the text, drops URLs (a 1Password URL
  contains "zero-knowledge"), splits on sentence ends and semicolons, and
  allows the phrase only in a sentence that also contains "not", "never" or
  "no". Checked by mutation: appending "Kaleta is zero-knowledge." to the
  document fails it, as does removing one "**Reopen when:**" line.
- **Table cells start with a verdict word.** The Adversaries test also
  requires each cell to begin with `protected`, `exposed`, `partial` or
  `not applicable` (one cell: computing over ciphertext does not apply to a
  Valkey dump), so the table cannot drift into free prose.
- **The 2026-10 ADR-35 addendum is not edited.** It says failover and
  operator-blindness are mutually exclusive; the new addendum records that the
  study found a design that keeps both, and that `session-key-share` would
  amend that line when it ships. Editing the older addendum now would describe
  something not built.
- **`session-key-share` is a draft with no executable criteria yet.** It
  states what they must include; writing them before the websocket spike
  would guess at its outcome.
- **Version 0.12.** The owner wants 0.12 to carry improved security. This
  plan only documents and corrects the record; the security change itself is
  `session-key-share`, which must leave draft and pass its spike first.

## Implementation

Landed on 2026-12-16 (PR #538).

| SHA | Author | Date | Message |
|---|---|---|---|
| `7d6ad94d` | Dawid Adamski | 2026-12-16 | Merge pull request #538 from DawidAdamski/plan/encryption-posture-research |

**Files changed:**
- docs/adr/035-hosted-multi-tenancy-and-user-held-encryption.md
- docs/harness/runs/encryption-posture-research.jsonl
- docs/plans/encryption-posture-research.md
- docs/plans/session-key-share.md
- docs/privacy.md
- docs/security/README.md
- docs/security/encryption-posture.md
- tests/unit/security/test_encryption_posture_doc.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
