package com.levango7.dataenginebdp.sqlgateway.abac;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.time.LocalTime;
import java.util.Map;

/**
 * ABAC 决策端点。
 */
@RestController
@Tag(name = "ABAC决策", description = "基于属性的访问控制运行时决策")
@RequestMapping("/api/v1/abac")
@PreAuthorize("isAuthenticated()")
public class AbacController {

    private final AbacDecisionService service;

    public AbacController(AbacDecisionService service) {
        this.service = service;
    }

    /**
     * 执行一次 ABAC 决策。
     */
    @Operation(summary = "ABAC 决策")
    @PostMapping("/decide")
    public ResponseEntity<AbacDecisionResult> decide(
            @Valid @RequestBody AbacDecisionRequest request) {
        if (!service.isConfigured()) {
            return ResponseEntity.status(503).body(null);
        }
        LocalTime time = request.time() == null || request.time().isBlank()
                ? LocalTime.now()
                : LocalTime.parse(request.time());
        AbacDecisionResult result = service.decide(
                request.role(), request.department(), request.objectLevel(),
                request.action(), time, request.sourceIp());
        return ResponseEntity.ok(result);
    }

    /**
     * 策略健康检查（仅返回是否配置，不泄露策略内容）。
     */
    @Operation(summary = "ABAC 策略配置状态")
    @PostMapping("/status")
    public ResponseEntity<Map<String, Boolean>> status() {
        return ResponseEntity.ok(Map.of("configured", service.isConfigured()));
    }
}
