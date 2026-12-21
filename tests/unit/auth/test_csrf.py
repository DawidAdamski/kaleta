# SPDX-License-Identifier: AGPL-3.0-or-later
"""The decisions behind a cookie write, on plain header values."""

from __future__ import annotations

import pytest
from starlette.datastructures import Headers

from kaleta.auth.csrf import RequestSource, csrf_token_matches, derive_csrf_token


def _source(
    *, site: str | None = None, origin: str | None = None, host: str | None = "kaleta.lan:8080"
) -> RequestSource:
    given = {"sec-fetch-site": site, "origin": origin, "host": host}
    return RequestSource.from_headers(Headers({k: v for k, v in given.items() if v is not None}))


class TestFetchSite:
    def test_only_same_origin_passes(self) -> None:
        assert _source(site="same-origin").is_same_origin(None)

    @pytest.mark.parametrize("site", ["same-site", "cross-site", "none", "", "Same-Origin"])
    def test_anything_else_is_refused_whatever_origin_says(self, site: str) -> None:
        assert not _source(site=site, origin="http://kaleta.lan:8080").is_same_origin(None)

    def test_same_origin_is_enough_behind_a_proxy_that_rewrites_host(self) -> None:
        source = _source(site="same-origin", origin="https://money.example", host="app:8080")
        assert source.is_same_origin(None)

    def test_a_repeated_header_is_refused(self) -> None:
        raw = [(b"sec-fetch-site", b"same-origin")] * 2
        assert not RequestSource.from_headers(Headers(raw=raw)).is_same_origin(None)


class TestOriginAgainstHost:
    @pytest.mark.parametrize(
        ("origin", "host"),
        [
            ("http://kaleta.lan:8080", "kaleta.lan:8080"),
            ("http://KALETA.lan:8080", "kaleta.lan:8080"),
            ("http://192.168.1.10:8080", "192.168.1.10:8080"),
            ("http://[::1]:8080", "[::1]:8080"),
            # TLS ended at the proxy: the scheme differs, host and port do not.
            ("https://money.example", "money.example"),
            ("https://money.example", "money.example:443"),
        ],
    )
    def test_the_same_host_and_port_pass(self, origin: str, host: str) -> None:
        assert _source(origin=origin, host=host).is_same_origin(None)

    @pytest.mark.parametrize("extra", ["/x", "?a", "#a", "\t", " ", "\n"])
    def test_a_host_header_with_anything_after_the_port_is_refused(self, extra: str) -> None:
        source = _source(origin="http://kaleta.lan:8080", host=f"kaleta.lan:8080{extra}")
        assert not source.is_same_origin(None)

    @pytest.mark.parametrize(
        ("origin", "host"),
        [
            ("http://kaleta.lan:9090", "kaleta.lan:8080"),
            ("http://kaleta.lan", "kaleta.lan:8080"),
            ("http://kaleta.lan:8080", "kaleta.lan"),
            ("https://money.example", "money.example:80"),
            ("https://money.example.other.example", "money.example"),
            ("https://sub.money.example", "money.example"),
        ],
    )
    def test_another_host_or_port_is_refused(self, origin: str, host: str) -> None:
        assert not _source(origin=origin, host=host).is_same_origin(None)

    @pytest.mark.parametrize(
        "origin",
        [
            None,
            "",
            "null",
            "kaleta.lan:8080",
            "ftp://kaleta.lan:8080",
            "http://",
            "http://kaleta.lan:8080/",
            "http://kaleta.lan:8080?x",
            "http://me@kaleta.lan:8080",
            "http://kaleta.lan:port",
            "http://kaleta.lan:99999",
            "http://[::1",
        ],
    )
    def test_no_usable_origin_is_refused(self, origin: str | None) -> None:
        assert not _source(origin=origin).is_same_origin(None)

    @pytest.mark.parametrize("host", [None, "", "me@kaleta.lan:8080", "kaleta.lan:port"])
    def test_no_usable_host_is_refused(self, host: str | None) -> None:
        assert not _source(origin="http://kaleta.lan:8080", host=host).is_same_origin(None)

    @pytest.mark.parametrize("repeated", [b"origin", b"host"])
    def test_a_repeated_header_is_refused(self, repeated: bytes) -> None:
        raw = [(b"origin", b"http://kaleta.lan:8080"), (b"host", b"kaleta.lan:8080")]
        assert RequestSource.from_headers(Headers(raw=raw)).is_same_origin(None)
        raw += [pair for pair in raw if pair[0] == repeated]
        assert not RequestSource.from_headers(Headers(raw=raw)).is_same_origin(None)


class TestOriginAgainstPublicUrl:
    @pytest.mark.parametrize(
        "public_url",
        ["https://money.example", "https://money.example/", "https://money.example:443/app"],
    )
    def test_its_origin_passes(self, public_url: str) -> None:
        source = _source(origin="https://money.example", host="app:8080")
        assert source.is_same_origin(public_url)

    @pytest.mark.parametrize(
        "public_url",
        [None, "", "http://money.example", "https://money.example:8443", "money.example"],
    )
    def test_another_origin_is_refused(self, public_url: str | None) -> None:
        source = _source(origin="https://money.example", host="app:8080")
        assert not source.is_same_origin(public_url)


class TestToken:
    def test_it_is_stable_and_belongs_to_one_session_and_one_secret(self) -> None:
        token = derive_csrf_token("secret", "session-1")
        assert token == derive_csrf_token("secret", "session-1")
        assert len(token) == 64
        assert token != derive_csrf_token("secret", "session-2")
        assert token != derive_csrf_token("other secret", "session-1")

    def test_only_the_exact_value_once_matches(self) -> None:
        token = derive_csrf_token("secret", "session-1")
        assert csrf_token_matches([token], token)
        for given in ([], [""], [token[:-1]], [token.upper() + "x"], [token, token], ["żółw"]):
            assert not csrf_token_matches(given, token)

    def test_without_a_session_nothing_matches(self) -> None:
        assert not csrf_token_matches([""], None)
