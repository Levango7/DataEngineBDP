package com.levango7.dataenginebdp.mcpgov.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import lombok.Data;

/**
 * MCP 服务器注册实体。
 */
@Data
@Entity
@Table(name = "mcp_server")
public class McpServer {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false, unique = true)
    private String name;

    @Column(nullable = false)
    private String endpoint;

    private String description;

    @Column(nullable = false)
    private Boolean enabled = Boolean.TRUE;

    @Column(nullable = false)
    private String tenantId;

    /** 计量：累计调用次数。 */
    @Column(nullable = false)
    private Long callCount = 0L;

    /** 限流：每分钟调用上限（null 表示不限流）。 */
    private Integer rateLimitPerMinute;

    /** 限流：当前窗口起始毫秒（System.currentTimeMillis）。 */
    private Long windowStart = 0L;

    /** 限流：当前窗口内已调用次数。 */
    private Long windowCalls = 0L;
}
