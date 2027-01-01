# SPDX-License-Identifier: AGPL-3.0-or-later
"""E2E tests for Feature: Navigation (workflow-based sidebar).

Covers: KAL-NAV-001, KAL-NAV-002, KAL-NAV-004, KAL-NAV-005, KAL-NAV-010,
KAL-NAV-011, KAL-NAV-012

Guards the Phase A regroup from docs/ux/feature-categorization-audit.md:
pinned Dashboard/Wizard entries, workflow groups, Setup collapsed by
default, and every sidebar entry routing to its page.

The routing runs at phone width, where the drawer is an overlay opened by
the tab bar's "More" — the one width at which every group can be expanded
and clicked without the click racing a docked drawer's scroll. The same
entries are what the docked desktop drawer shows; that it is docked, 236px
and collapsible is KAL-NAV-007, in ``test_dashboard_desktop.py``.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from playwright.sync_api import Locator, Page, expect

from kaleta.spa import is_spa_path

# (group label, [(item label, path), ...]) — mirrors NAV_GROUPS in views/layout.py.
GROUPS: list[tuple[str, list[tuple[str, str]]]] = [
    ("Capture", [("Transactions", "/transactions"), ("Import", "/import")]),
    (
        "Monthly cycle",
        [
            ("Budgets", "/budgets"),
            ("Payment Calendar", "/payment-calendar"),
            ("Monthly Readiness", "/wizard/monthly-readiness"),
            ("Subscriptions", "/wizard/subscriptions"),
        ],
    ),
    (
        "Plans & funds",
        [
            ("Safety Funds", "/wizard/safety-funds"),
            ("Personal Loans", "/wizard/personal-loans"),
        ],
    ),
    (
        "Insight",
        [
            ("Reports", "/reports"),
            ("Net Worth", "/net-worth"),
            ("Investments", "/investments"),
            ("Forecast", "/forecast"),
            ("Credit", "/credit"),
            ("Credit Calculator", "/credit-calculator"),
        ],
    ),
    (
        "Setup",
        [
            ("Accounts", "/accounts"),
            ("Institutions", "/institutions"),
            ("Categories", "/categories"),
            ("Tags", "/tags"),
            ("Payees", "/payees"),
            ("Rules", "/rules"),
            ("Housekeeping", "/housekeeping"),
            ("Settings", "/settings"),
        ],
    ),
]

PINNED: list[tuple[str, str]] = [("Dashboard", "/"), ("Financial Wizard", "/wizard")]


PHONE = {"width": 390, "height": 844}
DESKTOP = {"width": 1360, "height": 900}


def _drawer(page: Page) -> Locator:
    return page.locator("aside.q-drawer")


def _open_drawer(page: Page) -> None:
    """Tap "More" and wait for the overlay.

    Below 768px the drawer is an overlay, so it has to be asked for before
    anything in it can be read or clicked — and it closes itself again on
    navigation, which is why this runs before every click below.
    """
    drawer = _drawer(page)
    if drawer.is_visible():
        return
    more = page.locator('.k-tabbar [data-tab="nav.tab_more"]')
    expect(more).to_be_visible(timeout=10000)
    more.click()
    expect(drawer).to_be_visible(timeout=10000)


def _goto_phone(page: Page, base_url: str, path: str = "/") -> None:
    page.set_viewport_size(PHONE)
    page.goto(f"{base_url}{path}")
    _connected(page)


def _connected(page: Page) -> None:
    """Wait until the page answers clicks: the SPA's shell, or a NiceGUI handshake.

    A page of the SPA has no socket: once its shell is drawn, it is live. On a
    NiceGUI page a group header or "More" is clickable as soon as Vue mounts, which is
    before the socket is up; an event fired in that window is queued
    client-side and only replayed once the socket connects. Waiting for the
    handshake means the click is going to a client that is already live.
    """
    page.wait_for_function(
        """() => window.did_handshake === true
            || document.querySelector('[data-testid="spa-shell"]') !== null""",
        timeout=20000,
    )


#: Set on the document before a nav click; a full page load wipes it, which
#: is how the helpers below tell "arrived" from "URL happened to match".
_NAV_PROBE = "__kaletaNavProbe"


def _arm_nav_probe(page: Page) -> None:
    page.evaluate(f"() => {{ window.{_NAV_PROBE} = true; }}")


def _stays_in_the_document(page: Page, path: str) -> bool:
    """From one page of the SPA to another, the router draws the new one in place."""
    return is_spa_path(urlsplit(page.url).path) and is_spa_path(path)


def _navigated(page: Page, *, timeout: float) -> None:
    """Block until the click replaced the document and the new one is live.

    Not for a click from one page of the SPA to another, which loads none.

    The URL alone cannot say this. Dashboard routes to ``/`` from ``/``, so
    ``wait_for_url`` returns before the load even starts — and the drawer,
    an overlay at this width, is then opened on a document about to be thrown
    away, leaving the next click waiting on an element that vanishes under
    it.
    """
    page.wait_for_function(f"() => window.{_NAV_PROBE} === undefined", timeout=timeout)
    _connected(page)


#: Pages whose title in the page is not their name: the payment calendar shows the
#: month (artboard 3c), net worth leads with its figure (artboard 3b), and the safety
#: funds keep their longer "Safety & Reserve Funds" as on the NiceGUI page. Their name
#: is in the top bar.
_TITLED_BY_ITS_CONTENT = frozenset({"/", "/net-worth", "/payment-calendar", "/wizard/safety-funds"})


#: Entries whose address answers with a redirect: Settings opens its first tab
#: in the SPA while NiceGUI keeps ``/settings`` (plan spa-identity-wave-a).
_LANDS_ON = {"/settings": "/settings/general"}


def _click_nav(page: Page, label: str, path: str, base_url: str) -> None:
    """Click one drawer entry and assert it lands on its page, live."""
    entry = _drawer(page).get_by_text(label, exact=True)
    expect(entry).to_be_visible(timeout=10000)
    if _stays_in_the_document(page, path):
        _arm_nav_probe(page)
        entry.click()
        if path in _TITLED_BY_ITS_CONTENT:
            # The page's name is in the top bar; its own title is what it shows.
            expect(page.get_by_role("banner").get_by_role("heading", name=label)).to_be_visible()
            expect(page.get_by_role("main").get_by_role("heading").first).to_be_visible()
        else:
            expect(page.get_by_role("main").get_by_role("heading", name=label)).to_be_visible()
        # The overlay closes by itself here too, only without a new document.
        expect(_drawer(page)).to_be_hidden()
        assert page.evaluate(f"() => window.{_NAV_PROBE}") is True, "the page was loaded again"
    else:
        _arm_nav_probe(page)
        entry.click()
        _navigated(page, timeout=15000)
    expect(page).to_have_url(f"{base_url}{_LANDS_ON.get(path, path)}", timeout=10000)


def _ensure_group_expanded(page: Page, group_label: str, probe_item: str) -> None:
    """Expand a collapsed nav group by clicking its header (no-op when expanded).

    ``is_visible`` reads the DOM as it stands *now*, so it must not run while
    the drawer is still being streamed in after a navigation: an expanded
    group that has not arrived yet probes as collapsed, the header click then
    *collapses* it, and the item click that follows times out on an element
    that is present but hidden. Waiting for the header first is what makes
    the probe answer a question about the finished drawer.
    """
    drawer = _drawer(page)
    header = drawer.get_by_text(group_label, exact=True)
    expect(header).to_be_visible(timeout=10000)
    probe = drawer.get_by_text(probe_item, exact=True)
    if not probe.is_visible():
        header.click()
        expect(probe).to_be_visible(timeout=5000)


def test_sidebar_shows_pinned_and_groups(page: Page, base_url: str) -> None:
    """Covers: KAL-NAV-001"""
    _goto_phone(page, base_url)
    _open_drawer(page)
    drawer = _drawer(page)
    for label, _path in PINNED:
        expect(drawer.get_by_text(label, exact=True)).to_be_visible(timeout=10000)
    for group_label, _items in GROUPS:
        expect(drawer.get_by_text(group_label, exact=True)).to_be_visible()


def test_setup_group_collapsed_by_default(page: Page, base_url: str) -> None:
    """Covers: KAL-NAV-002

    Runs before the routing loop below (pytest keeps in-file order), so the
    per-session storage still has no stored collapse choice for Setup.
    """
    _goto_phone(page, base_url)
    _open_drawer(page)
    drawer = _drawer(page)
    expect(drawer.get_by_text("Setup", exact=True)).to_be_visible(timeout=10000)
    expect(drawer.get_by_text("Institutions", exact=True)).to_be_hidden()
    drawer.get_by_text("Setup", exact=True).click()
    expect(drawer.get_by_text("Institutions", exact=True)).to_be_visible(timeout=5000)


def test_every_nav_entry_routes(page: Page, base_url: str) -> None:
    """Covers: KAL-NAV-004, KAL-NAV-005

    Clicks every sidebar entry (pinned + all groups, expanding collapsed
    groups first) and asserts the URL changes to the entry's page. The
    drawer is re-opened before each one: it is an overlay now and closes
    itself on navigation. ``_click_nav`` returns only once the page it
    routed to is live, so the drawer is never opened on a document that is
    about to be replaced.
    """
    _goto_phone(page, base_url)
    for label, path in PINNED:
        _open_drawer(page)
        _click_nav(page, label, path, base_url)
    for group_label, items in GROUPS:
        for label, path in items:
            _open_drawer(page)
            _ensure_group_expanded(page, group_label, items[0][0])
            _click_nav(page, label, path, base_url)


def _goto_desktop(page: Page, base_url: str, path: str) -> None:
    """Open *path* at desktop width, with the drawer at its full width.

    The rail width is a stored preference of the login the whole suite
    shares, so a file that ran earlier on the same app may have left it
    narrow. Every test here starts from the wide drawer it reads labels from.
    """
    page.set_viewport_size(DESKTOP)
    page.goto(f"{base_url}{path}")
    _connected(page)
    if page.locator(".q-drawer--mini").count():
        page.locator("[data-drawer-mini-toggle]").click()
        expect(page.locator(".q-drawer--mini")).to_have_count(0, timeout=10000)


def _shows_focus(control: Locator) -> None:
    """*control* has the keyboard's focus, and a ring that says so."""
    expect(control).to_be_focused()
    expect(control).to_have_css("outline-style", "solid")
    expect(control).to_have_css("outline-width", "2px")


def test_every_sidebar_entry_is_a_link(page: Page, base_url: str) -> None:
    """Covers: KAL-NAV-010"""
    # A NiceGUI page: Administration is one of the last left (the e2e login runs
    # the instance), and its drawer has every entry.
    _goto_desktop(page, base_url, "/admin")
    nav = page.get_by_role("navigation", name="Navigation", exact=True)

    entries = PINNED + [item for _group, items in GROUPS for item in items]
    for label, path in entries:
        # By text, and not by role: a collapsed group's links have no role.
        link = nav.locator("a").filter(has=page.get_by_text(label, exact=True))
        expect(link).to_have_attribute("href", path)
    # Nothing in there that only looks like an entry.
    expect(nav.locator(".q-item:not(a[href])")).to_have_count(0)

    current = nav.locator('[aria-current="page"]')
    expect(current).to_have_count(1)
    expect(current).to_have_attribute("href", "/admin")


def test_the_api_docs_entry_opens_a_new_tab(page: Page, base_url: str) -> None:
    """Covers: KAL-NAV-010"""
    # The SPA's drawer: the instance serves its docs, so the entry is there.
    _goto_desktop(page, base_url, "/settings/general")
    entry = _drawer(page).get_by_role("link", name="API Docs", exact=True)
    expect(entry).to_have_attribute("href", "/api-docs")
    expect(entry).to_have_attribute("target", "_blank")
    expect(entry).to_have_attribute("rel", "noopener")


def test_the_rail_of_icons_still_names_its_links(page: Page, base_url: str) -> None:
    """Covers: KAL-NAV-010

    The 64px rail hides the labels, and a link with no text has no name unless
    it carries one.
    """
    _goto_desktop(page, base_url, "/transactions")
    toggle = page.locator("[data-drawer-mini-toggle]")
    toggle.click()
    expect(page.locator(".q-drawer--mini")).to_have_count(1, timeout=10000)
    try:
        expect(_drawer(page).get_by_text("Budgets", exact=True)).to_be_hidden()
        expect(_drawer(page).get_by_role("link", name="Budgets", exact=True)).to_be_visible()
    finally:
        # The width is a stored preference the whole suite shares.
        toggle.click()
        expect(page.locator(".q-drawer--mini")).to_have_count(0, timeout=10000)


def test_a_group_opens_and_closes_from_the_keyboard(page: Page, base_url: str) -> None:
    """Covers: KAL-NAV-011"""
    _goto_desktop(page, base_url, "/transactions")
    drawer = _drawer(page)
    header = drawer.get_by_role("button", name="Setup", exact=True)
    accounts = drawer.get_by_role("link", name="Accounts", exact=True)
    # The whole suite shares the stored choice, so start from a known one.
    if header.get_attribute("aria-expanded") == "true":
        header.press("Enter")
    expect(header).to_have_attribute("aria-expanded", "false")
    expect(accounts).to_be_hidden()

    header.press("Enter")
    expect(header).to_have_attribute("aria-expanded", "true")
    expect(accounts).to_be_visible()
    _shows_focus(header)
    page.keyboard.press("Tab")
    _shows_focus(accounts)

    header.press("Space")
    expect(header).to_have_attribute("aria-expanded", "false")
    expect(accounts).to_be_hidden()


def test_a_palette_row_opens_from_the_keyboard(page: Page, base_url: str) -> None:
    """Covers: KAL-NAV-012"""
    _goto_desktop(page, base_url, "/transactions")
    page.keyboard.press("Control+k")
    dialog = page.get_by_role("dialog")
    expect(dialog.locator("input")).to_be_focused(timeout=10000)

    wizard = dialog.get_by_role("link", name="Financial Wizard", exact=True)
    # The second row: the first is the Dashboard.
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    _shows_focus(wizard)
    page.keyboard.press("Enter")

    expect(page).to_have_url(f"{base_url}/wizard", timeout=10000)


def test_the_phone_tabs_are_links_and_more_is_a_button(page: Page, base_url: str) -> None:
    """Covers: KAL-NAV-006"""
    _goto_phone(page, base_url, "/transactions")
    bar = page.get_by_role("navigation", name="Quick navigation", exact=True)

    for label, path in (
        ("Home", "/"),
        ("Ledger", "/transactions"),
        ("Add", "/transactions?new=1"),
        ("Plan", "/payment-calendar"),
    ):
        expect(bar.get_by_role("link", name=label, exact=True)).to_have_attribute("href", path)
    expect(bar.get_by_role("button", name="More", exact=True)).to_be_visible()
