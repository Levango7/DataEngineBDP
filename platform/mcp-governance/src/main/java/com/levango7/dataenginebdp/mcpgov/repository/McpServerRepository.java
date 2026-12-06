package com.levango7.dataenginebdp.mcpgov.repository;

import com.levango7.dataenginebdp.mcpgov.model.McpServer;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

/**
 * MCP 服务器注册仓储。
 */
public interface McpServerRepository extends JpaRepository<McpServer, Long> {

    List<McpServer> findByTenantIdOrderByEnabledDescNameAsc(String tenantId);
}
