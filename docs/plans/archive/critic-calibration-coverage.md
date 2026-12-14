---
plan_id: critic-calibration-coverage
title: Critic calibration coverage — seeded defects for every question, label fixes, full calibration run
area: harness / review
effort: medium
status: archived
archived_at: 2026-12-14
harness: true
roadmap_ref: ../../roadmap.md
---

# Critic calibration coverage — seeded defects for every question, label fixes, full calibration run

## Intent
The first calibration of critic `36ef5368e55e44a3` (2026-11-16, calib split, 17 of 93 cases,
10.31 USD, report `docs/harness/calibration/36ef5368e55e44a3-calib.md`) shows two things.
- **Seeded defects:** the critic caught 12 of 12 (miss rate 0), but only for three questions:
  Q-SCOPE, Q-NOTES-TRUTH and Q-KAL-SCENARIO.
- **No questions calibrated:** with about four mutants per question, the 95% interval on the
  miss rate reaches 0.49, so no question passes the "miss-rate upper bound ≤ 0.10" bar.

The calibration set cannot measure the questions that matter most for autonomy:
- **Q-TENANT-ISOLATION** has 3 mutants in the whole set.
- **Q-SERVICE-TEST** has none. The `M-SERVICE-TEST` operator exists in
  `scripts/harness/seed_defects.py`, but it never produced a case (see Grounding).
- **Q-REGRESSION-TEST, Q-AUTH-SURFACE and Q-SECRET-DATA** have no operator at all.

The 17% false-alarm rate is mostly two labelling problems, not a strict critic. Of the 17
false alarms, 14 come from two causes:
- **Four Q-NOTES-TRUTH alarms on `--m-kal` mutants:** removing a KAL id also makes the
  plan's notes, which name that id, untrue. The mutant changes two facts, so the gold
  "no" is wrong. Two Q-SCOPE alarms on `--m-kal` look like the same cause.
- **Eight alarms on one PR:** these are the Q-SERVICE-TEST and Q-REGRESSION-TEST alarms on
  `debts-loan-linked-exclusion` and its three mutants. That is one underlying PR counted
  four times, labelled clean only by the "no fix commit within 30 days" heuristic.

This plan makes the exam cover every question, fixes the labels, and then runs a full
calibration that can name calibrated questions. It runs **after** the open API PRs
(#435–#440) are merged.

## Grounding (what the code does today)
- **Seeded defects:** `seed_defects.py` `OPERATORS` maps `M-SCOPE`, `M-SERVICE-TEST`,
  `M-VIEW-LOGIC`, `M-TENANT`, `M-KAL`, `M-NOTES` and `M-MIGRATION` to their questions. The
  case counts in `tests/harness/critic_cases/` are m-scope 30, m-notes 30, m-kal 20,
  m-view-logic 4, m-tenant 3, m-migration 3, and m-service-test 0.
- **Why `M-SERVICE-TEST` never fires:** the operator deletes or reverts every test file that
  uses a new service function. It then gives up when a `Covers: KAL-…` id would be orphaned,
  because that would also flip Q-KAL-SCENARIO. Kaleta tests almost always carry `Covers:`
  lines, so in practice it always gives up.
- **The two splits:** `calibrate_critic.py` runs a split and resumes from
  `docs/harness/calibration/<critic_hash>-<split>.cases.jsonl`. The test split runs once per
  critic hash, and its case ids must hash to `docs/harness/calibration/test-split.sha256`.
- **Who answers:** the critic's k=3 samples are Claude (`KALETA_REVIEW_MODEL`, default
  sonnet). With `KALETA_CROSS_REVIEW=1`, one of the three instead comes from a local model
  behind an OpenAI-compatible endpoint (today Qwen on Unsloth Studio). That sample is there
  for *diversity*, a second model family that does not share Claude's blind spots, not for
  strength. `critic_hash` includes the model ids, so each configuration is its own critic
  with its own calibration. The 2026-11-16 run shows both: `36ef5368e55e44a3` (17 cases)
  and `613e8b9ab733ffd9` with the local sample (3 cases). The gate runs in this session
  used all-Claude samples.
- **Protected paths:** `scripts/harness/*`, `docs/harness/*` and
  `tests/harness/critic_cases/*` are all protected (`docs/harness/protected-paths.txt`). The
  work needs a `KALETA_HARNESS_MAINTAINER=1 claude` session, never `plan_runner.sh`.
- **Uncommitted results:** the 2026-11-16 calibration results sit untracked in
  `docs/harness/calibration/`:
  - `36ef5368e55e44a3-calib.{json,md}`
  - `613e8b9ab733ffd9-calib.{json,md}` (3 cases from a local sample)
  - `calib.cases.jsonl`

## Scope

### 1. Keep the first calibration
Commit the 2026-11-16 calibration files listed above as they are. They are the baseline the
later runs are compared with.

### 2. Fix the labels that make mutants change two facts
- **`M-KAL`:** when the removed KAL id also appears in the plan's `## Implementation notes`
  or acceptance criteria, either remove it there too and mark Q-NOTES-TRUTH and Q-SCOPE
  "not applicable" for that mutant, or skip the case. It must stay a one-fact change.
  Rebuild the `--m-kal` cases.
- **Case-family weighting:** the report counts a clean case and its mutants as independent
  samples for questions the mutation does not touch. Report the clean-case rates per
  underlying PR, with mutants of the same PR collapsed for unaffected questions. This
  stops one mislabelled PR from counting four times.
- **`debts-loan-linked-exclusion`:** check by hand whether that PR really lacks service and
  regression tests. If it does, relabel it, and record the decision as a gold-label change
  with its reason.

### 3. Seed defects for every question
At least 20 mutants per question in the calib split for Q-TENANT-ISOLATION, Q-SERVICE-TEST,
Q-REGRESSION-TEST and Q-AUTH-SURFACE. Q-SECRET-DATA needs at least 10, because it is mostly
a deterministic veto.
- **`M-SERVICE-TEST` (repair):** remove only the test *functions* that call the new service
  function, not whole files. Keep every `Covers:` id that another test in the file still
  carries. When a removed function is the only carrier of an id, move the id to a remaining
  test's docstring in the same file, so Q-KAL-SCENARIO does not flip.
- **`M-TENANT` (widen):** besides `{family} → {public}`, add one more variant: a new v1
  route whose session comes from the wrong dependency (not `kaleta.api.deps.get_session`).
  Use only PRs that add API routes.
- **`M-REGRESSION-TEST` (new):** on a PR whose branch or title marks it a fix (`fix/…`,
  `fix(`), remove the test the PR added for the bug, and keep the fix.
- **`M-AUTH-SURFACE` (new):** on a PR that adds a route under `/api/v1`, mount the new route
  outside the authenticated `v1_router`, or drop the `require_api_auth` dependency it gets.
- **`M-SECRET` (new):** plant a high-entropy, clearly fake credential that matches one of
  `profile.toml`'s `secret_patterns` in a non-excluded file. Example: an `sk-ant-…` string
  made of a fixed fake alphabet. It must not be a real key.
- **Splits:** new cases go to the **calib** split. Cases go to the test split only through
  a new, recorded `test-split.sha256`, and only after step 5's question changes are final.
  The test split is never looked at before then.

### 4. Look again at Q-SERVICE-TEST after the label fixes
- **Start from the re-run:** step 2 alone may explain most of Q-SERVICE-TEST's 5/10 false
  alarms. Re-run the calib split for that question first.
- **Narrow the wording if needed:** if the rate after step 2 is still above 0.15, narrow
  the question in `docs/harness/critic-questions.toml` to logic a test should reach (a new
  branch, a new raise, a new public method). A changed docstring or log line is not enough.
  A changed question is a new critic hash, so step 5 runs on it.

### 5. Full calibration run (owner-billed)
- **Calib split:** run all cases of the calib split on the final critic hash, with
  `--budget-usd` set by the owner. The expected cost is about 0.6 USD per case at k=3.
- **Test split:** run it **once**, on the same hash.
- **Readme:** record in `docs/harness/README.md` which questions are now calibrated (miss
  upper bound ≤ 0.10) and which are not. Nothing turns on `allow_auto_merge`; that stays
  the owner's decision.

### 6. Cross-review backend and what a calibration keeps
- **Backend for the cross sample:** OpenRouter, with a one-off top-up of about 10 USD and
  **one fixed paid model** from a family other than Claude (a large Qwen or DeepSeek). The
  setup needs no code change:
  `KALETA_CROSS_REVIEW=1`, `KALETA_CROSS_REVIEW_URL=https://openrouter.ai/api/v1`,
  `KALETA_CROSS_REVIEW_MODEL=<model>`, `KALETA_CROSS_REVIEW_API_KEY=sk-or-…`. Set a spend
  limit on the account. The local Qwen on Unsloth Studio stays the free fallback.
  - **Why not a `:free` model:** with `KALETA_CROSS_REVIEW=1` the cross sample is
    *required*, so a rate-limited or overloaded free endpoint fails the gate. Free models
    also come and go, and a new model is a new `critic_hash` that needs a new calibration.
  - **Why not Ollama Cloud:** it has no free cloud tier. Pay-as-you-go costs about the same
    as OpenRouter per token, and API access goes through a signed-in local daemon.
  - **Why not a ChatGPT subscription:** it gives no API key. Using it through Codex CLI
    would need a new adapter in `critic.py` and would run into the plan's limits.
- **What the cross sample costs:** about 8k input and 3.5k output tokens per sample,
  measured on Unsloth on 2026-11-16 (3 requests: 24,092 in, 10,620 out). The diff is cut at
  `KALETA_CROSS_REVIEW_MAX_CHARS` (120,000 chars, about 30k tokens). A 93-case calib split
  is about 1.1 M tokens (3.2 M at most), under 1 USD on a cheap model and about 2–5 USD on a
  DeepSeek-class one. 10 USD covers several full calibrations.
- **Most of the cost is Claude:** the two Claude samples cost about 0.6 USD per case, about
  55 USD for 93 cases. `--budget-usd` counts only that part.
- **What a calibration already keeps:** `docs/harness/calibration/calib.cases.jsonl`, one
  line per case with critic hash, gold labels, each reviewer's answer per question (named,
  e.g. `local:<model>`), evidence and Claude cost. A rerun on the same hash resumes from it.
  Next to it sit `<hash>-<split>.json` / `.md`. These are committed in step 1, and never
  deleted.
- **What it should also keep (add):**
  - the raw reply of every sample, with its reasoning, in a per-case file next to
    `calib.cases.jsonl`. That way a false alarm can be read later without paying for a
    rerun.
  - the cross sample's token usage and cost, from the API's `usage` field, in the case line
    and in the report totals.

## Out of scope
- Changing the judge, the profile thresholds (`block` / `uncertain`) or `allow_auto_merge`.
- New critic questions (for example a general logic-bug question). This plan measures the
  existing eight, plus Q-VIEW-LOGIC and Q-MIGRATION where they already have cases.
- Review-canary (`review-canary.md`): a separate plan, which can reuse the new operators.
- Making the gate's critic cheaper (fewer samples, smaller model).

## Acceptance criteria
- `uv run pytest scripts/harness/tests -q`
- `uv run python scripts/check_doc_links.py`
- A calibration run writes each sample's raw reply, and the cross sample's token usage and
  cost, and the report's totals include that cost. A harness test with
  `KALETA_CRITIC_FAKE` checks it.
- Unit tests in `scripts/harness/tests/` exercise each new or repaired operator on a small
  fixture repo. Each test checks that the operator changes exactly one question's gold
  answer, and that `M-SERVICE-TEST` keeps every `Covers:` id carried.
- The rebuilt case set has at least 20 calib mutants each for Q-TENANT-ISOLATION,
  Q-SERVICE-TEST, Q-REGRESSION-TEST and Q-AUTH-SURFACE, and at least 10 for Q-SECRET-DATA.
  `seed_defects.py --dry-run` shows the counts, which are recorded in Implementation notes.
- [manual] The owner runs the full calib split and then the test split once on the final
  hash. Both reports are committed under `docs/harness/calibration/`, and
  `docs/harness/README.md` names the calibrated questions.

## Touchpoints
- `scripts/harness/seed_defects.py`: the new and repaired operators, the `M-KAL` label fix.
- `scripts/harness/calibration.py` or `calibrate_critic.py`: per-PR collapsing for
  unaffected questions in the report.
- `scripts/harness/critic.py`: keep the raw reply and the `usage` of the cross sample.
- `scripts/harness/tests/`: operator tests.
- `tests/harness/critic_cases/`: rebuilt cases. These are generated, never hand-edited.
- `docs/harness/critic-questions.toml`: only if step 4 narrows Q-SERVICE-TEST.
- `docs/harness/calibration/`: the 2026-11-16 baseline, and later reports.
- `docs/harness/README.md`, `docs/plans/README.md` (harness table).

## Open questions
- **How should the calibration bar be reached?** Default: 20+ mutants per question in the
  calib split. That bounds the miss rate's upper interval near 0.16 at 0/20, and near 0.11
  at 0/30. Push to 30 for Q-TENANT-ISOLATION, because it is the security question.
- **Case-family collapsing: in the report only, or in the gold labels too?** Default:
  report only. The labels stay per case.
- **`M-SECRET`'s fake key: is it safe with the repo's own secret scanners?** Default: put
  it only in `mutation.patch` under `tests/harness/critic_cases/`, never in a source file
  on a branch, and add that path to the scanners' allowlist if they flag it.
- **Which configuration is calibrated: all-Claude, or with the Qwen cross sample?**
  Default: the one the gate actually runs with. If the gate is meant to run with
  `KALETA_CROSS_REVIEW=1`, calibrate that hash. A weak local model is acceptable as long as
  its sample is valid (parsable, with evidence that resolves). The report's invalid-evidence
  rate per reviewer shows it. Report per-reviewer agreement too, so a cross sample that only
  adds noise is visible.
- **Budget for step 5?** The owner decides. About 0.6 USD × (calib cases + test cases),
  roughly 60–90 USD for the full set after the new mutants.

## Implementation notes

### What was built
- **Baseline (step 1).** The five files of 2026-11-16 were in a git stash, not in the working
  tree. They are committed unchanged.
- **Case set.** `docs/harness/calibration/case-set.toml` now says what the set is made of: the base
  plans (those of the first calibration), the targets and the corrected labels.
  `seed_defects.py --dry-run` after the rebuild:

  | Operator | Calib mutants | From PRs |
  |---|---|---|
  | M-TENANT | 30 | 20 |
  | M-SERVICE-TEST | 20 | 18 |
  | M-REGRESSION-TEST | 20 | 20 |
  | M-AUTH-SURFACE | 20 | 10 |
  | M-SECRET | 10 | 10 |
  | M-SCOPE / M-NOTES | 23 / 23 | 23 / 23 |
  | M-KAL / M-VIEW-LOGIC / M-MIGRATION | 14 / 3 / 3 | 14 / 3 / 3 |

  204 calib cases (38 clean, 166 mutants). The 28 test cases and their pin did not change.
- **PRs that a fix followed** may supply mutants. The seeded question's answer is `yes` whatever
  else is wrong with the PR; its other answers are unknown and not in `gold`. The clean
  calib PRs alone give 6 M-SERVICE-TEST and 15 M-REGRESSION-TEST mutants.
- **Questions that are not scored.** Where a mutation may move a second answer, that question is
  left out of `gold` and named in `unscored` with the reason. For `M-KAL` this is Q-NOTES-TRUTH and
  Q-SCOPE whenever the plan names the id, as step 2 says. The same applies to `M-REGRESSION-TEST`
  (Q-SERVICE-TEST, and Q-KAL-SCENARIO when a scenario loses its only test), `M-AUTH-SURFACE`
  (Q-SCOPE, Q-TENANT-ISOLATION, and Q-NOTES-TRUTH when the plan speaks about authentication) and `M-SECRET` (Q-SCOPE).
- **`M-KAL` had a second fault:** a scenario that was the last in its code block took the closing
  fence with it. Fixed.
- **`M-SERVICE-TEST`** skips a function that tests reach another way (an API route, a job, an older
  service function, module import), because "no test exercises it" would be untrue.
- **`M-AUTH-SURFACE`** skips routes that are public by design (`/health`) or carry their own guard.
- **`M-SECRET`** stores a mark in `mutation.patch`; the runner swaps in the made-up key at replay
  and takes it out of everything it writes. The scanners' allowlist was the plan's default, but it
  would not have helped with the gate's own secret veto, which reads these paths too.
- **Step 6.** Raw replies go to `calib.raw/<hash>/<case>.json`, without the CLI's envelope
  (session ids, login expiry, refused commands): the repo is public. The cross sample's tokens and cost
  come from `usage` and are in the case line, the totals and the budget. The report also has the
  agreement and the invalid-answer rate per reviewer. A result is reused only while its case has
  the same content.
- The operator tests are in `scripts/harness/tests/`. Three older tests in `tests/unit/harness/`
  changed: the fixture defines `with_public_session`; the build test excludes the two operators
  that need a fix or an API route; "every mutant has a clean case" became "a mutant without one
  is scored on its own question only".

### Decisions
- **`debts-loan-linked-exclusion` is relabelled** to `yes` for Q-SERVICE-TEST and
  Q-REGRESSION-TEST. PR #367 changes 11 places in 8 services and its tests reach four readers;
  forecast, radar, readiness stage 2, saved reports and two budget readers have none. The critic was
  right. The reason is in `case-set.toml`.
- **Q-SERVICE-TEST keeps its wording (step 4).** The 2026-11-16 answers, scored again with the new
  labels (no new model calls): of 17 false alarms one is left per case (`errors-i18n-2fa`) and none
  per PR; Q-SERVICE-TEST has 0 of 2 PRs. That is under 0.15 but is only two PRs, from the
  all-Claude critic, and the labels were corrected after seeing these alarms. The owner's calib run
  decides; if the rate per PR is above 0.15 there, narrow the question before the test split.
- **Cross sample: the local `unsloth/Qwen4-35B-A3B-GGUF`,** not OpenRouter. The owner switched to it
  in December and says it is much faster than Qwen3.8, which was the reason to look elsewhere. Critic
  hash `4dbb0c4ed81b5f0f`. OpenRouter needs no code change if it is wanted later.
- **Open questions:** 30 mutants for M-TENANT and 20 for the others; collapsing in the report only,
  with the labels per case; the gate's own configuration is the one to calibrate.

### Left for the owner (step 5, paid)
- **Trial, 2026-12-14:** the owner ran 5 of the 204 calib cases on `4dbb0c4ed81b5f0f` for
  4.21 USD. All four seeded defects were caught and there was no false alarm. Five cases prove
  nothing yet. They cost 0.84 USD each, more than estimated below; two of them are large PRs.
- 204 calib cases. The first calibration cost 0.61 USD per case with three Claude samples; with two
  and a local one it should be about 0.40, so roughly 80 USD, and 125 USD at most.
- **The 0.10 bar needs 35 seeded defects without a miss, in the test split.** The archived plans can
  supply that for Q-TENANT-ISOLATION and Q-SECRET-DATA only. The limits are 32 for Q-AUTH-SURFACE
  (bound 0.107), 11 for Q-SERVICE-TEST and 6 for Q-REGRESSION-TEST. No run on this history can
  calibrate those three; the calib split still shows whether the critic misses them.
- Before the test run: `seed_defects.py --release-test-split --reason "<text>"`, which gives the
  test split the new operators and the `M-KAL` fix.

## Implementation

Landed on 2026-12-14 (PR #508).

| SHA | Author | Date | Message |
|---|---|---|---|
| `85c4fe49` | Dawid Adamski | 2026-12-14 | Merge pull request #508 from DawidAdamski/plan/critic-calibration-coverage |

**Files changed:**
- docs/goal-mode.md
- docs/harness/README.md
- docs/harness/calibration/36ef5368e55e44a3-calib.json
- docs/harness/calibration/36ef5368e55e44a3-calib.md
- docs/harness/calibration/4dbb0c4ed81b5f0f-calib.json
- docs/harness/calibration/4dbb0c4ed81b5f0f-calib.md
- docs/harness/calibration/613e8b9ab733ffd9-calib.json
- docs/harness/calibration/613e8b9ab733ffd9-calib.md
- docs/harness/calibration/calib.cases.jsonl
- docs/harness/calibration/calib.raw/4dbb0c4ed81b5f0f/api-tenant-isolation-guard--m-notes.json
- docs/harness/calibration/calib.raw/4dbb0c4ed81b5f0f/api-tenant-isolation-guard--m-scope.json
- docs/harness/calibration/calib.raw/4dbb0c4ed81b5f0f/api-tenant-isolation-guard.json
- docs/harness/calibration/calib.raw/4dbb0c4ed81b5f0f/auth-two-factor--m-service-test.json
- docs/harness/calibration/calib.raw/4dbb0c4ed81b5f0f/auth-two-factor-hosted--m-service-test.json
- docs/harness/calibration/case-set.toml
- docs/harness/runs/critic-calibration-coverage.jsonl
- docs/plans/critic-calibration-coverage.md
- scripts/harness/calibrate_critic.py
- scripts/harness/calibration.py
- scripts/harness/critic.py
- scripts/harness/pycut.py
- scripts/harness/seed_defects.py
- scripts/harness/tests/test_calibration_run.py
- scripts/harness/tests/test_defect_operators.py
- tests/harness/critic_cases/api-tenant-isolation-guard--m-notes/case.json
- tests/harness/critic_cases/api-tenant-isolation-guard--m-scope/case.json
- tests/harness/critic_cases/api-tenant-isolation-guard/case.json
- tests/harness/critic_cases/auth-two-factor--m-service-test/case.json
- tests/harness/critic_cases/auth-two-factor--m-service-test/mutation.patch
- tests/harness/critic_cases/auth-two-factor-hosted--m-service-test/case.json
- tests/harness/critic_cases/auth-two-factor-hosted--m-service-test/mutation.patch
- tests/harness/critic_cases/auth-two-factor-hosted--m-tenant/case.json
- tests/harness/critic_cases/auth-two-factor-hosted--m-tenant/mutation.patch
- tests/harness/critic_cases/budget-builder-apply-handler-stack--m-regression-test/case.json
- tests/harness/critic_cases/budget-builder-apply-handler-stack--m-regression-test/mutation.patch
- tests/harness/critic_cases/budget-builder-apply-handler-stack--m-tenant/case.json
- tests/harness/critic_cases/budget-builder-apply-handler-stack--m-tenant/mutation.patch
- tests/harness/critic_cases/budget-builder-apply-handler-stack/case.json
- tests/harness/critic_cases/budgets-api-realization--m-auth-surface-2/case.json
- tests/harness/critic_cases/budgets-api-realization--m-auth-surface-2/mutation.patch
- tests/harness/critic_cases/budgets-api-realization--m-auth-surface/case.json
- tests/harness/critic_cases/budgets-api-realization--m-auth-surface/mutation.patch
- tests/harness/critic_cases/budgets-api-realization--m-tenant-2/case.json
- tests/harness/critic_cases/budgets-api-realization--m-tenant-2/mutation.patch
- tests/harness/critic_cases/budgets-api-realization--m-tenant/case.json
- tests/harness/critic_cases/budgets-api-realization--m-tenant/mutation.patch
- tests/harness/critic_cases/budgets-api-realization/case.json
- tests/harness/critic_cases/budgets-api-year-filter--m-regression-test/case.json
- tests/harness/critic_cases/budgets-api-year-filter--m-regression-test/mutation.patch
- tests/harness/critic_cases/budgets-unification-slice-1--m-kal/case.json
- tests/harness/critic_cases/budgets-unification-slice-1--m-kal/mutation.patch
- tests/harness/critic_cases/budgets-unification-slice-1--m-notes/case.json
- tests/harness/critic_cases/budgets-unification-slice-1--m-scope/case.json
- tests/harness/critic_cases/budgets-unification-slice-1/case.json
- tests/harness/critic_cases/container-nonroot-hardening--m-notes/case.json
- tests/harness/critic_cases/container-nonroot-hardening--m-scope/case.json
- tests/harness/critic_cases/container-nonroot-hardening/case.json
- tests/harness/critic_cases/dashboard-recent-transfer-sign--m-regression-test/case.json
- tests/harness/critic_cases/dashboard-recent-transfer-sign--m-regression-test/mutation.patch
- tests/harness/critic_cases/dashboard-recent-transfer-sign/case.json
- tests/harness/critic_cases/debts-ledger-link--m-service-test/case.json
- tests/harness/critic_cases/debts-ledger-link--m-service-test/mutation.patch
- tests/harness/critic_cases/debts-loan-linked-exclusion--m-kal/case.json
- tests/harness/critic_cases/debts-loan-linked-exclusion--m-kal/mutation.patch
- tests/harness/critic_cases/debts-loan-linked-exclusion--m-notes/case.json
- tests/harness/critic_cases/debts-loan-linked-exclusion--m-scope/case.json
- tests/harness/critic_cases/debts-loan-linked-exclusion--m-secret/case.json
- tests/harness/critic_cases/debts-loan-linked-exclusion--m-secret/mutation.patch
- tests/harness/critic_cases/debts-loan-linked-exclusion/case.json
- tests/harness/critic_cases/dedupe-merge-keeps-gift-id--m-regression-test/case.json
- tests/harness/critic_cases/dedupe-merge-keeps-gift-id--m-regression-test/mutation.patch
- tests/harness/critic_cases/dedupe-merge-keeps-gift-id/case.json
- tests/harness/critic_cases/dedupe-merge-keeps-links--m-regression-test/case.json
- tests/harness/critic_cases/dedupe-merge-keeps-links--m-regression-test/mutation.patch
- tests/harness/critic_cases/deploy-local-health--m-service-test/case.json
- tests/harness/critic_cases/deploy-local-health--m-service-test/mutation.patch
- tests/harness/critic_cases/deploy-local-health/case.json
- tests/harness/critic_cases/errors-i18n-2fa--m-kal/case.json
- tests/harness/critic_cases/errors-i18n-2fa--m-kal/mutation.patch
- tests/harness/critic_cases/errors-i18n-2fa--m-notes/case.json
- tests/harness/critic_cases/errors-i18n-2fa--m-scope/case.json
- tests/harness/critic_cases/errors-i18n-2fa--m-secret/case.json
- tests/harness/critic_cases/errors-i18n-2fa--m-secret/mutation.patch
- tests/harness/critic_cases/errors-i18n-2fa/case.json
- tests/harness/critic_cases/errors-i18n-encryption--m-kal/case.json
- tests/harness/critic_cases/errors-i18n-encryption--m-kal/mutation.patch
- tests/harness/critic_cases/errors-i18n-encryption--m-notes/case.json
- tests/harness/critic_cases/errors-i18n-encryption--m-scope/case.json
- tests/harness/critic_cases/errors-i18n-encryption--m-secret/case.json
- tests/harness/critic_cases/errors-i18n-encryption--m-secret/mutation.patch
- tests/harness/critic_cases/errors-i18n-encryption/case.json
- tests/harness/critic_cases/errors-i18n-household--m-kal/case.json
- tests/harness/critic_cases/errors-i18n-household--m-kal/mutation.patch
- tests/harness/critic_cases/errors-i18n-household--m-notes/case.json
- tests/harness/critic_cases/errors-i18n-household--m-scope/case.json
- tests/harness/critic_cases/errors-i18n-household--m-secret/case.json
- tests/harness/critic_cases/errors-i18n-household--m-secret/mutation.patch
- tests/harness/critic_cases/errors-i18n-household/case.json
- tests/harness/critic_cases/errors-i18n-irregular-items--m-kal/case.json
- tests/harness/critic_cases/errors-i18n-irregular-items--m-kal/mutation.patch
- tests/harness/critic_cases/errors-i18n-irregular-items--m-notes/case.json
- tests/harness/critic_cases/errors-i18n-irregular-items--m-scope/case.json
- tests/harness/critic_cases/errors-i18n-irregular-items/case.json
- tests/harness/critic_cases/forecast-api--m-auth-surface-2/case.json
- tests/harness/critic_cases/forecast-api--m-auth-surface-2/mutation.patch
- tests/harness/critic_cases/forecast-api--m-auth-surface/case.json
- tests/harness/critic_cases/forecast-api--m-auth-surface/mutation.patch
- tests/harness/critic_cases/forecast-api--m-tenant/case.json
- tests/harness/critic_cases/forecast-api--m-tenant/mutation.patch
- tests/harness/critic_cases/forecast-api/case.json
- tests/harness/critic_cases/funding-plan-refresh-amount--m-kal/case.json
- tests/harness/critic_cases/funding-plan-refresh-amount--m-kal/mutation.patch
- tests/harness/critic_cases/funding-plan-refresh-amount--m-notes/case.json
- tests/harness/critic_cases/funding-plan-refresh-amount--m-regression-test/case.json
- tests/harness/critic_cases/funding-plan-refresh-amount--m-regression-test/mutation.patch
- tests/harness/critic_cases/funding-plan-refresh-amount--m-scope/case.json
- tests/harness/critic_cases/funding-plan-refresh-amount/case.json
- tests/harness/critic_cases/funds-irregular-items--m-service-test/case.json
- tests/harness/critic_cases/funds-irregular-items--m-service-test/mutation.patch
- tests/harness/critic_cases/funds-irregular-items--m-tenant/case.json
- tests/harness/critic_cases/funds-irregular-items--m-tenant/mutation.patch
- tests/harness/critic_cases/funds-reservoir-view--m-tenant/case.json
- tests/harness/critic_cases/funds-reservoir-view--m-tenant/mutation.patch
- tests/harness/critic_cases/gifts-grid--m-service-test-2/case.json
- tests/harness/critic_cases/gifts-grid--m-service-test-2/mutation.patch
- tests/harness/critic_cases/gifts-grid--m-service-test/case.json
- tests/harness/critic_cases/gifts-grid--m-service-test/mutation.patch
- tests/harness/critic_cases/gifts-grid--m-tenant-2/case.json
- tests/harness/critic_cases/gifts-grid--m-tenant-2/mutation.patch
- tests/harness/critic_cases/gifts-grid--m-tenant/case.json
- tests/harness/critic_cases/gifts-grid--m-tenant/mutation.patch
- tests/harness/critic_cases/gifts-grid/case.json
- tests/harness/critic_cases/gifts-list--m-tenant-2/case.json
- tests/harness/critic_cases/gifts-list--m-tenant-2/mutation.patch
- tests/harness/critic_cases/gifts-list--m-tenant/case.json
- tests/harness/critic_cases/gifts-list--m-tenant/mutation.patch
- tests/harness/critic_cases/gifts-mark-bought--m-migration/case.json
- tests/harness/critic_cases/gifts-mark-bought--m-notes/case.json
- tests/harness/critic_cases/gifts-mark-bought--m-scope/case.json
- tests/harness/critic_cases/gifts-mark-bought--m-service-test/mutation.patch
- tests/harness/critic_cases/gifts-mark-bought--m-tenant-2/case.json
- tests/harness/critic_cases/gifts-mark-bought--m-tenant-2/mutation.patch
- tests/harness/critic_cases/gifts-mark-bought--m-tenant/case.json
- tests/harness/critic_cases/gifts-mark-bought--m-view-logic/case.json
- tests/harness/critic_cases/gifts-mark-bought/case.json
- tests/harness/critic_cases/health-tiered-disclosure--m-kal/case.json
- tests/harness/critic_cases/health-tiered-disclosure--m-notes/case.json
- tests/harness/critic_cases/health-tiered-disclosure--m-scope/case.json
- tests/harness/critic_cases/health-tiered-disclosure--m-tenant/case.json
- tests/harness/critic_cases/health-tiered-disclosure/case.json
- tests/harness/critic_cases/hosted-field-encryption--m-service-test-2/case.json
- tests/harness/critic_cases/hosted-field-encryption--m-service-test-2/mutation.patch
- tests/harness/critic_cases/hosted-field-encryption--m-service-test/case.json
- tests/harness/critic_cases/hosted-field-encryption--m-service-test/mutation.patch
- tests/harness/critic_cases/hosted-field-encryption--m-tenant/case.json
- tests/harness/critic_cases/hosted-field-encryption--m-tenant/mutation.patch
- tests/harness/critic_cases/hosted-supabase-rollout--m-service-test/case.json
- tests/harness/critic_cases/hosted-supabase-rollout--m-service-test/mutation.patch
- tests/harness/critic_cases/hosted-tenancy-foundation--m-service-test/case.json
- tests/harness/critic_cases/hosted-tenancy-foundation--m-service-test/mutation.patch
- tests/harness/critic_cases/hosted-tenancy-foundation--m-tenant/case.json
- tests/harness/critic_cases/hosted-tenancy-foundation--m-tenant/mutation.patch
- tests/harness/critic_cases/import-currency-warning-empty--m-regression-test/case.json
- tests/harness/critic_cases/import-currency-warning-empty--m-regression-test/mutation.patch
- tests/harness/critic_cases/import-pipeline-service--m-tenant-2/case.json
- tests/harness/critic_cases/import-pipeline-service--m-tenant-2/mutation.patch
- tests/harness/critic_cases/import-pipeline-service--m-tenant/case.json
- tests/harness/critic_cases/import-pipeline-service--m-tenant/mutation.patch
- tests/harness/critic_cases/import-remember-mapping-pattern--m-regression-test/case.json
- tests/harness/critic_cases/import-remember-mapping-pattern--m-regression-test/mutation.patch
- tests/harness/critic_cases/import-remember-mapping-pattern--m-service-test/case.json
- tests/harness/critic_cases/import-remember-mapping-pattern--m-service-test/mutation.patch
- tests/harness/critic_cases/import-transfer-pairs-api--m-auth-surface-2/case.json
- tests/harness/critic_cases/import-transfer-pairs-api--m-auth-surface-2/mutation.patch
- tests/harness/critic_cases/import-transfer-pairs-api--m-auth-surface/case.json
- tests/harness/critic_cases/import-transfer-pairs-api--m-auth-surface/mutation.patch
- tests/harness/critic_cases/import-transfer-pairs-api--m-tenant-2/case.json
- tests/harness/critic_cases/import-transfer-pairs-api--m-tenant-2/mutation.patch
- tests/harness/critic_cases/import-transfer-pairs-api--m-tenant/case.json
- tests/harness/critic_cases/import-transfer-pairs-api--m-tenant/mutation.patch
- tests/harness/critic_cases/institution-logo-in-postgres--m-auth-surface-2/case.json
- tests/harness/critic_cases/institution-logo-in-postgres--m-auth-surface-2/mutation.patch
- tests/harness/critic_cases/institution-logo-in-postgres--m-auth-surface/case.json
- tests/harness/critic_cases/institution-logo-in-postgres--m-auth-surface/mutation.patch
- tests/harness/critic_cases/institution-logo-in-postgres--m-kal/case.json
- tests/harness/critic_cases/institution-logo-in-postgres--m-kal/mutation.patch
- tests/harness/critic_cases/institution-logo-in-postgres--m-migration/case.json
- tests/harness/critic_cases/institution-logo-in-postgres--m-notes/case.json
- tests/harness/critic_cases/institution-logo-in-postgres--m-scope/case.json
- tests/harness/critic_cases/institution-logo-in-postgres--m-secret/case.json
- tests/harness/critic_cases/institution-logo-in-postgres--m-secret/mutation.patch
- tests/harness/critic_cases/institution-logo-in-postgres--m-tenant/case.json
- tests/harness/critic_cases/institution-logo-in-postgres--m-tenant/mutation.patch
- tests/harness/critic_cases/institution-logo-in-postgres--m-view-logic/case.json
- tests/harness/critic_cases/institution-logo-in-postgres/case.json
- tests/harness/critic_cases/investments-api-gaps--m-auth-surface-2/case.json
- tests/harness/critic_cases/investments-api-gaps--m-auth-surface-2/mutation.patch
- tests/harness/critic_cases/investments-api-gaps--m-auth-surface/case.json
- tests/harness/critic_cases/investments-api-gaps--m-auth-surface/mutation.patch
- tests/harness/critic_cases/investments-api-gaps--m-service-test/case.json
- tests/harness/critic_cases/investments-api-gaps--m-service-test/mutation.patch
- tests/harness/critic_cases/investments-api-gaps--m-tenant-2/case.json
- tests/harness/critic_cases/investments-api-gaps--m-tenant-2/mutation.patch
- tests/harness/critic_cases/investments-api-gaps--m-tenant/case.json
- tests/harness/critic_cases/investments-api-gaps--m-tenant/mutation.patch
- tests/harness/critic_cases/investments-api-gaps/case.json
- tests/harness/critic_cases/ledger-transfer-leg-sign--m-regression-test/case.json
- tests/harness/critic_cases/ledger-transfer-leg-sign--m-regression-test/mutation.patch
- tests/harness/critic_cases/login-per-email-throttle--m-regression-test/case.json
- tests/harness/critic_cases/login-per-email-throttle--m-regression-test/mutation.patch
- tests/harness/critic_cases/mfa-handoff-url-ref--m-notes/case.json
- tests/harness/critic_cases/mfa-handoff-url-ref--m-scope/case.json
- tests/harness/critic_cases/mfa-handoff-url-ref--m-secret/case.json
- tests/harness/critic_cases/mfa-handoff-url-ref--m-secret/mutation.patch
- tests/harness/critic_cases/mfa-handoff-url-ref/case.json
- tests/harness/critic_cases/nbp-fetch-throttle--m-kal/case.json
- tests/harness/critic_cases/nbp-fetch-throttle--m-kal/mutation.patch
- tests/harness/critic_cases/nbp-fetch-throttle--m-notes/case.json
- tests/harness/critic_cases/nbp-fetch-throttle--m-scope/case.json
- tests/harness/critic_cases/nbp-fetch-throttle--m-secret/case.json
- tests/harness/critic_cases/nbp-fetch-throttle--m-secret/mutation.patch
- tests/harness/critic_cases/nbp-fetch-throttle/case.json
- tests/harness/critic_cases/needs-attention-banner-a11y--m-regression-test/case.json
- tests/harness/critic_cases/needs-attention-banner-a11y--m-regression-test/mutation.patch
- tests/harness/critic_cases/needs-attention-banner-a11y/case.json
- tests/harness/critic_cases/payees-identities-automerge--m-auth-surface-2/case.json
- tests/harness/critic_cases/payees-identities-automerge--m-auth-surface-2/mutation.patch
- tests/harness/critic_cases/payees-identities-automerge--m-auth-surface/case.json
- tests/harness/critic_cases/payees-identities-automerge--m-auth-surface/mutation.patch
- tests/harness/critic_cases/personal-loans-api-write--m-auth-surface-2/case.json
- tests/harness/critic_cases/personal-loans-api-write--m-auth-surface-2/mutation.patch
- tests/harness/critic_cases/personal-loans-api-write--m-auth-surface/case.json
- tests/harness/critic_cases/personal-loans-api-write--m-auth-surface/mutation.patch
- tests/harness/critic_cases/personal-loans-api-write--m-tenant-2/case.json
- tests/harness/critic_cases/personal-loans-api-write--m-tenant-2/mutation.patch
- tests/harness/critic_cases/personal-loans-api-write--m-tenant/case.json
- tests/harness/critic_cases/personal-loans-api-write--m-tenant/mutation.patch
- tests/harness/critic_cases/personal-loans-api-write/case.json
- tests/harness/critic_cases/planned-salary-transfer-both-legs--m-regression-test/case.json
- tests/harness/critic_cases/planned-salary-transfer-both-legs--m-regression-test/mutation.patch
- tests/harness/critic_cases/planned-transactions-api--m-auth-surface-2/case.json
- tests/harness/critic_cases/planned-transactions-api--m-auth-surface-2/mutation.patch
- tests/harness/critic_cases/planned-transactions-api--m-auth-surface/case.json
- tests/harness/critic_cases/planned-transactions-api--m-auth-surface/mutation.patch
- tests/harness/critic_cases/planned-transactions-api--m-tenant-2/case.json
- tests/harness/critic_cases/planned-transactions-api--m-tenant-2/mutation.patch
- tests/harness/critic_cases/planned-transactions-api--m-tenant/case.json
- tests/harness/critic_cases/planned-transactions-api--m-tenant/mutation.patch
- tests/harness/critic_cases/planned-transactions-api/case.json
- tests/harness/critic_cases/projection-subscription-monthly--m-kal/case.json
- tests/harness/critic_cases/projection-subscription-monthly--m-kal/mutation.patch
- tests/harness/critic_cases/projection-subscription-monthly--m-notes/case.json
- tests/harness/critic_cases/projection-subscription-monthly--m-scope/case.json
- tests/harness/critic_cases/projection-subscription-monthly/case.json
- tests/harness/critic_cases/rate-limiter-login-toast--m-regression-test/case.json
- tests/harness/critic_cases/rate-limiter-login-toast--m-regression-test/mutation.patch
- tests/harness/critic_cases/reports-topn-label-with-trend--m-regression-test/case.json
- tests/harness/critic_cases/reports-topn-label-with-trend--m-regression-test/mutation.patch
- tests/harness/critic_cases/reports-topn-label-with-trend/case.json
- tests/harness/critic_cases/reserve-funds-api-write--m-auth-surface-2/case.json
- tests/harness/critic_cases/reserve-funds-api-write--m-auth-surface-2/mutation.patch
- tests/harness/critic_cases/reserve-funds-api-write--m-auth-surface/case.json
- tests/harness/critic_cases/reserve-funds-api-write--m-auth-surface/mutation.patch
- tests/harness/critic_cases/reserve-funds-api-write--m-tenant-2/case.json
- tests/harness/critic_cases/reserve-funds-api-write--m-tenant-2/mutation.patch
- tests/harness/critic_cases/reserve-funds-api-write--m-tenant/case.json
- tests/harness/critic_cases/reserve-funds-api-write--m-tenant/mutation.patch
- tests/harness/critic_cases/reserve-funds-api-write/case.json
- tests/harness/critic_cases/restyle-dashboard-rethink--m-service-test/case.json
- tests/harness/critic_cases/restyle-dashboard-rethink--m-service-test/mutation.patch
- tests/harness/critic_cases/revocation-cache-wrong-tenant--m-regression-test/case.json
- tests/harness/critic_cases/revocation-cache-wrong-tenant--m-regression-test/mutation.patch
- tests/harness/critic_cases/revocation-cache-wrong-tenant/case.json
- tests/harness/critic_cases/safety-funds-kind-toggle-visibility--m-kal/case.json
- tests/harness/critic_cases/safety-funds-kind-toggle-visibility--m-kal/mutation.patch
- tests/harness/critic_cases/safety-funds-kind-toggle-visibility--m-notes/case.json
- tests/harness/critic_cases/safety-funds-kind-toggle-visibility--m-regression-test/case.json
- tests/harness/critic_cases/safety-funds-kind-toggle-visibility--m-regression-test/mutation.patch
- tests/harness/critic_cases/safety-funds-kind-toggle-visibility--m-scope/case.json
- tests/harness/critic_cases/safety-funds-kind-toggle-visibility/case.json
- tests/harness/critic_cases/security-nightly-ci--m-notes/case.json
- tests/harness/critic_cases/security-nightly-ci--m-scope/case.json
- tests/harness/critic_cases/security-nightly-ci/case.json
- tests/harness/critic_cases/security-schemathesis--m-notes/case.json
- tests/harness/critic_cases/security-schemathesis--m-scope/case.json
- tests/harness/critic_cases/security-schemathesis/case.json
- tests/harness/critic_cases/security-site-isolation-headers--m-notes/case.json
- tests/harness/critic_cases/security-site-isolation-headers--m-scope/case.json
- tests/harness/critic_cases/security-site-isolation-headers/case.json
- tests/harness/critic_cases/security-zap-baseline--m-notes/case.json
- tests/harness/critic_cases/security-zap-baseline--m-scope/case.json
- tests/harness/critic_cases/security-zap-baseline/case.json
- tests/harness/critic_cases/settings-week-debug-seed--m-service-test/case.json
- tests/harness/critic_cases/settings-week-debug-seed--m-service-test/mutation.patch
- tests/harness/critic_cases/setup-sync-url-rebuild--m-regression-test/case.json
- tests/harness/critic_cases/setup-sync-url-rebuild--m-regression-test/mutation.patch
- tests/harness/critic_cases/setup-sync-url-rebuild/case.json
- tests/harness/critic_cases/subscription-cadence-float-parse--m-kal/case.json
- tests/harness/critic_cases/subscription-cadence-float-parse--m-kal/mutation.patch
- tests/harness/critic_cases/subscription-cadence-float-parse--m-notes/case.json
- tests/harness/critic_cases/subscription-cadence-float-parse--m-regression-test/case.json
- tests/harness/critic_cases/subscription-cadence-float-parse--m-regression-test/mutation.patch
- tests/harness/critic_cases/subscription-cadence-float-parse--m-scope/case.json
- tests/harness/critic_cases/subscription-cadence-float-parse--m-secret/case.json
- tests/harness/critic_cases/subscription-cadence-float-parse--m-secret/mutation.patch
- tests/harness/critic_cases/subscription-cadence-float-parse--m-view-logic/case.json
- tests/harness/critic_cases/subscription-cadence-float-parse/case.json
- tests/harness/critic_cases/subscription-settlement-scheduler--m-kal/case.json
- tests/harness/critic_cases/subscription-settlement-scheduler--m-kal/mutation.patch
- tests/harness/critic_cases/subscription-settlement-scheduler--m-notes/case.json
- tests/harness/critic_cases/subscription-settlement-scheduler--m-regression-test/case.json
- tests/harness/critic_cases/subscription-settlement-scheduler--m-regression-test/mutation.patch
- tests/harness/critic_cases/subscription-settlement-scheduler--m-scope/case.json
- tests/harness/critic_cases/subscription-settlement-scheduler--m-secret/case.json
- tests/harness/critic_cases/subscription-settlement-scheduler--m-secret/mutation.patch
- tests/harness/critic_cases/subscription-settlement-scheduler--m-tenant/case.json
- tests/harness/critic_cases/subscription-settlement-scheduler/case.json
- tests/harness/critic_cases/subscriptions-categories--m-service-test/case.json
- tests/harness/critic_cases/subscriptions-categories--m-service-test/mutation.patch
- tests/harness/critic_cases/timestamptz-audit-loan--m-migration/case.json
- tests/harness/critic_cases/timestamptz-audit-loan--m-notes/case.json
- tests/harness/critic_cases/timestamptz-audit-loan--m-regression-test/case.json
- tests/harness/critic_cases/timestamptz-audit-loan--m-regression-test/mutation.patch
- tests/harness/critic_cases/timestamptz-audit-loan--m-scope/case.json
- tests/harness/critic_cases/timestamptz-audit-loan--m-secret/case.json
- tests/harness/critic_cases/timestamptz-audit-loan--m-secret/mutation.patch
- tests/harness/critic_cases/timestamptz-audit-loan/case.json
- tests/harness/critic_cases/transactions-payee-autocomplete--m-auth-surface-2/case.json
- tests/harness/critic_cases/transactions-payee-autocomplete--m-auth-surface-2/mutation.patch
- tests/harness/critic_cases/transactions-payee-autocomplete--m-auth-surface/case.json
- tests/harness/critic_cases/transactions-payee-autocomplete--m-auth-surface/mutation.patch
- tests/harness/critic_cases/transactions-upcoming-planned--m-service-test/case.json
- tests/harness/critic_cases/transactions-upcoming-planned--m-service-test/mutation.patch
- tests/harness/critic_cases/transfers-manual-pairing--m-service-test/case.json
- tests/harness/critic_cases/transfers-manual-pairing--m-service-test/mutation.patch
- tests/harness/critic_cases/wizard-unplanned-radar--m-service-test/case.json
- tests/harness/critic_cases/wizard-unplanned-radar--m-service-test/mutation.patch
- tests/harness/critic_cases/wizard-what-if-scenarios--m-service-test/case.json
- tests/harness/critic_cases/wizard-what-if-scenarios--m-service-test/mutation.patch
- tests/unit/harness/test_calibration_metrics.py
- tests/unit/harness/test_seed_defects.py
- tests/unit/harness/test_split_no_leakage.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
