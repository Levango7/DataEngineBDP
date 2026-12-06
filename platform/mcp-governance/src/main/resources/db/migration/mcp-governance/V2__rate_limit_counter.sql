-- Flyway V2：分布式限流计数器表（PostgreSQL）
-- 行级 CAS 限流：每 (server_id, window_start) 一行，
-- call_count 达 rate_limit_per_minute 后拒绝。

create table if not exists mcp_rate_limit_counter (
    server_id    bigint not null,
    window_start bigint not null,
    call_count   bigint not null default 0,
    primary key (server_id, window_start)
);

comment on table mcp_rate_limit_counter is 'MCP 服务器分布式限流计数器（60 秒滑动窗口）';
comment on column mcp_rate_limit_counter.server_id is 'MCP 服务器 ID（mcp_server.id）';
comment on column mcp_rate_limit_counter.window_start is '窗口起始毫秒（System.currentTimeMillis）';
comment on column mcp_rate_limit_counter.call_count is '当前窗口内已调用次数';
