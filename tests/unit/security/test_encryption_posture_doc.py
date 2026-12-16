# SPDX-License-Identifier: AGPL-3.0-or-later
"""The encryption posture study keeps its shape, its sources and its wording.

``docs/security/encryption-posture.md`` is the record behind the hosted tier's
privacy promise (plan ``encryption-posture-research``). These tests check its
structure, not its prose: the sections, a complete adversary table, a verdict
and a reopen condition per option, every cited link listed under Sources, and
no claim that Kaleta is zero-knowledge or end-to-end encrypted.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs" / "security" / "encryption-posture.md"
PRIVACY = ROOT / "docs" / "privacy.md"

SECTIONS = ["Summary", "Baseline", "Adversaries", "Options", "Wording", "Sources"]
ADVERSARIES = [
    "Database or backup leak",
    "Valkey dump",
    "Honest-but-curious operator",
    "Operator under a legal order",
    "Operator who modifies server code",
    "Cloud provider",
    "Network attacker or ingress log",
    "XSS in the app",
]
COLUMNS = [
    "Today",
    "Client key share",
    "Posture 2",
    "Web E2EE",
    "TEE",
    "Ciphertext computing",
]
OPTIONS = [
    "Client key share",
    "Posture 2: operator-held KMS key",
    "Web end-to-end encryption",
    "Confidential computing",
    "Computing over ciphertext",
    "Browser-side labels and local-first",
]
CLAIMS = ("zero-knowledge", "end-to-end encrypted")
NEGATION = re.compile(r"\b(not|never|no)\b", re.IGNORECASE)
VERDICT = re.compile(r"(protected|exposed|partial|not applicable)\b")
URL = re.compile(r"https?://[^\s)>\]]+")


def _text() -> str:
    return DOC.read_text(encoding="utf-8")


def _section(text: str, name: str) -> str:
    match = re.search(rf"^## {re.escape(name)}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if match is None:
        pytest.fail(f"section '## {name}' is missing")
    return match.group(1)


def _cells(row: str) -> list[str]:
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def test_sections_are_present_in_order() -> None:
    assert re.findall(r"^## (.+)$", _text(), re.M) == SECTIONS


def test_adversary_table_is_complete() -> None:
    rows = [line for line in _section(_text(), "Adversaries").splitlines() if line.startswith("|")]
    header, separator, *body = rows
    assert _cells(header) == ["Adversary", *COLUMNS]
    assert set(_cells(separator)) == {"---"}
    assert [_cells(row)[0] for row in body] == ADVERSARIES
    for row in body:
        cells = _cells(row)
        assert len(cells) == len(COLUMNS) + 1, row
        assert all(cells), f"empty cell in: {row}"
        assert all(re.match(VERDICT, cell) for cell in cells[1:]), row


def test_every_option_has_one_verdict_and_one_reopen_condition() -> None:
    options = _section(_text(), "Options")
    blocks = re.split(r"^### ", options, flags=re.M)[1:]
    assert [block.splitlines()[0] for block in blocks] == OPTIONS
    for block in blocks:
        title = block.splitlines()[0]
        assert block.count("**Verdict:**") == 1, title
        assert block.count("**Reopen when:**") == 1, title


def test_every_cited_link_is_listed_under_sources() -> None:
    text = _text()
    body = text.split("\n## Sources\n")[0]
    listed = set(URL.findall(_section(text, "Sources")))
    cited = set(URL.findall(body))
    assert cited, "the study cites no sources"
    assert cited <= listed, sorted(cited - listed)


@pytest.mark.parametrize("path", [DOC, PRIVACY], ids=["encryption-posture", "privacy"])
def test_no_unqualified_zero_knowledge_or_e2ee_claim(path: Path) -> None:
    prose = " ".join(URL.sub("", path.read_text(encoding="utf-8")).split())
    sentences = re.split(r"(?<=[.!?;])\s+", prose)
    offending = [
        sentence
        for sentence in sentences
        if any(claim in sentence.lower() for claim in CLAIMS) and not NEGATION.search(sentence)
    ]
    assert offending == []
