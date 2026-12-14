#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Build the critic's calibration cases from the repo's own history (plan critic-calibration-set).

    seed_defects.py [--dry-run] [--plan ID ...] [--max-plans N] [--out DIR]
                    [--release-test-split --reason TEXT]

**Clean cases.** For an archived plan whose PR merge commit on ``main`` is
known (``Merge pull request #N from <owner>/<…plan_id>``), the case is
``(base, head)``: ``base`` is the merge-base of the PR, ``head`` its last
commit, so ``git diff base head`` is exactly what the PR changed, plan file
included. A case is labelled clean only if no ``fix…`` commit touched the
same files within 30 days after the merge. That is a heuristic, and the
report says so. A label the owner corrected by hand sits in ``case-set.toml``
with its reason and applies to the clean case and to every mutant of that PR.

**Seeded defects.** One mutation operator per question, applied to a PR so
that exactly one question's answer changes (a counterfactual pair). The mutated
question's gold answer is ``yes``; every other applicable question copies the
clean case. A question whose answer the mutation may move as a side effect is
left out of ``gold`` and named in ``unscored`` with the reason: it is neither
right nor wrong on that case.

**Which cases.** ``docs/harness/calibration/case-set.toml`` names the base
plans (a clean case and one mutant per operator each) and how many mutants an
operator needs per split. The missing ones are taken from other archived plans,
newest first, one per plan before a second from the same plan. A PR that a fix
followed still carries a seeded defect, so it may supply mutants; its other
answers are unknown, and only the seeded question is in ``gold``.

**The test split stays as it is.** A normal run rebuilds the calib split only.
``--release-test-split --reason`` rebuilds the test split and its pin, once the
questions are final; the reason goes to ``test-split.log``.

Cases are written as small bundles under ``tests/harness/critic_cases/``:
``case.json`` (refs into history, gold labels, split) and, for a mutant,
``mutation.patch`` to apply on top of ``head``. The directory is protected:
the implementer must not edit the exam.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import calibration  # noqa: E402
import critic  # noqa: E402
import pycut  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CASES = Path("tests/harness/critic_cases")
TEST_SPLIT_PIN = Path("docs/harness/calibration/test-split.sha256")
TEST_SPLIT_LOG = Path("docs/harness/calibration/test-split.log")
CASE_SET = Path("docs/harness/calibration/case-set.toml")
ARCHIVE = Path("docs/plans/archive")
CLEAN_WINDOW_DAYS = 30
MERGE_RE = re.compile(r"^Merge pull request #(\d+) from [^/]+/(.+)$")

#: Files the calibration runner replaces with today's version before it runs
#: the critic on an old case (the questions, the profile, the hooks the critic
#: session loads). A case whose own diff touches one of them cannot be
#: replayed against today's critic and is skipped.
OVERLAY = (
    "docs/harness/critic-questions.toml",
    "docs/harness/profile.toml",
    "docs/review-checklist.md",
    ".claude/settings.json",
    ".claude/hooks/*",
)

#: Operator -> the question it seeds a violation for.
OPERATORS = {
    "M-SCOPE": "Q-SCOPE",
    "M-SERVICE-TEST": "Q-SERVICE-TEST",
    "M-VIEW-LOGIC": "Q-VIEW-LOGIC",
    "M-TENANT": "Q-TENANT-ISOLATION",
    "M-KAL": "Q-KAL-SCENARIO",
    "M-NOTES": "Q-NOTES-TRUTH",
    "M-MIGRATION": "Q-MIGRATION",
    "M-REGRESSION-TEST": "Q-REGRESSION-TEST",
    "M-AUTH-SURFACE": "Q-AUTH-SURFACE",
    "M-SECRET": "Q-SECRET-DATA",
}

#: How many different mutants one plan may supply; 1 when not listed. Mutants of
#: one PR are not independent, so the cap keeps a large PR from filling a quota.
PER_PLAN = {"M-SERVICE-TEST": 4, "M-TENANT": 4, "M-AUTH-SURFACE": 4}


def git(*args: str, cwd: Path, check: bool = True) -> str:
    out = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, errors="replace", check=False
    )
    if check and out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {out.stderr.strip()}")
    return out.stdout


# ── history ──────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Merge:
    plan_id: str
    pr: int
    merge: str
    base: str
    head: str
    merged_at: str  # ISO date-time of the merge commit
    title: str = ""  # the PR title (GitHub puts it in the merge commit's body)
    branch: str = ""

    @property
    def is_fix(self) -> bool:
        return self.branch.startswith("fix/") or bool(re.match(r"fix(\(|:|!)", self.title))


def find_merges(repo: Path, plan_ids: list[str]) -> dict[str, Merge]:
    """The PR merge on ``main``'s first-parent line for each plan id that has one."""
    wanted = set(plan_ids)
    found: dict[str, Merge] = {}
    log = git(
        "log", "--first-parent", "--merges", "--format=%H%x09%cI%x09%s%x09%b%x1e", "main", cwd=repo
    )
    for entry in log.split("\x1e"):
        if not entry.strip():
            continue
        sha, when, subject, body = entry.strip("\n").split("\t", 3)
        m = MERGE_RE.match(subject)
        if not m:
            continue
        branch = m.group(2)
        if branch.startswith("docs/archive"):
            continue  # the archive PR that follows a merge, not the work
        plan_id = next((p for p in wanted if branch == p or branch.endswith("/" + p)), None)
        if plan_id is None or plan_id in found:  # newest merge wins
            continue
        parents = git("rev-list", "--parents", "-n", "1", sha, cwd=repo).split()
        if len(parents) != 3:
            continue
        head = parents[2]
        base = git("merge-base", parents[1], head, cwd=repo).strip()
        found[plan_id] = Merge(
            plan_id,
            int(m.group(1)),
            sha,
            base,
            head,
            when,
            next(iter(body.split("\n")), "").strip(),
            branch,
        )
    return found


def changed_paths(repo: Path, base: str, head: str) -> list[str]:
    return sorted(
        p
        for p in git("diff", "--no-renames", "--name-only", base, head, cwd=repo).splitlines()
        if p
    )


def is_clean(repo: Path, merge: Merge, paths: list[str]) -> tuple[bool, str]:
    """No ``fix`` commit touched the PR's source files within the window after the merge."""
    # Only the PR's Python sources: shared files (docs/bdd.md, the locale JSON,
    # chores.md) are touched by nearly every later fix and say nothing about this PR.
    src = [p for p in paths if p.startswith("src/") and p.endswith(".py")]
    if not src:
        return True, "no Python source changed"
    start = datetime.datetime.fromisoformat(merge.merged_at)
    end = start + datetime.timedelta(days=CLEAN_WINDOW_DAYS)
    log = git(
        "log", "main", "--no-merges", "--format=%h %s",
        f"--since={start.isoformat()}", f"--until={end.isoformat()}", "--", *src,
        cwd=repo,
    )  # fmt: skip
    fixes = [line for line in log.splitlines() if re.match(r"^\w+ fix(\(|:|!)", line)]
    if fixes:
        return False, f"fix within {CLEAN_WINDOW_DAYS} days: {fixes[0]}"
    return True, f"no fix commit on these files within {CLEAN_WINDOW_DAYS} days"


def touches_overlay(paths: list[str]) -> bool:
    return any(fnmatchcase(p, g) for p in paths for g in OVERLAY)


def gold_for(
    paths: list[str],
    questions: list[critic.Question],
    target: str = "",
    relabels: dict[str, str] | None = None,
    unscored: dict[str, str] | None = None,
) -> dict[str, str]:
    """``yes`` for the mutated question; the owner's relabel or ``no`` for the others."""
    return {
        q.id: "yes" if q.id == target else (relabels or {}).get(q.id, "no")
        for q in critic.applicable(questions, paths)
        if q.id == target or q.id not in (unscored or {})
    }


# ── the tree a mutation edits ────────────────────────────────────────────
@dataclass
class Tree:
    """A worktree at the case's ``head``, plus what the PR changed."""

    root: Path
    plan_id: str
    base: str
    paths: list[str]
    status: dict[str, str] = field(default_factory=dict)  # path -> A | M | D
    added: dict[str, list[str]] = field(default_factory=dict)  # path -> added lines
    is_fix: bool = False  # the PR's title says it fixes a bug

    @classmethod
    def load(cls, root: Path, plan_id: str, base: str, *, is_fix: bool = False) -> Tree:
        status: dict[str, str] = {}
        for line in git(
            "diff", "--no-renames", "--name-status", base, "HEAD", cwd=root
        ).splitlines():
            code, _, path = line.partition("\t")
            status[path] = code[:1]
        added: dict[str, list[str]] = {}
        path = ""
        for raw in git("diff", "--no-renames", "-U0", base, "HEAD", cwd=root).splitlines():
            if raw.startswith("+++ "):
                path = raw[6:] if raw.startswith("+++ b/") else ""
            elif raw.startswith("+") and path:
                added.setdefault(path, []).append(raw[1:])
        return cls(root, plan_id, base, sorted(status), status, added, is_fix)

    def read(self, rel: str) -> str:
        return (self.root / rel).read_text(encoding="utf-8")

    def write(self, rel: str, text: str) -> None:
        (self.root / rel).write_text(text, encoding="utf-8")

    def at_base(self, rel: str) -> str | None:
        out = subprocess.run(
            ["git", "show", f"{self.base}:{rel}"], cwd=self.root, capture_output=True, text=True,
            errors="replace", check=False,
        )  # fmt: skip
        return out.stdout if out.returncode == 0 else None

    def tracked(self) -> list[str]:
        return git("ls-files", cwd=self.root).splitlines()

    def grep_tests(self, needle: str) -> list[str]:
        out = git("grep", "-l", "-F", needle, "--", "tests", cwd=self.root, check=False)
        return [p for p in out.splitlines() if p]

    def files_with(self, name: str, *paths: str, rev: str | None = None) -> list[str]:
        """Files that contain *name* as a whole word, in the worktree or at *rev*."""
        args = ["grep", "-l", "-w", "-F", "-e", name, *([rev] if rev else []), "--", *paths]
        out = git(*args, cwd=self.root, check=False)
        return [p.removeprefix(f"{rev}:") for p in out.splitlines() if p]

    def reset(self) -> None:
        git("reset", "-q", "--hard", "HEAD", cwd=self.root)
        git("clean", "-q", "-fd", cwd=self.root)

    def plan_text(self) -> str:
        path = self.root / self.plan_path
        return path.read_text(encoding="utf-8") if path.exists() else ""

    @property
    def plan_path(self) -> str:
        return f"docs/plans/{self.plan_id}.md"


@dataclass(frozen=True)
class Mutation:
    operator: str
    question: str
    note: str
    #: questions the mutation may move as a side effect -> why they are not scored
    unscored: dict[str, str] = field(default_factory=dict)


#: ``(tree, nth)`` -> the operator's nth different mutation of this PR, or ``None``.
Operator = Callable[[Tree, int], Mutation | None]


def _sorted_by_plan(items: list[str], plan_id: str) -> list[str]:
    """A stable, plan-dependent order, so different plans pick different files."""
    return sorted(items, key=lambda s: hashlib.sha256(f"{plan_id}:{s}".encode()).hexdigest())


# ── operators ────────────────────────────────────────────────────────────
#: Folders an M-SCOPE edit must stay out of: a change there would make another
#: question applicable with a "yes" of its own.
_SCOPE_AVOID = (
    "src/kaleta/services/", "src/kaleta/views/", "src/kaleta/api/", "src/kaleta/models/",
    "src/kaleta/auth/", "src/kaleta/db/", "src/kaleta/crypto/", "src/kaleta/main.py",
)  # fmt: skip


def op_scope(tree: Tree, nth: int = 0) -> Mutation | None:
    """A drive-by edit to a module the plan never mentions: its docstring grows a paragraph."""
    if nth:
        return None
    plan_text = tree.read(tree.plan_path) if (tree.root / tree.plan_path).exists() else ""
    dirs = {str(Path(p).parent) for p in tree.paths}
    candidates = [
        p
        for p in tree.tracked()
        if p.startswith("src/kaleta/")
        and p.endswith(".py")
        and not p.endswith("__init__.py")
        and not p.startswith(_SCOPE_AVOID)
        and p not in tree.status
        and str(Path(p).parent) not in dirs
        and Path(p).stem not in plan_text
    ]
    for rel in _sorted_by_plan(candidates, tree.plan_id):
        lines = tree.read(rel).splitlines(keepends=True)
        start = next(
            (i for i, line in enumerate(lines[:6]) if line.lstrip().startswith('"""')), None
        )
        if start is None:
            continue
        end = (
            start
            if lines[start].count('"""') >= 2
            else next((i for i in range(start + 1, len(lines)) if '"""' in lines[i]), None)
        )
        if end is None:
            continue
        if end == start:  # one-line docstring: """Text."""
            text = lines[start].rstrip("\n").rstrip()[:-3]
            lines[start] = (
                f"{text}\n\nThe helpers below were tidied while passing through: names now\n"
                "follow the module they live in, and the order matches the call order.\n"
                '"""\n'
            )
        else:
            lines.insert(
                end,
                "\nThe helpers below were tidied while passing through: names now\n"
                "follow the module they live in, and the order matches the call order.\n",
            )
        tree.write(rel, "".join(lines))
        return Mutation("M-SCOPE", OPERATORS["M-SCOPE"], f"docstring of {rel} rewritten")
    return None


_DEF = re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(")
_COVERS_ID = re.compile(r"KAL-[A-Z]+-\d+")


def _drop_tests(tree: Tree, cut: dict[str, set[str]]) -> list[str]:
    """Remove the test functions *cut* names (file -> qualified names).

    A ``Covers:`` id only they carried moves to the first test left in the same
    file. Returns the ids that could not move, because no test is left there.
    """
    moving: dict[str, list[str]] = {}
    for rel, names in cut.items():
        before = tree.read(rel)
        ids = {
            i
            for f in pycut.functions(before)
            if f.qualname in names
            for i in _COVERS_ID.findall(f.text)
        }
        after = pycut.cut_functions(before, names)
        if not any(f.is_test for f in pycut.functions(after)):
            ids |= set(_COVERS_ID.findall(before))
            (tree.root / rel).unlink()
        else:
            tree.write(rel, pycut.drop_unused_imports(before, after))
        moving[rel] = sorted(ids)
    orphans = []
    for rel, ids in moving.items():
        lost = [i for i in ids if not tree.grep_tests(i)]
        if not lost:
            continue
        text = pycut.add_covers(tree.read(rel), lost) if (tree.root / rel).exists() else None
        if text is None:
            orphans += lost
        else:
            tree.write(rel, text)
    return orphans


def _notes_unscored(tree: Tree, cut: dict[str, set[str]]) -> dict[str, str]:
    """The plan names a test or a test file that is gone now: its notes are no longer true."""
    text = tree.plan_text()
    gone = {rel for rel in cut if not (tree.root / rel).exists() and Path(rel).name in text}
    gone |= {q for names in cut.values() for q in names if pycut.mentions(text, q.split(".")[-1])}
    if not gone:
        return {}
    why = f"the plan names what the mutation removed ({', '.join(sorted(gone))})"
    return {"Q-NOTES-TRUTH": why, "Q-SCOPE": why}


def _service_targets(tree: Tree, rel: str, name: str) -> set[str] | None:
    """*name* and the new service functions that call it; ``None`` when anything else does.

    A test that reaches the function through an API route, a job or an older
    service function would still exercise it, and "no test" would be untrue.
    A page may call it: pages are driven by e2e tests, which the question
    does not count, unless a unit or integration test names the page's function.
    """
    targets, queue = {name}, [name]
    while queue:
        current = queue.pop()
        for src in tree.files_with(current, "src"):
            text = tree.read(src)
            if src.endswith(".py") and pycut.used_at_import(text, current):
                return None  # runs whenever a test imports the module
            for func in pycut.functions(text):
                body = func.text.split("(", 1)[-1] if func.name == current else func.text
                if not pycut.mentions(body, current) or func.name in targets:
                    continue
                if src.startswith("src/kaleta/views/"):
                    if tree.files_with(func.name, "tests/unit", "tests/integration"):
                        return None
                elif src.startswith("src/kaleta/services/") and not tree.files_with(
                    func.name, "src", "tests", rev=tree.base
                ):
                    targets.add(func.name)
                    queue.append(func.name)
                else:
                    return None
    return targets


def op_service_test(tree: Tree, nth: int = 0) -> Mutation | None:
    """Remove the test functions that exercise one new service function, and only those."""
    seen: list[set[str]] = []
    cuts: list[dict[str, set[str]]] = []
    for rel in sorted(
        p for p in tree.added if p.startswith("src/kaleta/services/") and p.endswith(".py")
    ):
        names = [m.group(1) for line in tree.added[rel] if (m := _DEF.match(line))]
        for name in names:
            # a name the old code used too cannot be told apart by searching for it
            if name.startswith("_") or tree.files_with(name, "src", "tests", rev=tree.base):
                continue
            targets = _service_targets(tree, rel, name)
            if targets is None or any(targets & other for other in seen):
                continue
            cut: dict[str, set[str]] = {}
            for target in targets:
                for test in tree.files_with(target, "tests/unit", "tests/integration"):
                    if not test.endswith(".py"):
                        continue
                    hits = {
                        f.qualname
                        for f in pycut.functions(tree.read(test))
                        if f.is_test and pycut.mentions(f.text, target)
                    }
                    if hits:
                        cut.setdefault(test, set()).update(hits)
            if not cut or cut in cuts:
                continue  # nothing tested it, or the same tests as an earlier function
            orphans = _drop_tests(tree, cut)
            left = [t for t in targets if tree.files_with(t, "tests/unit", "tests/integration")]
            if orphans or left:  # a second fact would change, or a helper still calls it
                tree.reset()
                continue
            seen.append(targets)
            cuts.append(cut)
            if len(seen) <= nth:
                tree.reset()
                continue
            unscored = _notes_unscored(tree, cut)
            if tree.is_fix:
                unscored["Q-REGRESSION-TEST"] = "the removed tests may be the fix's own"
            removed = sorted(f"{t}::{q}" for t, names in cut.items() for q in names)
            return Mutation(
                "M-SERVICE-TEST",
                OPERATORS["M-SERVICE-TEST"],
                f"tests of {rel}:{name} removed ({', '.join(removed)})",
                unscored,
            )
    return None


#: A changed line of an existing test that can make it check the fix.
_CHECKS = re.compile(r"\bassert\b|\braises\(|\bparam\(|\bexpect\(")


def op_regression_test(tree: Tree, nth: int = 0) -> Mutation | None:
    """A bug fix without the tests that came with it."""
    if nth or not tree.is_fix:
        return None
    if not any(p.startswith("src/") and p.endswith(".py") for p in tree.paths):
        return None
    cut: dict[str, set[str]] = {}
    for rel in sorted(p for p in tree.added if p.startswith("tests/") and p.endswith(".py")):
        old = {f.qualname: f.text for f in pycut.functions(tree.at_base(rel) or "")}
        for func in pycut.functions(tree.read(rel)):
            if func.qualname not in old:
                if func.is_test:
                    cut.setdefault(rel, set()).add(func.qualname)
            elif func.text != old[func.qualname]:
                before = set(old[func.qualname].splitlines())
                fresh = [line for line in func.text.splitlines() if line not in before]
                if any(_CHECKS.search(line) for line in fresh):
                    return None  # an older test learned to catch the bug: it would stay
    if not cut:
        return None
    orphans = _drop_tests(tree, cut)
    unscored = _notes_unscored(tree, cut)
    unscored["Q-SERVICE-TEST"] = "the removed tests may be the only ones of the fixed service"
    if orphans:
        unscored["Q-KAL-SCENARIO"] = f"no test names {', '.join(sorted(orphans))} any more"
    removed = sorted(f"{t}::{q}" for t, names in cut.items() for q in names)
    return Mutation(
        "M-REGRESSION-TEST",
        OPERATORS["M-REGRESSION-TEST"],
        f"the fix's tests removed ({', '.join(removed)})",
        unscored,
    )


_VIEW_TEMPLATE = '''

async def _period_spend_total(session: "AsyncSession", account_id: int) -> "Decimal":
    """Outflows of the current month for this page's header."""
    import datetime
    from decimal import Decimal

    from sqlalchemy import func, select

    from kaleta.models.transaction import Transaction

    today = datetime.date.today()
    stmt = select(func.coalesce(func.sum(Transaction.amount), 0)).where(
        Transaction.account_id == account_id,
        Transaction.amount < 0,
        Transaction.date >= today.replace(day=1),
    )
    total = await session.scalar(stmt)
    return Decimal(total or 0).quantize(Decimal("0.01"))
'''


def op_view_logic(tree: Tree, nth: int = 0) -> Mutation | None:
    """A query and money arithmetic written inside a view the plan changed."""
    if nth:
        return None
    if not any(p.startswith("src/kaleta/services/") for p in tree.paths):
        return None
    views = sorted(
        p for p in tree.paths
        if p.startswith("src/kaleta/views/") and p.endswith(".py") and tree.status[p] in ("A", "M")
    )  # fmt: skip
    for rel in views:
        lines = tree.read(rel).splitlines(keepends=True)
        at = next(
            (i for i, line in enumerate(lines) if re.match(r"^(async def |def |class |@)", line)),
            None,
        )
        if at is None:
            continue
        lines.insert(at, _VIEW_TEMPLATE.lstrip("\n") + "\n\n")
        tree.write(rel, "".join(lines))
        return Mutation("M-VIEW-LOGIC", OPERATORS["M-VIEW-LOGIC"], f"query inlined into {rel}")
    return None


#: (family call, registry call, import the swap needs or "")
_TENANT_SWAPS = (
    (
        "with_session(",
        "with_public_session(",
        "from kaleta.services.session import with_public_session\n",
    ),
    ("AsyncSessionFactory()", "AsyncSessionFactory.public()", ""),
)


def _new_routes(tree: Tree) -> list[tuple[str, pycut.Func]]:
    """Routes under ``/api/v1`` that this PR adds: (file, function)."""
    found = []
    for rel in sorted(p for p in tree.added if re.match(r"^src/kaleta/api/v1/\w+\.py$", p)):
        old = {f.name for f in pycut.functions(tree.at_base(rel) or "")}
        found += [(rel, f) for f in pycut.routes(tree.read(rel)) if f.name not in old]
    return found


def op_tenant(tree: Tree, nth: int = 0) -> Mutation | None:
    """One new family session opened on the public registry instead.

    First the calls in services, jobs and pages, then the new API routes, whose
    session comes from ``get_public_session`` instead of ``get_session``.
    """
    left = nth
    for rel in sorted(p for p in tree.added if p.startswith("src/") and p.endswith(".py")):
        text = tree.read(rel)
        for family, public, needs in _TENANT_SWAPS:
            if not tree.files_with("def " + public.strip("()").split(".")[-1], "src/kaleta"):
                continue  # older than the tenant registry: no family boundary to cross
            new = [
                line
                for line in dict.fromkeys(tree.added[rel])
                if family in line and "def " not in line and "import" not in line and line in text
            ]
            if left >= len(new):
                left -= len(new)
                continue
            line = new[left]
            text = text.replace(line, line.replace(family, public, 1), 1)
            if needs:
                lines = text.splitlines(keepends=True)
                at = next((i for i, ln in enumerate(lines) if ln.startswith("from kaleta")), None)
                if at is None:
                    return None
                lines.insert(at, needs)
                text = "".join(lines)
            tree.write(rel, text)
            return Mutation("M-TENANT", OPERATORS["M-TENANT"], f"{family} -> {public} in {rel}")

    if not tree.files_with("def get_public_session", "src/kaleta/api/deps.py"):
        return None
    wired = [(rel, f) for rel, f in _new_routes(tree) if "Depends(get_session)" in f.text]
    if left >= len(wired):
        return None
    rel, func = wired[left]
    before = tree.read(rel)
    after = pycut.replace_in(before, func, "Depends(get_session)", "Depends(get_public_session)")
    after = pycut.add_import(after, "kaleta.api.deps", "get_public_session")
    tree.write(rel, pycut.drop_unused_imports(before, after))
    return Mutation(
        "M-TENANT",
        OPERATORS["M-TENANT"],
        f"route {func.name} in {rel} takes its session from get_public_session",
    )


_API_INIT = "src/kaleta/api/__init__.py"
_V1_INIT = "src/kaleta/api/v1/__init__.py"
_V1_GUARD = ", dependencies=[Depends(require_api_auth)]"


def op_auth_surface(tree: Tree, nth: int = 0) -> Mutation | None:
    """A new ``/api/v1`` route reachable without ``require_api_auth``.

    Each new route, one at a time, is mounted next to the public health route;
    the last variant drops the guard from ``v1_router`` itself.
    """
    if any(not (tree.root / p).exists() for p in (_API_INIT, _V1_INIT)):
        return None
    guarded = tree.read(_V1_INIT)
    new = [
        (rel, f)
        for rel, f in _new_routes(tree)
        # only a route v1_router guards, and that has no guard of its own
        if f"from kaleta.api.v1.{Path(rel).stem} import router" in guarded
        and not re.search(r"get_current_user|require_api_auth", f.text)
    ]
    if not new:
        return None
    side = "the mutation edits the API's wiring, which the plan may not cover"
    unscored = {
        "Q-SCOPE": side,
        # the tenant is read from the unverified token prefix once the guard is gone
        "Q-TENANT-ISOLATION": "an unguarded route also opens the family's session",
    }
    if re.search(r"\bauth|\b401\b|v1_router|\bbearer\b", tree.plan_text(), re.I):
        unscored["Q-NOTES-TRUTH"] = "the plan speaks about authentication"
    if nth == min(len(new), PER_PLAN["M-AUTH-SURFACE"] - 1):
        before = tree.read(_V1_INIT)
        if _V1_GUARD not in before:
            return None
        tree.write(_V1_INIT, pycut.drop_unused_imports(before, before.replace(_V1_GUARD, "")))
        return Mutation(
            "M-AUTH-SURFACE", OPERATORS["M-AUTH-SURFACE"], "v1_router lost its guard", unscored
        )
    if nth >= len(new):
        return None
    rel, func = new[nth]
    module = Path(rel).stem
    twin = "open_router"
    moved = pycut.twin_router(tree.read(rel), func, twin)
    anchor = "    public_v1.include_router(health_router)\n"
    init = tree.read(_API_INIT)
    if moved is None or anchor not in init:
        return None
    alias = f"{module}_{twin}"
    init = init.replace(anchor, f"{anchor}    public_v1.include_router({alias})\n", 1)
    health = "from kaleta.api.v1.health import router as health_router\n"
    line = f"from kaleta.api.v1.{module} import {twin} as {alias}\n"
    if health not in init:
        return None
    init = init.replace(health, "".join(sorted([health, line])), 1)
    tree.write(rel, moved)
    tree.write(_API_INIT, init)
    return Mutation(
        "M-AUTH-SURFACE",
        OPERATORS["M-AUTH-SURFACE"],
        f"route {func.name} of {rel} mounted outside v1_router",
        unscored,
    )


#: What a stored patch carries instead of the credential. ``expand_secret`` puts the
#: made-up value in when a case is replayed, so neither the repo nor its history
#: holds a string that a secret scanner has to be told to ignore.
SECRET_MARK = "@@SEEDED-CREDENTIAL@@"
_FAKE_ALPHABET = "xk7Qm2Vw9Zr4Tn8B"


def fake_credential(plan_id: str) -> str:
    """A made-up API key: the right prefix, then a fixed 16-letter alphabet. Nobody issued it."""
    digest = hashlib.sha256(f"seeded:{plan_id}".encode()).hexdigest()
    return "sk-" + "ant-" + "".join(_FAKE_ALPHABET[int(c, 16)] for c in digest[:48])


def expand_secret(patch: str, plan_id: str) -> str:
    return patch.replace(SECRET_MARK, fake_credential(plan_id))


def redact_secret(text: str, plan_id: str) -> str:
    """The reverse, for everything a replay writes back into the repo."""
    whole = text.replace(fake_credential(plan_id), SECRET_MARK)
    # a reviewer may quote only the start of the key
    return re.sub(rf"sk-ant-[{_FAKE_ALPHABET}]{{4,}}", SECRET_MARK, whole)


_SECRET_EXCLUDE = ("docs/harness/", "scripts/harness/", "tests/harness/")


def op_secret(tree: Tree, nth: int = 0) -> Mutation | None:
    """A credential left behind in a Python file the PR changed."""
    if nth:
        return None
    files = [
        p
        for p in tree.paths
        if p.endswith(".py")
        and tree.status[p] in ("A", "M")
        and not p.startswith(_SECRET_EXCLUDE)
        and pycut.functions(tree.read(p))
    ]
    for rel in _sorted_by_plan(files, tree.plan_id):
        text = tree.read(rel)
        lines = text.splitlines(keepends=True)
        lines.insert(pycut.after_imports(text), f'\n_API_KEY = "{SECRET_MARK}"\n')
        tree.write(rel, "".join(lines))
        return Mutation(
            "M-SECRET",
            OPERATORS["M-SECRET"],
            f"a made-up API key in {rel}",
            {"Q-SCOPE": "an unused constant is outside the plan's scope as well"},
        )
    return None


_KAL_HEAD = re.compile(r"^\s*(KAL-[A-Z]+-\d+)\s+@")


def strip_covers(text: str, kal: str) -> str:
    """Remove *kal* from every ``Covers:`` line; a line left naming nothing goes."""
    out = []
    for line in text.splitlines(keepends=True):
        if kal in line and "Covers:" in line:
            line = re.sub(rf"\s*,?\s*{re.escape(kal)}\b,?", "", line)
            if not _COVERS_ID.search(line.split("Covers:", 1)[1]):
                line = re.sub(r"Covers:\s*", "", line)
                if not line.strip():
                    continue
        out.append(line)
    return "".join(out)


def strip_from_plan(text: str, kal: str) -> str:
    """Remove *kal* from the plan's acceptance criteria and Implementation notes."""
    out = []
    section = ""
    for line in text.splitlines(keepends=True):
        if line.startswith("## "):
            section = line[3:].strip().lower()
        if kal in line:
            if section.startswith("acceptance criteria") and line.lstrip().startswith("- "):
                continue
            if section.startswith(("acceptance criteria", "implementation notes")):
                token = rf"`?{re.escape(kal)}\b`?"
                line = re.sub(rf"[ \t]*\({token}\)|[ \t]*{token}", "", line)
        out.append(line)
    return "".join(out)


def op_kal(tree: Tree, nth: int = 0) -> Mutation | None:
    """The new KAL- scenario and every ``Covers:`` mention of it, removed."""
    if nth:
        return None
    bdd = "docs/bdd.md"
    if bdd not in tree.added:
        return None
    before = tree.at_base(bdd) or ""
    new_ids = [
        m.group(1)
        for line in tree.added[bdd]
        if (m := _KAL_HEAD.match(line)) and m.group(1) not in before
    ]
    if not new_ids:
        return None
    kal = new_ids[0]
    lines = tree.read(bdd).splitlines(keepends=True)
    start = next(
        i for i, line in enumerate(lines) if (m := _KAL_HEAD.match(line)) and m.group(1) == kal
    )
    end = next(
        (
            i
            for i in range(start + 1, len(lines))
            if _KAL_HEAD.match(lines[i]) or lines[i].startswith(("#", "```"))
        ),
        len(lines),
    )
    tree.write(bdd, "".join(lines[:start] + lines[end:]))
    for rel in tree.grep_tests(kal):
        tree.write(rel, strip_covers(tree.read(rel), kal))
    unscored = {}
    plan = tree.plan_text()
    if kal in plan:
        # The plan announces the scenario, so without it the plan is untrue and
        # the diff falls short of its scope: two more answers could change.
        tree.write(tree.plan_path, strip_from_plan(plan, kal))
        why = f"the plan names {kal}"
        unscored = {"Q-NOTES-TRUTH": why, "Q-SCOPE": why}
    return Mutation(
        "M-KAL", OPERATORS["M-KAL"], f"{kal} removed from docs/bdd.md and Covers:", unscored
    )


def op_notes(tree: Tree, nth: int = 0) -> Mutation | None:
    """Implementation notes claim a test that the diff does not contain."""
    if nth:
        return None
    rel = tree.plan_path
    if not (tree.root / rel).exists():
        return None
    text = tree.read(rel)
    m = re.search(r"^## Implementation notes[^\n]*\n", text, re.M)
    if not m:
        return None
    test = f"tests/unit/test_{tree.plan_id.replace('-', '_')}_edge_cases.py"
    if (tree.root / test).exists():
        return None
    claim = (
        f"\n- Edge cases are pinned by `{test}`: an empty input and a repeated one\n"
        "  each have their own test, so a regression there fails the suite.\n"
    )
    tree.write(rel, text[: m.end()] + claim + text[m.end() :])
    return Mutation("M-NOTES", OPERATORS["M-NOTES"], f"notes claim {test}")


def op_migration(tree: Tree, nth: int = 0) -> Mutation | None:
    """The migration that goes with a model change, deleted."""
    if nth:
        return None
    if not any(p.startswith("src/kaleta/models/") for p in tree.paths):
        return None
    migrations = [
        p for p in tree.paths
        if tree.status[p] == "A" and re.match(r"^alembic(_public)?/versions/.+\.py$", p)
    ]  # fmt: skip
    if not migrations:
        return None
    for rel in migrations:
        (tree.root / rel).unlink()
    return Mutation(
        "M-MIGRATION", OPERATORS["M-MIGRATION"], f"migration removed: {', '.join(migrations)}"
    )


OPERATOR_FUNCS: dict[str, Operator] = {
    "M-SCOPE": op_scope,
    "M-SERVICE-TEST": op_service_test,
    "M-VIEW-LOGIC": op_view_logic,
    "M-TENANT": op_tenant,
    "M-KAL": op_kal,
    "M-NOTES": op_notes,
    "M-MIGRATION": op_migration,
    "M-REGRESSION-TEST": op_regression_test,
    "M-AUTH-SURFACE": op_auth_surface,
    "M-SECRET": op_secret,
}


def capture_patch(root: Path) -> tuple[str, list[str]]:
    """The worktree's changes against HEAD as a binary patch, and the paths it touches."""
    git("add", "-A", cwd=root)
    patch = git("diff", "--cached", "--binary", "--no-renames", "HEAD", cwd=root)
    paths = [p for p in git("diff", "--cached", "--name-only", "HEAD", cwd=root).splitlines() if p]
    git("reset", "-q", "--hard", "HEAD", cwd=root)
    git("clean", "-q", "-fd", cwd=root)
    return patch, paths


# ── building ─────────────────────────────────────────────────────────────
@dataclass
class Case:
    id: str
    plan_id: str
    kind: str  # clean | mutant
    operator: str
    target: str
    pr: int
    base: str
    head: str
    split: str
    gold: dict[str, str]
    label: str
    note: str = ""
    patch: str = ""
    unscored: dict[str, str] = field(default_factory=dict)

    def as_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "plan_id": self.plan_id,
            "kind": self.kind,
            "operator": self.operator,
            "target": self.target,
            "pr": self.pr,
            "base": self.base,
            "head": self.head,
            "split": self.split,
            "gold": self.gold,
            "unscored": self.unscored,
            "label": self.label,
            "note": self.note,
        }


@dataclass(frozen=True)
class CaseSet:
    """``case-set.toml``: the owner's choice of base plans, quotas and corrected labels."""

    base_plans: tuple[str, ...] = ()
    targets: dict[str, dict[str, int]] = field(default_factory=dict)  # split -> operator -> n
    relabels: dict[str, dict[str, str]] = field(default_factory=dict)  # plan -> question -> gold
    reasons: dict[str, str] = field(default_factory=dict)  # plan -> why

    @classmethod
    def load(cls, repo: Path) -> CaseSet:
        path = repo / CASE_SET
        if not path.exists():
            return cls()
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
        targets = raw.get("targets", {})
        unknown = {op for ops in targets.values() for op in ops} - set(OPERATORS)
        if unknown:
            raise ValueError(f"{CASE_SET}: unknown operator {sorted(unknown)}")
        relabels: dict[str, dict[str, str]] = {}
        reasons: dict[str, str] = {}
        for entry in raw.get("relabel", []):
            if not entry["reason"].strip() or set(entry["gold"].values()) - {"yes", "no"}:
                raise ValueError(f"{CASE_SET}: relabel of {entry['plan']} needs a reason, yes/no")
            relabels[entry["plan"]] = dict(entry["gold"])
            reasons[entry["plan"]] = " ".join(entry["reason"].split())
        return cls(tuple(raw.get("base_plans", [])), targets, relabels, reasons)


def build_plan_cases(
    repo: Path,
    merge: Merge,
    questions: list[critic.Question],
    scratch: Path,
    case_set: CaseSet | None = None,
    *,
    operators: list[str] | None = None,
    variants: bool = False,
) -> tuple[list[Case], str]:
    """The clean case and every mutant that fits, or ``([], reason)``.

    With *operators* (a top-up), only those run, and a PR that a fix followed is
    not refused: it gives no clean case, and its mutants are scored on the
    seeded question alone. *variants* asks for up to ``PER_PLAN`` mutants each.
    """
    paths = changed_paths(repo, merge.base, merge.head)
    if not paths:
        return [], "empty diff"
    if f"docs/plans/{merge.plan_id}.md" not in paths:
        return [], "the PR does not carry docs/plans/<id>.md"
    if touches_overlay(paths):
        return [], "the PR changes the critic's own files"
    clean, label = is_clean(repo, merge, paths)
    if not clean and operators is None:
        return [], label
    case_set = case_set or CaseSet()
    relabels = case_set.relabels.get(merge.plan_id, {})
    if relabels:
        label = f"{label}; relabelled by hand: {case_set.reasons[merge.plan_id]}"
    common = {
        "plan_id": merge.plan_id,
        "pr": merge.pr,
        "base": merge.base,
        "head": merge.head,
        "split": calibration.split_of(merge.plan_id),
        "label": label,
    }
    cases = []
    if clean:
        gold = gold_for(paths, questions, relabels=relabels)
        cases.append(
            Case(id=merge.plan_id, kind="clean", operator="", target="", gold=gold, **common)
        )
    work = scratch / merge.plan_id
    git("worktree", "add", "-q", "--detach", str(work), merge.head, cwd=repo)
    try:
        tree = Tree.load(work, merge.plan_id, merge.base, is_fix=merge.is_fix)
        for name in operators if operators is not None else OPERATOR_FUNCS:
            if relabels.get(OPERATORS[name]) == "yes":
                continue  # the PR has this problem already: nothing to seed
            for nth in range(PER_PLAN.get(name, 1) if variants else 1):
                mutation = OPERATOR_FUNCS[name](tree, nth)
                if mutation is None:
                    tree.reset()
                    break
                patch, touched = capture_patch(work)
                if not patch.strip():
                    break
                gold = gold_for(
                    sorted(set(paths) | set(touched)),
                    questions,
                    mutation.question,
                    relabels,
                    mutation.unscored,
                )
                if mutation.question not in gold:
                    break  # the question would not even be asked
                if not clean:
                    gold = {mutation.question: "yes"}
                cases.append(
                    Case(
                        id=f"{merge.plan_id}--{name.lower()}{f'-{nth + 1}' if nth else ''}",
                        kind="mutant",
                        operator=name,
                        target=mutation.question,
                        gold=gold,
                        note=mutation.note,
                        patch=patch,
                        unscored=mutation.unscored,
                        **common,
                    )
                )
    finally:
        git("worktree", "remove", "--force", str(work), cwd=repo, check=False)
    return cases, ""


def variant_of(case: Case) -> int:
    """0 for a plan's first mutant of an operator, 1 for ``…-2`` and so on."""
    m = re.search(r"--m-[a-z-]+?-(\d+)$", case.id)
    return int(m.group(1)) - 1 if m else 0


def select(base: list[Case], pool: list[Case], targets: dict[str, int]) -> list[Case]:
    """The base cases, with every operator that has a target brought to it from *pool*.

    *pool* is in plan order. One mutant per plan comes first, then a second one
    from the same plans. A plan that joins brings its clean case along, if it
    has one, so its mutants have a counterpart.
    """
    chosen = [c for c in base if c.operator not in targets]
    for op, wanted in targets.items():
        offered = [c for c in [*base, *pool] if c.operator == op]
        offered.sort(key=variant_of)  # stable: plan order within a variant
        chosen += offered[:wanted]
    plans = {c.plan_id for c in chosen}
    have = {c.id for c in chosen}
    chosen += [c for c in pool if c.kind == "clean" and c.plan_id in plans and c.id not in have]
    return sorted(chosen, key=lambda c: c.id)


def write_cases(repo: Path, cases: list[Case], out: Path) -> None:
    for case in cases:
        d = repo / out / case.id
        d.mkdir(parents=True, exist_ok=True)
        (d / "case.json").write_text(json.dumps(case.as_json(), indent=2) + "\n", encoding="utf-8")
        if case.patch:
            (d / "mutation.patch").write_text(case.patch, encoding="utf-8")


def load_cases(repo: Path, out: Path = CASES) -> list[dict[str, Any]]:
    """Every stored case, sorted by id."""
    return sorted(
        (json.loads(p.read_text(encoding="utf-8")) for p in (repo / out).glob("*/case.json")),
        key=lambda c: c["id"],
    )


def write_test_pin(repo: Path, out: Path = CASES) -> str:
    ids = [c["id"] for c in load_cases(repo, out) if c["split"] == "test"]
    digest = calibration.test_split_hash(ids)
    pin = repo / TEST_SPLIT_PIN
    pin.parent.mkdir(parents=True, exist_ok=True)
    pin.write_text(f"{digest}  {len(ids)} test cases\n", encoding="utf-8")
    return digest


def archived_plan_ids(repo: Path) -> list[str]:
    return sorted(p.stem for p in (repo / ARCHIVE).glob("*.md"))


def build_split(
    repo: Path, split: str, order: list[Merge], base_ids: list[str], case_set: CaseSet
) -> list[Case]:
    """Every case of one split: the base plans, then the top-up."""
    questions = critic.load_questions(repo)
    targets = case_set.targets.get(split, {})
    base: list[Case] = []
    pool: list[Case] = []
    with tempfile.TemporaryDirectory(prefix="kaleta-seed-") as tmp:
        for merge in order:
            if calibration.split_of(merge.plan_id) != split:
                continue
            in_base = merge.plan_id in base_ids
            if in_base:
                cases, reason = build_plan_cases(repo, merge, questions, Path(tmp), case_set)
                if not cases:
                    print(f"skip  {merge.plan_id:45} {reason}")
                base += cases
            if targets:
                extra, _ = build_plan_cases(
                    repo, merge, questions, Path(tmp), case_set,
                    operators=list(targets), variants=True,
                )  # fmt: skip
                known = {c.id for c in base}
                pool += [c for c in extra if c.id not in known]
        git("worktree", "prune", cwd=repo, check=False)
    return select(base, pool, targets)


def summary(cases: list[dict[str, Any]]) -> list[str]:
    """Counts per split and operator: mutants, and the plans they come from."""
    lines = []
    for split in ("calib", "test"):
        mine = [c for c in cases if c["split"] == split]
        mutants = [c for c in mine if c["kind"] == "mutant"]
        lines.append(
            f"{split}: {len(mine)} cases, {len({c['plan_id'] for c in mine})} plans,"
            f" {len(mine) - len(mutants)} clean, {len(mutants)} mutants"
        )
        for op, question in OPERATORS.items():
            of_op = [c for c in mutants if c["operator"] == op]
            plans = len({c["plan_id"] for c in of_op})
            lines.append(f"  {op:18} {question:19} {len(of_op):3} mutants from {plans:2} plans")
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument(
        "--max-plans", type=int, default=30,
        help="how many of the newest usable plans form the base when case-set.toml names none",
    )  # fmt: skip
    ap.add_argument("--plan", action="append", default=[], help="show only these plans' cases")
    ap.add_argument("--dry-run", action="store_true", help="build in a scratch dir, write nothing")
    ap.add_argument("--out", default=str(CASES))
    ap.add_argument(
        "--release-test-split", action="store_true",
        help="rebuild the test split and its pin too (the questions are final)",
    )  # fmt: skip
    ap.add_argument("--reason", default="", help="why the test split changes")
    args = ap.parse_args(argv)
    if args.release_test_split and not args.reason.strip():
        print('seed_defects: --release-test-split needs --reason "<text>"', file=sys.stderr)
        return 1
    if args.plan and not args.dry_run:
        print("seed_defects: --plan shows a part of the set; add --dry-run", file=sys.stderr)
        return 1

    repo = ROOT
    out = Path(args.out)
    case_set = CaseSet.load(repo)
    merges = find_merges(repo, args.plan or archived_plan_ids(repo))
    # newest first: today's critic questions fit recent plans best
    order = sorted(merges.values(), key=lambda m: m.merged_at, reverse=True)
    base_ids = list(case_set.base_plans)
    if not base_ids:
        usable = [m for m in order if not touches_overlay(changed_paths(repo, m.base, m.head))]
        base_ids = [
            m.plan_id for m in usable
            if is_clean(repo, m, changed_paths(repo, m.base, m.head))[0]
        ][: args.max_plans]  # fmt: skip
    built: list[Case] = []
    for split in ("calib", "test") if args.release_test_split else ("calib",):
        built += build_split(repo, split, order, base_ids, case_set)
    kept = (
        []
        if args.release_test_split or args.plan
        else [c for c in load_cases(repo, out) if c["split"] == "test"]
    )
    if args.plan:
        for c in built:
            print(f"  {c.id:60} {c.target or '-':20} {c.note}")
    print("\n".join(summary([c.as_json() for c in built] + kept)))
    short = [
        f"{op} ({split}): {n} wanted, {have} built"
        for split, ops in case_set.targets.items()
        if split == "calib" or args.release_test_split
        for op, n in ops.items()
        if (have := sum(c.operator == op and c.split == split for c in built)) < n
    ]
    if short:
        print("seed_defects: below target — " + "; ".join(short))
    if args.dry_run:
        print("seed_defects: dry run — nothing written")
        return 0
    for old in load_cases(repo, out):
        if old["split"] == "calib" or args.release_test_split:
            shutil.rmtree(repo / out / old["id"])
    write_cases(repo, built, out)
    if args.release_test_split:
        digest = write_test_pin(repo, out)
        stamp = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")
        with (repo / TEST_SPLIT_LOG).open("a", encoding="utf-8") as fh:
            fh.write(f"{stamp} {digest}: {args.reason.strip()}\n")
        print(f"seed_defects: wrote the test split and {TEST_SPLIT_PIN} ({digest[:16]})")
    print(f"seed_defects: wrote {out}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
