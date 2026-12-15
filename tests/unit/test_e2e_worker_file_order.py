# SPDX-License-Identifier: AGPL-3.0-or-later
"""The e2e summary that names the files run before a failure on its xdist worker."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from tests.e2e.conftest import _WorkerFileOrder


def _report(nodeid: str, worker: str | None, *, failed: bool = False) -> Any:
    node = SimpleNamespace(gateway=SimpleNamespace(id=worker)) if worker else None
    return SimpleNamespace(nodeid=nodeid, node=node, failed=failed)


class _Terminal:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def section(self, title: str) -> None:
        self.lines.append(f"== {title}")

    def write_line(self, line: str) -> None:
        self.lines.append(line)


class TestWorkerFileOrder:
    def test_a_failure_lists_the_files_earlier_on_its_own_worker_only(self) -> None:
        order = _WorkerFileOrder()
        order.record(_report("tests/e2e/test_a.py::test_one", "gw0"))
        order.record(_report("tests/e2e/test_a.py::test_two", "gw0"))
        order.record(_report("tests/e2e/test_x.py::test_one", "gw1"))
        order.record(_report("tests/e2e/test_b.py::test_one", "gw0"))
        order.record(_report("tests/e2e/test_c.py::test_one", "gw0", failed=True))

        terminal = _Terminal()
        order.summarize(terminal)

        assert terminal.lines == [
            "== e2e: files that ran earlier on the failing test's worker",
            "tests/e2e/test_c.py::test_one (gw0), after:",
            "    tests/e2e/test_a.py",
            "    tests/e2e/test_b.py",
        ]

    def test_the_first_file_on_a_worker_says_so(self) -> None:
        order = _WorkerFileOrder()
        order.record(_report("tests/e2e/test_a.py::test_one", "gw2", failed=True))

        terminal = _Terminal()
        order.summarize(terminal)

        assert terminal.lines[-1] == "    (none: the first file on this worker)"

    def test_a_serial_run_or_a_green_run_prints_nothing(self) -> None:
        order = _WorkerFileOrder()
        order.record(_report("tests/e2e/test_a.py::test_one", None, failed=True))
        order.record(_report("tests/e2e/test_b.py::test_one", "gw0"))

        terminal = _Terminal()
        order.summarize(terminal)

        assert terminal.lines == []
