package com.levango7.dataenginebdp.mcpgov.service;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class PgRateLimiterTest {

    private JdbcTemplate jdbcTemplate;
    private PgRateLimiter limiter;

    @BeforeEach
    void setUp() {
        jdbcTemplate = mock(JdbcTemplate.class);
        limiter = new PgRateLimiter(jdbcTemplate, true);
    }

    @Test
    @DisplayName("激活判定")
    void active() {
        assertThat(limiter.isActive()).isTrue();
        assertThat(new PgRateLimiter(null, true).isActive()).isFalse();
        assertThat(new PgRateLimiter(jdbcTemplate, false).isActive())
                .isFalse();
    }

    @Test
    @DisplayName("CAS 命中 → 允许")
    void casHit_allowed() {
        // insert ignore（2 个绑定参数）
        when(jdbcTemplate.update(anyString(), any(), any())).thenReturn(1);
        // CAS update（3 个绑定参数）
        when(jdbcTemplate.update(anyString(), any(), any(), any()))
                .thenReturn(1);
        assertThat(limiter.tryAcquire(1L, 10)).isTrue();
    }

    @Test
    @DisplayName("CAS 未命中（已达上限）→ 拒绝")
    void casMiss_denied() {
        when(jdbcTemplate.update(anyString(), any(), any())).thenReturn(1);
        when(jdbcTemplate.update(anyString(), any(), any(), any()))
                .thenReturn(0);
        assertThat(limiter.tryAcquire(1L, 10)).isFalse();
    }

    @Test
    @DisplayName("任一 SQL 异常 → fail-open 允许")
    void casException_failOpen() {
        when(jdbcTemplate.update(anyString(), any(), any()))
                .thenThrow(new RuntimeException("db down"));
        when(jdbcTemplate.update(anyString(), any(), any(), any()))
                .thenThrow(new RuntimeException("db down"));
        assertThat(limiter.tryAcquire(1L, 10)).isTrue();
    }

    @Test
    @DisplayName("insert 未命中（行已存在）不影响 CAS")
    void insertIgnore_noConflict() {
        // insert ignore 返回 0（行已存在，幂等）
        when(jdbcTemplate.update(anyString(), any(), any())).thenReturn(0);
        when(jdbcTemplate.update(anyString(), any(), any(), any()))
                .thenReturn(1);
        assertThat(limiter.tryAcquire(1L, 10)).isTrue();
    }
}
