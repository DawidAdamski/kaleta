# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every subagent definition ends with the shared return report.

The orchestrator reads each subagent's last message in one shape (AGENTS.md,
"Available Subagents"). A new definition copied without the section would
hand back a report of its own design; this test catches that.
"""

from __future__ import annotations

from pathlib import Path

import pytest

AGENTS = Path(__file__).resolve().parents[2] / ".claude" / "agents"

#: The fields of the return report, in order.
FIELDS = (
    "BOTTOM LINE:",
    "DECISION NEEDED:",
    "FINDINGS",
    "ASSESSMENT",
    "DECISIONS I MADE",
    "NOT DONE",
    "HOW VERIFIED:",
    "ARTIFACTS:",
    "NEXT ACTIONS",
)


def _definitions() -> list[Path]:
    return sorted(AGENTS.glob("*.md"))


def test_the_agents_folder_is_found() -> None:
    """A wrong path would make every check below pass on nothing."""
    assert len(_definitions()) >= 10


@pytest.mark.parametrize("path", _definitions(), ids=lambda p: p.stem)
def test_each_definition_ends_with_the_return_report(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert "\n## Return report\n" in text
    section = text.split("\n## Return report\n", 1)[1]
    assert "\n## " not in section, "the return report must be the last section"
    assert "```" in section, "the template is a fenced block"
    template = section.split("```", 2)[1]
    lines = template.splitlines()
    positions = [
        next((i for i, line in enumerate(lines) if line.startswith(field)), -1) for field in FIELDS
    ]
    assert -1 not in positions, [f for f, at in zip(FIELDS, positions, strict=True) if at == -1]
    assert positions == sorted(positions), "the fields must keep their order"
    assert "STATUS: done | partial | blocked" in template
