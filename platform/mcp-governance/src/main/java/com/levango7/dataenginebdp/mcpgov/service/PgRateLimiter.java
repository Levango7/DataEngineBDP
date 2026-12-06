package com.levango7.dataenginebdp.mcpgov.service;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

/**
 * MCP 服务器分布式限流器（PostgreSQL 行级 CAS）。
 *
 * <p>把第四刀④的内存滑动窗口限流升级为跨副本一致：
 * 每 (server_id, window_start) 一行计数器，
 * 通过 {@code UPDATE ... WHERE call_count < limit}
 * 的原子行级 CAS 递增，多副本同轮命中窗口时
 * 只有一个 CAS 命中执行递增，其余拒绝。</p>
 *
 * <p>opt-in：仅当 {@code mcp.rate-limit.pg-enabled=true}
 * 且 JdbcTemplate 可用（PG 数据源已配置）时激活；
 * 未激活时调用方回退内存窗口限流。</p>
 */
@Component
public class PgRateLimiter {

    private static final Logger log = LoggerFactory.getLogger(PgRateLimiter.class);

    private static final long WINDOW_MS = 60_000L;

    private final JdbcTemplate jdbcTemplate;

    private final boolean pgEnabled;

    /**
     * 单构造器（Spring 自动检测；JdbcTemplate 可选注入）。
     *
     * @param jdbcTemplate PG JdbcTemplate（可空）
     * @param pgEnabled    分布式限流开关
     */
    @org.springframework.beans.factory.annotation.Autowired
    public PgRateLimiter(
            JdbcTemplate jdbcTemplate,
            @org.springframework.beans.factory.annotation.Value(
                    "${mcp.rate-limit.pg-enabled:false}") boolean pgEnabled) {
        this.jdbcTemplate = jdbcTemplate;
        this.pgEnabled = pgEnabled;
    }

    /** 限流器是否激活。 */
    public boolean isActive() {
        return pgEnabled && jdbcTemplate != null;
    }

    /**
     * 尝试为一次调用获取限流配额（行级 CAS）。
     *
     * @param serverId 服务器 ID
     * @param limit    每分钟调用上限
     * @return {@code true} 表示允许（配额获取成功）
     */
    public boolean tryAcquire(long serverId, int limit) {
        if (!isActive()) {
            return true;
        }
        long windowStart = System.currentTimeMillis() / WINDOW_MS * WINDOW_MS;
        try {
            // 确保当前窗口计数器行存在（幂等）
            jdbcTemplate.update(
                    "INSERT INTO mcp_rate_limit_counter (server_id, window_start, call_count) "
                            + "VALUES (?, ?, 0) ON CONFLICT (server_id, window_start) DO NOTHING",
                    serverId, windowStart);
            // 行级 CAS 递增：仅当 call_count < limit 时 +1
            int updated = jdbcTemplate.update(
                    "UPDATE mcp_rate_limit_counter "
                            + "SET call_count = call_count + 1 "
                            + "WHERE server_id = ? AND window_start = ? AND call_count < ?",
                    serverId, windowStart, limit);
            return updated > 0;
        } catch (Exception e) {
            // 限流器故障 fail-open：不阻断调用（治理层非关键路径）
            log.warn("分布式限流 CAS 失败，按允许处理 serverId={} err={}",
                    serverId, e.getMessage());
            return true;
        }
    }
}
