package com.levango7.dataenginebdp.sqlgateway.abac;

import jakarta.validation.constraints.NotBlank;

/**
 * ABAC 决策请求。
 */
public record AbacDecisionRequest(
        @NotBlank String role,
        @NotBlank String objectLevel,
        @NotBlank String action,
        String time,
        String sourceIp,
        String department) {
}
