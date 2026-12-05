package com.levango7.dataenginebdp.sqlgateway.abac;

/**
 * ABAC 决策响应。
 */
public record AbacDecisionResult(
        AbacDecision decision,
        String matchedPolicyId,
        String defaultDecision) {
}
