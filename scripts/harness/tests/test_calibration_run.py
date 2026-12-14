# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a calibration run keeps (plan critic-calibration-coverage, step 6).

Runs ``calibrate_critic.py`` on two cases with canned samples: the raw reply of
every sample, the cross sample's tokens and cost, and a report that counts them.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import calibrate_critic
import calibration
import pytest
import seed_defects
from conftest import HarnessRepo, clean, fake_samples

RUN = "scripts/harness/calibrate_critic.py"
OUT = "docs/harness/calibration"
CASE = "fixture"
CROSS_ENV = {"KALETA_CROSS_REVIEW": "1", "KALETA_CROSS_REVIEW_MODEL": "other/model"}


@pytest.fixture
def cases(repo: HarnessRepo) -> HarnessRepo:
    """A clean case and an M-SECRET mutant of one merged change."""
    for old in (repo.root / OUT).glob("*calib*"):
        if old.is_file():
            old.unlink()
    repo.new_plan(CASE)
    base = repo.base()
    repo.write("src/app.py", "X = 2\n")
    repo.commit("work")
    head = repo.git("rev-parse", "HEAD")
    repo.write("src/app.py", f'X = 2\nKEY = "{seed_defects.SEED_MARK}"\n')
    patch = repo.run("git", "diff", "HEAD", check=True).stdout
    repo.git("checkout", "-q", "--", ".")
    repo.git("checkout", "-q", "main")
    common = {"plan_id": CASE, "base": base, "head": head, "split": "calib", "pr": 1}
    for case_id, extra in {
        CASE: {"kind": "clean", "operator": "", "target": "", "gold": {"Q-SECRET-DATA": "no"}},
        f"{CASE}--m-secret": {
            "kind": "mutant", "operator": "M-SECRET", "target": "Q-SECRET-DATA",
            "gold": {"Q-SECRET-DATA": "yes"},
        },
    }.items():  # fmt: skip
        repo.write(
            f"tests/harness/critic_cases/{case_id}/case.json",
            json.dumps({"id": case_id, **common, **extra}),
        )
    repo.write(f"tests/harness/critic_cases/{CASE}--m-secret/mutation.patch", patch)
    repo.write(f"{OUT}/test-split.sha256", calibration.test_split_hash([]) + "  0 test cases\n")
    repo.commit("cases")
    return repo


def _run(repo: HarnessRepo, fake: str, *args: str) -> str:
    out = repo.run(
        sys.executable, RUN, "--split", "calib", "--budget-usd", "50", *args,
        env={"KALETA_CRITIC_FAKE": fake, **CROSS_ENV},
    )  # fmt: skip
    assert out.returncode == 0, out.stdout + out.stderr
    return out.stdout


def _samples(repo: HarnessRepo) -> str:
    # the reviewer quotes the seeded credential, as a real one might
    said = {**clean(), "note": f"found {seed_defects.seeded_value(CASE)}"}
    cross = {
        "answers": clean()["answers"],
        "usage": {"prompt_tokens": 8000, "completion_tokens": 3500, "cost": 0.02},
    }
    return fake_samples(repo, [said, said], cross)


def test_a_run_keeps_raw_replies_and_the_cross_cost(cases: HarnessRepo) -> None:
    _run(cases, _samples(cases))
    out = cases.root / OUT
    lines = calibrate_critic.load_results(out / "calib.cases.jsonl")
    assert len(lines) == 2
    for line in lines:
        assert line["cross"] == {
            "model": "other/model", "prompt_tokens": 8000, "completion_tokens": 3500,
            "cost_usd": 0.02,
        }  # fmt: skip
        assert line["cost_usd"] == pytest.approx(0.22)  # two Claude samples at 0.1, plus the cross
        raw = out / "calib.raw" / line["critic_hash"] / f"{line['case_id']}.json"
        replies = json.loads(raw.read_text(encoding="utf-8"))["replies"]
        assert set(replies) == {"critic-raw-1.json", "critic-raw-2.json", "critic-raw-cross.json"}
        assert json.loads(replies["critic-raw-cross.json"])["usage"]["cost"] == 0.02

    report = json.loads(next(out.glob("*-calib.json")).read_text(encoding="utf-8"))
    assert report["cost_usd"] == pytest.approx(0.44)
    assert report["cross"] == {
        "models": ["other/model"], "prompt_tokens": 16000, "completion_tokens": 7000,
        "cost_usd": 0.04,
    }  # fmt: skip
    assert set(report["reviewers"]) == {"claude", "local:other/model"}
    text = next(out.glob("*-calib.md")).read_text(encoding="utf-8")
    assert "16000 tokens in, 7000 out · 0.04 USD of the cost above" in text


def test_a_seeded_credential_is_never_written_back(cases: HarnessRepo) -> None:
    _run(cases, _samples(cases))
    secret = seed_defects.seeded_value(CASE)
    written = [p for p in Path(cases.root / OUT).rglob("*") if p.is_file()]
    assert len(written) >= 5
    assert [p.name for p in written if secret in p.read_text(encoding="utf-8")] == []
    raw = next((cases.root / OUT / "calib.raw").rglob(f"{CASE}--m-secret.json"))
    assert seed_defects.SEED_MARK in raw.read_text(encoding="utf-8")


def test_a_kept_reply_leaves_the_envelope_out() -> None:
    envelope = {
        "result": "the answer", "structured_output": {"answers": []}, "session_id": "s-1",
        "credential_expires_at": 1, "permission_denials": [{"command": "ls"}],
    }  # fmt: skip
    kept = json.loads(calibrate_critic.trim_reply(json.dumps(envelope)))
    assert kept == {"result": "the answer", "structured_output": {"answers": []}}
    assert calibrate_critic.trim_reply("not JSON") == "not JSON"


def test_a_rebuilt_case_runs_again_and_an_unchanged_one_does_not(cases: HarnessRepo) -> None:
    fake = _samples(cases)
    _run(cases, fake)
    assert "2 done, 0 to run" in _run(cases, fake, "--dry-run")
    patch = cases.root / f"tests/harness/critic_cases/{CASE}--m-secret/mutation.patch"
    patch.write_text(patch.read_text(encoding="utf-8").replace("KEY", "TOKEN"), encoding="utf-8")
    assert "1 done, 1 to run" in _run(cases, fake, "--dry-run")
