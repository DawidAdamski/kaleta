# SPDX-License-Identifier: AGPL-3.0-or-later
"""The gate checks the frontend: the script, the green-washing rules, the forced e2e run."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import gate_log
import judge
import pytest
from conftest import REPO, HarnessRepo, approve

CHECKS = ["generate:check", "typecheck", "lint", "format:check", "test"]
RULES = {g["id"]: g for g in judge.load_profile(REPO).raw["green_washing"]}

# Logs its arguments. A check waits until all five have started, so this
# finishes only when they run at the same time.
NPM_STUB = """#!/bin/bash
echo "$*" >> "$STUB_DIR/calls"
[ "$1" = run ] || exit 0
touch "$STUB_DIR/started-$2"
for _ in $(seq 100); do
  set -- "$1" "$2" "$STUB_DIR"/started-*
  [ $# -eq 7 ] && break
  sleep 0.1
done
[ $# -eq 7 ] || { echo "checks did not overlap"; exit 1; }
echo "output of $2"
[ "$2" != "$FAILING" ]
"""


def _run(
    tmp_path: Path, *args: str, npm: bool = True, failing: str = ""
) -> subprocess.CompletedProcess[str]:
    script = tmp_path / "scripts" / "harness" / "web_checks.sh"
    script.parent.mkdir(parents=True)
    shutil.copy2(REPO / "scripts/harness/web_checks.sh", script)
    (tmp_path / "web").mkdir()
    tools = tmp_path / "bin"
    tools.mkdir()
    # Only these are on the PATH, so the machine's own Node cannot help.
    for name in ("dirname", "mktemp", "rm", "cat", "touch", "seq", "sleep"):
        found = shutil.which(name)
        assert found is not None
        (tools / name).symlink_to(found)
    stubs = {"node": "#!/bin/bash\n"} | ({"npm": NPM_STUB} if npm else {})
    for name, text in stubs.items():
        (tools / name).write_text(text, encoding="utf-8")
        (tools / name).chmod(0o755)
    bash = shutil.which("bash")
    assert bash is not None
    env = {"PATH": str(tools), "STUB_DIR": str(tmp_path), "FAILING": failing}
    return subprocess.run(
        [bash, str(script), *args], capture_output=True, text=True, env=env, check=False
    )


def test_installs_from_the_lockfile_then_runs_every_check_at_the_same_time(tmp_path: Path) -> None:
    out = _run(tmp_path)
    assert out.returncode == 0, out.stdout + out.stderr
    calls = (tmp_path / "calls").read_text(encoding="utf-8").splitlines()
    assert calls[0].startswith("ci ")
    assert sorted(calls[1:]) == sorted(f"run {check}" for check in CHECKS)


@pytest.mark.parametrize("failing", CHECKS)
def test_any_failing_check_fails_the_run_and_shows_its_output(tmp_path: Path, failing: str) -> None:
    out = _run(tmp_path, failing=failing)
    assert out.returncode == 1
    assert f"output of {failing}" in out.stdout
    assert out.stdout.count("output of") == 1
    assert out.stderr.strip() == f"web/ checks failed: {failing}"


@pytest.mark.parametrize("args", [(), ("--tools",)])
def test_missing_node_tools_fail_with_a_hint(tmp_path: Path, args: tuple[str, ...]) -> None:
    out = _run(tmp_path, *args, npm=False)
    assert out.returncode == 1
    assert "npm is missing" in out.stderr
    assert "Install Node.js" in out.stderr


@pytest.mark.parametrize(
    ("rule", "line"),
    [
        ("ts-skipped-test", "  it.skip('shows the tags', () => {"),
        ("ts-skipped-test", "describe.only('the shell', () => {"),
        ("ts-skipped-test", "test.concurrent.skip('x', async () => {"),
        ("ts-skipped-test", "it.skipIf(process.env.CI)('x', () => {"),
        ("ts-skipped-test", "it.todo('signs out')"),
        ("ts-skipped-test", "it.fails('x', () => {"),
        ("ts-skipped-test", "it('x', { skip: true }, () => {"),
        ("ts-skipped-test", "  context.skip()"),
        ("ts-skipped-test", "xit('x', () => {"),
        ("ts-type-escape", "// @ts-ignore"),
        ("ts-type-escape", "// @ts-expect-error the types are wrong"),
        ("ts-type-escape", "// @ts-nocheck"),
        ("ts-type-escape", "const row = value as any;"),
        ("ts-type-escape", "const row = value as any as Row;"),
        ("eslint-disable", "// eslint-disable-next-line vue/no-v-html"),
        ("eslint-disable", "<!-- eslint-disable vue/no-v-html -->"),
        ("eslint-disable", "/* eslint complexity: off */"),
    ],
)
def test_typescript_green_washing_is_recognised(rule: str, line: str) -> None:
    assert [i for i, g in RULES.items() if _applies(g) and re.search(g["pattern"], line)] == [rule]


@pytest.mark.parametrize(
    "line",
    [
        "it('skips the empty rows', () => {",
        "const only = rows.filter((row) => row.skip);",
        "import eslint from '@eslint/js';",
        "const many = value as many;",
    ],
)
def test_ordinary_typescript_is_not_green_washing(line: str) -> None:
    assert not [i for i, g in RULES.items() if _applies(g) and re.search(g["pattern"], line)]


def _applies(rule: dict) -> bool:
    return rule["lines"] == "added" and rule["paths"] in (["*"], ["web/*"])


def _gate_record(repo: HarnessRepo, path: str, text: str) -> dict:
    repo.new_plan()
    repo.write(path, text)
    repo.commit("work")
    approve(repo)
    repo.gate()
    (rec,) = [r for r in gate_log.records(repo.root, "fixture") if r["kind"] == "gate"]
    return rec


@pytest.mark.parametrize(
    ("path", "cmd"),
    [
        ("web/src/App.vue", "./scripts/verify.sh --e2e"),
        ("src/kaleta/views/tags.py", "./scripts/verify.sh --e2e"),
        ("src/app.py", "./scripts/verify.sh"),
    ],
)
def test_a_frontend_change_forces_the_end_to_end_run(
    repo: HarnessRepo, path: str, cmd: str
) -> None:
    rec = _gate_record(repo, path, "changed\n")
    assert [c["cmd"] for c in rec["inputs"]["checks"] if c["kind"] == "verify"] == [cmd]


def test_a_skipped_frontend_test_blocks_the_gate(repo: HarnessRepo) -> None:
    rec = _gate_record(repo, "web/tests/tags.test.ts", "it.skip('x', () => {});\n")
    assert rec["outcome"] == "block"
    assert [r["code"] for r in rec["decision"]["reasons"]] == ["green_washing.ts-skipped-test"]


def test_the_generated_client_is_not_judged(repo: HarnessRepo) -> None:
    rec = _gate_record(repo, "web/src/generated/api.d.ts", "// eslint-disable\n")
    assert rec["inputs"]["green_washing"] == []
