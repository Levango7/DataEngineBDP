package com.levango7.dataenginebdp.mcpgov.service;

import com.levango7.dataenginebdp.mcpgov.model.McpServer;
import com.levango7.dataenginebdp.mcpgov.repository.McpServerRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

/**
 * MCP 治理服务：注册/计量/限流。
 *
 * <p>治理与编排层，自身不是 agent，不实现 ReAct/agent 运行时。</p>
 */
@Service
public class McpGovernanceService {

    private static final Logger log = LoggerFactory.getLogger(McpGovernanceService.class);

    private final McpServerRepository repository;

    public McpGovernanceService(McpServerRepository repository) {
        this.repository = repository;
    }

    /** 注册一个 MCP 服务器。 */
    @Transactional
    public McpServer register(String name, String endpoint, String description,
                              Integer rateLimitPerMinute, String tenantId) {
        McpServer server = new McpServer();
        server.setName(name);
        server.setEndpoint(endpoint);
        server.setDescription(description);
        server.setEnabled(Boolean.TRUE);
        server.setTenantId(tenantId);
        server.setCallCount(0L);
        server.setRateLimitPerMinute(rateLimitPerMinute);
        server.setWindowStart(0L);
        server.setWindowCalls(0L);
        return repository.save(server);
    }

    /** 列出租户下全部 MCP 服务器。 */
    public List<McpServer> list(String tenantId) {
        return repository.findByTenantIdOrderByEnabledDescNameAsc(tenantId);
    }

    /** 停用指定 MCP 服务器。 */
    @Transactional
    public McpServer disable(Long id, String tenantId) {
        McpServer server = findOwned(id, tenantId);
        server.setEnabled(Boolean.FALSE);
        return repository.save(server);
    }

    /**
     * 记录一次调用并做限流判定。
     *
     * @return 判定结果（allowed / rate_limited / disabled / not_found）
     */
    @Transactional
    public CallOutcome recordCall(Long id, String tenantId) {
        McpServer server = repository.findById(id).orElse(null);
        if (server == null) {
            return CallOutcome.NOT_FOUND;
        }
        if (!Boolean.TRUE.equals(server.getEnabled())) {
            return CallOutcome.DISABLED;
        }
        // 计量：累计调用次数
        server.setCallCount(server.getCallCount() + 1L);

        // 限流：60 秒滑动窗口
        Integer limit = server.getRateLimitPerMinute();
        if (limit != null && limit > 0) {
            long now = System.currentTimeMillis();
            long windowStart = server.getWindowStart() == null ? 0L
                    : server.getWindowStart();
            if (now - windowStart > 60_000L) {
                server.setWindowStart(now);
                server.setWindowCalls(1L);
            } else {
                long calls = (server.getWindowCalls() == null ? 0L
                        : server.getWindowCalls()) + 1L;
                server.setWindowCalls(calls);
                if (calls > limit) {
                    return CallOutcome.RATE_LIMITED;
                }
            }
        }
        repository.save(server);
        return CallOutcome.ALLOWED;
    }

    private McpServer findOwned(Long id, String tenantId) {
        return repository.findById(id)
                .filter(s -> s.getTenantId().equals(tenantId))
                .orElseThrow(() -> new IllegalArgumentException(
                        "mcp server not found or not owned: " + id));
    }

    /** 调用判定结果。 */
    public enum CallOutcome {
        /** 允许。 */
        ALLOWED,
        /** 限流拒绝。 */
        RATE_LIMITED,
        /** 已停用。 */
        DISABLED,
        /** 未找到。 */
        NOT_FOUND
    }
}
