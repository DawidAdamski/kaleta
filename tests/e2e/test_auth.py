# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Single-user authentication — a local login in the registry.

Covers: KAL-AUTH-001, KAL-AUTH-002, KAL-AUTH-003, KAL-AUTH-005,
KAL-AUTH-006, KAL-AUTH-011, KAL-AUTH-025, KAL-AUTH-026,
KAL-AUTH-027, KAL-AUTH-029, KAL-AUTH-030, KAL-AUTH-031, KAL-AUTH-033,
KAL-AUTH-043, KAL-AUTH-044
"""

from __future__ import annotations

import os
import re
import stat
import subprocess
import threading
from collections.abc import Generator
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import Browser, Page, expect

from tests.e2e._ports import pick_free_port
from tests.e2e.conftest import (
    E2E_APP_ENV,
    E2E_EMAIL,
    E2E_PASSWORD,
    PROJECT_ROOT,
    _pump_stdout_to_log,
    _terminate_process,
    _wait_for_server,
    prepare_e2e_database,
    session_cookie,
    storage_id,
)
from tests.suite_database import fresh_database_url

# Each server gets its own free port, chosen per pytest process so parallel
# e2e runs never collide (see tests/e2e/_ports.py).
SECURE_COOKIE_PORT = pick_free_port()
SECURE_COOKIE_BASE = f"http://127.0.0.1:{SECURE_COOKIE_PORT}"
# Restarted mid-test, so the port is picked once and reused across restarts.
RESTART_PORT = pick_free_port()
RESTART_BASE = f"http://127.0.0.1:{RESTART_PORT}"


def test_login_success(page_no_auth: Page, base_url: str) -> None:
    """Covers: KAL-AUTH-001"""
    page_no_auth.goto(f"{base_url}/login")
    page_no_auth.get_by_label("E-mail", exact=True).fill(E2E_EMAIL)
    page_no_auth.get_by_label("Password", exact=True).fill(E2E_PASSWORD)
    page_no_auth.get_by_role("button", name="Log in").click()

    expect(page_no_auth).not_to_have_url(f"{base_url}/login", timeout=10000)
    page_no_auth.goto(f"{base_url}/")
    expect(page_no_auth.get_by_text("Dashboard", exact=True).first).to_be_visible(timeout=10000)


def test_login_wrong_password(page_no_auth: Page, base_url: str) -> None:
    """Covers: KAL-AUTH-002"""
    page_no_auth.goto(f"{base_url}/login")
    page_no_auth.get_by_label("E-mail", exact=True).fill(E2E_EMAIL)
    page_no_auth.get_by_label("Password", exact=True).fill("definitely-wrong")
    page_no_auth.get_by_role("button", name="Log in").click()

    expect(page_no_auth).to_have_url(f"{base_url}/login", timeout=5000)
    expect(page_no_auth.get_by_text("Invalid e-mail or password.")).to_be_visible(timeout=5000)


def test_failed_login_does_not_move_the_button(page_no_auth: Page, base_url: str) -> None:
    """Covers: KAL-AUTH-011

    The message used to be a label that appeared, which pushed the button
    down by its own height at the moment the user was reaching for it again —
    so the second attempt landed on nothing.
    """
    page_no_auth.goto(f"{base_url}/login")
    button = page_no_auth.get_by_role("button", name="Log in")
    expect(button).to_be_visible(timeout=10000)
    before = button.bounding_box()
    assert before is not None

    page_no_auth.get_by_label("E-mail", exact=True).fill(E2E_EMAIL)
    page_no_auth.get_by_label("Password", exact=True).fill("definitely-wrong-too")
    button.click()

    expect(page_no_auth.get_by_text("Invalid e-mail or password.")).to_be_visible(timeout=5000)
    after = button.bounding_box()
    assert after is not None
    assert after["y"] == before["y"], (
        f"the button moved from y={before['y']} to y={after['y']} when the message appeared"
    )


def test_a_password_manager_can_tell_the_login_fields_apart(
    page_no_auth: Page, base_url: str
) -> None:
    """Covers: KAL-AUTH-043"""
    page_no_auth.goto(f"{base_url}/login")
    form = page_no_auth.locator("form")
    expect(form).to_have_count(1, timeout=10000)

    email = form.get_by_label("E-mail", exact=True)
    expect(email).to_have_attribute("autocomplete", "username")
    expect(email).to_have_attribute("type", "email")
    expect(email).to_have_attribute("name", "email")
    password = form.get_by_label("Password", exact=True)
    expect(password).to_have_attribute("autocomplete", "current-password")
    expect(password).to_have_attribute("type", "password")
    expect(password).to_have_attribute("name", "password")
    expect(form.get_by_role("button", name="Log in")).to_have_attribute("type", "submit")


def test_guard_redirects_unauthenticated_deep_link(page_no_auth: Page, base_url: str) -> None:
    """Covers: KAL-AUTH-003"""
    page_no_auth.goto(f"{base_url}/transactions")

    expect(page_no_auth).to_have_url(f"{base_url}/login?redirect_to=/transactions", timeout=10000)


def test_login_page_says_why_after_idle_sign_out(page_no_auth: Page, base_url: str) -> None:
    """Covers: KAL-AUTH-031

    The guard's half — an idle session is sent to ``?reason=idle`` — is
    unit-tested against the real middleware; twelve idle hours do not fit in
    an e2e run. This is the half the user sees.
    """
    page_no_auth.goto(f"{base_url}/login?redirect_to=/transactions&reason=idle")

    expect(
        page_no_auth.get_by_text("You were signed out after a period of inactivity. Sign in again.")
    ).to_be_visible(timeout=10000)


def _sent_to_login(base_url: str, raw_cookie: str) -> bool:
    """Whether a data page, asked for with exactly this cookie, bounces to login."""
    resp = httpx.get(
        f"{base_url}/transactions",
        cookies={"kaleta_session": raw_cookie},
        follow_redirects=False,
        timeout=10.0,
    )
    return resp.is_redirect and "/login" in resp.headers["location"]


def _sign_in(page: Page, base_url: str) -> None:
    page.get_by_label("E-mail", exact=True).fill(E2E_EMAIL)
    page.get_by_label("Password", exact=True).fill(E2E_PASSWORD)
    page.get_by_role("button", name="Log in").click()
    # Where it lands, not merely that it left: the rotated cookie is set by
    # the redirect in between, and is in the jar only once `/` has loaded.
    expect(page).to_have_url(f"{base_url}/", timeout=15000)


def test_login_and_logout_rotate_the_session_id(page_no_auth: Page, base_url: str) -> None:
    """Covers: KAL-AUTH-026, KAL-AUTH-027"""
    page = page_no_auth
    page.goto(f"{base_url}/login")
    expect(page.get_by_label("E-mail", exact=True)).to_be_visible(timeout=10000)
    before_login = session_cookie(page.context)

    # KAL-AUTH-026 — a new id, and the one from before the password opens nothing.
    _sign_in(page, base_url)
    signed_in = session_cookie(page.context)
    assert storage_id(signed_in) != storage_id(before_login)
    assert _sent_to_login(base_url, before_login)
    assert not _sent_to_login(base_url, signed_in)

    dark_toggle = page.locator(".q-btn").filter(has=page.locator("i", has_text="dark_mode"))
    dark_toggle.click()
    expect(page.locator("body.body--dark")).to_have_count(1, timeout=10000)

    # KAL-AUTH-027 — signing out moves the browser again and ends the old id.
    page.locator(".k-avatar").click()
    page.locator(".q-menu").get_by_text("Log out", exact=True).click()
    expect(page).to_have_url(f"{base_url}/login", timeout=15000)
    signed_out = session_cookie(page.context)
    assert storage_id(signed_out) != storage_id(signed_in)
    assert _sent_to_login(base_url, signed_in)

    # …and the preference came along both times.
    _sign_in(page, base_url)
    expect(page.locator("body.body--dark")).to_have_count(1, timeout=10000)


def test_sign_out_everywhere_ends_every_browser(
    page_no_auth: Page, browser: Browser, base_url: str, renew_shared_login: None
) -> None:
    """Covers: KAL-AUTH-029, KAL-AUTH-030

    Two browsers of their own rather than the shared login: this ends every
    session of the e2e user, and ``renew_shared_login`` puts the shared one
    back afterwards.
    """
    here = page_no_auth
    here.goto(f"{base_url}/login")
    _sign_in(here, base_url)

    other_context = browser.new_context()
    try:
        other = other_context.new_page()
        other.goto(f"{base_url}/login")
        _sign_in(other, base_url)
        # The other browser's cookie opens the API before the button is pressed…
        before = other_context.request.get(f"{base_url}/api/v1/accounts/")
        assert before.status == 200

        here.goto(f"{base_url}/settings")
        here.get_by_role("tab", name="Security").click()
        here.get_by_role("button", name="Sign out everywhere").click()
        here.locator(".q-dialog:visible").get_by_role("button", name="Sign out everywhere").click()

        # KAL-AUTH-029 — this browser is signed out…
        expect(here).to_have_url(f"{base_url}/login", timeout=15000)

        # KAL-AUTH-030 — …the other one's cookie no longer opens the API…
        after = other_context.request.get(f"{base_url}/api/v1/accounts/")
        assert after.status == 401

        # KAL-AUTH-029 — …nor a page, and the login page says why.
        other.goto(f"{base_url}/transactions")
        expect(other).to_have_url(
            f"{base_url}/login?redirect_to=/transactions&reason=signed_out_everywhere",
            timeout=15000,
        )
        expect(
            other.get_by_text("You were signed out of every browser. Sign in again.")
        ).to_be_visible(timeout=10000)
    finally:
        other_context.close()


def test_api_unauthorized_without_token(base_url: str) -> None:
    """Covers: KAL-AUTH-005"""
    resp = httpx.get(f"{base_url}/api/v1/accounts/", timeout=10.0)
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"


def test_api_authorized_with_bearer_token(base_url: str, e2e_api_token: str) -> None:
    """Covers: KAL-AUTH-006"""
    resp = httpx.get(
        f"{base_url}/api/v1/accounts/",
        headers={"Authorization": f"Bearer {e2e_api_token}"},
        timeout=10.0,
    )
    assert resp.status_code == 200


@pytest.fixture(scope="module")
def secure_cookie_server(
    tmp_path_factory: pytest.TempPathFactory,
) -> Generator[tuple[str, Path]]:
    """An isolated app started with ``KALETA_SESSION_COOKIE_SECURE=true``."""
    home = tmp_path_factory.mktemp("secure_cookie_home")
    db_url = fresh_database_url("e2e_secure_cookie")
    log_path = tmp_path_factory.mktemp("secure_cookie_logs") / "kaleta-secure-cookie.log"

    prepare_e2e_database(db_url)

    env = os.environ.copy()
    env.update(E2E_APP_ENV)
    env["HOME"] = str(home)
    env["KALETA_PORT"] = str(SECURE_COOKIE_PORT)
    env["KALETA_DB_URL"] = db_url
    env["KALETA_SESSION_COOKIE_SECURE"] = "true"
    env["KALETA_SESSION_TTL_HOURS"] = "72"
    env["NICEGUI_SCREEN_TEST_PORT"] = str(SECURE_COOKIE_PORT)
    # Keep this server's session store under its own temp HOME, not the dev's.
    env.pop("NICEGUI_STORAGE_PATH", None)

    proc = subprocess.Popen(
        ["uv", "run", "kaleta"],
        cwd=PROJECT_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    pump = threading.Thread(target=_pump_stdout_to_log, args=(proc, log_path), daemon=True)
    pump.start()
    try:
        _wait_for_server(SECURE_COOKIE_BASE)
        yield SECURE_COOKIE_BASE, log_path
    finally:
        _terminate_process(proc)
        pump.join(timeout=5)


def test_secure_session_cookie_flags(secure_cookie_server: tuple[str, Path]) -> None:
    """Covers: KAL-AUTH-025"""
    base, log_path = secure_cookie_server
    resp = httpx.get(f"{base}/login", timeout=10.0)
    assert resp.status_code == 200

    set_cookie = resp.headers["set-cookie"].lower()
    assert set_cookie.startswith("kaleta_session=")
    assert "; secure" in set_cookie
    assert "; httponly" in set_cookie
    assert "samesite=lax" in set_cookie
    assert "max-age=259200" in set_cookie

    # Debug + Secure is the copied-hosted-env foot-gun; startup says so.
    assert "KALETA_SESSION_COOKIE_SECURE is on in debug mode" in log_path.read_text(
        encoding="utf-8"
    )


class _RestartableServer:
    """One isolated app that a test can stop and start again on the same data."""

    def __init__(self, home: Path, db_url: str, log_dir: Path) -> None:
        self.home = home
        self.db_url = db_url
        self.log_dir = log_dir
        self._runs = 0
        self._proc: subprocess.Popen[str] | None = None
        self._pump: threading.Thread | None = None

    def start(self) -> None:
        self._runs += 1
        env = os.environ.copy()
        env.update(E2E_APP_ENV)
        env["HOME"] = str(self.home)
        env["KALETA_PORT"] = str(RESTART_PORT)
        env["KALETA_DB_URL"] = self.db_url
        env["NICEGUI_SCREEN_TEST_PORT"] = str(RESTART_PORT)
        # Importing kaleta in this process pinned the storage path to the
        # developer's ~/.kaleta; the app under test keeps its own, under HOME.
        env.pop("NICEGUI_STORAGE_PATH", None)
        self._proc = subprocess.Popen(
            ["uv", "run", "kaleta"],
            cwd=PROJECT_ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        log_path = self.log_dir / f"kaleta-restart-{self._runs}.log"
        self._pump = threading.Thread(
            target=_pump_stdout_to_log, args=(self._proc, log_path), daemon=True
        )
        self._pump.start()
        _wait_for_server(RESTART_BASE)

    def stop(self) -> None:
        if self._proc is not None:
            _terminate_process(self._proc)
        if self._pump is not None:
            self._pump.join(timeout=5)
        self._proc = None
        self._pump = None


@pytest.fixture
def restartable_server(
    tmp_path_factory: pytest.TempPathFactory,
) -> Generator[_RestartableServer]:
    home = tmp_path_factory.mktemp("restart_home")
    db_url = fresh_database_url("e2e_restart")
    prepare_e2e_database(db_url)
    server = _RestartableServer(home, db_url, tmp_path_factory.mktemp("restart_logs"))
    try:
        yield server
    finally:
        server.stop()


def test_login_survives_an_app_restart(
    page_no_auth: Page, restartable_server: _RestartableServer
) -> None:
    """Covers: KAL-AUTH-033

    Runs in both storage modes. Locally the session lives in owner-only files
    under ``~/.kaleta/nicegui``; in the CI ``valkey`` job ``KALETA_REDIS_URL``
    is set, the session lives in Valkey, and no session file may appear at all.
    """
    server = restartable_server
    server.start()
    page = page_no_auth
    context = page.context
    page.goto(f"{RESTART_BASE}/login")
    _sign_in(page, RESTART_BASE)
    signed_in = session_cookie(context)
    assert not _sent_to_login(RESTART_BASE, signed_in)
    # Closed before the restart: an open tab reconnects its websocket to the
    # new process and reloads its own URL, racing the navigation below.
    page.close()

    server.stop()
    server.start()

    assert not _sent_to_login(RESTART_BASE, signed_in)
    page = context.new_page()
    page.goto(f"{RESTART_BASE}/transactions")
    expect(page).to_have_url(f"{RESTART_BASE}/transactions", timeout=15000)

    storage_dir = server.home / ".kaleta" / "nicegui"
    user_files = sorted(storage_dir.glob("storage-user-*.json"))
    if os.environ.get("KALETA_REDIS_URL"):
        assert user_files == []
    else:
        assert user_files
        assert stat.S_IMODE(storage_dir.stat().st_mode) == 0o700
        for path in user_files:
            assert stat.S_IMODE(path.stat().st_mode) == 0o600, path


#: Counts how often the alert comes to say something. The wrong-password text is
#: the same every time, so its presence alone does not show that an attempt ended.
_COUNT_ALERTS = """() => {
  const alert = document.querySelector('[role=alert]');
  const text = () => alert.innerText.trim();
  let last = text();
  window.alertsSaid = 0;
  new MutationObserver(() => {
    if (text() !== last && text() !== '') window.alertsSaid += 1;
    last = text();
  }).observe(alert, {subtree: true, childList: true, characterData: true});
}"""


def test_enter_submits_once_and_the_failure_is_announced(
    page_no_auth: Page, restartable_server: _RestartableServer
) -> None:
    """Covers: KAL-AUTH-044

    On a server of its own, because it spends four of the five failures an
    address has. Were Enter to submit twice, the third one would already lock.
    """
    restartable_server.start()
    page = page_no_auth
    page.goto(f"{RESTART_BASE}/login")
    page.get_by_label("E-mail", exact=True).fill(E2E_EMAIL)
    password = page.get_by_label("Password", exact=True)
    page.evaluate(_COUNT_ALERTS)

    for attempt in range(1, 5):
        password.fill(f"wrong-{attempt}")
        password.press("Enter")
        page.wait_for_function(f"() => window.alertsSaid >= {attempt}", timeout=10000)
        # Still in the field, ready for another try.
        expect(password).to_be_focused()

    expect(page.get_by_role("alert")).to_have_text(re.compile("Invalid e-mail or password\\."))
    assert page.evaluate("window.alertsSaid") == 4
