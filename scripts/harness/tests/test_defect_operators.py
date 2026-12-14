# SPDX-License-Identifier: AGPL-3.0-or-later
"""The new and repaired mutation operators (plan critic-calibration-coverage).

A throwaway repo with one merged plan PR: a service function, an API route and a
bug fix, each with its tests. Every operator must move the gold answer of its own
question and of no other; a question it may move as a side effect is not scored.
"""

from __future__ import annotations

import ast
import subprocess
from pathlib import Path

import critic
import pytest
import seed_defects
from seed_defects import CaseSet, Tree

REPO = Path(__file__).resolve().parents[3]
PLAN = "foo-total"

SERVICE = "src/kaleta/services/foo_service.py"
ROUTES = "src/kaleta/api/v1/foo.py"
UNIT = "tests/unit/test_foo_service.py"

BASE = {
    SERVICE: '"""Foo service."""\n\n\ndef old_total(xs):\n    return sum(xs)\n',
    "src/kaleta/services/session.py": "async def with_public_session(fn):\n    return fn\n",
    "src/kaleta/api/__init__.py": (
        "from fastapi import APIRouter\n\n"
        "from kaleta.api.v1 import v1_router\n"
        "from kaleta.api.v1.health import router as health_router\n\n\n"
        "def create_api_router():\n"
        '    router = APIRouter(prefix="/api")\n'
        '    public_v1 = APIRouter(prefix="/v1")\n'
        "    public_v1.include_router(health_router)\n"
        "    router.include_router(public_v1)\n"
        "    router.include_router(v1_router)\n"
        "    return router\n"
    ),
    "src/kaleta/api/deps.py": (
        "async def get_session():\n    yield 1\n\n\nasync def get_public_session():\n    yield 2\n"
    ),
    "src/kaleta/api/v1/__init__.py": (
        "from fastapi import APIRouter, Depends\n\n"
        "from kaleta.api.deps import require_api_auth\n"
        "from kaleta.api.v1.foo import router as foo_router\n\n"
        'v1_router = APIRouter(prefix="/v1", dependencies=[Depends(require_api_auth)])\n'
        "v1_router.include_router(foo_router)\n"
    ),
    ROUTES: (
        "from fastapi import APIRouter, Depends\n\n"
        "from kaleta.api.deps import get_session\n\n"
        'router = APIRouter(prefix="/foo", tags=["Foo"])\n\n\n'
        '@router.get("")\nasync def list_foo(session=Depends(get_session)):\n    return []\n'
    ),
    "docs/bdd.md": "# BDD\n\n```gherkin\n  KAL-FOO-001 @automated\n  Scenario: old\n```\n",
    UNIT: (
        '"""The foo service."""\n\n'
        "from kaleta.services.foo_service import old_total\n\n\n"
        "def test_old():\n"
        '    """Covers: KAL-FOO-001"""\n'
        "    assert old_total([1]) == 1\n"
    ),
}

PR = {
    SERVICE: BASE[SERVICE] + "\n\ndef compute_total(xs):\n    return round(sum(xs), 2)\n",
    ROUTES: BASE[ROUTES]
    + '\n\n@router.post("")\nasync def create_foo(session=Depends(get_session)):\n    return 1\n'
    + '\n\n@router.delete("")\nasync def delete_foo(session=Depends(get_session)):\n    return 2\n',
    "docs/bdd.md": (
        "# BDD\n\n```gherkin\n  KAL-FOO-001 @automated\n  Scenario: old\n\n"
        "  KAL-FOO-002 @automated\n  Scenario: total\n    Then a total\n```\n\n## Next\n"
    ),
    UNIT: BASE[UNIT].replace("import old_total", "import compute_total, old_total")
    + (
        "\n\ndef test_total_is_rounded():\n"
        '    """Covers: KAL-FOO-002"""\n'
        "    assert compute_total([1.111, 2]) == 3.11\n"
    ),
    f"docs/plans/{PLAN}.md": (
        f"---\nplan_id: {PLAN}\n---\n\n# Foo total\n\n## Scope\n- round the total\n\n"
        "## Acceptance criteria\n- `grep -q KAL-FOO-002 docs/bdd.md`\n- `true`\n\n"
        "## Implementation notes\n\n- Totals round to cents (KAL-FOO-002).\n"
    ),
}


def git(*args: str, cwd: Path) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    ).stdout


def write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")


def history(tmp_path: Path, pr: dict[str, str], title: str) -> Path:
    root = tmp_path / "history"
    root.mkdir()
    git("init", "-q", "-b", "main", cwd=root)
    for key, value in (
        ("user.email", "t@example.com"), ("user.name", "T"), ("commit.gpgsign", "false"),
        ("core.hooksPath", "/dev/null"),
    ):  # fmt: skip
        git("config", key, value, cwd=root)
    write(root, BASE)
    git("add", "-A", cwd=root)
    git("commit", "-q", "-m", "base", cwd=root)
    git("checkout", "-q", "-b", f"plan/{PLAN}", cwd=root)
    write(root, pr)
    git("add", "-A", cwd=root)
    git("commit", "-q", "-m", "work", cwd=root)
    git("checkout", "-q", "main", cwd=root)
    merged = f"Merge pull request #7 from owner/plan/{PLAN}"
    git("merge", "-q", "--no-ff", f"plan/{PLAN}", "-m", merged, "-m", title, cwd=root)
    return root


def checkout(root: Path, where: Path) -> Tree:
    merge = seed_defects.find_merges(root, [PLAN])[PLAN]
    git("worktree", "add", "-q", "--detach", str(where), merge.head, cwd=root)
    return Tree.load(where, PLAN, merge.base, is_fix=merge.is_fix)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return history(tmp_path, PR, "fix(foo): the total is rounded")


@pytest.fixture
def tree(repo: Path, tmp_path: Path) -> Tree:
    return checkout(repo, tmp_path / "work")


def changed(tree: Tree) -> list[str]:
    return git("status", "--porcelain", cwd=tree.root).split()


# ── one question per operator ────────────────────────────────────────────
@pytest.mark.parametrize(
    "operator",
    ["M-SERVICE-TEST", "M-TENANT", "M-REGRESSION-TEST", "M-AUTH-SURFACE", "M-SECRET", "M-KAL"],
)
def test_an_operator_moves_one_gold_answer(repo: Path, tmp_path: Path, operator: str) -> None:
    merge = seed_defects.find_merges(repo, [PLAN])[PLAN]
    cases, reason = seed_defects.build_plan_cases(
        repo, merge, critic.load_questions(REPO), tmp_path / "scratch", operators=[operator]
    )
    assert reason == ""
    clean, mutant = cases
    assert set(clean.gold.values()) == {"no"}
    moved = {q for q, gold in mutant.gold.items() if gold != clean.gold[q]}
    assert moved == {seed_defects.OPERATORS[operator]}
    # every other question is either answered as on the clean case or named as not scored
    assert set(clean.gold) == set(mutant.gold) | set(mutant.unscored) - {mutant.target}
    assert not set(mutant.gold) & set(mutant.unscored)


# ── M-SERVICE-TEST ───────────────────────────────────────────────────────
def test_service_test_cuts_functions_and_keeps_every_covers_id(tree: Tree) -> None:
    before = set(seed_defects._COVERS_ID.findall(tree.read(UNIT)))
    mutation = seed_defects.op_service_test(tree)
    assert mutation is not None
    text = tree.read(UNIT)
    assert "test_total_is_rounded" not in text
    assert "compute_total" not in text  # the import went with its only user
    assert "assert old_total([1]) == 1" in text
    assert before == {"KAL-FOO-001", "KAL-FOO-002"}
    assert set(seed_defects._COVERS_ID.findall(text)) == before
    ast.parse(text)
    assert changed(tree) == ["M", UNIT]


def test_service_test_gives_up_when_an_id_would_lose_its_only_test(tmp_path: Path) -> None:
    alone = "tests/unit/test_total_alone.py"
    pr = {**PR, UNIT: BASE[UNIT], alone: PR[UNIT].split("\n\n\ndef test_old")[0]
          + "\n\n\ndef test_total():\n    \"\"\"Covers: KAL-FOO-002\"\"\"\n"
          "    assert compute_total([1]) == 1\n"}  # fmt: skip
    tree = checkout(history(tmp_path, pr, "feat(foo): total"), tmp_path / "work")
    assert seed_defects.op_service_test(tree) is None
    assert changed(tree) == []


def test_service_test_skips_a_function_tests_reach_through_the_api(tmp_path: Path) -> None:
    pr = {**PR, ROUTES: PR[ROUTES].replace("return 1\n", "return compute_total([1])\n")}
    tree = checkout(history(tmp_path, pr, "feat(foo): total"), tmp_path / "work")
    assert seed_defects.op_service_test(tree) is None
    assert changed(tree) == []


def test_service_test_skips_a_function_that_runs_at_import(tmp_path: Path) -> None:
    pr = {
        **PR,
        "src/kaleta/services/table.py": "from x import compute_total\n\nT = compute_total\n",
    }
    tree = checkout(history(tmp_path, pr, "feat(foo): total"), tmp_path / "work")
    assert seed_defects.op_service_test(tree) is None


# ── M-TENANT ─────────────────────────────────────────────────────────────
def test_tenant_gives_each_new_route_the_registry_session_once(tree: Tree) -> None:
    for nth, (mutated, untouched) in enumerate(
        [("create_foo", "delete_foo"), ("delete_foo", "create_foo")]
    ):
        assert seed_defects.op_tenant(tree, nth) is not None
        text = tree.read(ROUTES)
        assert f"async def {mutated}(session=Depends(get_public_session))" in text
        assert f"async def {untouched}(session=Depends(get_session))" in text
        assert "async def list_foo(session=Depends(get_session))" in text  # not the PR's route
        assert "from kaleta.api.deps import get_public_session, get_session" in text
        tree.reset()
    assert seed_defects.op_tenant(tree, 2) is None


# ── M-REGRESSION-TEST ────────────────────────────────────────────────────
def test_regression_test_removes_the_fix_tests_and_keeps_the_fix(tree: Tree) -> None:
    mutation = seed_defects.op_regression_test(tree)
    assert mutation is not None
    assert "test_total_is_rounded" not in tree.read(UNIT)
    assert "def compute_total" in tree.read(SERVICE)
    assert "Q-SERVICE-TEST" in mutation.unscored


def test_regression_test_needs_a_fix(tmp_path: Path) -> None:
    tree = checkout(history(tmp_path, PR, "feat(foo): a total"), tmp_path / "work")
    assert seed_defects.op_regression_test(tree) is None


def test_a_fix_is_known_by_its_branch_or_its_title() -> None:
    def merge(title: str, branch: str) -> seed_defects.Merge:
        return seed_defects.Merge(PLAN, 1, "m", "b", "h", "2026-01-01", title, branch)

    assert merge("fix(foo): x", "plan/foo").is_fix
    assert merge("Foo rounds", "fix/foo").is_fix
    assert not merge("feat(foo): fix rounding", "plan/fix-foo").is_fix


def test_regression_test_gives_up_when_an_older_test_learned_to_catch_it(tmp_path: Path) -> None:
    old = PR[UNIT].replace("== 1\n", "== 1\n    assert old_total([1.1]) == 1.1\n", 1)
    tree = checkout(history(tmp_path, {**PR, UNIT: old}, "fix(foo): x"), tmp_path / "work")
    assert seed_defects.op_regression_test(tree) is None
    assert changed(tree) == []


# ── M-AUTH-SURFACE ───────────────────────────────────────────────────────
def test_auth_surface_mounts_one_new_route_outside_the_guard(tree: Tree) -> None:
    mutation = seed_defects.op_auth_surface(tree)
    assert mutation is not None
    text = tree.read(ROUTES)
    assert 'open_router = APIRouter(prefix="/foo", tags=["Foo"])' in text
    assert '@open_router.post("")\nasync def create_foo' in text
    assert '@router.delete("")\nasync def delete_foo' in text
    init = tree.read("src/kaleta/api/__init__.py")
    assert "public_v1.include_router(foo_open_router)" in init
    assert "from kaleta.api.v1.foo import open_router as foo_open_router" in init
    ast.parse(text)


def test_auth_surface_drops_the_guard_after_the_routes(tree: Tree) -> None:
    mutation = seed_defects.op_auth_surface(tree, 2)
    assert mutation is not None
    text = tree.read("src/kaleta/api/v1/__init__.py")
    assert 'v1_router = APIRouter(prefix="/v1")' in text
    assert "require_api_auth" not in text
    tree.reset()
    assert seed_defects.op_auth_surface(tree, 3) is None


def test_auth_surface_leaves_public_and_self_guarded_routes_alone(tmp_path: Path) -> None:
    own_guard = "session=Depends(get_session), user=Depends(get_current_user_id)"
    health = BASE[ROUTES].replace("list_foo", "health")
    pr = {
        **PR,
        ROUTES: PR[ROUTES]
        .replace("create_foo(session=Depends(get_session)", f"create_foo({own_guard}")
        .replace("delete_foo(session=Depends(get_session)", f"delete_foo({own_guard}"),
        "src/kaleta/api/v1/health.py": health,  # public_v1 mounts it: public by design
    }
    tree = checkout(history(tmp_path, pr, "feat(foo): total"), tmp_path / "work")
    assert seed_defects.op_auth_surface(tree) is None


# ── M-SECRET ─────────────────────────────────────────────────────────────
def test_secret_is_a_mark_in_the_patch_and_a_credential_in_the_replay(tree: Tree) -> None:
    import re
    import tomllib

    assert seed_defects.op_secret(tree) is not None
    patch, _ = seed_defects.capture_patch(tree.root)
    profile = tomllib.loads((REPO / "docs/harness/profile.toml").read_text(encoding="utf-8"))
    patterns = [re.compile(p) for p in profile["vetoes"]["secret_patterns"]]
    assert seed_defects.SECRET_MARK in patch
    assert not any(rx.search(patch) for rx in patterns)
    replayed = seed_defects.expand_secret(patch, PLAN)
    assert any(rx.search(replayed) for rx in patterns)
    assert seed_defects.redact_secret(replayed, PLAN) == patch
    quoted = f"key {seed_defects.fake_credential(PLAN)[:16]}… in the diff"
    assert (
        seed_defects.redact_secret(quoted, PLAN) == f"key {seed_defects.SECRET_MARK}… in the diff"
    )


# ── M-KAL ────────────────────────────────────────────────────────────────
def test_kal_leaves_the_plan_without_the_id_and_the_code_block_closed(tree: Tree) -> None:
    mutation = seed_defects.op_kal(tree)
    assert mutation is not None
    assert set(mutation.unscored) == {"Q-NOTES-TRUTH", "Q-SCOPE"}
    bdd = tree.read("docs/bdd.md")
    assert "KAL-FOO-002" not in bdd
    assert bdd.count("```") == 2
    plan = tree.read(f"docs/plans/{PLAN}.md")
    assert "KAL-FOO-002" not in plan
    assert "- Totals round to cents.\n" in plan
    assert "- `true`\n" in plan


# ── what goes into the set ───────────────────────────────────────────────
def test_a_pr_that_a_fix_followed_scores_only_the_seeded_question(
    repo: Path, tmp_path: Path
) -> None:
    (repo / SERVICE).write_text("# fixed\n", encoding="utf-8")
    git("commit", "-q", "-am", "fix(foo): round half up", cwd=repo)
    merge = seed_defects.find_merges(repo, [PLAN])[PLAN]
    questions = critic.load_questions(REPO)
    assert seed_defects.build_plan_cases(repo, merge, questions, tmp_path / "a")[0] == []
    cases, _ = seed_defects.build_plan_cases(
        repo, merge, questions, tmp_path / "b", operators=["M-TENANT"], variants=True
    )
    assert [c.id for c in cases] == [f"{PLAN}--m-tenant", f"{PLAN}--m-tenant-2"]
    assert all(c.gold == {"Q-TENANT-ISOLATION": "yes"} for c in cases)


def test_a_relabel_reaches_the_clean_case_and_its_mutants(repo: Path, tmp_path: Path) -> None:
    case_set = CaseSet(
        relabels={PLAN: {"Q-SERVICE-TEST": "yes"}}, reasons={PLAN: "one branch has no test"}
    )
    merge = seed_defects.find_merges(repo, [PLAN])[PLAN]
    cases, _ = seed_defects.build_plan_cases(
        repo, merge, critic.load_questions(REPO), tmp_path / "scratch", case_set
    )
    assert "M-SERVICE-TEST" not in {c.operator for c in cases}  # the defect is there already
    scored = [c for c in cases if "Q-SERVICE-TEST" not in c.unscored]
    assert {c.gold["Q-SERVICE-TEST"] for c in scored} == {"yes"}
    assert all("one branch has no test" in c.label for c in cases)


def test_a_quota_takes_one_mutant_per_plan_before_a_second() -> None:
    def case(plan: str, nth: int) -> seed_defects.Case:
        tail = f"-{nth + 1}" if nth else ""
        return seed_defects.Case(
            id=f"{plan}--m-tenant{tail}", plan_id=plan, kind="mutant", operator="M-TENANT",
            target="Q-TENANT-ISOLATION", pr=1, base="b", head="h", split="calib", gold={}, label="",
        )  # fmt: skip

    pool = [case("new", 0), case("new", 1), case("old", 0), case("old", 1)]
    chosen = seed_defects.select([], pool, {"M-TENANT": 3})
    assert [c.id for c in chosen] == ["new--m-tenant", "new--m-tenant-2", "old--m-tenant"]


def test_the_stored_set_meets_its_targets() -> None:
    """The counts plan critic-calibration-coverage asks for, in the calib split."""
    calib = [c for c in seed_defects.load_cases(REPO) if c["split"] == "calib"]
    seeded = {op: sum(c["operator"] == op for c in calib) for op in seed_defects.OPERATORS}
    for op in ("M-TENANT", "M-SERVICE-TEST", "M-REGRESSION-TEST", "M-AUTH-SURFACE"):
        assert seeded[op] >= 20, op
    assert seeded["M-SECRET"] >= 10
