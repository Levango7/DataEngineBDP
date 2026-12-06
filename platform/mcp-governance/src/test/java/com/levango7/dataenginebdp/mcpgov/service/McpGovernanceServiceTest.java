package com.levango7.dataenginebdp.mcpgov.service;

import com.levango7.dataenginebdp.mcpgov.model.McpServer;
import com.levango7.dataenginebdp.mcpgov.repository.McpServerRepository;
import com.levango7.dataenginebdp.mcpgov.service.PgRateLimiter;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.Optional;
import java.util.concurrent.atomic.AtomicLong;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

class McpGovernanceServiceTest {

    private McpServerRepository repository;
    private McpGovernanceService service;
    private final AtomicLong seq = new AtomicLong();

    @BeforeEach
    void setUp() {
        repository = mock(McpServerRepository.class);
        // save：未赋 id 时分配自增 id
        when(repository.save(any(McpServer.class))).thenAnswer(inv -> {
            McpServer s = inv.getArgument(0);
            if (s.getId() == null) {
                s.setId(seq.incrementAndGet());
            }
            return s;
        });
        // PgRateLimiter 未激活（无 JdbcTemplate），回退内存窗口
        PgRateLimiter inactive = new PgRateLimiter(null, false);
        service = new McpGovernanceService(repository, inactive);
    }

    private McpServer registered(String name, Integer rateLimit) {
        McpServer s = service.register(name, "http://" + name + ":8080/mcp",
                null, rateLimit, "t1");
        when(repository.findById(s.getId())).thenReturn(Optional.of(s));
        return s;
    }

    @Test
    @DisplayName("注册 → 停用")
    void registerDisable() {
        McpServer s = registered("weather", 60);
        assertThat(s.getId()).isNotNull();
        assertThat(s.getEnabled()).isTrue();
        assertThat(s.getCallCount()).isZero();

        McpServer disabled = service.disable(s.getId(), "t1");
        assertThat(disabled.getEnabled()).isFalse();
    }

    @Test
    @DisplayName("计量：recordCall 累计 callCount")
    void metering() {
        McpServer s = registered("calc", null);
        assertThat(service.recordCall(s.getId(), "t1"))
                .isEqualTo(McpGovernanceService.CallOutcome.ALLOWED);
        assertThat(service.recordCall(s.getId(), "t1"))
                .isEqualTo(McpGovernanceService.CallOutcome.ALLOWED);
        assertThat(s.getCallCount()).isEqualTo(2L);
    }

    @Test
    @DisplayName("限流：超过 rateLimitPerMinute 拒绝")
    void rateLimit() {
        McpServer s = registered("strict", 2);
        assertThat(service.recordCall(s.getId(), "t1"))
                .isEqualTo(McpGovernanceService.CallOutcome.ALLOWED);
        assertThat(service.recordCall(s.getId(), "t1"))
                .isEqualTo(McpGovernanceService.CallOutcome.ALLOWED);
        assertThat(service.recordCall(s.getId(), "t1"))
                .isEqualTo(McpGovernanceService.CallOutcome.RATE_LIMITED);
        // 被限流那次也累计计量
        assertThat(s.getCallCount()).isEqualTo(3L);
    }

    @Test
    @DisplayName("停用后调用 → DISABLED")
    void disabledCall() {
        McpServer s = registered("off", null);
        service.disable(s.getId(), "t1");
        assertThat(service.recordCall(s.getId(), "t1"))
                .isEqualTo(McpGovernanceService.CallOutcome.DISABLED);
    }

    @Test
    @DisplayName("未找到 → NOT_FOUND")
    void notFound() {
        assertThat(service.recordCall(999L, "t1"))
                .isEqualTo(McpGovernanceService.CallOutcome.NOT_FOUND);
    }

    @Test
    @DisplayName("不限流（rateLimitPerMinute 为 null）→ 恒 ALLOWED")
    void noRateLimit() {
        McpServer s = registered("free", null);
        for (int i = 0; i < 10; i++) {
            assertThat(service.recordCall(s.getId(), "t1"))
                    .isEqualTo(McpGovernanceService.CallOutcome.ALLOWED);
        }
    }

    @Test
    @DisplayName("跨租户停用 → 拒绝")
    void crossTenantDisable_rejected() {
        McpServer s = registered("mine", null);
        when(repository.findById(s.getId())).thenAnswer(inv -> {
            McpServer copy = new McpServer();
            copy.setId(s.getId());
            copy.setName("mine");
            copy.setTenantId("t1");
            return Optional.of(copy);
        });
        assertThatThrownBy(() -> service.disable(s.getId(), "t2"))
                .isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    @DisplayName("PG 限流激活时走行级 CAS，拒绝时返回 RATE_LIMITED")
    void pgRateLimit_active() {
        org.springframework.jdbc.core.JdbcTemplate jt =
                org.mockito.Mockito.mock(
                        org.springframework.jdbc.core.JdbcTemplate.class);
        // insert ignore 返回 1，CAS update 返回 0（已达上限）
        when(jt.update(org.mockito.ArgumentMatchers.anyString(),
                org.mockito.ArgumentMatchers.any(),
                org.mockito.ArgumentMatchers.anyLong()))
                .thenReturn(1);
        when(jt.update(org.mockito.ArgumentMatchers.anyString(),
                org.mockito.ArgumentMatchers.any(),
                org.mockito.ArgumentMatchers.anyLong(),
                org.mockito.ArgumentMatchers.anyInt()))
                .thenReturn(0);
        PgRateLimiter active = new PgRateLimiter(jt, true);
        McpGovernanceService pgService =
                new McpGovernanceService(repository, active);

        McpServer s = pgService.register("strict", "http://strict:8080/mcp",
                null, 2, "t1");
        when(repository.findById(s.getId())).thenReturn(Optional.of(s));
        assertThat(pgService.recordCall(s.getId(), "t1"))
                .isEqualTo(McpGovernanceService.CallOutcome.RATE_LIMITED);
    }
}
