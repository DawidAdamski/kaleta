---
plan_id: review-canary
title: Canary PRs with a planted defect to measure the CI reviewer and owner attention
area: harness / review
effort: medium
status: archived
archived_at: 2026-12-16
harness: true
roadmap_ref: ../../roadmap.md#5-engineering-hygiene
---

# Canary PRs with a planted defect to measure the CI reviewer and owner attention

## Intent
With a green gate, an approving critic and a CI reviewer, it gets easy to
click merge without reading (Parasuraman & Manzey, 2010: automation bias).
The calibration set measures the local critic offline. Nothing measures the
CI reviewer (`pr-review.yml`) on live PRs, or whether the owner still
catches what the automation misses. This plan plants known defects in PRs
that can never reach `main` and scores who caught them.

## Scope
Covers:
- A long-lived branch `canary-base` that tracks `main` and is never merged
  back, guarded by a GitHub branch rule and by `canary.py`, which refuses
  any other base.
- `scripts/harness/canary.py`:
  - `open [--question Q-...]`: picks an archived plan, builds a mutant with
    `seed_defects.py` (`critic-calibration-set`), rebases it onto
    `canary-base`, and opens a PR with an ordinary title and body (no
    "canary" wording). The planted defect is recorded only in the
    git-ignored `logs/canary/<pr>.json`, so no reviewer sees the answer;
  - `score <pr>`: reads the CI review comment and the owner's review
    comments and records `ci_hit`, `owner_hit` (defect named at the right
    file within ±5 lines), time to the owner's review, and the outcome. It
    appends to `docs/harness/canary.jsonl` (hash-chained like the run log)
    and closes the PR;
  - `report`: hit rates per reviewer and per question, with Wilson
    intervals.
- Cadence lives in the profile (`[canary] per_month = 2`). There is no
  scheduler: the owner runs `canary.py open`, or a later scheduled task
  does.
- `docs/goal-mode.md` "Canaries": what they are, why they exist, how to
  score them.

Does **not** cover:
- Blinding the owner fully. The base branch gives a canary away to anyone
  who looks. The CI reviewer is measured blind; the owner measurement is a
  drill, and the report labels it that way.
- Changing the CI reviewer's prompt based on results (follow-up chore).

## Acceptance criteria

- `uv run pytest tests/unit/harness/test_canary_score.py -q`
- `uv run pytest tests/unit/harness/test_canary_refuses_main.py -q`
- `uv run python scripts/harness/canary.py report --help`
- `./scripts/verify.sh`
- `[manual]` Branch rule on `canary-base` set in GitHub; one canary opened,
  reviewed by CI, scored and closed.

## Touchpoints
- `scripts/harness/canary.py` (new), `docs/harness/canary.jsonl` (new)
- `docs/harness/profile.toml` (`[canary]`)
- `.gitignore` (`logs/canary/` is already covered by `logs/`; verify)
- `tests/unit/harness/test_canary_*.py`
- `docs/goal-mode.md`

## Open questions
- *Does a canary PR trigger CI costs?* Yes, one CI review per canary.
  Default cadence of two per month keeps that negligible.
- *What if the owner merges a canary?* It can only merge into
  `canary-base`, which is reset from `main` by `canary.py open`. The score
  records it as `owner_hit = false, merged = true`.

## Implementation notes
- **How a canary is built.** `open` takes archived plans newest first and asks
  `seed_defects.build_plan_cases` for mutants, with the operators in random
  order (one question with `--question`). A mutant whose patch touches
  `docs/plans/` is skipped: an archived plan's file now sits in
  `docs/plans/archive/`, so a defect in it cannot be replayed on today's tree
  (that rules out the M-NOTES mutants, and an M-KAL one whenever it strips the
  scenario from the plan too). Two commits are made in a scratch worktree from `origin/main`.
  The base is `main` with the PR's change reversed (`git apply -R --3way`,
  `docs/plans` excluded). The canary is `main` plus the mutation, committed
  on top of the base (`git commit-tree`). So the PR's diff is the old change
  with the defect in it, and the defect lines are the diff between `main`
  and the canary. A plan whose change no longer reverses or applies cleanly
  is skipped.
- **"Rebases onto canary-base"** is done that way rather than with
  `git rebase`: the old PR's commits are already in `main`, and a rebase would
  leave an empty diff.
- **One canary at a time.** `open` force-pushes `canary-base`, which would
  pull the base from under an earlier canary, so it refuses while a record in
  `logs/canary/` is not scored.
- **The PR looks ordinary.** Title and body are the original PR's (so the CI
  reviewer finds the plan it names, in `docs/plans/archive/`). The branch is
  the original head branch plus a short sha. The base commit's message is
  `chore: sync`.
- **Scoring.** The reviewer logins come from the profile: `owner_login`
  (`DawidAdamski`, the repository owner) and `ci_logins`
  (`github-actions[bot]`, which posts with the job token, and `claude[bot]`).
  Reviews with a body or a verdict, inline review comments and PR comments
  all count. A merged canary counts as an owner miss. The time to review is
  from the PR's creation to the owner's first comment. `score` also refuses
  a PR whose base is not `canary-base`, and refuses to score the same PR twice.
- **The log.** `gate_log.append_to(path, kind, payload)` is the existing chained
  append, now addressed by path (`append` calls it), so `canary.jsonl` uses the
  same chain and `gate_log.verify_file` checks it. The record kind `canary`
  was already reserved in `gate_log.KINDS`. `docs/harness/canary.jsonl` is
  committed empty.
- **Profile.** `[canary]` (`per_month = 2`, `line_window = 5`, `owner_login`,
  `ci_logins`), with `version` 3 and `signed` 2026-12-16. The owner should
  re-read and re-sign it, because this session wrote it in maintainer mode.
  `scripts/harness/tests/test_judge.py::test_note_for_the_owner` reads the
  real profile and pinned "Profile v2" in the owner's note; it now expects
  "Profile v3". The assertion is the same; only the version changed.
- **`.gitignore`.** `logs/` already covers `logs/canary/`
  (`git check-ignore` confirms it).
- **Tried for real, short of GitHub.** `canary.py open --dry-run` on today's
  repo built a canary from PR #534 with an M-AUTH-SURFACE defect (a route
  mounted outside the authenticated router), and left no worktree behind.
  Opening one for real, the branch rule and a scored canary are the owner's
  `[manual]` criterion.

## Implementation

Landed on 2026-12-16 (PR #536).

| SHA | Author | Date | Message |
|---|---|---|---|
| `7c41b76d` | Dawid Adamski | 2026-12-16 | Merge pull request #536 from DawidAdamski/plan/review-canary |

**Files changed:**
- docs/goal-mode.md
- docs/harness/canary.jsonl
- docs/harness/profile.toml
- docs/harness/runs/review-canary.jsonl
- docs/plans/review-canary.md
- scripts/harness/canary.py
- scripts/harness/gate_log.py
- scripts/harness/tests/test_judge.py
- tests/unit/harness/test_canary_refuses_main.py
- tests/unit/harness/test_canary_score.py

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
