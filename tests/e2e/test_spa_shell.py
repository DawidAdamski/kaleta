# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E: the SPA shell in a browser, on an app with one shell-only ported path.

The frontend is built from ``web/`` for the run, so the test never passes on an
old build; it needs Node.

Covers: KAL-SPA-005, KAL-SPA-006, KAL-SPA-007, KAL-SPA-008, KAL-SPA-015,
KAL-SPA-016
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from collections.abc import Generator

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
from tests.e2e.frontend import ensure_frontend
from tests.suite_database import fresh_database_url

SHELL_PATH = "/spa-shell-test"
PORT = pick_free_port()
BASE = f"http://127.0.0.1:{PORT}"

#: Runs before every page's own scripts: what the browser's policy refused.
_RECORD_REFUSALS = """
window.refused = [];
document.addEventListener('securitypolicyviolation', (event) => {
  window.refused.push(`${event.effectiveDirective} ${event.blockedURI}`);
});
"""
#: A file of ours, so it may run; what it tries may not. Playwright's own
#: ``evaluate`` is exempt from the rule on ``eval`` and would prove nothing.
_EVAL_PROBE = """
try { window.evaluated = new Function('return "ran"')(); }
catch (error) { window.evaluated = error.name; }
"""
_TRY_INLINE = """() => {
  const script = document.createElement('script');
  script.textContent = 'window.ran = "ran"';
  document.head.append(script);
  return window.ran ?? 'refused';
}"""


@pytest.fixture(scope="module")
def spa_server(tmp_path_factory: pytest.TempPathFactory) -> Generator[str]:
    build = ensure_frontend()
    home = tmp_path_factory.mktemp("spa_home")
    db_url = fresh_database_url("e2e_spa")
    prepare_e2e_database(db_url)

    env = os.environ.copy()
    env.update(E2E_APP_ENV)
    env["HOME"] = str(home)
    env["KALETA_PORT"] = str(PORT)
    env["KALETA_DB_URL"] = db_url
    env["NICEGUI_SCREEN_TEST_PORT"] = str(PORT)
    env.pop("NICEGUI_STORAGE_PATH", None)

    proc = subprocess.Popen(
        [sys.executable, "-m", "tests.e2e.spa_shell_app", str(build)],
        cwd=PROJECT_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    log_path = home / "server.log"
    pump = threading.Thread(target=_pump_stdout_to_log, args=(proc, log_path), daemon=True)
    pump.start()
    try:
        _wait_for_server(BASE)
        yield BASE
    finally:
        _terminate_process(proc)
        pump.join(timeout=5)


@pytest.fixture
def visitor(browser: Browser, spa_server: str) -> Generator[Page]:
    """A browser nobody is signed in to, on its way to the ported path."""
    context = browser.new_context()
    context.add_init_script(_RECORD_REFUSALS)
    page = context.new_page()
    page.goto(f"{spa_server}{SHELL_PATH}")
    yield page
    context.close()


def _sign_in(page: Page) -> None:
    page.get_by_label("E-mail", exact=True).fill(E2E_EMAIL)
    page.get_by_label("Password", exact=True).fill(E2E_PASSWORD)
    page.get_by_role("button", name="Log in").click()
    page.wait_for_url(f"{BASE}{SHELL_PATH}", timeout=15000)
    expect(page.get_by_test_id("spa-shell")).to_be_visible()


def test_signing_in_returns_to_the_ported_path(visitor: Page) -> None:
    """Covers: KAL-SPA-005"""
    assert visitor.url == f"{BASE}/login?redirect_to=/spa-shell-test"
    _sign_in(visitor)
    assert visitor.url == f"{BASE}/spa-shell-test"


def test_the_shell_has_the_language_and_the_theme_of_the_member(visitor: Page) -> None:
    """Both are chosen on NiceGUI's pages, and the shell follows.

    Covers: KAL-SPA-006
    """
    _sign_in(visitor)
    expect(visitor.get_by_role("navigation", name="Navigation")).to_be_visible()
    dark = visitor.locator("body.body--dark")
    expect(dark).to_have_count(0)
    visitor.goto(f"{BASE}/settings")
    visitor.get_by_role("button", name="Toggle dark mode").click()
    visitor.get_by_label("Select language", exact=True).click()
    visitor.get_by_role("option", name="Polski", exact=True).click()
    expect(visitor.get_by_role("heading", level=1)).to_have_text("Ustawienia", timeout=15000)

    visitor.goto(f"{BASE}{SHELL_PATH}")
    expect(visitor.locator("html")).to_have_attribute("lang", "pl")
    expect(visitor.get_by_role("navigation", name="Nawigacja")).to_be_visible()
    expect(visitor.get_by_role("link", name="Budżety")).to_be_visible()
    expect(dark).to_have_count(1)


def test_the_page_runs_no_inline_script_and_no_eval(visitor: Page) -> None:
    """The browser refuses both, and the whole shell works without either.

    Covers: KAL-SPA-007
    """
    _sign_in(visitor)
    sockets: list[str] = []
    visitor.on("websocket", lambda socket: sockets.append(socket.url))
    response = visitor.reload()
    assert response is not None
    assert "unsafe-" not in response.headers["content-security-policy"]

    # Every overlay once: each brings markup and styles the policy could refuse.
    expect(visitor.get_by_test_id("spa-shell")).to_be_visible()
    visitor.keyboard.press("Control+k")
    expect(visitor.get_by_placeholder("Jump to a page…")).to_be_focused()
    visitor.keyboard.press("Escape")
    visitor.get_by_test_id("notification-bell").click()
    expect(visitor.get_by_test_id("notification-empty")).to_be_visible()
    visitor.get_by_role("button", name="Close").click()
    visitor.get_by_test_id("dark-toggle").click()
    visitor.locator(".k-avatar").click()
    visitor.get_by_text("Report a problem").click()
    expect(visitor.get_by_test_id("bug-report")).to_be_visible()
    assert visitor.evaluate("window.refused") == []
    assert sockets == []

    probe = f"{BASE}/spa/assets/eval-probe.js"
    visitor.route(
        probe, lambda route: route.fulfill(body=_EVAL_PROBE, content_type="text/javascript")
    )
    visitor.add_script_tag(url=probe)
    assert visitor.evaluate("window.evaluated") == "EvalError"
    assert visitor.evaluate(_TRY_INLINE) == "refused"


def test_a_screen_that_is_not_ported_is_an_ordinary_page_load(visitor: Page) -> None:
    """From the shell to a NiceGUI page, still signed in, with that page's own policy."""
    _sign_in(visitor)
    # The tabs of Settings not ported yet are the last of NiceGUI's in the app.
    visitor.goto(f"{BASE}/settings/general")
    with visitor.expect_navigation(url=f"{BASE}/settings?tab=security") as navigation:
        visitor.locator(".k-tabs").get_by_role("tab", name="Security").click()
    assert "'unsafe-eval'" in navigation.value.headers["content-security-policy"]


def test_from_a_ported_screen_to_one_that_is_not_and_back(visitor: Page) -> None:
    """Both halves are one session to the member and to the server.

    Covers: KAL-SPA-008
    """
    _sign_in(visitor)
    storage = storage_id(session_cookie(visitor.context))
    add_tag = visitor.get_by_role("button", name="Add Tag")
    # A new family's navigation starts with this group closed, on both halves.
    visitor.get_by_role("button", name="Setup", exact=True).click()
    visitor.get_by_role("link", name="Tags", exact=True).click()
    expect(add_tag).to_be_visible()

    # The tabs of Settings not ported yet are the last of NiceGUI's in this group.
    visitor.get_by_role("link", name="Settings", exact=True).click()
    with visitor.expect_navigation(url=f"{BASE}/settings?tab=security"):
        visitor.locator(".k-tabs").get_by_role("tab", name="Security").click()
    expect(visitor.get_by_role("tab", name="General")).to_be_visible(timeout=15000)

    visitor.wait_for_function("() => window.did_handshake === true", timeout=20000)
    visitor.get_by_role("button", name="Setup", exact=True).click()
    with visitor.expect_navigation(url=f"{BASE}/tags"):
        visitor.get_by_role("link", name="Tags", exact=True).click()
    expect(add_tag).to_be_visible(timeout=15000)
    assert storage_id(session_cookie(visitor.context)) == storage

    # The session still writes: the token the page has read is this session's.
    add_tag.click()
    visitor.get_by_label("Tag name").fill("Across E2E")
    visitor.get_by_label("Tag name").press("Enter")
    expect(visitor.get_by_text("Across E2E", exact=True)).to_be_visible()


def test_signing_out_from_a_ported_screen(visitor: Page) -> None:
    """Covers: KAL-SPA-015"""
    _sign_in(visitor)
    storage = storage_id(session_cookie(visitor.context))
    visitor.locator(".k-avatar").click()
    visitor.get_by_text("Log out").click()
    visitor.wait_for_url(f"{BASE}/login", timeout=15000)
    assert storage_id(session_cookie(visitor.context)) != storage

    for path in (SHELL_PATH, "/settings"):
        visitor.goto(f"{BASE}{path}")
        assert visitor.url == f"{BASE}/login?redirect_to={path}"


def test_dark_mode_and_the_sidebar_are_kept_for_both_halves(visitor: Page) -> None:
    """Chosen on a page of the SPA, and found on NiceGUI's pages and after a reload.

    Covers: KAL-SPA-016
    """
    _sign_in(visitor)
    dark, rail = visitor.locator("body.body--dark"), visitor.locator(".q-drawer--mini")
    expect(dark).to_have_count(0)
    expect(rail).to_have_count(0)
    for toggle in ("[data-testid=dark-toggle]", "[data-drawer-mini-toggle]"):
        with visitor.expect_response(f"{BASE}/api/v1/session") as saved:
            visitor.locator(toggle).click()
        assert saved.value.status == 204

    for path in ("/settings", SHELL_PATH):
        visitor.goto(f"{BASE}{path}")
        expect(dark).to_have_count(1)
        expect(rail).to_have_count(1)
