package com.levango7.dataenginebdp.sqlgateway.abac;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

/**
 * 政务 ABAC 访问控制策略根对象。
 *
 * <p>策略源为行业模板
 * {@code industry-templates/templates/government/compliance/access-control.yaml}，
 * 本类只消费其中运行决策需要的字段，不修改策略源。</p>
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public record AbacPolicy(
        @JsonProperty("access_control") AccessControl accessControl) {

    /**
     * 访问控制根节点。
     */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record AccessControl(
            @JsonProperty("metadata") Metadata metadata,
            List<Policy> policies,
            @JsonProperty("decision_rules") DecisionRules decisionRules) {
    }

    /**
     * 策略元信息。
     */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Metadata(
            String model,
            @JsonProperty("default_decision") String defaultDecision) {
    }

    /**
     * 单条访问控制策略。
     */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Policy(
            @JsonProperty("policy_id") String policyId,
            @JsonProperty("policy_type") String policyType,
            @JsonProperty("subject_role") String subjectRole,
            @JsonProperty("subject_department") List<String> subjectDepartment,
            @JsonProperty("object_level") List<String> objectLevel,
            List<String> action,
            String condition,
            Integer priority) {
    }

    /**
     * 决策规则。
     */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record DecisionRules(
            @JsonProperty("deny_overrides_allow") Boolean denyOverridesAllow,
            @JsonProperty("priority_order") String priorityOrder,
            @JsonProperty("default_decision") String defaultDecision) {
    }
}
