package com.levango7.dataenginebdp.common.security;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertThrows;

/**
 * {@link UrlSecurityValidator} 的政策判据单测（台账 #142）。
 *
 * <p>覆盖：scheme 白名单、userinfo 拒绝、环回/私有/保留段、
 * IPv4-mapped IPv6（::ffff:x.x.x.x 按内嵌 IPv4 复核）、公网放行。</p>
 */
class UrlSecurityValidatorTest {

    @Test
    void httpAndHttpsSchemeAllowed() {
        assertDoesNotThrow(() -> UrlSecurityValidator.validateUrl("http://8.8.8.8/api"));
        assertDoesNotThrow(() -> UrlSecurityValidator.validateUrl("https://8.8.8.8/api"));
    }

    @Test
    void nonHttpSchemeRejected() {
        assertThrows(IllegalArgumentException.class, () -> UrlSecurityValidator.validateUrl("ftp://8.8.8.8/api"));
        assertThrows(IllegalArgumentException.class, () -> UrlSecurityValidator.validateUrl("file:///etc/passwd"));
        assertThrows(IllegalArgumentException.class, () -> UrlSecurityValidator.validateUrl("gopher://8.8.8.8"));
    }

    @Test
    void userinfoRejected() {
        assertThrows(IllegalArgumentException.class, () -> UrlSecurityValidator.validateUrl("http://user:pass@8.8.8.8/api"));
    }

    @Test
    void blankAndMissingHostRejected() {
        assertThrows(IllegalArgumentException.class, () -> UrlSecurityValidator.validateUrl(""));
        assertThrows(IllegalArgumentException.class, () -> UrlSecurityValidator.validateUrl("http://"));
    }

    @Test
    void loopbackAndPrivateRejected() {
        String[] blocked = {
            "http://localhost/api", "http://127.0.0.1/api", "http://127.0.0.2/api",
            "http://[::1]/api",
            "http://192.168.1.1/api", "http://10.0.0.1/api", "http://172.16.0.1/api",
            "http://169.254.0.1/api", "http://0.0.0.0/api",
        };
        for (String url : blocked) {
            assertThrows(IllegalArgumentException.class, () -> UrlSecurityValidator.validateUrl(url), url);
        }
    }

    @Test
    void reservedRangesRejected() {
        String[] blocked = {
            "http://100.64.0.1/api",
            "http://192.0.0.1/api",
            "http://192.0.2.1/api",
            "http://198.18.0.1/api",
            "http://198.51.100.1/api",
            "http://203.0.113.1/api",
            "http://224.0.0.1/api",
            "http://240.0.0.1/api",
        };
        for (String url : blocked) {
            assertThrows(IllegalArgumentException.class, () -> UrlSecurityValidator.validateUrl(url), url);
        }
    }

    @Test
    void ipv4MappedIpv6Rejected() {
        assertThrows(IllegalArgumentException.class, () -> UrlSecurityValidator.validateUrl("http://[::ffff:192.168.1.1]/api"));
        assertThrows(IllegalArgumentException.class, () -> UrlSecurityValidator.validateUrl("http://[::ffff:127.0.0.1]/api"));
        assertDoesNotThrow(() -> UrlSecurityValidator.validateUrl("http://[::ffff:8.8.8.8]/api"));
    }

    @Test
    void ipv6SpecialRangesRejected() {
        assertThrows(IllegalArgumentException.class, () -> UrlSecurityValidator.validateUrl("http://[::]/api"));
        assertThrows(IllegalArgumentException.class, () -> UrlSecurityValidator.validateUrl("http://[fc00::1]/api"));
        assertThrows(IllegalArgumentException.class, () -> UrlSecurityValidator.validateUrl("http://[fe80::1]/api"));
    }

    @Test
    void publicIpAllowed() {
        assertDoesNotThrow(() -> UrlSecurityValidator.validateUrl("http://8.8.8.8:8080/api"));
        assertDoesNotThrow(() -> UrlSecurityValidator.validateUrl("https://1.1.1.1/api"));
    }
}
