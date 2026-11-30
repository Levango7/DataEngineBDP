package com.levango7.dataenginebdp.sqlgateway.virtual.adapter;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** headers 双控行为对账（台账 #142 补审：大小写/变形/CRLF 绕过与合法头放行）。 */
class RestVirtualAdapterHeadersTest {

    @Test
    void forbiddenHostHeaderRejected() {
        assertFalse(RestVirtualAdapter.isHeaderAllowed("Host", "evil.com"));
        assertFalse(RestVirtualAdapter.isHeaderAllowed("host", "evil.com"));
        assertFalse(RestVirtualAdapter.isHeaderAllowed("HOST", "evil.com"));
    }

    @Test
    void forbiddenAuthorizationHeaderRejected() {
        assertFalse(RestVirtualAdapter.isHeaderAllowed("Authorization", "Bearer x"));
        assertFalse(RestVirtualAdapter.isHeaderAllowed("authorization", "Bearer x"));
        assertFalse(RestVirtualAdapter.isHeaderAllowed("AUTHORIZATION", "Bearer x"));
    }

    @Test
    void xForwardedAndProxyPrefixedRejected() {
        assertFalse(RestVirtualAdapter.isHeaderAllowed("X-Forwarded-For", "1.2.3.4"));
        assertFalse(RestVirtualAdapter.isHeaderAllowed("x-forwarded-host", "evil.com"));
        assertFalse(RestVirtualAdapter.isHeaderAllowed("X-FORWARDED-PROTO", "https"));
        assertFalse(RestVirtualAdapter.isHeaderAllowed("Proxy-Authorization", "Basic x"));
        assertFalse(RestVirtualAdapter.isHeaderAllowed("proxy-connection", "keep-alive"));
        assertFalse(RestVirtualAdapter.isHeaderAllowed("Proxy-Connection", "keep-alive"));
    }

    @Test
    void crlfInjectionRejected() {
        assertFalse(RestVirtualAdapter.isHeaderAllowed("X-Custom", "a\r\nb"));
        assertFalse(RestVirtualAdapter.isHeaderAllowed("X-Custom", "a\nb"));
        assertFalse(RestVirtualAdapter.isHeaderAllowed("X-Custom", "a\rb"));
        assertFalse(RestVirtualAdapter.isHeaderAllowed("X-Cus\rtom", "v"));
        assertFalse(RestVirtualAdapter.isHeaderAllowed("X-Cus\ntom", "v"));
    }

    @Test
    void nullKeyValueRejected() {
        assertFalse(RestVirtualAdapter.isHeaderAllowed(null, "v"));
        assertFalse(RestVirtualAdapter.isHeaderAllowed("X-Custom", null));
    }

    @Test
    void benignHeadersAllowed() {
        assertTrue(RestVirtualAdapter.isHeaderAllowed("Content-Type", "application/json"));
        assertTrue(RestVirtualAdapter.isHeaderAllowed("Accept", "application/json"));
        assertTrue(RestVirtualAdapter.isHeaderAllowed("X-Request-Id", "abc-123"));
        assertTrue(RestVirtualAdapter.isHeaderAllowed("User-Agent", "it-test"));
    }
}
