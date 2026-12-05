package com.levango7.dataenginebdp.mcpgov.controller;

import com.levango7.dataenginebdp.mcpgov.model.McpServer;
import com.levango7.dataenginebdp.mcpgov.service.McpGovernanceService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.Map;

/**
 * MCP 治理 REST 控制器。
 */
@RestController
@Tag(name = "MCP治理", description = "MCP 服务器注册/计量/限流治理")
@RequestMapping("/api/v1/mcp/servers")
@PreAuthorize("isAuthenticated()")
public class McpGovernanceController {

    private final McpGovernanceService service;

    public McpGovernanceController(McpGovernanceService service) {
        this.service = service;
    }

    @Operation(summary = "注册 MCP 服务器")
    @PostMapping
    @PreAuthorize("hasRole('MCP_GOVERNANCE_WRITER') or hasRole('SUPER_ADMIN')")
    public ResponseEntity<McpServer> register(@Valid @RequestBody RegisterRequest request) {
        McpServer server = service.register(
                request.name(), request.endpoint(), request.description(),
                request.rateLimitPerMinute(), request.tenantId());
        return ResponseEntity.status(HttpStatus.CREATED).body(server);
    }

    @Operation(summary = "列出租户下 MCP 服务器")
    @GetMapping
    public ResponseEntity<List<McpServer>> list(String tenantId) {
        return ResponseEntity.ok(service.list(tenantId));
    }

    @Operation(summary = "停用 MCP 服务器")
    @PostMapping("/{id}/disable")
    @PreAuthorize("hasRole('MCP_GOVERNANCE_WRITER') or hasRole('SUPER_ADMIN')")
    public ResponseEntity<McpServer> disable(@PathVariable Long id, String tenantId) {
        return ResponseEntity.ok(service.disable(id, tenantId));
    }

    @Operation(summary = "记录一次调用并做限流判定")
    @PostMapping("/{id}/call")
    public ResponseEntity<Map<String, Object>> call(@PathVariable Long id,
                                                    String tenantId) {
        McpGovernanceService.CallOutcome outcome = service.recordCall(id, tenantId);
        boolean allowed = outcome == McpGovernanceService.CallOutcome.ALLOWED;
        int status = allowed ? 200
                : outcome == McpGovernanceService.CallOutcome.RATE_LIMITED ? 429
                : outcome == McpGovernanceService.CallOutcome.DISABLED ? 403
                : 404;
        return ResponseEntity.status(status)
                .body(Map.of("outcome", outcome.name(), "allowed", allowed));
    }

    /** 注册请求。 */
    public record RegisterRequest(
            @NotBlank String name,
            @NotBlank String endpoint,
            String description,
            Integer rateLimitPerMinute,
            @NotNull String tenantId) {
    }
}
