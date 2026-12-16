# SPDX-License-Identifier: AGPL-3.0-or-later
"""A canary targets ``canary-base`` and nothing else (plan review-canary).

The guard runs before anything touches git or GitHub, so a canary can never
be opened against ``main`` — nor scored on a PR whose base is not
``canary-base``.
"""

from __future__ import annotations

import json
from pathlib import Path

import canary
import pytest


def _no_calls(*args: str, **_: object) -> str:
    raise AssertionError(f"nothing may run before the base is checked: {args}")


@pytest.mark.parametrize("base", ["main", "master", "release", "canary-base-2", ""])
def test_any_base_but_canary_base_is_refused(base: str) -> None:
    with pytest.raises(canary.CanaryError, match="refusing base"):
        canary.check_base(base)


def test_canary_base_is_accepted() -> None:
    assert canary.check_base("canary-base") == "canary-base"


def test_open_against_main_is_refused_before_any_command(tmp_path: Path) -> None:
    with pytest.raises(canary.CanaryError, match="refusing base 'main'"):
        canary.open_canary(tmp_path, base="main", runner=_no_calls)


def test_the_command_line_refuses_main(capsys: pytest.CaptureFixture[str]) -> None:
    assert canary.main(["open", "--base", "main"]) == 1
    assert "refusing base 'main'" in capsys.readouterr().err


def test_scoring_a_pr_into_main_is_refused(tmp_path: Path) -> None:
    (tmp_path / canary.PENDING).mkdir(parents=True)
    (tmp_path / canary.PENDING / "7.json").write_text(
        json.dumps({"pr": 7, "plan_id": "p", "question": "Q", "operator": "M", "defects": []})
    )
    calls: list[tuple[str, ...]] = []

    def runner(*args: str, **_: object) -> str:
        calls.append(args)
        if args[-1].endswith("pulls/7"):
            return json.dumps({"created_at": "2026-12-01T00:00:00Z", "base": {"ref": "main"}})
        return "[]"

    with pytest.raises(canary.CanaryError, match="refusing base 'main'"):
        canary.score_pr(tmp_path, 7, runner)
    assert not any(args[:3] == ("gh", "pr", "close") for args in calls)
    assert not (tmp_path / canary.LOG).exists()


def test_a_second_canary_waits_for_the_first_to_be_scored(tmp_path: Path) -> None:
    (tmp_path / canary.PENDING).mkdir(parents=True)
    (tmp_path / canary.PENDING / "9.json").write_text(json.dumps({"pr": 9}))
    with pytest.raises(canary.CanaryError, match="#9 is not scored yet"):
        canary.open_canary(tmp_path, runner=_no_calls)
