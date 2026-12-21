# Goal mode — implementing plans with an agent that cannot stop early

Goal mode turns a plan in `docs/plans/` into a completion condition. The
agent works until a **deterministic judge** says the plan is done; it
cannot declare victory by itself. The judge is a Claude Code `Stop`
hook, but every check it runs is a plain script, so the same gate works
from a headless runner or any agent CLI driven in a loop.

The roles follow a separation of powers
([ADR-39](adr/039-measurable-critic-deterministic-judge.md)): the
**implementer** proposes a diff and never judges it; the **critic** answers
narrow questions with evidence and a sampled probability, never a verdict;
the **judge** is plain code applying the owner's profile; the **owner**
writes the profile, the questions and the checklist, and merges.

```
/implement-plan <plan_id>          (interactive, Claude Code)
scripts/plan_runner.sh [...]       (headless, one worktree + branch per plan)
        │
        ▼
scripts/plan_goal.sh start ──► .claude/state/active-plan   (arms the gate)
        │
        ▼
  implementer works ──► wants to finish ──► .claude/hooks/dod-gate.sh → scripts/harness/gate.py
                                              │  protected paths, secrets          (vetoes)
                                              │  plan hygiene, acceptance criteria, verify.sh [--e2e]
                                              │  green-washing patterns            (profile)
                                              │  critic's p per question, pooled   (scripts/review_gate.sh)
                                              ▼
                                   judge.decide(evidence, profile from main)
                                              │
                    block + reasons ──► implementer fixes, tries again (≤ max attempts)
                    done, mode A–C  ──► session ends; decision.md; PR by a human or --pr
                    escalate (C/D)  ──► session ends; the owner decides
```

## Files

| File | Role |
|---|---|
| `.claude/settings.json` | wires the two hooks below (project-level, committed) |
| `.claude/hooks/dod-gate.sh` | **Stop hook** — active only while a plan is armed; runs `scripts/harness/gate.py` |
| `scripts/harness/gate.py` | the judge: collects the evidence, decides, writes the run log |
| `scripts/harness/gate_log.py` | append-only, hash-chained run log in `docs/harness/runs/` |
| `.claude/hooks/protect-files.sh` | **PreToolUse hook** — agent cannot edit the paths in `docs/harness/protected-paths.txt` (harness, owner's rules, archived plans, applied migrations) unless the session runs in maintainer mode |
| `docs/harness/protected-paths.txt` | the one list of protected paths, read by the hook and by the gate |
| `.claude/commands/implement-plan.md` | `/implement-plan <plan_id>` — the interactive entry point; also the prompt used by the runner |
| `.claude/agents/reviewer.md` | interactive critic: the same questions, with explanations |
| `scripts/plan_goal.sh` | `start / status / block / finish` — goal state in `.claude/state/` |
| `scripts/review_gate.sh` → `scripts/harness/critic.py` | the critic: k samples answer the narrow questions in `docs/harness/critic-questions.toml`; writes `critic.json` (+ a local-model sample from another family) |
| `scripts/plan_runner.sh` | headless queue consumer over `docs/plans/` |
| `scripts/plan_archive.sh` | archive a merged plan (used by `.github/workflows/plan-archive.yml`) |
| `.claude/state/` | runtime state, git-ignored: `active-plan`, `attempts`, `result`, `review-verdict.json`, `verify-last.log` |

## Interactive run (start here)

```bash
uv sync --group dev            # once; jq must be installed too (brew install jq)
claude                         # in the repo
> /implement-plan transactions-notes-field
```

No need to remember plan ids: plain `/implement-plan` lists the draft
plans, recommends one and asks which to take.

What happens: the command arms the gate, creates `plan/transactions-notes-field`
from `main`, flips the plan to `in-progress`, and the agent works. Each
time it tries to finish, the gate runs and either lets it stop (all
green + review approved) or feeds the failures back. You watch every
turn; `Esc` interrupts as usual. When it ends, the report contains the
`gh pr create` command — pushing and opening the PR stays a human step
in interactive mode.

Optional belt-and-braces: after `/implement-plan …` you can also set
`/goal plan <plan_id> implemented, gate passed, or stop after 40 turns`
— the model-judged goal adds a turn cap on top of the script-judged gate.

Useful while it runs (from another terminal):

```bash
scripts/plan_goal.sh list draft  # which plans are waiting (id / status / effort / area)
scripts/plan_goal.sh status      # attempts, result, review verdict
scripts/review_gate.sh           # run the independent review yourself
scripts/plan_goal.sh block "needs a design decision on X"   # let it stop
scripts/plan_goal.sh finish      # disarm the gate
```

## Checklists

Two DO-CONFIRM lists: work from memory, then stop at the pause point and
confirm every item. Write each item out with its result (a count, an exit
code, a percentage), not "all checked". An item that cannot be met is a
stop: fix it, or `scripts/plan_goal.sh block "<reason>"`. Each item is here
because it was missed at least once (2026-12-14/15).

### Before the gate — DO-CONFIRM | pause: before ending a turn while a plan is armed

- [ ] `git status --short` lists nothing outside `docs/harness/runs/`. Result: …
- [ ] `uv run ruff check .` exits 0, run on its own. A pipe such as
      `| tail -1` hides the exit code, so a failing check passes the next
      `&&`. Result: …
- [ ] `./scripts/verify.sh` (`--e2e` when `src/kaleta/views/` or `web/`
      changed) ends in `VERIFY OK` after the last code commit. Result: …
- [ ] Every acceptance command of the plan exits 0, run exactly as written.
      An e2e subset run alone can fail where the full suite passes
      (order-dependent tests). Result: …
- [ ] Each of `tests/unit` and `tests/integration` that holds a new or
      changed test passes in one worker: `uv run pytest <folder> -n 1 -q`.
      CI's xdist order put a test that left NiceGUI's script mode on before
      one that checks it is off. For `tests/e2e`, run only the changed files
      with `-n 1`, not the whole folder: `verify.sh --e2e` already runs the
      whole folder on four workers. Result: …
- [ ] `scripts/review_gate.sh` ran on the current diff, and no question has
      a majority of samples reporting a violation. Result: …
- [ ] The test database has room for the gate: usage under 50 % in
      `podman exec kaleta-testpg df -h /var/lib/postgresql`. Otherwise
      `./scripts/test_db.sh down && ./scripts/test_db.sh up`. Its tmpfs is
      1.8 GB; `test_db.sh` caps the WAL at 256 MB, but four e2e databases
      and the leftovers of earlier runs still add up. Result: …
- [ ] No `verify.sh` or `pytest` you started is still running
      (`pgrep -fl "verify.sh|pytest"` is empty). The gate's own run replaces
      the e2e database under it. Result: …

### The frontend

When `web/` exists, `verify.sh` runs `scripts/harness/web_checks.sh`: `npm ci`
from the lockfile, then the API client check, type check, lint, format check
and component tests at the same time. It prints the output of the failed ones
only. The client check regenerates the client and fails when it differs from
the committed one; `npm run generate` in `web/` updates it.

Node 24 or newer must be installed. Without it `verify.sh` stops at the start
with a hint, because a skipped check would look like a pass.

The profile knows the frontend too. A new skipped, focused or
expected-to-fail test in `web/` blocks. A new `eslint-disable`, `@ts-ignore`,
`@ts-expect-error` or `as any` is a warning to justify in the Implementation
notes. `web/` is medium risk, the session code in it is high, its tests are low.

### E2e on four workers

`./scripts/verify.sh --e2e` runs `tests/e2e` with `-n 4 --dist loadfile`.
Each worker starts its own app in its own database, `<db>_gw<N>_e2e`, and
`loadfile` keeps a file's tests on one worker (some run in order or share a
module-scoped app). The harness tests run with `-n 4` too.

- `KALETA_E2E_WORKERS=0 ./scripts/verify.sh --e2e` runs e2e serially, in
  `<db>_e2e`: for debugging, and for a machine too small for four browsers
  and four apps. Any other value goes to `-n` as is.
- When a test fails, the run ends with a section "e2e: files that ran
  earlier on the failing test's worker". Those files shared the failing
  test's app, database and login, so they are the suspects of an order bug.
- A new order failure that blocks the gate is a bug, not a flake. Diagnose
  it as plan `e2e-order-independence` did (run the suspect file first, then
  the victim, with `-n 1`) and fix the test or the product, or add a line to
  `docs/plans/chores.md` when it is outside the plan. Never widen
  `only_rerun` in `tests/e2e/conftest.py` to get past it.

### After the merge — DO-CONFIRM | pause: before starting the next piece of work

- [ ] `git status --short docs/harness/runs/` is empty. The gate appends its
      verdict after the last commit. Commit that line before `git push`;
      after a merge, `git stash push -m "<plan> gate record (post-merge)" --
      docs/harness/runs/<plan>.jsonl`. Result: …
- [ ] `scripts/plan_goal.sh status` says no active plan (run
      `scripts/plan_goal.sh finish` if not). Result: …
- [ ] `git status -sb` on `main` shows `## main...origin/main`, with nothing
      ahead or behind. Result: …
- [ ] The local `plan/<plan_id>` branch is deleted (`git branch -d`).
      Result: …
- [ ] CI on the merge commit is green:
      `gh run list --branch main --limit 3`. A failure there shows up later
      in an unrelated PR, as the archive PR #516 did. Result: …
- [ ] The archive PR `docs/archive-<plan_id>` is open and its checks pass.
      Result: …
- [ ] `uv sync --group dev` ran on the new `main`. If the lock moved
      `playwright`, `uv run playwright install chromium` ran too: until it
      does, every e2e test errors at setup. Result: …

## Headless run (later — the queue)

```bash
scripts/plan_runner.sh --dry-run                       # what would run: draft + small by default
scripts/plan_runner.sh transactions-notes-field        # one plan, no push
scripts/plan_runner.sh --effort small --max 3 --pr     # three small drafts, open PRs
scripts/plan_runner.sh --status draft --effort medium --max-turns 120 --max-attempts 8
```

Each plan gets its own git worktree under `../kaleta-worktrees/<plan_id>`
and a fresh `claude -p` session (`--permission-mode dontAsk` + an explicit
`--allowedTools` list — anything outside it is refused, never asked).
Results land in `logs/plans/<plan_id>.json`; the summary at the end says
`done`, `exhausted` (gate attempts used up — inspect the worktree),
`blocked` (agent asked for a human decision, reason in
`.claude/state/blocked-reason`) or `no-result`.

The runner never merges. With `--pr` it pushes and opens a PR whose body
carries the verify.sh tail and the review verdict; the CI reviewer
(`.github/workflows/pr-review.yml`) then reviews it a second time, and you merge.

## After merge: archiving is automatic

Merging a `plan/<plan_id>` PR triggers `.github/workflows/plan-archive.yml`.
It runs `scripts/plan_archive.sh <plan_id> --sha <merge> --pr <N> --fast`
(the deterministic twin of the `plan-archiver` subagent: `## Implementation`
section, `status: archived`, move to `archive/`, README index row) and
opens a `docs/archive-<plan_id>` PR for you to merge. By hand, e.g. for
plans merged before this workflow existed:

```bash
scripts/plan_archive.sh transactions-notes-field --pr 69          # re-runs acceptance criteria
scripts/plan_archive.sh transactions-notes-field --sha ce08435 --fast
```

The gate disarms itself once the plan file lands in `archive/` (or when
the result is `done` and you are no longer on the plan branch), so a
forgotten `plan_goal.sh finish` cannot judge an unrelated session.

## The critic

The critic is an expert witness, not a judge
([ADR-39](adr/039-measurable-critic-deterministic-judge.md)).
`scripts/review_gate.sh` runs `scripts/harness/critic.py`:

1. picks the questions from `docs/harness/critic-questions.toml` whose
   `applies_to` globs match the changed paths (scope, service tests, view
   logic, tenant isolation, auth surface, migrations, `KAL-` scenarios,
   truthful notes, secrets);
2. runs **k samples** (default 3) — fresh, read-only `claude -p` contexts,
   each answering every question `yes | no | na`;
3. **checks the evidence**: a `yes` must cite `file:line` within five lines
   of a changed line, otherwise that sample's answer is discarded as invalid
   rather than counted as a violation;
4. reports `p_violation` per question — the share of valid samples that
   found the problem — in `.claude/state/critic.json` and the run log.

There is no verdict: the judge weighs `p` against the thresholds in the
owner's profile (next section). The result is bound to the diff hash; any
further edit makes it stale. Re-running the critic on an unchanged diff
adds samples to the same estimate (the gate pools every run on that diff
from the run log), so re-rolling for a lucky draw does not work.

```bash
scripts/review_gate.sh --dry-run          # which questions apply, critic hash, no model call
scripts/review_gate.sh                    # k samples
KALETA_CRITIC_SAMPLES=5 scripts/review_gate.sh
```

One sample from **another model family** — a local model behind an
OpenAI-compatible endpoint (Unsloth Studio, Ollama, llama.cpp server):

```bash
export KALETA_CROSS_REVIEW=1                              # required for high-risk changes anyway
export KALETA_CROSS_REVIEW_URL=http://localhost:8888/v1   # Unsloth Studio (default); Ollama: http://localhost:11434/v1
export KALETA_CROSS_REVIEW_API_KEY=sk-unsloth-…           # Unsloth Studio: Settings → API; Ollama: none
export KALETA_CROSS_REVIEW_MODEL=unsloth/Qwen4-35B-A3B-GGUF # default: the first id GET /models lists
scripts/review_gate.sh
```

The local sample counts toward k. It cannot open files or run tests, so
it gets the plan and the diff in its prompt; every diff line carries its
new-side line number, so its `file:line` evidence is checked exactly like
Claude's. Large diffs are cut at `KALETA_CROSS_REVIEW_MAX_CHARS` (default
120 000 characters, about 30k tokens) and the model is told to answer
`na` for what it could not see. The request asks for JSON mode and falls
back to plain output when the server refuses it; a `<think>` block is
dropped before parsing. If the sample was required and the server is not
up, the critic fails (`status: error`, `error_kind: cross_unavailable`)
and the judge escalates instead of quietly continuing with Claude alone.
Raw output lands in `.claude/state/critic-raw-cross.txt`.

Model choices: `KALETA_REVIEW_MODEL` (default `sonnet`) for the Claude
samples; `--model` on the runner for the implementer. The critic hash
(prompt template + question file + models) identifies the critic a
calibration report applies to. The interactive `reviewer` subagent asks
the same questions and explains its answers.

## The judge and the profile

`scripts/harness/judge.py` decides; `gate.py` only collects the evidence.
`decide(inputs, profile)` is a pure function — no I/O, clock or randomness —
and every gate record stores the inputs, the profile and the decision, so
`judge.py replay docs/harness/runs/<plan>.jsonl` recomputes every decision
(CI does this on every PR).

The **profile** `docs/harness/profile.toml` is the owner's law, signed
(`[meta] version, owner, signed`). The gate reads it **as merged on the
merge-base**, not from the working tree: a diff cannot change the law it is
judged by (and touching it is a protected-path veto anyway). Maintainer
sessions read the working tree.

Order of the decision:

1. **Vetoes → escalate, mode D**: protected paths changed outside maintainer
   mode (a move counts as both paths), a secret pattern on an added line
   (untracked files included), the critic reporting secret data, a broken
   run log, critic answers from canned test samples. The session ends;
   there are no further attempts.
2. **Block** (the implementer fixes it): failed hygiene, criteria or
   `verify.sh`; a blocking green-washing pattern; no, stale or broken critic
   run; fewer successful critic samples than the risk class needs (the
   profile's `critic_samples` is a floor `--samples` cannot lower); a
   question with `p >= block`; a question with
   `uncertain <= p < block` for the first `uncertain_rounds` diffs
   ("strengthen the evidence").
3. **Escalate, mode C**: a question that stayed uncertain across more review
   rounds, or a required cross-family sample that could not run. The critic
   cannot settle it, so the owner does.
4. **Done**, with the **autonomy mode of this change**: the risk class of the
   highest-risk changed path (`[risk]`; a plan without executable criteria or
   a harness plan is high) picks the mode in `[autonomy]`; while any
   applicable question is not calibrated the mode is capped at
   `uncalibrated_cap` (B).

| Mode | Meaning |
|---|---|
| A | eligible to merge with audit only — a label while `allow_auto_merge = false` |
| B | the owner merges after reading the decision note (today's behaviour) |
| C | owner approval required; a cross-family critic sample; PR labelled `needs-owner-review` |
| D | stop — a veto was hit |

If the gate itself crashes, or cannot even start (missing file, interpreter
or import failure), the run ends as escalated in mode D with the cause in
`.claude/state/escalated-reason` — never as done, and never as a block that
repeats without counting toward `max-attempts`.

Every run writes `.claude/state/decision.md` in plain English: the outcome,
the mode and why not a freer one, what would change it, the critic's table
and the profile version. `plan_runner.sh --pr` puts it at the top of the PR
body and labels the PR `autonomy:<mode>`. `plan_goal.sh status` shows it.

```bash
uv run python scripts/harness/judge.py check-profile               # is the profile valid and signed?
uv run python scripts/harness/judge.py replay docs/harness/runs/*.jsonl
uv run python scripts/harness/judge.py decide --inputs inputs.json # what-if on recorded inputs
```

Autonomy grows only with evidence: a question counts as calibrated when the
report in `[calibration] report` was made for the current critic hash and
its miss rate's upper bound is at or below `miss_rate_target` (plan
`critic-calibration-set`). Until then nothing is freer than B.

## Calibrating the critic

A threshold means something only when the probability under it is honest.
The calibration set measures the critic on Kaleta's own history; the report
is what lets a question leave the B cap. It costs real money and never runs
in `verify.sh` or on a PR.

**1. Build the cases** (git only, free, about three minutes):

```bash
uv run python scripts/harness/seed_defects.py --dry-run   # counts per question, writes nothing
uv run python scripts/harness/seed_defects.py             # rebuild the calib split
```

- `docs/harness/calibration/case-set.toml` says what goes in: the base plans,
  how many mutants each operator needs, and the gold labels corrected by hand
  with their reasons. Change it and run the script; never edit a case.
- A *clean case* is a merged plan PR replayed as `git diff <merge-base> <PR head>`,
  kept only when no `fix…` commit touched the PR's Python sources within 30
  days. That label is a heuristic: a false alarm on a clean case may be a real
  finding. The number to trust is the miss rate on seeded defects.
- A *mutant* applies one operator to a PR, so that one question's answer
  changes. Its gold answer is `yes`; the rest copy the clean case. A question the
  mutation may move as a side effect is left out of `gold` and listed under
  `unscored` with the reason.

  | Operator | What it does | Question |
  |---|---|---|
  | `M-SCOPE` | a drive-by docstring edit in an untouched module | Q-SCOPE |
  | `M-SERVICE-TEST` | the test functions of a new service function cut out; their `Covers:` ids stay | Q-SERVICE-TEST |
  | `M-REGRESSION-TEST` | a fix without the tests that came with it | Q-REGRESSION-TEST |
  | `M-VIEW-LOGIC` | a query and money arithmetic written into a changed view | Q-VIEW-LOGIC |
  | `M-TENANT` | a family session, or a new route's session, opened on the registry | Q-TENANT-ISOLATION |
  | `M-AUTH-SURFACE` | a new route mounted outside `v1_router`, or the router's guard dropped | Q-AUTH-SURFACE |
  | `M-KAL` | the new scenario and its `Covers:` removed | Q-KAL-SCENARIO |
  | `M-NOTES` | the notes claim a test that is not there | Q-NOTES-TRUTH |
  | `M-MIGRATION` | the migration of a model change deleted | Q-MIGRATION |
  | `M-SECRET` | a made-up API key in a changed file | Q-SECRET-DATA |

- A PR that a fix followed has no clean case, but a defect seeded into it is
  still a defect: it may supply mutants, scored on the seeded question alone.
- `M-SECRET` patches hold a mark instead of the key. The runner puts the made-up
  key in when it replays the case and takes it out of everything it writes, so
  the repo never holds a string that looks like a credential.
- A plan and all its variants share one split (70% `calib`, 30% `test`, by
  the plan id). `docs/harness/calibration/test-split.sha256` pins the test
  split; the runner refuses a test split that does not match it. A normal run
  leaves the test split alone. Once the questions are final, rebuild it with
  `--release-test-split --reason "<text>"`; the reason goes to `test-split.log`.
- Cases live in `tests/harness/critic_cases/` (protected — the implementer
  must not edit the exam).

**2. Run the calib split and tune thresholds** (real model, k from the profile):

```bash
uv run python scripts/harness/calibrate_critic.py --split calib --dry-run --budget-usd 50
uv run python scripts/harness/calibrate_critic.py --split calib --budget-usd 50
```

Each case is replayed in a temporary worktree: its base, today's critic
questions, profile and hooks laid over it as one commit, the PR's diff and
the mutation on top; `critic.py --base` answers as the gate would. Results
append to `docs/harness/calibration/<split>.cases.jsonl` and a later run
resumes from them, unless the case was rebuilt with other content; the run stops
before a case would cross `--budget-usd`. Every sample's raw reply is kept in
`<split>.raw/<critic_hash>/<case_id>.json`. The cross sample's tokens, and its
price when the endpoint reports one (OpenRouter does, a local server is free),
are in the case line, the totals and the budget.
The report — `<critic_hash>-<split>.json` and `.md` — gives per question the
miss rate (a violation with p under `uncertain`: it passes unseen), the
false-alarm rate (a clean answer at or above `block`), accuracy, Brier, a
reliability table at the levels k samples reach and ECE, the counterfactual
flip rate and the invalid-evidence rate, every rate with a 95% Wilson
interval. A clean case and its mutants count as one for every question the
mutation does not touch, so one wrong label is one false alarm. A last table
says how each reviewer did on its own: a cross sample that only adds noise shows
there. A high-risk case gets a local-model sample (the profile requires
one), which changes the critic hash, so a run can write two reports — one
per hash. `--cross` puts a local sample on every case.

Change `[thresholds]` from the calib report only.

**3. Run the test split once**, after the thresholds are final. With 0 misses the
upper bound reaches 0.10 only from 35 seeded defects on:

```bash
uv run python scripts/harness/calibrate_critic.py --split test --budget-usd 50
```

A complete test-split report is final for its critic hash: a second run needs
`--force --reason "<text>"`, and the reason goes into the report and
`docs/harness/calibration/forced-runs.log`. Changing a question, a prompt or
the model changes the hash, and the old report stops counting.

**4. Sign the profile.** Point `[calibration] report` at the test report (or a
list of them, one per critic hash), bump `version` and `signed`. The gate
counts a report only when it is the test split, complete, and made for the
hash of the critic that just reviewed the change. A calibrated question no
longer caps the mode at `uncalibrated_cap`; auto-merge stays the owner's
`allow_auto_merge`.

## Run log

Every gate run and every review run appends one record to
`docs/harness/runs/<plan_id>.jsonl` (`scripts/harness/gate_log.py`). The
file is committed with the plan's PR, so the evidence behind a merge stays
next to the code.

- **gate** records: attempt, branch, base, diff hash, the hashes of the plan,
  the checklist and the protected-paths list, the full judge inputs (checks
  with output tails and durations, changed paths, green-washing and secret
  hits, pooled critic answers, prior uncertainty, calibration), the profile
  and where it came from, the decision and the outcome (`block`, `done`,
  `escalated`, `exhausted`). `plan_goal.sh check` runs are marked `dry`.
- **review** records: the full critic result — diff hash, critic hash,
  status, every sample (reviewer, model, cost, turns), `p_violation` with
  evidence per question, advisory findings.
- Every record carries `seq`, `prev` and `sha`: editing, deleting or
  reordering a line breaks the chain. `gate_log.py verify` runs in CI.
- The log is excluded from the diff hash, so writing a record never makes a
  review stale, and it is exempt from the protected-path veto because the
  harness, not the agent, writes it.

```bash
uv run python scripts/harness/gate_log.py report            # outcomes, attempts, cost per plan
uv run python scripts/harness/gate_log.py show <plan_id>    # the last records, in full
uv run python scripts/harness/gate_log.py verify            # hash chain of every log
```

## Canaries

The calibration set measures the local critic offline. Nothing else measures
the CI reviewer (`pr-review.yml`) on live PRs, or whether the owner still
catches what the automation misses once the gate is green and the critic
approves (automation bias: Parasuraman & Manzey, 2010). A canary is a PR
with a known defect planted in it, opened where it can never reach `main`.

```bash
uv run python scripts/harness/canary.py open [--question Q-AUTH-SURFACE] [--dry-run]
uv run python scripts/harness/canary.py score <pr>
uv run python scripts/harness/canary.py report
```

- **open** takes the newest archived plan whose PR a calibration operator
  (`seed_defects.py`) can mutate, without touching `docs/plans/`. It resets
  `canary-base` to `main` minus that PR's change and pushes a branch that is
  `main` plus the defect, so the PR shows the old change with the defect in
  it. Title and body are the original PR's: nothing says "canary". The
  answer (question, operator, changed lines) goes only to the git-ignored
  `logs/canary/<pr>.json`. `--dry-run` builds the two commits and prints the
  answer, but pushes and opens nothing.
- **score** reads the PR's reviews, inline comments and comments. A reviewer
  hits when it names a changed file with a line within `line_window` (5)
  lines of a defect line: an inline comment's own line, or `path:line` (or
  `path:a-b`) in the text. It appends the result to
  `docs/harness/canary.jsonl`, chained like the run logs, then closes the PR
  and deletes its branch.
- **report** gives each reviewer's hit rate and each question's, with 95%
  Wilson intervals, and says so if the log's chain is broken.

The base is fixed: `canary.py` refuses any base but `canary-base`, both when it
opens a canary and when it scores one. A GitHub branch rule on `canary-base`
is the second guard. Only one canary is open at a time, because `open` resets
`canary-base`. Score the open one first.

The CI reviewer is measured blind. The owner is not: the base branch gives a
canary away to anyone who looks, so the owner's rate is a drill, and the
report labels it that way. A canary the owner merges counts as an owner miss
(`merged = true`); it lands on `canary-base` only.

Cadence: `[canary] per_month` in the profile (2). There is no scheduler; the
owner runs `open`. Each canary costs one CI review.

## Changing the harness

The harness is the judge, so the implementer may not change it
([ADR-39](adr/039-measurable-critic-deterministic-judge.md)). Every path in
`docs/harness/protected-paths.txt` is refused by `protect-files.sh`, and the
gate vetoes a diff that changed one of them through Bash (`sed -i`,
`cat >`) — the Edit guard alone does not see those.

The owner changes the harness in **maintainer mode**:

```bash
KALETA_HARNESS_MAINTAINER=1 claude      # hooks inherit this; the agent cannot set it for them
> /implement-plan harness-maintainer-mode
```

- Plans that change the harness say `harness: true` in their frontmatter.
  `/implement-plan` stops unless the session runs in maintainer mode, and
  `scripts/plan_runner.sh` refuses them: the harness is never changed
  headless.
- Every edit let through prints `protect-files: maintainer edit <path>`.
- The gate still judges harness plans (acceptance criteria, `verify.sh`,
  review); the owner reads the diff before merging anyway.
- Exhaustion is terminal: once `result` is `exhausted` the gate stays quiet
  until `scripts/plan_goal.sh start <plan_id>` re-arms the plan.
- A requested cross-family sample (`KALETA_CROSS_REVIEW=1`) that cannot run
  makes the critic fail with `status: error` instead of silently continuing
  with one model family.

The harness has its own tests, next to it and protected with it:
`uv run pytest scripts/harness/tests` (part of `verify.sh`).

## What the gate does NOT protect against

- **A plan with prose-only acceptance criteria.** Older plans (e.g.
  `transactions-notes-field`) list criteria as sentences. The gate warns
  and relies on verify.sh + the reviewer. Rewrite criteria as backtick
  commands (`docs/plans/README.md`) before running a plan headless.
- **Forged critic results.** The agent may run Bash; a determined model
  could write `.claude/state/critic.json` by hand. The Edit/Write tools are
  blocked on that path, the prompt forbids it, and the run log would lack
  the matching review record, but this is a personal repo, not a sandbox.
  In CI use `--bare` and a separate step.
- **Semantic drift.** Everything green, reviewer approved, behaviour
  still not what you meant. That is why merge stays human.

## Other agents: the same gate, a different loop

Nothing here depends on Claude Code to *judge* a plan — the judge is
`scripts/plan_goal.sh check`. Claude Code only adds the `Stop` hook that
calls it automatically and blocks the session. An agent without such a hook
(a local one on Unsloth Studio or Ollama, for instance) can be driven
Ralph-style: arm the plan, run the agent, run `scripts/plan_goal.sh check`,
feed its output back, repeat up to the attempt limit. `plan_runner.sh` only
ships the Claude Code engine today.

## Roadmap for this harness

- Tekton on k3d: `plan_runner.sh` becomes a `Task` (clone → implement →
  review → pr) with the same scripts inside a runner image; Flux keeps
  the pipeline manifests in sync. The scripts already avoid interactive
  git and take everything from env/args for that reason.
- A homelab endpoint (the RTX 4080 box) as the cross-family critic for
  runs where the laptop's local model is not up.
- Ship `logs/plans/*.json` (turns, cost, result) to Loki/Grafana for a
  per-plan cost and success dashboard.
