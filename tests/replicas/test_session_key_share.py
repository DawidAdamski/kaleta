# SPDX-License-Identifier: AGPL-3.0-or-later
"""Two replicas, one Valkey, one database, one browser: the unlock follows the member.

Two app processes on two ports share the database and ``KALETA_REDIS_URL``,
and one ``KALETA_SECRET_KEY``, as two pods behind one ingress do. Cookies are
scoped to the host, not the port, so the browser presents the same cookies to
both — what a request that an ingress sends to another pod looks like.

Needs a real Redis-protocol server shared by the two processes, so it lives
outside ``tests/e2e`` (``verify.sh --e2e`` runs without one) and runs through
``./scripts/test_valkey.sh run …`` locally and in the CI ``valkey`` job. The
scenarios are covered at the integration level by
``tests/integration/test_session_key_share_replicas.py``; this test checks the
same behaviour through real processes and a real browser.
"""

from __future__ import annotations

import os
import re
import secrets
import subprocess
import threading
from collections.abc import Generator
from dataclasses import dataclass
from pathlib import Path

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, expect

from tests.e2e._ports import pick_free_port
from tests.e2e.conftest import (
    E2E_APP_ENV,
    PROJECT_ROOT,
    _pump_stdout_to_log,
    _terminate_process,
    _wait_for_server,
    login,
    prepare_e2e_database,
)
from tests.suite_database import fresh_database_url

PASSPHRASE = "two pods one household"

if not os.environ.get("KALETA_REDIS_URL"):
    msg = (
        "tests/replicas needs a Valkey shared by two processes: run it through "
        "./scripts/test_valkey.sh run uv run pytest tests/replicas -q"
    )
    raise pytest.UsageError(msg)


@dataclass
class Replica:
    base: str
    proc: subprocess.Popen[str]


def _start(port: int, env: dict[str, str], home: Path, log: Path) -> Replica:
    env = {
        **env,
        "HOME": str(home),
        "KALETA_PORT": str(port),
        "NICEGUI_SCREEN_TEST_PORT": str(port),
    }
    proc = subprocess.Popen(
        ["uv", "run", "kaleta"],
        cwd=PROJECT_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    threading.Thread(target=_pump_stdout_to_log, args=(proc, log), daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    _wait_for_server(base)
    return Replica(base, proc)


@pytest.fixture(scope="module")
def replicas(tmp_path_factory: pytest.TempPathFactory) -> Generator[tuple[str, str]]:
    db_url = fresh_database_url("replicas_key_share")
    prepare_e2e_database(db_url)
    env = os.environ.copy()
    env.update(E2E_APP_ENV)
    env["KALETA_DB_URL"] = db_url
    env["KALETA_ENCRYPTION"] = "passphrase"
    env["KALETA_SECRET_KEY"] = secrets.token_urlsafe(32)
    env["KALETA_REDIS_URL"] = os.environ["KALETA_REDIS_URL"]
    env.pop("NICEGUI_STORAGE_PATH", None)
    logs = tmp_path_factory.mktemp("replica_logs")
    started: list[Replica] = []
    try:
        # extend() appends each replica as it starts, so a failed second start
        # still leaves the first one in `started` to be terminated.
        started.extend(
            _start(
                pick_free_port(),
                env,
                tmp_path_factory.mktemp(f"replica_{name}_home"),
                logs / f"replica-{name}.log",
            )
            for name in ("a", "b")
        )
        yield started[0].base, started[1].base
    finally:
        for replica in started:
            _terminate_process(replica.proc)


@pytest.fixture
def context(browser: Browser) -> Generator[BrowserContext]:
    ctx = browser.new_context()
    yield ctx
    ctx.close()


def _on_unlock(page: Page) -> None:
    page.wait_for_url(re.compile(r"/unlock"), timeout=15000)


def _left_unlock(page: Page) -> None:
    page.wait_for_url(lambda url: "/unlock" not in url, timeout=20000)


def _unlock_on(page: Page, base: str) -> None:
    """Sign in on ``base`` and unlock — choosing the passphrase the first time."""
    login(page, base)
    _on_unlock(page)
    if page.get_by_text("Choose a data passphrase").is_visible():
        page.get_by_label("New data passphrase", exact=True).fill(PASSPHRASE)
        page.get_by_label("Repeat the passphrase", exact=True).fill(PASSPHRASE)
        page.get_by_role("button", name="Set passphrase").click()
        expect(page.get_by_test_id("recovery-code")).to_be_visible(timeout=20000)
        page.get_by_text("I have saved my recovery code").click()
        page.get_by_role("button", name="Continue").click()
    else:
        page.get_by_label("Data passphrase", exact=True).fill(PASSPHRASE)
        page.get_by_role("button", name="Unlock", exact=True).click()
    _left_unlock(page)


def _opens_unlocked(page: Page, url: str) -> None:
    page.goto(url)
    page.wait_for_load_state("networkidle")
    assert "/login" not in page.url, f"not signed in at {url}: {page.url}"
    assert "/unlock" not in page.url, f"asked for the passphrase at {url}"


def test_an_unlock_on_one_replica_opens_the_other(
    replicas: tuple[str, str], context: BrowserContext
) -> None:
    a, b = replicas
    page = context.new_page()
    _unlock_on(page, a)
    _opens_unlocked(page, f"{a}/transactions")
    _opens_unlocked(page, f"{b}/transactions")


def test_locking_on_one_replica_locks_the_other(
    replicas: tuple[str, str], context: BrowserContext
) -> None:
    a, b = replicas
    page = context.new_page()
    _unlock_on(page, a)
    _opens_unlocked(page, f"{b}/transactions")
    page.goto(f"{b}/settings?tab=security")
    page.get_by_role("button", name="Lock now").click()
    _on_unlock(page)
    page.goto(f"{a}/transactions")
    _on_unlock(page)


def test_without_the_key_cookie_the_other_replica_asks(
    replicas: tuple[str, str], context: BrowserContext
) -> None:
    a, b = replicas
    page = context.new_page()
    _unlock_on(page, a)
    key_cookies = [c for c in context.cookies() if c["name"].endswith("kaleta_key")]
    assert key_cookies, "the unlock set no key cookie"
    context.clear_cookies(name=re.compile(r"kaleta_key$"))
    page.goto(f"{b}/transactions")
    _on_unlock(page)
