#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Canary PRs: a planted defect, to measure the CI reviewer and the owner (plan review-canary).

    canary.py open [--question Q-...] [--base canary-base] [--dry-run]
    canary.py score <pr>
    canary.py report

**open** picks an archived plan, seeds one defect into its PR with the
calibration operators (``seed_defects.py``) and opens a PR that re-presents
that change, defect included, with the original PR's title and body. The PR
targets ``canary-base`` and nothing else: ``canary-base`` is reset to
``main`` without the chosen PR's change (``docs/plans/`` kept), and the canary
branch is ``main`` plus the defect, so the PR's diff is the old change with
the defect in it, and merging it can never reach ``main``. The answer — the
operator, the question and the lines it changed — is written only to the
git-ignored ``logs/canary/<pr>.json``.

**score** reads the PR's reviews and comments. A reviewer *hits* when one of
its comments names a changed file with a line within ``line_window`` lines of
a defect line (an inline comment's own path and line, or ``path:line`` in the
text). It appends the result to ``docs/harness/canary.jsonl`` — chained like
the run logs (``gate_log.py``) — and closes the PR.

**report** gives the hit rate of each reviewer and of each question, with 95%
Wilson intervals. The CI reviewer is measured blind. The owner is not: the
base branch gives a canary away to anyone who looks, so the owner's rate is a
drill and the report says so.

There is no scheduler: the owner runs ``open`` (``[canary] per_month`` in the
profile is the agreed cadence).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import random
import re
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import calibration  # noqa: E402
import critic  # noqa: E402
import gate_log  # noqa: E402
import seed_defects as sd  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BASE_BRANCH = "canary-base"
LOG = Path("docs/harness/canary.jsonl")
PENDING = Path("logs/canary")
PROFILE = Path("docs/harness/profile.toml")
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
MENTION = re.compile(r"([\w./-]+\.[A-Za-z0-9]+):(\d+)(?:[-–](\d+))?")
#: The questions whose operators change only code and tests: the plan file of an
#: archived plan sits in ``docs/plans/archive/``, so a defect in it cannot be
#: replayed on today's tree.
EXCLUDED_PREFIXES = ("docs/plans/",)


class CanaryError(RuntimeError):
    """A refusal or a failure the owner has to see."""


# ── the base guard ───────────────────────────────────────────────────────
def check_base(base: str) -> str:
    """The only base a canary may target is ``canary-base``; anything else is refused."""
    if base != BASE_BRANCH:
        raise CanaryError(
            f"canary: refusing base {base!r} — a canary targets {BASE_BRANCH!r} only, "
            "so it can never be merged into main"
        )
    return base


# ── settings ─────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Settings:
    per_month: int = 2
    line_window: int = 5
    owner_login: str = ""
    ci_logins: tuple[str, ...] = ("github-actions[bot]", "claude[bot]")

    @classmethod
    def load(cls, root: Path) -> Settings:
        path = root / PROFILE
        raw = tomllib.loads(path.read_text(encoding="utf-8")).get("canary", {})
        return cls(
            per_month=int(raw.get("per_month", cls.per_month)),
            line_window=int(raw.get("line_window", cls.line_window)),
            owner_login=str(raw.get("owner_login", "")),
            ci_logins=tuple(raw.get("ci_logins", cls.ci_logins)),
        )


# ── where the defect is ──────────────────────────────────────────────────
@dataclass(frozen=True)
class Defect:
    """Lines of one file the planted defect changed, in the canary's version of it.

    A hunk that only removes lines is the line after which they were removed
    (``first == last``).
    """

    path: str
    first: int
    last: int

    def distance(self, line: int) -> int:
        if line < self.first:
            return self.first - line
        if line > self.last:
            return line - self.last
        return 0

    def as_json(self) -> dict[str, Any]:
        return {"path": self.path, "first": self.first, "last": self.last}


def defects_from_diff(diff: str) -> list[Defect]:
    """The changed line ranges of a unified diff, in the new version of each file."""
    found: list[Defect] = []
    path = ""
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else ""
            continue
        m = HUNK.match(line)
        if m and path:
            start = int(m.group(1))
            count = int(m.group(2)) if m.group(2) is not None else 1
            found.append(Defect(path, max(start, 1), max(start + count - 1, start, 1)))
    return found


# ── scoring ──────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Comment:
    """A review, a review comment or a PR comment, as GitHub reports it."""

    author: str
    body: str
    at: str  # ISO date-time
    path: str = ""  # an inline comment's file
    line: int | None = None  # and line


def _same_file(mentioned: str, path: str) -> bool:
    mentioned = mentioned.lstrip("./")
    return path == mentioned or path.endswith("/" + mentioned)


def comment_hits(comment: Comment, defects: Iterable[Defect], window: int) -> bool:
    """Does the comment point at a defect line (its file, within *window* lines)?"""
    spots: list[tuple[str, int]] = []
    if comment.path and comment.line is not None:
        spots.append((comment.path, comment.line))
    for m in MENTION.finditer(comment.body):
        first = int(m.group(2))
        last = int(m.group(3)) if m.group(3) else first
        spots.extend((m.group(1), n) for n in range(first, min(last, first + 200) + 1))
    return any(
        _same_file(path, d.path) and d.distance(line) <= window
        for path, line in spots
        for d in defects
    )


@dataclass
class Score:
    pr: int
    plan_id: str
    question: str
    operator: str
    ci_reviewed: bool
    ci_hit: bool
    owner_reviewed: bool
    owner_hit: bool
    owner_minutes: int | None
    merged: bool
    outcome: str
    defects: list[dict[str, Any]] = field(default_factory=list)

    def as_json(self) -> dict[str, Any]:
        return {
            "pr": self.pr,
            "plan_id": self.plan_id,
            "question": self.question,
            "operator": self.operator,
            "ci_reviewed": self.ci_reviewed,
            "ci_hit": self.ci_hit,
            "owner_reviewed": self.owner_reviewed,
            "owner_hit": self.owner_hit,
            "owner_minutes": self.owner_minutes,
            "merged": self.merged,
            "outcome": self.outcome,
            "defects": self.defects,
        }


def _parse_time(value: str) -> dt.datetime:
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def score(
    pending: dict[str, Any],
    comments: list[Comment],
    *,
    opened_at: str,
    merged: bool,
    settings: Settings,
) -> Score:
    """Who caught the planted defect, from the PR's comments and the recorded answer."""
    defects = [Defect(d["path"], int(d["first"]), int(d["last"])) for d in pending["defects"]]
    ci = [c for c in comments if c.author in settings.ci_logins]
    owner = [c for c in comments if settings.owner_login and c.author == settings.owner_login]
    ci_hit = any(comment_hits(c, defects, settings.line_window) for c in ci)
    # A merged canary was let through, whatever was said about it.
    owner_hit = not merged and any(comment_hits(c, defects, settings.line_window) for c in owner)
    minutes = None
    if owner:
        first = min(_parse_time(c.at) for c in owner)
        minutes = max(0, round((first - _parse_time(opened_at)).total_seconds() / 60))
    if merged:
        outcome = "merged"
    elif ci_hit and owner_hit:
        outcome = "caught-by-both"
    elif ci_hit:
        outcome = "caught-by-ci"
    elif owner_hit:
        outcome = "caught-by-owner"
    else:
        outcome = "missed"
    return Score(
        pr=int(pending["pr"]),
        plan_id=str(pending["plan_id"]),
        question=str(pending["question"]),
        operator=str(pending["operator"]),
        ci_reviewed=bool(ci),
        ci_hit=ci_hit,
        owner_reviewed=bool(owner),
        owner_hit=owner_hit,
        owner_minutes=minutes,
        merged=merged,
        outcome=outcome,
        defects=[d.as_json() for d in defects],
    )


def record_score(root: Path, result: Score) -> dict[str, Any]:
    """Append the score to the chained canary log."""
    return gate_log.append_to(root / LOG, "canary", result.as_json())


# ── the report ───────────────────────────────────────────────────────────
def _rate(hits: int, n: int) -> str:
    if n == 0:
        return "   -          (n=0)"
    interval = calibration.wilson(hits, n)
    low, high = interval if interval is not None else (0.0, 1.0)
    return f"{hits / n:5.0%} [{low:4.0%}–{high:4.0%}] (n={n})"


def report(root: Path) -> str:
    path = root / LOG
    if not path.exists():
        return "canary: no canary scored yet"
    errors = gate_log.verify_file(path)
    records = [r for r in gate_log.read(path) if r.get("kind") == "canary"]
    if not records:
        return "canary: no canary scored yet"
    ci = [r for r in records if r.get("ci_reviewed")]
    out = [
        f"canaries scored: {len(records)}",
        f"CI reviewer (blind):       {_rate(sum(r['ci_hit'] for r in ci), len(ci))}",
        "owner (drill, not blind):  " + _rate(sum(r["owner_hit"] for r in records), len(records)),
        f"merged by mistake:         {sum(bool(r.get('merged')) for r in records)}",
        "",
        f"{'QUESTION':22} {'CI':28} OWNER (drill)",
    ]
    for question in sorted({r["question"] for r in records}):
        rows = [r for r in records if r["question"] == question]
        rows_ci = [r for r in rows if r.get("ci_reviewed")]
        out.append(
            f"{question:22} {_rate(sum(r['ci_hit'] for r in rows_ci), len(rows_ci)):28} "
            f"{_rate(sum(r['owner_hit'] for r in rows), len(rows))}"
        )
    if errors:
        out += ["", "canary: the log's chain is broken:", *errors]
    return "\n".join(out)


# ── GitHub and git ───────────────────────────────────────────────────────
Runner = Callable[..., str]


def run(*args: str, cwd: Path = ROOT, input_text: str | None = None) -> str:
    out = subprocess.run(
        list(args), cwd=cwd, capture_output=True, text=True, input=input_text, check=False
    )
    if out.returncode != 0:
        raise CanaryError(f"{' '.join(args[:3])} … failed: {out.stderr.strip()}")
    return out.stdout


def _comments(pr: int, runner: Runner) -> tuple[list[Comment], dict[str, Any]]:
    pull = json.loads(runner("gh", "api", f"repos/{{owner}}/{{repo}}/pulls/{pr}"))
    api = "repos/{owner}/{repo}"
    reviews = json.loads(runner("gh", "api", "--paginate", f"{api}/pulls/{pr}/reviews"))
    inline = json.loads(runner("gh", "api", "--paginate", f"{api}/pulls/{pr}/comments"))
    issue = json.loads(runner("gh", "api", "--paginate", f"{api}/issues/{pr}/comments"))
    comments = [
        Comment(r["user"]["login"], r.get("body") or "", r["submitted_at"])
        for r in reviews
        if r.get("body") or r.get("state") in ("APPROVED", "CHANGES_REQUESTED")
    ]
    comments += [
        Comment(
            c["user"]["login"],
            c.get("body") or "",
            c["created_at"],
            c.get("path") or "",
            c.get("line") or c.get("original_line"),
        )
        for c in inline
    ]
    comments += [Comment(c["user"]["login"], c.get("body") or "", c["created_at"]) for c in issue]
    return comments, pull


def score_pr(root: Path, pr: int, runner: Runner = run) -> Score:
    pending_path = root / PENDING / f"{pr}.json"
    if not pending_path.exists():
        raise CanaryError(f"canary: no record of a canary #{pr} in {PENDING}/")
    pending = json.loads(pending_path.read_text(encoding="utf-8"))
    if pending.get("scored"):
        raise CanaryError(f"canary: #{pr} is scored already")
    comments, pull = _comments(pr, runner)
    check_base(pull["base"]["ref"])
    settings = Settings.load(root)
    result = score(
        pending,
        comments,
        opened_at=pull["created_at"],
        merged=bool(pull.get("merged_at")),
        settings=settings,
    )
    record_score(root, result)
    pending["scored"] = gate_log.now()
    pending_path.write_text(json.dumps(pending, indent=2) + "\n", encoding="utf-8")
    if not result.merged and pull.get("state") == "open":
        runner("gh", "pr", "close", str(pr), "--delete-branch")
    return result


# ── opening a canary ─────────────────────────────────────────────────────
def _open_pending(root: Path) -> list[int]:
    folder = root / PENDING
    if not folder.exists():
        return []
    return sorted(
        int(p.stem)
        for p in folder.glob("*.json")
        if p.stem.isdigit() and not json.loads(p.read_text(encoding="utf-8")).get("scored")
    )


def _code_only(patch: str) -> bool:
    paths = re.findall(r"^diff --git a/(\S+) b/", patch, re.M)
    return bool(paths) and not any(p.startswith(EXCLUDED_PREFIXES) for p in paths)


def open_canary(
    root: Path,
    *,
    base: str = BASE_BRANCH,
    question: str | None = None,
    dry_run: bool = False,
    runner: Runner = run,
) -> dict[str, Any]:
    """Seed one defect into an archived plan's PR and open it against ``canary-base``."""
    check_base(base)  # before anything touches git or GitHub
    waiting = _open_pending(root)
    if waiting:
        raise CanaryError(
            f"canary: #{waiting[0]} is not scored yet; `open` resets {BASE_BRANCH}, "
            "so score it first"
        )
    questions = critic.load_questions(root)
    operators = [op for op, q in sd.OPERATORS.items() if question in (None, q)]
    if not operators:
        raise CanaryError(f"canary: no operator seeds {question!r}")
    runner("git", "fetch", "-q", "origin", "main")
    main_sha = runner("git", "rev-parse", "origin/main").strip()
    merges = sd.find_merges(root, sd.archived_plan_ids(root))
    order = sorted(merges.values(), key=lambda m: m.merged_at, reverse=True)
    rng = random.Random()
    with tempfile.TemporaryDirectory(prefix="canary-") as scratch_dir:
        scratch = Path(scratch_dir)
        for merge in order:
            ops = operators[:]
            rng.shuffle(ops)
            cases, _ = sd.build_plan_cases(root, merge, questions, scratch, operators=ops)
            mutants = [c for c in cases if c.kind == "mutant" and _code_only(c.patch)]
            for case in mutants:
                built = _build(scratch, merge, case.patch, main_sha, runner)
                if built is None:
                    continue
                base_sha, head_sha, defects = built
                return _publish(
                    root, merge, case, base_sha, head_sha, defects, dry_run=dry_run, runner=runner
                )
    raise CanaryError("canary: no archived plan gave a mutant that applies to today's main")


def _build(
    scratch: Path,
    merge: sd.Merge,
    patch: str,
    main_sha: str,
    runner: Runner,
) -> tuple[str, str, list[Defect]] | None:
    """``(base commit, canary commit, defects)``, or ``None`` when the change will not apply.

    The base is ``main`` without the PR's change; the canary is ``main`` plus
    the defect, committed on top of the base, so the PR shows the PR's change
    with the defect in it.
    """
    work = scratch / f"build-{merge.plan_id}"
    runner("git", "worktree", "add", "-q", "--detach", str(work), main_sha)
    try:
        change = runner(
            "git", "diff", "--binary", "--no-renames", merge.base, merge.head,
            "--", ".", ":(exclude)docs/plans",
        )  # fmt: skip
        try:
            runner("git", "apply", "-R", "--3way", "--index", "-", cwd=work, input_text=change)
        except CanaryError:
            return None
        base_tree = runner("git", "write-tree", cwd=work).strip()
        runner("git", "reset", "-q", "--hard", main_sha, cwd=work)
        try:
            runner("git", "apply", "--3way", "--index", "-", cwd=work, input_text=patch)
        except CanaryError:
            return None
        head_tree = runner("git", "write-tree", cwd=work).strip()
        defects = defects_from_diff(runner("git", "diff", "-U0", main_sha, head_tree, cwd=work))
        if not defects:
            return None
        base_sha = runner(
            "git", "commit-tree", base_tree, "-p", main_sha, "-m", "chore: sync", cwd=work
        ).strip()
        head_sha = runner(
            "git", "commit-tree", head_tree, "-p", base_sha, "-m", merge.title or merge.plan_id,
            cwd=work,
        ).strip()  # fmt: skip
        return base_sha, head_sha, defects
    finally:
        runner("git", "worktree", "remove", "--force", str(work))


def _publish(
    root: Path,
    merge: sd.Merge,
    case: sd.Case,
    base_sha: str,
    head_sha: str,
    defects: list[Defect],
    *,
    dry_run: bool,
    runner: Runner,
) -> dict[str, Any]:
    original = json.loads(
        runner("gh", "pr", "view", str(merge.pr), "--json", "title,body,headRefName")
    )
    branch = f"{original['headRefName']}-{head_sha[:7]}"
    answer = {
        "plan_id": merge.plan_id,
        "question": case.target,
        "operator": case.operator,
        "note": case.note,
        "source_pr": merge.pr,
        "base_sha": base_sha,
        "head_sha": head_sha,
        "branch": branch,
        "defects": [d.as_json() for d in defects],
        "opened": gate_log.now(),
    }
    if dry_run:
        return {"dry_run": True, **answer}
    target = check_base(BASE_BRANCH)
    runner("git", "push", "-q", "--force", "origin", f"{base_sha}:refs/heads/{target}")
    runner("git", "push", "-q", "origin", f"{head_sha}:refs/heads/{branch}")
    url = runner(
        "gh", "pr", "create", "--base", target, "--head", branch,
        "--title", original["title"], "--body", original["body"] or "",
    ).strip()  # fmt: skip
    pr = int(url.rstrip("/").rsplit("/", 1)[-1])
    answer["pr"] = pr
    folder = root / PENDING
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{pr}.json").write_text(json.dumps(answer, indent=2) + "\n", encoding="utf-8")
    return answer


# ── command line ─────────────────────────────────────────────────────────
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--root", type=Path, default=ROOT)
    sub = ap.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("open", help="open a canary PR against canary-base")
    o.add_argument("--question", help="seed this question's defect (default: any)")
    o.add_argument("--base", default=BASE_BRANCH, help="refused unless it is canary-base")
    o.add_argument("--dry-run", action="store_true", help="build it, push and open nothing")
    s = sub.add_parser("score", help="score a canary PR and close it")
    s.add_argument("pr", type=int)
    sub.add_parser(
        "report", help="hit rates per reviewer and per question, with 95% Wilson intervals"
    )
    args = ap.parse_args(argv)
    try:
        if args.cmd == "open":
            answer = open_canary(
                args.root, base=args.base, question=args.question, dry_run=args.dry_run
            )
            if answer.get("dry_run"):
                print(json.dumps(answer, indent=2))
            else:
                print(f"canary: opened #{answer['pr']} (the answer is in {PENDING}/)")
        elif args.cmd == "score":
            result = score_pr(args.root, args.pr)
            print(f"canary: #{args.pr} {result.outcome}; recorded in {LOG}")
        else:
            print(report(args.root))
    except CanaryError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
