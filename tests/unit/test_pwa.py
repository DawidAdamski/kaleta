# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unit tests for the PWA module (pwa.py).

Covers:
- pwa_head() contains all required HTML tags and script
- Static files exist on disk (manifest.json, sw.js, icon.svg)
- manifest.json is valid JSON with required PWA fields
- The manifest's icons exist and have the size they claim
- sw.js contains the expected service-worker event listeners and cache identifier
- offline.html needs nothing but itself
- _STATIC_DIR resolves to the correct absolute path
"""

from __future__ import annotations

import json
import re
import struct
from pathlib import Path

import pytest

from kaleta.pwa import _STATIC_DIR, pwa_head

PWA_HEAD = pwa_head(dark=False)


def _png_size(path: Path) -> str:
    """``WxH`` from the PNG header: the signature, then the IHDR chunk."""
    header = path.read_bytes()[:24]
    assert header[:8] == b"\x89PNG\r\n\x1a\n", f"{path.name} is not a PNG"
    width, height = struct.unpack(">II", header[16:24])
    return f"{width}x{height}"


# ---------------------------------------------------------------------------
# pwa_head() content
# ---------------------------------------------------------------------------


class TestPwaHead:
    """pwa_head() must include every tag required for a PWA-capable page."""

    def test_manifest_link_present(self):
        assert '<link rel="manifest" href="/manifest.json">' in PWA_HEAD

    def test_icon_link_present(self):
        assert 'href="/static/icons/icon.svg"' in PWA_HEAD

    def test_theme_color_meta_present(self):
        assert '<meta name="theme-color" content="#F3EFE7">' in PWA_HEAD

    def test_theme_color_follows_the_mode(self):
        dark = pwa_head(dark=True)
        assert '<meta name="theme-color" content="#171613">' in dark
        assert "#F3EFE7" not in dark

    def test_mobile_web_app_capable_meta_present(self):
        assert '<meta name="mobile-web-app-capable" content="yes">' in PWA_HEAD

    def test_apple_mobile_web_app_capable_meta_present(self):
        assert '<meta name="apple-mobile-web-app-capable" content="yes">' in PWA_HEAD

    def test_apple_mobile_web_app_status_bar_style_meta_present(self):
        assert '<meta name="apple-mobile-web-app-status-bar-style" content="default">' in PWA_HEAD

    def test_apple_mobile_web_app_title_meta_present(self):
        assert '<meta name="apple-mobile-web-app-title" content="Kaleta">' in PWA_HEAD

    def test_apple_touch_icon_link_present(self):
        assert '<link rel="apple-touch-icon" href="/static/icons/icon-180.png">' in PWA_HEAD

    def test_service_worker_registration_script_present(self):
        assert "serviceWorker" in PWA_HEAD
        assert "navigator.serviceWorker.register('/sw.js')" in PWA_HEAD

    def test_service_worker_registration_guarded_by_feature_check(self):
        assert "'serviceWorker' in navigator" in PWA_HEAD

    def test_head_is_non_empty_string(self):
        assert isinstance(PWA_HEAD, str)
        assert len(PWA_HEAD) > 0

    def test_head_does_not_start_or_end_with_whitespace(self):
        # .strip() is applied in the module — verify no leading/trailing blank lines
        assert PWA_HEAD.strip() == PWA_HEAD


# ---------------------------------------------------------------------------
# Static directory
# ---------------------------------------------------------------------------


class TestStaticDir:
    """_STATIC_DIR must point to the real static folder inside the package."""

    def test_static_dir_is_path_object(self):
        assert isinstance(_STATIC_DIR, Path)

    def test_static_dir_exists(self):
        assert _STATIC_DIR.exists(), f"_STATIC_DIR does not exist: {_STATIC_DIR}"

    def test_static_dir_is_directory(self):
        assert _STATIC_DIR.is_dir(), f"_STATIC_DIR is not a directory: {_STATIC_DIR}"

    def test_static_dir_named_static(self):
        assert _STATIC_DIR.name == "static"

    def test_static_dir_parent_is_kaleta_package(self):
        # The parent folder should be the kaleta package directory
        assert _STATIC_DIR.parent.name == "kaleta"


# ---------------------------------------------------------------------------
# Static files exist on disk
# ---------------------------------------------------------------------------


class TestStaticFilesExist:
    """Every static asset referenced by the PWA must be present on disk."""

    def test_manifest_json_exists(self):
        assert (_STATIC_DIR / "manifest.json").is_file()

    def test_sw_js_exists(self):
        assert (_STATIC_DIR / "sw.js").is_file()

    def test_icon_svg_exists(self):
        assert (_STATIC_DIR / "icons" / "icon.svg").is_file()

    def test_icons_directory_exists(self):
        assert (_STATIC_DIR / "icons").is_dir()


# ---------------------------------------------------------------------------
# manifest.json content
# ---------------------------------------------------------------------------


class TestManifestJson:
    """manifest.json must be valid JSON containing required PWA fields."""

    @pytest.fixture(scope="class")
    @classmethod
    def manifest(cls) -> dict:
        raw = (_STATIC_DIR / "manifest.json").read_text(encoding="utf-8")
        return json.loads(raw)

    def test_manifest_is_valid_json(self):
        raw = (_STATIC_DIR / "manifest.json").read_text(encoding="utf-8")
        parsed = json.loads(raw)  # raises json.JSONDecodeError if invalid
        assert isinstance(parsed, dict)

    def test_manifest_has_name(self, manifest: dict):
        assert "name" in manifest
        assert manifest["name"] == "Kaleta"

    def test_manifest_has_short_name(self, manifest: dict):
        assert "short_name" in manifest
        assert isinstance(manifest["short_name"], str)

    def test_manifest_has_start_url(self, manifest: dict):
        assert "start_url" in manifest
        assert manifest["start_url"] == "/"

    def test_manifest_has_display(self, manifest: dict):
        assert "display" in manifest
        assert manifest["display"] == "standalone"

    def test_manifest_has_icons(self, manifest: dict):
        assert "icons" in manifest
        assert isinstance(manifest["icons"], list)
        assert len(manifest["icons"]) >= 1

    def test_manifest_icons_have_required_fields(self, manifest: dict):
        required_icon_keys = {"src", "sizes", "type"}
        for icon in manifest["icons"]:
            missing = required_icon_keys - icon.keys()
            assert not missing, f"Icon entry missing keys: {missing}"

    def test_manifest_icons_exist_and_have_the_size_they_claim(self, manifest: dict):
        for icon in manifest["icons"]:
            path = _STATIC_DIR / icon["src"].removeprefix("/static/")
            assert path.is_file(), icon["src"]
            if icon["type"] == "image/png":
                assert _png_size(path) == icon["sizes"], icon["src"]

    def test_manifest_offers_the_sizes_an_install_needs(self, manifest: dict):
        sizes = {i["sizes"] for i in manifest["icons"] if i["type"] == "image/png"}
        assert sizes == {"192x192", "512x512"}

    def test_only_the_padded_icon_is_maskable(self, manifest: dict):
        maskable = [i["src"] for i in manifest["icons"] if "maskable" in i.get("purpose", "")]
        assert maskable == ["/static/icons/icon-maskable-512.png"]

    def test_apple_touch_icon_has_its_size(self):
        assert _png_size(_STATIC_DIR / "icons" / "icon-180.png") == "180x180"

    def test_manifest_has_theme_color(self, manifest: dict):
        assert "theme_color" in manifest
        assert manifest["theme_color"] == "#F3EFE7"

    def test_manifest_has_background_color(self, manifest: dict):
        assert "background_color" in manifest

    def test_manifest_scope_is_root(self, manifest: dict):
        assert manifest.get("scope") == "/"


# ---------------------------------------------------------------------------
# sw.js content
# ---------------------------------------------------------------------------


class TestServiceWorkerJs:
    """sw.js must contain the cache identifier and all three lifecycle listeners."""

    @pytest.fixture(scope="class")
    @classmethod
    def sw_content(cls) -> str:
        return (_STATIC_DIR / "sw.js").read_text(encoding="utf-8")

    def test_sw_defines_cache_name(self, sw_content: str):
        assert "CACHE_NAME" in sw_content

    def test_sw_cache_name_has_kaleta_prefix(self, sw_content: str):
        assert "kaleta" in sw_content

    def test_sw_has_install_event_listener(self, sw_content: str):
        assert "addEventListener('install'" in sw_content

    def test_sw_has_activate_event_listener(self, sw_content: str):
        assert "addEventListener('activate'" in sw_content

    def test_sw_has_fetch_event_listener(self, sw_content: str):
        assert "addEventListener('fetch'" in sw_content

    def test_sw_install_opens_cache(self, sw_content: str):
        assert "caches.open" in sw_content

    def test_sw_activate_deletes_old_caches(self, sw_content: str):
        assert "caches.delete" in sw_content

    def test_sw_fetch_uses_caches_match(self, sw_content: str):
        assert "caches.match" in sw_content

    def test_sw_skips_waiting_on_install(self, sw_content: str):
        assert "skipWaiting" in sw_content

    def test_sw_claims_clients_on_activate(self, sw_content: str):
        assert "clients.claim" in sw_content

    def test_sw_leaves_everything_but_navigations_alone(self, sw_content: str):
        handler = sw_content[sw_content.index("addEventListener('fetch'") :]
        guard = handler.index("if (request.mode !== 'navigate') return;")
        assert guard < handler.index("respondWith")

    def test_sw_stores_nothing_it_fetched(self, sw_content: str):
        assert "cache.put" not in sw_content
        assert "addAll" not in sw_content
        assert sw_content.count("cache.add(") == 1

    def test_sw_is_non_empty(self, sw_content: str):
        assert len(sw_content.strip()) > 0


# ---------------------------------------------------------------------------
# offline.html content
# ---------------------------------------------------------------------------


class TestOfflinePage:
    """The page is shown when nothing else can be fetched."""

    @pytest.fixture(scope="class")
    @classmethod
    def offline_page(cls) -> str:
        return (_STATIC_DIR / "offline.html").read_text(encoding="utf-8")

    def test_offline_page_loads_nothing(self, offline_page: str):
        assert not re.search(r"<(script|link|img|iframe)\b|\bsrc=|url\(|@import", offline_page)

    def test_offline_page_speaks_both_languages(self, offline_page: str):
        assert '<html lang="en">' in offline_page
        assert '<p lang="pl">' in offline_page

    def test_offline_page_offers_a_way_back(self, offline_page: str):
        assert '<a href="/">' in offline_page

    def test_offline_page_follows_the_system_colours(self, offline_page: str):
        assert "prefers-color-scheme: dark" in offline_page
