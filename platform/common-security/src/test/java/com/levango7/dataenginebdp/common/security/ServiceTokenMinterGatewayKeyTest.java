package com.levango7.dataenginebdp.common.security;

import static org.assertj.core.api.Assertions.assertThat;

import io.jsonwebtoken.Claims;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * B3（台账 B-1）：签发的服务令牌必须带网关 consumer 标识 claim。
 *
 * <p>APISIX 的 jwt-auth 用 token 里的 {@code key} claim 匹配 consumer
 * （容器内 {@code plugins/jwt-auth.lua} 的 {@code consumers_kv(..., "key")}）。
 * 缺该 claim 时，经网关的请求一律 401 —— 这正是 B-1 里「开关打开即全量 401」
 * 的成因。本测试把该约定钉在签发侧，避免"网关切了、签发忘了"的漂移。
 *
 * <p>期望值 {@code platform} 必须与 STATUS.yaml 的
 * {@code gateway.auth.consumer_key} 一致（APISIX 契约测试同源校验）。
 */
class ServiceTokenMinterGatewayKeyTest {

    private static final String SECRET = "b3-verify-secret-for-unit-test-32bytes!!";
    private static final String ISSUER = "shuqing-bigdata";

    @Test
    @DisplayName("服务令牌含 key=platform claim（网关 jwt-auth 匹配 consumer 用）")
    void mintedTokenCarriesGatewayConsumerKey() {
        String token = ServiceTokenMinter.mint(SECRET, ISSUER, "tenant-b3", "catalog");

        Claims claims = Jwts.parser()
                .verifyWith(Keys.hmacShaKeyFor(SECRET.getBytes(StandardCharsets.UTF_8)))
                .build()
                .parseSignedClaims(token)
                .getPayload();

        assertThat(claims.get("key", String.class))
                .as("网关 consumer 标识 claim 缺失或取值漂移，APISIX jwt-auth 将无法匹配 consumer")
                .isEqualTo("platform");
    }

    @Test
    @DisplayName("原有 claim 不受影响（tenantId / act / sub / iss）")
    void existingClaimsUnchanged() {
        String token = ServiceTokenMinter.mint(SECRET, ISSUER, "tenant-b3", "catalog");

        Map<String, Object> claims = Jwts.parser()
                .verifyWith(Keys.hmacShaKeyFor(SECRET.getBytes(StandardCharsets.UTF_8)))
                .build()
                .parseSignedClaims(token)
                .getPayload();

        assertThat(claims.get("tenantId")).isEqualTo("tenant-b3");
        assertThat(claims.get("act")).isEqualTo("service");
        assertThat(claims.get("sub")).isEqualTo("catalog");
        assertThat(claims.get("iss")).isEqualTo(ISSUER);
    }
}