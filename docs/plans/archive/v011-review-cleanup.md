---
plan_id: v011-review-cleanup
title: v0.11.0 review clean-up — agent contract, ADR status, product docs, image supply chain
area: docs
effort: small
status: archived
archived_at: 2026-12-09
roadmap_ref: ../../roadmap.md#q4-2026-open-source-launch
---

# v0.11.0 review clean-up — agent contract, ADR status, product docs, image supply chain

## Intent

The v0.11.0 review found the documents an agent reads first had drifted from
the code: a contract rule about an ignore list that no longer exists, a
subagent table two rows short, a second contract in the Cursor rules that
says something different, ADRs that still read `proposed` months after they
shipped, and product documents that describe the March 2026 MVP as if it
were today. Separately, the container image ships without an SBOM or build
provenance, and nothing scans the image before it is pushed. This plan brings
the documents back in line with the code and adds the two release-side
checks. One commit per part.

## Scope

1. **Agent contract** — `AGENTS.md`, `.cursor/rules/kaleta.mdc`,
   `.claude/agents/security-auditor.md` (one stale link); `CLAUDE.md` checked.
2. **ADR freshness** — statuses and cross-links only, no rewritten decisions;
   `docs/architecture.md` index; one new item in `docs/review-checklist.md`.
3. **Product layer** — `.ai/mvp.md` marked historical; `.ai/prd.md` gains a
   short "what the product has today" section.
4. **Release** — SBOM + `mode=max` provenance on pushed images, a
   non-blocking Trivy image scan on pull requests, Dependabot for the
   `Containerfile` base images.

Not in scope:

- **Signing images with cosign.** A deliberate decision for later: signing
  needs a key or keyless identity policy, a documented verify command for
  self-hosters and a decision on Docker Hub vs GHCR as the signed source.
  SBOM and provenance come first because they cost nothing to consumers who
  ignore them.
- Making the Trivy image scan blocking (it reports only until the current
  findings are triaged).
- Rewriting the content of any ADR, or the problem statement and audience
  of the PRD.
- Re-enabling or fixing `pr-review.yml` (see `docs/plans/chores.md`).

## Acceptance criteria

- `uv run pre-commit run --all-files --hook-stage pre-commit`
- `uv run python scripts/check_doc_links.py`
- `./scripts/verify.sh`
- `test -z "$(grep -n 'q3-views-refactor' AGENTS.md)"`
- `test "$(ls .claude/agents/*.md | wc -l | tr -d ' ')" = "$(grep -cE '^\| `[a-z0-9-]+` \|' AGENTS.md)"`
- `test -z "$(grep -n 'Bandit static analysis' AGENTS.md)"`
- `grep -q "AGENTS.md" .cursor/rules/kaleta.mdc`
- `test -z "$(grep -lE '^status: proposed' docs/adr/*.md)"`
- `grep -q "^status: superseded" docs/adr/003-mvc-service-layer-separation.md`
- `grep -q "Supersedes\*\* \[ADR-3\]" docs/adr/032-retire-the-controller-layer-views-call-services-directly.md`
- `grep -q "alter a decision recorded in an existing ADR" docs/review-checklist.md`
- `grep -q "historical" .ai/mvp.md`
- `grep -q "sbom:" .github/workflows/docker.yml`
- `grep -q 'package-ecosystem: "docker"' .github/dependabot.yml`
- `[manual]` CI on the PR is green, and the Trivy image job reports without failing the build.

There is no markdown linter in the repo (no markdownlint / mdformat in
pre-commit, CI or `pyproject.toml`); the doc link checker is the markdown
gate that exists.

## AGENTS.md: before and after

| Area | Before | After |
|---|---|---|
| Working Agreement §6 | "The `TODO(q3-views-refactor)` ignore list may only shrink" — that list is gone from `pyproject.toml` | `ignore_imports` holds one documented entry (`kaleta.db.audit -> kaleta.models.audit_log`); a new entry needs a comment with the reason, and the list may not grow to make a check pass |
| Subagent table | 10 of 12 agents (no `reviewer`, no `plan-archiver`) | All 12 in `.claude/agents/` |
| `security-auditor` row | "runs Bandit static analysis" | Ruff's bandit-derived `S` rules (Bandit itself is not installed) |
| Project layout | No `tests/e2e/`, no `tests/harness/`, no `scripts/`, no Alembic trees, a subset of `src/kaleta/` | Those added; `src/kaleta/` lists the packages that exist |
| Business & non-functional docs | Not linked | New section: `.ai/prd.md`, `docs/product/`, `docs/privacy.md`, `docs/security/`, `SECURITY.md`, each with when to read it |
| Language, migrations | Only in `.cursor/rules/kaleta.mdc` | In AGENTS.md (code/commits/docs in English, conversation in the user's language; never edit an applied migration) |
| `.cursor/rules/kaleta.mdc` | A second, different rule set (incl. "never commit or push without being asked", which contradicts goal mode) | A pointer to AGENTS.md, nothing else |

`CLAUDE.md` already only imports `AGENTS.md`; unchanged.

## ADRs changed

| ADR | Before | After | Change |
|---|---|---|---|
| [ADR-1](../../adr/001-nicegui-as-ui-framework.md) | accepted | accepted | Note: the desktop (app) mode in its rationale was removed by ADR-38 §7 |
| [ADR-3](../../adr/003-mvc-service-layer-separation.md) | accepted | superseded | Superseded by ADR-32 (no controller layer) |
| [ADR-8](../../adr/008-prophet-for-financial-forecasting.md) | accepted | accepted | Current state: Prophet is the `forecast` extra with a naive fallback; the container image ships it |
| [ADR-32](../../adr/032-retire-the-controller-layer-views-call-services-directly.md) | accepted | accepted | "Supersedes ADR-3" |
| [ADR-35](../../adr/035-hosted-multi-tenancy-and-user-held-encryption.md) | proposed | accepted (2026-10-12) | Its four plans are archived; already amended by ADR-38 |
| [ADR-36](../../adr/036-local-column-encryption-and-totp-as-base-dependencies.md) | accepted | accepted | Note: ADR-38 §3 made field encryption always on |
| [ADR-39](../../adr/039-measurable-critic-deterministic-judge.md) | proposed | accepted (2026-11-10) | Plans 1–6 of the harness programme archived; 7–8 are follow-ups |

The other 32 ADRs were read for status only: ADR-2 was already `superseded`
by ADR-38 with links both ways; the rest stand. `docs/architecture.md`'s
index is updated to match, and ADR-39, missing from it, is added.

## Touchpoints

- Contract: `AGENTS.md`, `.cursor/rules/kaleta.mdc`, `.claude/agents/security-auditor.md`
- ADRs: `docs/adr/` 001, 003, 008, 032, 035, 036, 039, and `docs/architecture.md`
- Checklist: `docs/review-checklist.md` (harness-protected: maintainer change)
- Product: `.ai/mvp.md`, `.ai/prd.md`
- Release: `.github/workflows/docker.yml`, `.github/dependabot.yml`

No `src/`, no views, no BDD scenario: nothing user-facing changes.

## Open questions

None.

## Implementation notes

- **`docs/review-checklist.md` is harness-protected** (`docs/harness/protected-paths.txt`,
  "legislation"). The Edit guard refused the change, as it should; the new
  ADR item is left as a patch for the maintainer to apply in maintainer mode,
  in its own commit on this branch. The agent did not route around the guard.
- **Dropped from the Cursor rule:** "never commit or push without being
  asked". It contradicts goal mode and `plan_runner.sh`, which commit by
  design; when to commit is the user's call in each session, not a repo rule.
  "Reply in Polish" became "the user's language" in AGENTS.md.
- **`CLAUDE.md`** already imports `AGENTS.md` and holds nothing else; left as is.
- **ADR status format** follows ADR-2: frontmatter `status:` plus a quoted
  note at the end (`Superseded by`, `Supersedes`, `Amended by`, `Accepted`).
  ADR-1 and ADR-36 keep `accepted`: ADR-38 changed one consequence of each,
  not the decision.
- **Acceptance dates** are the archive dates of the last implementing plan:
  ADR-35 → `hosted-household-sharing` (2026-10-12); ADR-39 →
  `critic-calibration-set` (2026-11-10). `review-canary` and
  `critic-calibration-coverage` are follow-ups, not preconditions.
- **ADR-8**: the extra and fallback came from
  `q3-forecast-optional-prophet`; the container image installs
  `--extra forecast` (Containerfile). The draft plan `ship-prophet-in-image`
  may now be partly done; not touched here.
- **`.ai/` is in `.gitignore` but both files are tracked**; `git add` needs
  the file paths.
- **Attestations vs `load`.** The docker exporter (`load: true`) cannot
  carry attestations, so the PR build loads without them and the pushed
  build attests. The default provenance of `build-push-action` would already
  be `mode=max` on a public repo; it is set explicitly so a visibility change
  does not quietly downgrade it.
- **Trivy on PRs** reuses `scan_trivy.sh image` (pinned 0.76.0, saves the
  local image to a tarball for the containerised scanner) with
  `continue-on-error: true`: a finding shows as a failed step on a green job.
- **Dependabot `docker`** matches `Containerfile` and `Containerfile.full`
  (its file fetcher accepts any name containing `containerfile`).
- **Cosign signing: not now, on purpose.** It needs a choice between a key
  and keyless (OIDC) identity, a verify command documented for self-hosters,
  and a decision on which registry is the signed source. Revisit with the
  public-launch release work.
- **No markdown linter exists** in the repo; `check_doc_links.py` is the
  markdown gate and passes. `.ai/` is outside its scan, so its links were
  checked by hand.


## Implementation

Landed on 2026-12-09 (PR #471).

| SHA | Author | Date | Message |
|---|---|---|---|
| `b751632c` | Dawid Adamski | 2026-12-09 | Merge pull request #471 from DawidAdamski/plan/v011-review-cleanup |

**Files changed:**
- .ai/mvp.md
- .ai/prd.md
- .claude/agents/security-auditor.md
- .cursor/rules/kaleta.mdc
- .github/dependabot.yml
- .github/workflows/docker.yml
- AGENTS.md
- docs/adr/001-nicegui-as-ui-framework.md
- docs/adr/003-mvc-service-layer-separation.md
- docs/adr/008-prophet-for-financial-forecasting.md
- docs/adr/032-retire-the-controller-layer-views-call-services-directly.md
- docs/adr/035-hosted-multi-tenancy-and-user-held-encryption.md
- docs/adr/036-local-column-encryption-and-totp-as-base-dependencies.md
- docs/adr/039-measurable-critic-deterministic-judge.md
- docs/architecture.md
- docs/plans/v011-review-cleanup.md

**Acceptance criteria run:**

| Command | Exit |
|---|---|
| _(skipped: --fast, validated by PR CI)_ | – |

**Notes:** Partial coverage: none of the plan's Touchpoints matched the commit's changed files — verify the SHA.
