"""url_security 的政策判据单测（台账 #142 线2，与 Java UrlSecurityValidatorTest 同口径）。"""

from __future__ import annotations

import pytest

from llmops.services.url_security import SsrfBlockedError, validate_url_security


@pytest.mark.parametrize(
    "url",
    [
        "http://8.8.8.8/api",
        "https://1.1.1.1/api",
        "http://[::ffff:8.8.8.8]/api",
    ],
)
def test_public_allowed(url):
    validate_url_security(url)


@pytest.mark.parametrize(
    "url",
    [
        "ftp://8.8.8.8/api",
        "file:///etc/passwd",
        "gopher://8.8.8.8",
    ],
)
def test_non_http_scheme_rejected(url):
    with pytest.raises(SsrfBlockedError):
        validate_url_security(url)


def test_userinfo_rejected():
    with pytest.raises(SsrfBlockedError):
        validate_url_security("http://user:pass@8.8.8.8/api")


@pytest.mark.parametrize("url", ["", "http://"])
def test_blank_and_missing_host_rejected(url):
    with pytest.raises(SsrfBlockedError):
        validate_url_security(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/api",
        "http://127.0.0.1/api",
        "http://127.0.0.2/api",
        "http://[::1]/api",
        "http://192.168.1.1/api",
        "http://10.0.0.1/api",
        "http://172.16.0.1/api",
        "http://169.254.0.1/api",
        "http://0.0.0.0/api",
    ],
)
def test_loopback_and_private_rejected(url):
    with pytest.raises(SsrfBlockedError):
        validate_url_security(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://100.64.0.1/api",
        "http://100.127.255.254/api",
        "http://192.0.0.1/api",
        "http://192.0.2.1/api",
        "http://198.18.0.1/api",
        "http://198.51.100.1/api",
        "http://203.0.113.1/api",
        "http://224.0.0.1/api",
        "http://240.0.0.1/api",
    ],
)
def test_reserved_ranges_rejected(url):
    with pytest.raises(SsrfBlockedError):
        validate_url_security(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://[::ffff:192.168.1.1]/api",
        "http://[::ffff:127.0.0.1]/api",
    ],
)
def test_ipv4_mapped_ipv6_rejected(url):
    with pytest.raises(SsrfBlockedError):
        validate_url_security(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://[::]/api",
        "http://[fc00::1]/api",
        "http://[fe80::1]/api",
    ],
)
def test_ipv6_special_ranges_rejected(url):
    with pytest.raises(SsrfBlockedError):
        validate_url_security(url)


def test_cgnat_boundary():
    # 100.128.0.1 出 CGNAT 段（100.64.0.0/10）⇒ 公网放行
    validate_url_security("http://100.128.0.1/api")
