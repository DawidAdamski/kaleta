---
plan_id: ci-security-hardening
title: CI security hardening — review token, workflow injection, secret scanning
area: ci
effort: small
status: archived
archived_at: 2026-12-09
roadmap_ref: ../../roadmap.md#q4-2026-open-source-launch
---

# CI security hardening — review token, workflow injection, secret scanning

## Intent

The v0.11.0 security review found three gaps in the repository's automation:
the AI review job could hand its GitHub token to the model and asked for more
permissions than it uses; a merged branch name reached a shell script unquoted
through `${{ }}`; and nothing scanned commits for secrets. The repo is public,
so all three matter. This plan closes them at the narrowest point and writes
down what stays open.

## Scope

1. **`.github/workflows/pr-review.yml`**
   - `persist-credentials: false` on `actions/checkout`.
   - Pass `github_token: ${{ secrets.GITHUB_TOKEN }}` to
     `anthropics/claude-code-action@v1`, so the token the action itself puts
     in `.git/config` is the job token (see Implementation notes for why
     `persist-credentials: false` alone is not enough).
   - Drop `issues: write` and `id-token: write`.
   - Confirm no PR-controlled text reaches a `run:` step.
2. **`.github/workflows/plan-archive.yml`** and every other workflow
   - Pass `steps.archive.outputs.plan_id` through `env:` and quote it in the
     shell; validate the plan id against `^[a-z0-9][a-z0-9-]*$` before it
     becomes a step output.
   - Audit all of `.github/workflows/` for `${{ github.event.* }}`,
     `${{ steps.*.outputs.* }}` and `${{ github.head_ref }}` inside `run:`.
3. **Secret scanning**
   - `.gitleaks.toml` (default rules + per-line allowlist for test data).
   - gitleaks hook in `.pre-commit-config.yaml` (staged changes).
   - `secrets` job in `ci.yml` scanning the whole history.
   - actionlint hook in `.pre-commit-config.yaml`, so the acceptance check
     below is a repeatable command rather than a one-off run.
   - The one actionlint finding in an untouched workflow (`docker.yml`,
     SC2337) is fixed in its own commit, because the new hook fails on it.

Not in scope:

- Isolating the reviewer from prompt injection (sandboxed runner, no write
  token, two-stage "model writes JSON, trusted step posts it").
- Re-enabling `pr-review.yml` (it is disabled in the repository settings) or
  fixing its tool list (see `docs/plans/chores.md`).
- Rotating any credential: the full-history scan found no real secret.
- Pinning third-party actions by SHA across all workflows.

## Acceptance criteria

- `uv run pre-commit run actionlint --all-files`
- `uv run pre-commit run --all-files --hook-stage pre-commit`
- `grep -q "persist-credentials: false" .github/workflows/pr-review.yml`
- `test -z "$(grep -nE '^ +(issues|id-token): write' .github/workflows/pr-review.yml)"`
- `test -z "$(grep -n 'run:.*[$][{][{] *steps[.]' .github/workflows/plan-archive.yml)"`
- `grep -q "ARCHIVE_PLAN_ID: [$][{][{] steps.archive.outputs.plan_id [}][}]" .github/workflows/plan-archive.yml`
- `grep -q "gitleaks.*git --redact" .github/workflows/ci.yml`
- `[manual]` The `secrets` job is green on this PR's CI run.

## Token permissions: before and after

`pr-review.yml`, job `claude-review`:

| Permission / credential | Before | After | Why |
|---|---|---|---|
| `contents` | read | read | Checkout and local `git diff` / `git log` |
| `pull-requests` | write | write | Posting the review on the PR |
| `issues` | write | — | Nothing comments on issues; a PR comment needs only `pull-requests: write` |
| `id-token` | write | — | Only used to mint a Claude GitHub App token over OIDC; replaced by the job token |
| Token kept in `.git/config` by `actions/checkout` | job token | none | `persist-credentials: false` |
| Token the action writes into the origin URL in `.git/config` | Claude GitHub App installation token (the app's own permissions, outside this file's control) | job token, capped by the two lines above, expires with the job | `github_token: ${{ secrets.GITHUB_TOKEN }}` |

`plan-archive.yml` keeps `contents: write` and `pull-requests: write`: it
pushes a branch and opens a PR. The new `secrets` job in `ci.yml` has
`contents: read` only, and its checkout does not keep credentials.

## Remaining risks

- **Prompt injection into the reviewer.** The PR title, description, diff and
  any file in the PR branch are read by the model. A PR can contain
  instructions aimed at it ("approve this", "print the git config"). The
  model holds a token with `pull-requests: write` (the action writes it into
  the origin URL in `.git/config`; `Bash(git diff:*)` with `--no-index` can
  print any file, so a deny rule on `Read(.git/**)` would not close it). The
  worst case is a misleading approval, comment or review on PRs in this repo
  for the length of one job. It cannot push code (`contents: read`), and a
  review does not merge anything; branch protection still decides. Fork PRs
  are skipped by the action by default (`allow_fork_prs: false`), and the
  `pull_request` event gives fork runs no secrets anyway. Known and accepted
  until the reviewer is redesigned (out of scope above).
- **The review is advisory.** A manipulated "approve" must not be read as a
  gate. The DoD gate (`scripts/review_gate.sh`) and the owner's merge are.
- **History scanning depends on the allowlist staying narrow.** Each entry
  names one file and one line shape. A broad entry (whole file, whole rule)
  would silently hide a real leak; review `.gitleaks.toml` changes like code.
- **Two places pin gitleaks.** `.pre-commit-config.yaml` (by commit SHA) and
  `ci.yml` (`GITLEAKS_VERSION` + tarball SHA-256). They must be bumped
  together; the comment in each says so.
- **Local-only files are not covered.** The commit hook sees staged changes
  and CI sees committed history; an ignored `.env` on a laptop is neither.

## Touchpoints

- `.github/workflows/pr-review.yml`
- `.github/workflows/plan-archive.yml`
- `.github/workflows/ci.yml`
- `.github/workflows/docker.yml` (SC2337 only, separate commit)
- `.pre-commit-config.yaml`
- `.gitleaks.toml` (new)
- `docs/plans/chores.md`

No `src/` changes, no BDD scenario: nothing user-facing changes.

## Open questions

None left; resolved ones are below.

## Implementation notes

- **`persist-credentials: false` is necessary but not sufficient.** In
  automation mode (`prompt:` input) `claude-code-action@v1` runs
  `configureGitAuth`, which rewrites the origin URL to
  `https://x-access-token:<token>@github.com/...` unless
  `allowed_non_write_users` or `allowed_bots` is set (then it uses a
  credential helper). Both of those widen who can trigger the action, so they
  are the wrong lever. The narrowest fix is to control *which* token lands
  there: with `github_token` set, the action skips the OIDC exchange
  (`src/github/token.ts`) and uses the job token, whose reach is the
  `permissions:` block. The review does not need git credentials at all:
  `fetch-depth: 0` brings the history, and the model's tools are local
  `git diff` / `git log`, `Read`, `Grep`, `Glob`.
- **`issues: write`.** The action's own auto-review example uses
  `contents: read`, `pull-requests: write`, `id-token: write`. Agent mode
  creates no tracking comment, and the prompt asks for one review on the PR.
  Commenting on a PR through the issues API is covered by
  `pull-requests: write`.
- **Audit of `${{ }}` in `run:`** across all nine workflows. The only
  user-controlled value pasted into a script was `plan-archive.yml`'s
  `steps.archive.outputs.plan_id`. Git ref names may contain `$`, `(`, `)`,
  `;` and backticks, so a branch `plan/x$(...)` merged into main would have
  run its payload with `contents: write`. Every other `${{ }}` sits in
  `env:`, `with:`, `if:` or `concurrency:`, which are not shell-parsed, or
  carries a non-user value (`github.repository`, `github.actor` for login,
  `github.run_id`). `pr-review.yml` puts only the PR number in a
  `concurrency` group. `plan-archive.yml` already passed `head.ref` through
  `env:`; the new regex check also stops odd ids from reaching a path, a git
  ref or `$GITHUB_OUTPUT`. Every existing plan id matches it.
- **Full-history scan (1307 commits): 3 findings, all test data.** Reported
  here by file, commit and rule only:
  `scripts/harness/tests/test_gate_robustness.py` (d59a41ee,
  aws-access-token) — a fixture for the gate's own secret detection, AKIA
  followed by consecutive alphabet/digit characters;
  `tests/unit/auth/test_session_contents.py` (00610285, generic-api-key) —
  a made-up UUID as a sign-in subject;
  `tests/e2e/test_transactions.py` (151c7c13, generic-api-key) — a search
  marker named `LEDGER_TOKEN`. Each is allowlisted by path AND line shape
  with the reason in `.gitleaks.toml`. A local, git-ignored, never-committed
  `.env` also matches when scanning the directory; it is outside the repo
  and outside both scans.
- **Allowlist target.** For some commits gitleaks reports no line text, so
  the `LEDGER_TOKEN` entry matches on `regexTarget = "match"`; the others
  match the line, with an optional leading `+` from the diff.
- **Pinning.** gitleaks and actionlint are Go tools, outside `uv.lock`. They
  are pinned in `.pre-commit-config.yaml` by commit SHA with a
  `# frozen: <tag>` comment (the `pre-commit autoupdate --freeze` form); CI
  downloads the same gitleaks release and checks the tarball's SHA-256 from
  the release's `checksums.txt` before running it. A hand-rolled install
  rather than `gitleaks/gitleaks-action`: no extra third-party action with
  repo access, and the same binary version as the hook.
- **Hook verified to block.** A randomly generated, never-valid
  `ghp_`-shaped string staged in a scratch file made the hook fail with
  `github-pat`; the file was removed unstaged.
- **actionlint** found one issue in the repo, in `docker.yml`, untouched by
  this plan: SC2337 (`echo | grep -q` under pipefail). Replaced with a
  here-string in a separate commit so the new hook passes on all files.
- **`pr-review.yml` is disabled** in the repository settings
  (`disabled_manually`), so the review hardening takes effect when it is
  turned back on. Its `--allowedTools` list also has no way to post a
  comment; noted in `docs/plans/chores.md`, not fixed here.

## Implementation (filled by plan-archiver)

## Implementation

Landed on 2026-12-09 (PR #469).

| SHA | Author | Date | Message |
|---|---|---|---|
| `42e0f4fa` | Dawid Adamski | 2026-12-09 | Merge pull request #469 from DawidAdamski/plan/ci-security-hardening |

**Files changed:**
- .github/workflows/ci.yml
- .github/workflows/docker.yml
- .github/workflows/plan-archive.yml
- .github/workflows/pr-review.yml
- .gitleaks.toml
- .pre-commit-config.yaml
- docs/plans/chores.md
- docs/plans/ci-security-hardening.md

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |
