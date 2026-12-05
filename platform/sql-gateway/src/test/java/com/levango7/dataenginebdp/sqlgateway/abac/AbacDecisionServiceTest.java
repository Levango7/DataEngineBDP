package com.levango7.dataenginebdp.sqlgateway.abac;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.nio.file.Path;
import java.time.LocalTime;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class AbacDecisionServiceTest {

    private static final String POLICY =
            "../industry-templates/templates/government/compliance/access-control.yaml";

    private AbacDecisionService service() throws IOException {
        return new AbacDecisionService(Path.of(POLICY).toAbsolutePath().toString());
    }

    @Test
    @DisplayName("公众用户读 L1 允许")
    void publicReadL1_shouldAllow() throws IOException {
        AbacDecisionResult result = service()
                .decide("public_user", "L1", "READ", LocalTime.of(12, 0), "10.0.0.1");
        assertThat(result.decision()).isEqualTo(AbacDecision.ALLOW);
        assertThat(result.matchedPolicyId()).isEqualTo("allow_public_l1_read");
    }

    @Test
    @DisplayName("公众用户读 L2 拒绝")
    void publicReadL2_shouldDeny() throws IOException {
        AbacDecisionResult result = service()
                .decide("public_user", "L2", "READ", LocalTime.of(12, 0), "10.0.0.1");
        assertThat(result.decision()).isEqualTo(AbacDecision.DENY);
        assertThat(result.matchedPolicyId()).isEqualTo("deny_public_l2_l3_l4");
    }

    @Test
    @DisplayName("管理员读 L4 拒绝")
    void adminReadL4_shouldDeny() throws IOException {
        AbacDecisionResult result = service()
                .decide("gov_admin", "L4", "READ", LocalTime.of(12, 0), "10.0.0.1");
        assertThat(result.decision()).isEqualTo(AbacDecision.DENY);
        assertThat(result.matchedPolicyId()).isEqualTo("deny_admin_l4");
    }

    @Test
    @DisplayName("审计员读 L4 允许")
    void auditorReadL4_shouldAllow() throws IOException {
        AbacDecisionResult result = service()
                .decide("auditor", "L4", "READ", LocalTime.of(12, 0), "10.0.0.1");
        assertThat(result.decision()).isEqualTo(AbacDecision.ALLOW);
        assertThat(result.matchedPolicyId()).isEqualTo("allow_auditor_l4_read");
    }

    @Test
    @DisplayName("非工作时间访问 L4 拒绝")
    void offHoursL4_shouldDeny() throws IOException {
        AbacDecisionResult result = service()
                .decide("auditor", "L4", "READ", LocalTime.of(23, 0), "10.0.0.1");
        assertThat(result.decision()).isEqualTo(AbacDecision.DENY);
        assertThat(result.matchedPolicyId()).isEqualTo("deny_off_hours_l4");
    }

    @Test
    @DisplayName("非内网 IP 访问 L3 拒绝")
    void externalIpL3_shouldDeny() throws IOException {
        AbacDecisionResult result = service()
                .decide("gov_admin", "L3", "READ", LocalTime.of(12, 0), "8.8.8.8");
        assertThat(result.decision()).isEqualTo(AbacDecision.DENY);
        assertThat(result.matchedPolicyId()).isEqualTo("deny_external_ip_l3_l4");
    }

    @Test
    @DisplayName("数据分析师读 L3 拒绝")
    void analystReadL3_shouldDeny() throws IOException {
        AbacDecisionResult result = service()
                .decide("data_analyst", "L3", "READ", LocalTime.of(12, 0), "10.0.0.1");
        assertThat(result.decision()).isEqualTo(AbacDecision.DENY);
        assertThat(result.matchedPolicyId()).isEqualTo("deny_analyst_l3_l4");
        assertThat(result.defaultDecision()).isEqualTo("DENY");
    }

    @Test
    @DisplayName("未配置策略 fail-fast")
    void unconfigured_shouldFailFast() throws IOException {
        AbacDecisionService unconfigured = new AbacDecisionService((String) null);
        assertThat(unconfigured.isConfigured()).isFalse();
        assertThatThrownBy(() -> unconfigured.decide(
                "public_user", "L1", "READ", LocalTime.NOON, "10.0.0.1"))
                .isInstanceOf(IllegalStateException.class);
    }

    @Test
    @DisplayName("部门属性匹配 → ALLOWED；部门不符 → DENIED")
    void departmentMatch() {
        AbacPolicy.Policy deptPolicy = new AbacPolicy.Policy(
                "allow_finance_l2", "ALLOW", null,
                List.of("finance"), List.of("L2"), List.of("READ"),
                null, 10);
        AbacPolicy.AccessControl ac = new AbacPolicy.AccessControl(
                null, List.of(deptPolicy), null);
        AbacPolicy policy = new AbacPolicy(ac);
        AbacDecisionService svc = new AbacDecisionService(policy);

        AbacDecisionResult hit = svc.decide(
                "dept_user", "finance", "L2", "READ",
                LocalTime.NOON, "10.0.0.1");
        assertThat(hit.decision()).isEqualTo(AbacDecision.ALLOW);
        assertThat(hit.matchedPolicyId()).isEqualTo("allow_finance_l2");

        AbacDecisionResult miss = svc.decide(
                "dept_user", "hr", "L2", "READ",
                LocalTime.NOON, "10.0.0.1");
        assertThat(miss.decision()).isEqualTo(AbacDecision.DENY);
        assertThat(miss.matchedPolicyId()).isNull();

        // 部门为 null 时不匹配带部门约束的策略
        AbacDecisionResult nullDept = svc.decide(
                "dept_user", null, "L2", "READ",
                LocalTime.NOON, "10.0.0.1");
        assertThat(nullDept.decision()).isEqualTo(AbacDecision.DENY);
    }
}
