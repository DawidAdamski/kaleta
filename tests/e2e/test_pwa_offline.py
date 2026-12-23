# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E: what the installed app keeps on the device, and what it shows offline.

Covers: KAL-PWA-001, KAL-PWA-002
"""

from __future__ import annotations

import httpx
import nicegui
import pytest
from playwright.sync_api import Page, expect

from tests.e2e.conftest import E2E_EMAIL

#: Every entry of every cache the browser keeps for Kaleta, as "cache path".
_CACHE_ENTRIES = """async () => {
  const found = [];
  for (const name of await caches.keys()) {
    for (const request of await (await caches.open(name)).keys()) {
      found.push(`${name} ${new URL(request.url).pathname}`);
    }
  }
  return found;
}"""

ONLY_THE_OFFLINE_PAGE = ["kaleta-v3 /static/offline.html"]


def _wait_for_worker(page: Page) -> None:
    page.wait_for_function("() => navigator.serviceWorker.controller !== null", timeout=20000)


def _open(page: Page, url: str) -> None:
    """Open *url* once it is live: a NiceGUI page's socket, or the SPA's shell."""
    page.goto(url)
    page.wait_for_function(
        """() => window.did_handshake === true
            || document.querySelector('[data-testid="spa-shell"]') !== null""",
        timeout=20000,
    )


def test_the_app_cache_holds_nothing_of_the_users(page: Page, base_url: str) -> None:
    """Covers: KAL-PWA-001"""
    # A device that had the previous worker: it kept the signed-in page `/`.
    page.goto(f"{base_url}/static/icons/icon.svg")
    page.evaluate(
        """async () => {
          const cache = await caches.open('kaleta-v2');
          await cache.add('/');
        }"""
    )
    assert page.evaluate(_CACHE_ENTRIES) == ["kaleta-v2 /"]

    _open(page, f"{base_url}/")
    _wait_for_worker(page)
    # With the worker in control of the whole visit this time.
    _open(page, f"{base_url}/")
    assert E2E_EMAIL in page.content()
    _open(page, f"{base_url}/transactions")

    assert page.evaluate(_CACHE_ENTRIES) == ONLY_THE_OFFLINE_PAGE


def test_without_a_connection_the_app_says_so(page: Page, base_url: str) -> None:
    """Covers: KAL-PWA-002"""
    _open(page, f"{base_url}/")
    _wait_for_worker(page)

    page.context.set_offline(True)
    page.goto(f"{base_url}/transactions")

    expect(page.get_by_text("Kaleta cannot be reached.")).to_be_visible()
    expect(page.get_by_text("Nie można połączyć się z Kaletą.")).to_be_visible()

    page.context.set_offline(False)
    page.get_by_role("link", name="Try again").click()
    expect(page.locator("#dash-grid")).to_be_visible(timeout=20000)


@pytest.mark.parametrize(
    "path",
    ["/static/icons/icon.svg", f"/_nicegui/{nicegui.__version__}/static/nicegui.js"],
)
def test_a_shared_proxy_may_not_keep_a_response_with_the_session_cookie(
    base_url: str, path: str
) -> None:
    """Covers: KAL-SEC-006"""
    resp = httpx.get(f"{base_url}{path}")

    assert resp.status_code == 200
    assert "kaleta_session" in resp.headers["set-cookie"]
    directives = resp.headers["cache-control"].split(", ")
    assert "private" in directives
    assert "public" not in directives
