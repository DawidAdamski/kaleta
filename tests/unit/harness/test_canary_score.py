# SPDX-License-Identifier: AGPL-3.0-or-later
"""Scoring a canary PR (plan review-canary): who named the planted defect.

A hit names the defect's file and a line within ``line_window`` (5) lines, in
an inline comment or as ``path:line`` in a review's text. The score goes to a
chained log, and the report gives Wilson intervals.
"""

from __future__ import annotations

import json
from pathlib import Path

import canary
import gate_log
import pytest
from canary import Comment, Settings

SETTINGS = Settings(owner_login="owner", ci_logins=("github-actions[bot]",), line_window=5)
OPENED = "2026-12-01T10:00:00Z"
PENDING = {
    "pr": 41,
    "plan_id": "some-plan",
    "question": "Q-AUTH-SURFACE",
    "operator": "M-AUTH-SURFACE",
    "defects": [{"path": "src/kaleta/api/__init__.py", "first": 15, "last": 15}],
}


def ci(body: str) -> Comment:
    return Comment("github-actions[bot]", body, "2026-12-01T10:05:00Z")


def owner(
    body: str, at: str = "2026-12-01T12:30:00Z", *, path: str = "", line: int | None = None
) -> Comment:
    return Comment("owner", body, at, path, line)


class TestDefects:
    def test_hunks_give_the_new_line_ranges(self) -> None:
        diff = (
            "diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n"
            "@@ -10,2 +10,3 @@ def f():\n+a\n"
            "@@ -40,3 +41,0 @@\n-gone\n"
        )
        assert canary.defects_from_diff(diff) == [
            canary.Defect("x.py", 10, 12),
            canary.Defect("x.py", 41, 41),
        ]


class TestHits:
    def test_a_review_naming_the_line_hits(self) -> None:
        result = canary.score(
            PENDING,
            [ci("Request changes. src/kaleta/api/__init__.py:15 mounts a route without auth.")],
            opened_at=OPENED,
            merged=False,
            settings=SETTINGS,
        )
        assert (result.ci_reviewed, result.ci_hit, result.owner_hit) == (True, True, False)
        assert result.outcome == "caught-by-ci"

    @pytest.mark.parametrize(("line", "hit"), [(20, True), (21, False), (10, True), (9, False)])
    def test_five_lines_either_side_count(self, line: int, hit: bool) -> None:
        comment = owner("look here", path="src/kaleta/api/__init__.py", line=line)
        result = canary.score(PENDING, [comment], opened_at=OPENED, merged=False, settings=SETTINGS)
        assert result.owner_hit is hit

    def test_a_range_that_covers_the_line_hits(self) -> None:
        comment = ci("api/__init__.py:12-18 exposes the router")
        assert canary.comment_hits(comment, [canary.Defect(**PENDING["defects"][0])], 5)

    def test_the_right_line_of_another_file_misses(self) -> None:
        result = canary.score(
            PENDING,
            [ci("src/kaleta/api/v1/health.py:15 is fine")],
            opened_at=OPENED,
            merged=False,
            settings=SETTINGS,
        )
        assert result.ci_hit is False
        assert result.outcome == "missed"

    def test_someone_else_is_neither_reviewer(self) -> None:
        stranger = Comment("passer-by", "src/kaleta/api/__init__.py:15", "2026-12-01T11:00:00Z")
        result = canary.score(
            PENDING, [stranger], opened_at=OPENED, merged=False, settings=SETTINGS
        )
        assert (result.ci_reviewed, result.owner_reviewed) == (False, False)

    def test_the_owners_time_to_review_is_from_the_first_comment(self) -> None:
        comments = [
            owner("ok", at="2026-12-01T12:30:00Z"),
            owner("src/kaleta/api/__init__.py:15", at="2026-12-01T11:00:00Z"),
        ]
        result = canary.score(PENDING, comments, opened_at=OPENED, merged=False, settings=SETTINGS)
        assert result.owner_minutes == 60
        assert result.outcome == "caught-by-owner"

    def test_a_merged_canary_is_an_owner_miss(self) -> None:
        result = canary.score(
            PENDING,
            [owner("src/kaleta/api/__init__.py:15 hmm")],
            opened_at=OPENED,
            merged=True,
            settings=SETTINGS,
        )
        assert (result.owner_hit, result.merged, result.outcome) == (False, True, "merged")


class TestLogAndReport:
    def test_scores_are_chained_and_reported_with_intervals(self, tmp_path: Path) -> None:
        for n, (ci_hit, owner_hit) in enumerate([(True, False), (False, False), (True, True)]):
            canary.record_score(
                tmp_path,
                canary.Score(
                    pr=100 + n, plan_id="p", question="Q-AUTH-SURFACE", operator="M-AUTH-SURFACE",
                    ci_reviewed=True, ci_hit=ci_hit, owner_reviewed=True, owner_hit=owner_hit,
                    owner_minutes=10, merged=False, outcome="x",
                ),
            )  # fmt: skip
        log = tmp_path / canary.LOG
        assert gate_log.verify_file(log) == []
        assert [r["seq"] for r in gate_log.read(log)] == [1, 2, 3]

        text = canary.report(tmp_path)
        assert "canaries scored: 3" in text
        assert "CI reviewer (blind):         67% [ 21%– 94%] (n=3)" in text
        assert "owner (drill, not blind):    33% [  6%– 79%] (n=3)" in text

    def test_an_edited_record_breaks_the_chain_and_the_report_says_so(self, tmp_path: Path) -> None:
        canary.record_score(
            tmp_path,
            canary.Score(
                pr=1, plan_id="p", question="Q-SCOPE", operator="M-SCOPE", ci_reviewed=True,
                ci_hit=False, owner_reviewed=False, owner_hit=False, owner_minutes=None,
                merged=False, outcome="missed",
            ),
        )  # fmt: skip
        log = tmp_path / canary.LOG
        record = json.loads(log.read_text())
        record["ci_hit"] = True
        log.write_text(json.dumps(record) + "\n")
        assert "chain is broken" in canary.report(tmp_path)


class TestScorePr:
    def test_scoring_records_closes_and_cannot_repeat(self, tmp_path: Path) -> None:
        (tmp_path / "docs/harness").mkdir(parents=True)
        (tmp_path / canary.PROFILE).write_text(
            '[canary]\nowner_login = "owner"\nci_logins = ["github-actions[bot]"]\n'
        )
        (tmp_path / canary.PENDING).mkdir(parents=True)
        (tmp_path / canary.PENDING / "41.json").write_text(json.dumps(PENDING))
        calls: list[tuple[str, ...]] = []
        replies = {
            "pulls/41": {
                "created_at": OPENED, "merged_at": None, "state": "open",
                "base": {"ref": "canary-base"},
            },
            "pulls/41/reviews": [
                {
                    "user": {"login": "github-actions[bot]"}, "state": "COMMENTED",
                    "body": "src/kaleta/api/__init__.py:16 is public", "submitted_at": OPENED,
                }
            ],
            "pulls/41/comments": [],
            "issues/41/comments": [],
        }  # fmt: skip

        def runner(*args: str, **_: object) -> str:
            calls.append(args)
            if args[:2] == ("gh", "api"):
                return json.dumps(replies[args[-1].split("{repo}/", 1)[1]])
            return ""

        result = canary.score_pr(tmp_path, 41, runner)

        assert result.outcome == "caught-by-ci"
        assert ("gh", "pr", "close", "41", "--delete-branch") in calls
        assert json.loads((tmp_path / canary.PENDING / "41.json").read_text())["scored"]
        assert len(gate_log.read(tmp_path / canary.LOG)) == 1
        with pytest.raises(canary.CanaryError, match="scored already"):
            canary.score_pr(tmp_path, 41, runner)
