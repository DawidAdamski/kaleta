# Encryption posture: what the hosted tier promises, and what comes next

This document records a desk study made on 2026-12-16 for the
[`encryption-posture-research`](../plans/archive/encryption-posture-research.md) plan.
It asks how far the hosted tier can move beyond the guarantee of
[ADR-35](../adr/035-hosted-multi-tenancy-and-user-held-encryption.md) without
losing the product, and it decides which direction to build. It changes no
decision of ADR-35.

A claim marked *(secondary)* rests on a search summary, a third-party summary
or vendor crowd data rather than the primary page; no verdict rests on such a
claim alone. Numbers marked *(estimate)* are this study's arithmetic, not
measurements.

## Summary

Kaleta's hosted tier encrypts what people write under a key the operator does
not hold, and decrypts it on the server while a member is signed in; that
active session is the one exposure no server-side design removes. Seamless pod
failover does not require giving that up: a random key share held in the
member's browser cookie can wrap the household key cached in Valkey, so any pod
can rebuild it while the member is signed in and nobody can afterwards. That is
the one direction worth building now, in its own plan
([`session-key-share`](../plans/archive/session-key-share.md)); an operator-held KMS key
(Posture 2) stays a fallback only. End-to-end encryption in the browser,
confidential computing and computing over encrypted amounts each fail on a
specific, documented obstacle in 2026, and each gets a condition under which to
look again. Kaleta keeps describing its model as encryption at rest under a key
the operator does not hold, and never as "zero-knowledge" or "end-to-end".

## Baseline

What ADR-35 and the code do today, stated precisely.

- **Encrypted.** Every column carrying user-written text (names,
  descriptions, notes, payees and their contact fields, account numbers, rule
  patterns, report configs, yearly-plan lines, holdings' names, audit
  snapshots) is AES-256-GCM ciphertext under the household's data key (DEK),
  through one SQLAlchemy `TypeDecorator` (`src/kaleta/db/types.py`).
- **Plaintext by design.** Amounts, dates, currencies, enums and foreign keys
  (ADR-35 decision 4). This is what lets SQL compute totals, budgets, net worth
  and forecasts without the key. The operator sees the shape of an account:
  how many transactions, their amounts and dates.
- **Equality uses a blind index, not deterministic encryption.** Unique names
  and account-number matches use a keyed HMAC-SHA256 index under a key derived
  from the DEK by HKDF (`src/kaleta/crypto/keys.py` `derive_index_key`,
  `src/kaleta/db/types.py` `blind_index`). The index is full length, so it
  reveals which encrypted values are equal **within one household** (how often
  a payee or category repeats), never across households, because each
  household has its own index key. It must stay full length: it carries unique
  constraints, and truncating it would make distinct names collide. Published
  guidance treats a full-length HMAC index as leaking the same as deterministic
  encryption ([ankane/blind_index](https://github.com/ankane/blind_index),
  [CipherSweet security](https://ciphersweet.paragonie.com/security)); for a
  household's handful of categories no index length could hide frequency
  anyway.
- **The key lives in one pod's memory while a member is signed in.** A member's
  data passphrase is stretched with Argon2id (64 MiB, t=3, p=1) to unwrap their
  private key, which opens the DEK. The DEK is never written to Valkey, disk or
  logs (ADR-35, addendum 2026-10). A compromised or malicious app host can
  capture it during that window; ADR-35 and `docs/privacy.md` already say so.
- **Posture 1 gaps.** With several replicas, sticky sessions keep a browser on
  the pod that holds its key; losing that pod costs every affected member a
  re-unlock. Unlocks are serialised process-wide
  (`src/kaleta/services/key_service.py`, `_derivations`), so 500 sessions on a
  dead pod queue for roughly 30-50 s of Argon2 alone *(estimate, from
  60-100 ms per derivation)*. Lock, member lock-out, freeze and re-key act on
  the in-process `KeyRing` (`src/kaleta/crypto/keyring.py`) only, so they do
  not reach a session another pod holds. *(Since the
  [`session-key-share`](../plans/archive/session-key-share.md) plan, both gaps are
  closed where Valkey is configured; the Adversaries table's "Today" column
  still describes ADR-35 with Posture 1 alone.)*

## Adversaries

What each adversary learns of user-written text under each option. "Today" is
ADR-35 with Posture 1. Amounts and dates are plaintext in every column except
where a cell says otherwise.

| Adversary | Today | Client key share | Posture 2 | Web E2EE | TEE | Ciphertext computing |
|---|---|---|---|---|---|---|
| Database or backup leak | protected: ciphertext only | protected: ciphertext only | protected if the KMS key is out of reach | protected | protected | protected, amounts too, minus what the scheme leaks |
| Valkey dump | protected: no keys in Valkey | protected: wrapped DEK, share not in Valkey | partial: wrapped DEKs, safe while KMS holds | protected | protected | not applicable |
| Honest-but-curious operator | protected outside sessions | protected outside sessions | exposed: can unwrap any live household | protected | protected from the cloud, exposed to cluster-admin | partial: sees equality, order or frequency |
| Operator under a legal order | exposed for live sessions only | exposed for live sessions only | exposed: text is producible on demand | partial: metadata and served code | exposed: operator writes the release policy | partial: what the scheme leaks |
| Operator who modifies server code | exposed during sessions | exposed during sessions | exposed | exposed: serves key-stealing JavaScript | exposed: approves a new measurement | exposed |
| Cloud provider | exposed: host memory | exposed: host memory | exposed: host memory and KMS | protected | partial: physical attacks remain | exposed: host memory |
| Network attacker or ingress log | protected by TLS | partial: an ingress that logs `Cookie` holds the share | protected by TLS | protected by TLS | protected by TLS | protected by TLS |
| XSS in the app | partial: acts within the session | partial: HttpOnly keeps the share, not the session | partial: acts within the session | exposed: script runs beside the key | partial: acts within the session | partial: acts within the session |

## Options

### Client key share

At unlock the server makes a random 32-byte share and sends it once to the
browser in a `__Host-` cookie (HttpOnly, Secure, SameSite=Strict). A key
derived from it by HKDF, bound to the household and session, wraps the DEK;
the wrapped DEK goes to Valkey with a TTL no longer than the session's idle
limit. Any pod rebuilds the DEK in microseconds from the cookie and Valkey; no
Argon2 runs on failover; logout or revocation deletes the Valkey entry, which
reaches every pod. The operator still holds no key that unwraps a DEK at rest,
and a household nobody is signed in to stays unreadable.

Production precedents: Proton's persisted session splits a `ClientKey` held by
the server from an encrypted blob held by the browser
([persistedSessionHelper.ts](https://github.com/ProtonMail/WebClients/blob/main/packages/shared/lib/authentication/persistedSessionHelper.ts),
[clientKey.ts](https://github.com/ProtonMail/WebClients/blob/main/packages/shared/lib/authentication/clientKey.ts));
Nextcloud's server-side encryption keeps the user's private key in a PHP
session encrypted by a cookie
([Nextcloud portal](https://portal.nextcloud.com/article/Security/How-does-the-server-side-encryption-mechanism-work)),
and says plainly that this does not protect against a compromised server or a
malicious administrator
([Nextcloud docs](https://docs.nextcloud.com/server/stable/admin_manual/configuration_files/encryption_configuration.html)).
Kaleta's design is structurally the Nextcloud case. No academic analysis of
the pattern was found.

Pitfalls: HttpOnly stops XSS from stealing the share, not from using the
session, and raw session identifiers must stay out of logs
([OWASP Session Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)),
which here means `Cookie` and `Set-Cookie` at the ingress. Valkey needs a
dedicated ACL user limited to the key prefix, TLS and no RDB/AOF persistence
for that prefix ([Valkey security](https://valkey.io/topics/security/)). It is
unverified that a NiceGUI websocket reconnecting to another pod presents the
cookie and keeps its session; the follow-up plan starts with that spike.

WebAuthn PRF is a later complement for unlock, not for failover: Bitwarden
unlocks its vault with it in production
([Bitwarden contributing docs](https://contributing.bitwarden.com/architecture/deep-dives/passkeys/implementations/relying-party/prf)),
but providers differ widely, from about 99% of logins returning PRF on Apple
and Google to 12% on Bitwarden as a passkey provider
([Corbado](https://www.corbado.com/blog/passkeys-prf-webauthn), *(secondary)*,
vendor crowd data), so it can only ever sit beside the passphrase.

**Verdict:** build it; built in [`session-key-share`](../plans/archive/session-key-share.md)
(ADR-35 addendum "session key share"), with a bounded Argon2 pool and
per-member and per-address limits on the remaining unlock path. The websocket
question resolved itself: NiceGUI reloads a tab whose websocket reconnects to
another process, so failover happens on a page load that carries the cookie.
WebAuthn PRF remains a later, optional second wrapper.

**Reopen when:** the websocket spike shows a session cannot follow the cookie
to another pod; then Posture 2 is the fallback.

### Posture 2: operator-held KMS key

The DEK is wrapped with an operator-held KMS key and cached in Valkey, so any
pod can unwrap it while a session is live. AWS KMS encryption context
([AWS KMS](https://docs.aws.amazon.com/kms/latest/developerguide/encrypt_context.html)),
Cloud KMS additional authenticated data
([Cloud KMS](https://docs.cloud.google.com/kms/docs/additional-authenticated-data))
and Vault Transit derived keys
([Vault Transit](https://developer.hashicorp.com/vault/api-docs/secret/transit))
can each bind the wrapped key to a household, which stops a bug from opening
household A's key for household B; it does not stop the operator, who writes
the key policy and owns the pods' identity. AWS logs the encryption context in
CloudTrail in plaintext, so it must hold opaque ids only; Cloud Audit Logs do
not log AAD. Cost is no obstacle: USD 1 a month per key and about USD 0.03 per
10,000 requests ([AWS KMS pricing](https://aws.amazon.com/kms/pricing/)). AWS's
own guidance is to "use the minimum amount of caching"
([AWS Encryption SDK](https://docs.aws.amazon.com/encryption-sdk/latest/developer-guide/thresholds.html)).

The cost is the promise. With the key in KMS, the operator can unwrap any live
household's DEK at will, and user-written text becomes something a legal order
can obtain. Proton's transparency report shows why the distinction matters: it
separates what it can be compelled to hand over from content it has "no means
to decrypt" ([Proton transparency report](https://proton.me/legal/transparency)).
Under GDPR Article 34(3)(a), data "unintelligible to any person who is not
authorised" can spare a breach notice
([GDPR Art. 34](https://gdpr-info.eu/art-34-gdpr/)); whether that still holds
when the operator's KMS identity is compromised needs legal advice.

**Verdict:** do not build it as the default; it buys nothing the client key
share does not, at the price of operator-blindness. If it is ever built: AAD of
opaque `{family_id, purpose}`, every decrypt audited, a published policy on
legal requests, and disclosure in the five points of the Wording section.

**Reopen when:** the client key share proves unworkable, or a paid tier asks
for operator-assisted recovery and accepts the disclosure.

### Web end-to-end encryption

Decrypting in the browser means the operator serves the JavaScript that holds
the key. "The main problem is code distribution"
([Cloudflare](https://blog.cloudflare.com/improving-the-trustworthiness-of-javascript-on-the-web/));
a malicious server "could selectively serve modified code to some users"
([Mozilla Hacks](https://hacks.mozilla.org/2026/05/trustworthy-javascript-for-the-open-web/)).
Subresource Integrity "does not stop a compromised server from generating
correct hashes for malicious code"
([Freedom of the Press Foundation](https://securedrop.org/news/browser-based-cryptography/)).
In December 2026 the tools that would close the gap are not ready: WAICT, a
joint effort of Mozilla, Cloudflare, Meta and the Freedom of the Press
Foundation, is a Firefox Nightly prototype and "other browsers have not yet
indicated a position" ([waict.dev](https://waict.dev/)); WEBCAT is
"experimental software … released as an alpha"
([freedomofpress/webcat](https://github.com/freedomofpress/webcat)); Meta Code
Verify covers Meta's own sites
([Cloudflare](https://blog.cloudflare.com/cloudflare-verifies-code-whatsapp-web-serves-users/)).
An evaluation of five such tools found 18 bugs that let secrets out
([CISPA, Trust on Reload](https://cispa.de/en/research/publications/213253-trust-on-reload-securing-browser-based-end-to-end-encryption)).
Services with E2EE keep their web clients and state the gap: CryptPad's users
"must trust the server to provide the correct application"
([CryptPad threat model](https://blueprints.cryptpad.org/document/threatmodel/)).
For Kaleta, a NiceGUI page pushes HTML and JavaScript over a websocket, so any
browser-side crypto would first have to move into a static, hashed bundle.

**Verdict:** do not build it. Against an active operator it protects no more
than today's design; self-hosting is Kaleta's answer to a distrusted operator.
Any future browser-side crypto module ships as a static bundle with listed
hashes and no `eval`, so it can enrol in WAICT later.

**Reopen when:** WAICT or WEBCAT ships enforced in at least two major browsers'
stable releases, or Kaleta ships a native client.

### Confidential computing

Running pods in AMD SEV-SNP or Intel TDX confidential VMs hides memory from
the hypervisor. Node-level offerings (Confidential GKE Nodes, confidential-VM
node pools on AKS, EKS on SEV-SNP) exclude the cloud provider, not
cluster-admin, who keeps `kubectl exec`, logs and rollouts. Pod-level designs
aim to exclude the cluster administrator
([Edgeless Contrast](https://github.com/edgelesssys/contrast)); the only
managed one, AKS Confidential Containers, was announced for retirement
([AZ502044](https://mc.merill.net/message/AZ502044), *(secondary)*) while its
documentation still lists it as a preview with no exec or logs by default and
2 GB per pod VM
([Microsoft Learn](https://learn.microsoft.com/en-us/azure/aks/confidential-containers-overview)).
Physical attacks are out of scope for both vendors, and they are cheap:
BadRAM for about USD 10
([SecurityWeek](https://www.securityweek.com/badram-attack-uses-10-equipment-to-break-amd-processor-protections/)),
Battering RAM and WireTap in 2025
([Kaspersky](https://www.kaspersky.com/blog/wiretap-battering-ram-tee-attacks/54598/)),
TEE.fail on DDR5
([The Hacker News](https://thehackernews.com/2025/10/new-teefail-side-channel-attack.html)),
and Heracles needs only the hypervisor ([Heracles](https://heracles-attack.github.io)).
On a self-owned k3s host the operator owns the memory modules. Attestation-bound
key release exists on every cloud
([AWS KMS for Nitro](https://docs.aws.amazon.com/kms/latest/developerguide/conditions-nitro-enclaves.html)),
but the operator writes the policy. What works elsewhere (Apple Private Cloud
Compute, [Apple Security](https://security.apple.com/blog/private-cloud-compute/);
Signal SVR3, [OSDI '24](https://usenix.org/system/files/osdi24-connell.pdf))
relies on a native client that checks attestation against a public log; a
browser on a NiceGUI page cannot. Network-heavy workloads lose 21-60% of TCP
throughput in confidential VMs
([TUM, SIGMETRICS 2025](https://dse.in.tum.de/wp-content/uploads/2024/11/sigmetrics25summer-CVM-Explained.pdf)).

**Verdict:** do not build it. It removes the cloud provider, not the Kaleta
team, and the version that might remove the team is a multi-quarter project
with no browser-side verification.

**Reopen when:** Kaleta ships a native client that can verify attestation, and
a managed pod-level offering is generally available in an EU region.

### Computing over ciphertext

Encrypting amounts while keeping SQL totals would need additively homomorphic
or property-preserving encryption. 2048-bit Paillier ciphertexts are about 512
bytes against 8 for a bigint, at 1-85 ms per encryption
([pypaillier](https://pypi.org/project/pypaillier/),
[LightPHE](https://arxiv.org/abs/2408.05219)), with no maintained PostgreSQL
extension found. No product checked sums encrypted values: CipherStash says
"SUM, AVG, multiplication … require decryption at the application boundary"
([CipherStash](https://cipherstash.com/docs/concepts/compare/fhe)); MongoDB
Queryable Encryption groups only "on unencrypted fields"
([MongoDB](https://www.mongodb.com/docs/manual/core/queryable-encryption/reference/supported-operations/));
SQL Server Always Encrypted with enclaves lists no SUM
([Microsoft Learn](https://learn.microsoft.com/en-us/sql/relational-databases/security/encryption/always-encrypted-enclaves)).
Order-preserving and deterministic schemes on amounts and dates are what
published attacks recover: over 80% of records in 95% of 200 hospitals
([Naveed, Kamara, Wright, CCS 2015](https://www.microsoft.com/en-us/research/publication/inference-attacks-property-preserving-encrypted-databases/)),
full reconstruction from range-query leakage
([Lacharité, Minaud, Paterson](https://eprint.iacr.org/2017/701)). A
household's salary, rent and subscriptions are exactly the skewed, recurring
values those attacks feed on.

**Verdict:** do not build it. If amounts are ever encrypted, use randomised
AES-GCM and compute totals in the application for one household at a time,
accepting the loss of SQL aggregation.

**Reopen when:** users ask for encrypted amounts and accept slower reports, or
a maintained PostgreSQL extension offers aggregation over ciphertext with
documented leakage.

### Browser-side labels and local-first

Two architectures change where decryption happens. In the first, the server
keeps aggregating plaintext amounts and the browser decrypts only labels.
Proton Mail splits this way: subjects stay outside end-to-end encryption
([Proton support](https://proton.me/support/does-protonmail-encrypt-email-subjects)),
while message search uses an index built and encrypted on the device
([Proton engineering](https://proton.me/blog/engineering-message-content-search)).
Mylar, the general framework for this idea, was broken by a malicious server
through metadata and access patterns
([Grubbs et al., ePrint 2016/920](https://eprint.iacr.org/2016/920)). NiceGUI
has the primitives (`ui.run_javascript`,
[NiceGUI docs](https://nicegui.io/documentation/section_action_events)), but
whether swapped labels survive Vue re-rendering is untested, and the operator
still serves the code (see Web end-to-end encryption). In the second,
local-first, the whole dataset lives on the client and syncs encrypted, as in
Actual Budget's opt-in end-to-end encryption
([Actual docs](https://actualbudget.org/docs/getting-started/sync/)); group
keys wrapped per member and rotated on removal, as in Jazz
([Jazz groups](https://jazz.tools/docs/react/groups/intro)), are the model for
households. Local-first means a TypeScript client and leaving server-rendered
NiceGUI. No survey was found of budgeting-app users choosing or paying for
end-to-end encryption.

**Verdict:** do not build either now. Label decryption adds little against the
operator; local-first is a different product. Jazz's group-key pattern is worth
keeping in mind for any future per-member key work.

**Reopen when:** there is documented demand from users for end-to-end
encryption with an unrecoverable passphrase, for example from a survey of
hosted and self-hosted users.

## Wording

What Kaleta may claim about the hosted tier:

- Encryption at rest under a key the operator does not hold.
- What stays readable: amounts, dates, currencies, counts, budget figures, the
  e-mail and user id, and which encrypted names are equal within a household.
- That the server holds the key while a member is signed in, to compute
  totals, forecasts and search, and that a compromised server could capture it
  in that window.
- That self-hosting is the answer for those who do not want to trust an
  operator at all.

What Kaleta must not claim: that it is zero-knowledge, that it is end-to-end
encrypted, or that the operator "cannot read" data without the qualifier "at
rest". ETH Zurich's analyses of cloud storage
([ePrint 2024/1616](https://eprint.iacr.org/2024/1616)) and of password
managers under a malicious server
([ePrint 2026/058](https://eprint.iacr.org/2026/058)) show that a
zero-knowledge label does not survive a server that misbehaves; 1Password's answer, admitting there is no "robust method for a user to
verify" public keys
([1Password](https://1password.com/blog/eth-zurich-zero-knowledge-malicious-server-review)),
is the tone to follow.

If Posture 2 is ever adopted, the disclosure must add five points: what the
operator always sees, what it can decrypt and when, what records every
decrypt, who holds the KMS key and changes its policy, and what happens on a
legal order.

## Sources

- https://github.com/ankane/blind_index
- https://ciphersweet.paragonie.com/security
- https://github.com/ProtonMail/WebClients/blob/main/packages/shared/lib/authentication/persistedSessionHelper.ts
- https://github.com/ProtonMail/WebClients/blob/main/packages/shared/lib/authentication/clientKey.ts
- https://portal.nextcloud.com/article/Security/How-does-the-server-side-encryption-mechanism-work
- https://docs.nextcloud.com/server/stable/admin_manual/configuration_files/encryption_configuration.html
- https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
- https://valkey.io/topics/security/
- https://contributing.bitwarden.com/architecture/deep-dives/passkeys/implementations/relying-party/prf
- https://www.corbado.com/blog/passkeys-prf-webauthn
- https://docs.aws.amazon.com/kms/latest/developerguide/encrypt_context.html
- https://docs.cloud.google.com/kms/docs/additional-authenticated-data
- https://developer.hashicorp.com/vault/api-docs/secret/transit
- https://aws.amazon.com/kms/pricing/
- https://docs.aws.amazon.com/encryption-sdk/latest/developer-guide/thresholds.html
- https://proton.me/legal/transparency
- https://gdpr-info.eu/art-34-gdpr/
- https://blog.cloudflare.com/improving-the-trustworthiness-of-javascript-on-the-web/
- https://hacks.mozilla.org/2026/05/trustworthy-javascript-for-the-open-web/
- https://securedrop.org/news/browser-based-cryptography/
- https://waict.dev/
- https://github.com/freedomofpress/webcat
- https://blog.cloudflare.com/cloudflare-verifies-code-whatsapp-web-serves-users/
- https://cispa.de/en/research/publications/213253-trust-on-reload-securing-browser-based-end-to-end-encryption
- https://blueprints.cryptpad.org/document/threatmodel/
- https://github.com/edgelesssys/contrast
- https://mc.merill.net/message/AZ502044
- https://learn.microsoft.com/en-us/azure/aks/confidential-containers-overview
- https://www.securityweek.com/badram-attack-uses-10-equipment-to-break-amd-processor-protections/
- https://www.kaspersky.com/blog/wiretap-battering-ram-tee-attacks/54598/
- https://thehackernews.com/2025/10/new-teefail-side-channel-attack.html
- https://heracles-attack.github.io
- https://docs.aws.amazon.com/kms/latest/developerguide/conditions-nitro-enclaves.html
- https://security.apple.com/blog/private-cloud-compute/
- https://usenix.org/system/files/osdi24-connell.pdf
- https://dse.in.tum.de/wp-content/uploads/2024/11/sigmetrics25summer-CVM-Explained.pdf
- https://pypi.org/project/pypaillier/
- https://arxiv.org/abs/2408.05219
- https://cipherstash.com/docs/concepts/compare/fhe
- https://www.mongodb.com/docs/manual/core/queryable-encryption/reference/supported-operations/
- https://learn.microsoft.com/en-us/sql/relational-databases/security/encryption/always-encrypted-enclaves
- https://www.microsoft.com/en-us/research/publication/inference-attacks-property-preserving-encrypted-databases/
- https://eprint.iacr.org/2017/701
- https://proton.me/support/does-protonmail-encrypt-email-subjects
- https://proton.me/blog/engineering-message-content-search
- https://eprint.iacr.org/2016/920
- https://nicegui.io/documentation/section_action_events
- https://actualbudget.org/docs/getting-started/sync/
- https://jazz.tools/docs/react/groups/intro
- https://eprint.iacr.org/2024/1616
- https://eprint.iacr.org/2026/058
- https://1password.com/blog/eth-zurich-zero-knowledge-malicious-server-review
