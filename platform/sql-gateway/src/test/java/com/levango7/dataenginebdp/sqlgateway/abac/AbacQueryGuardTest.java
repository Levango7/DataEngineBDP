package com.levango7.dataenginebdp.sqlgateway.abac;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.nio.file.Path;
import java.time.LocalTime;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

class AbacQueryGuardTest {

    private static final String POLICY =
            "../industry-templates/templates/government/compliance/access-control.yaml";

    /** 政务模板表分级映射的子集（与 data-classification.yaml 对齐）。 */
    private static final Map<String, String> CLASSIFICATION = Map.of(
            "government_service", "L1",
            "service_hot_topic", "L1",
            "population_structure", "L2",
            "population_base", "L3",
            "audit_log", "L4");

    private AbacDecisionService service() throws IOException {
        return new AbacDecisionService(Path.of(POLICY).toAbsolutePath().toString());
    }

    private AbacQueryGuard activeGuard() throws IOException {
        return new AbacQueryGuard(service(), true, CLASSIFICATION);
    }

    @Test
    @DisplayName("守卫未启用 → SKIPPED")
    void disabled_shouldSkip() throws IOException {
        AbacQueryGuard guard = new AbacQueryGuard(service(), false, CLASSIFICATION);
        assertThat(guard.isActive()).isFalse();
        assertThat(guard.evaluate(
                "SELECT * FROM government_service", "public_user", "10.0.0.1", LocalTime.of(12, 0)))
                .isEqualTo(AbacQueryGuard.Outcome.SKIPPED);
    }

    @Test
    @DisplayName("公众用户读 L1 公开表 → ALLOWED")
    void publicReadL1_shouldAllow() throws IOException {
        assertThat(activeGuard().evaluate(
                "SELECT * FROM government_service", "public_user", "10.0.0.1", LocalTime.of(12, 0)))
                .isEqualTo(AbacQueryGuard.Outcome.ALLOWED);
    }

    @Test
    @DisplayName("公众用户读 L2 内部表 → DENIED")
    void publicReadL2_shouldDeny() throws IOException {
        assertThat(activeGuard().evaluate(
                "SELECT * FROM population_structure", "public_user", "10.0.0.1", LocalTime.of(12, 0)))
                .isEqualTo(AbacQueryGuard.Outcome.DENIED);
    }

    @Test
    @DisplayName("政务管理员读 L4 审计表 → DENIED")
    void adminReadL4_shouldDeny() throws IOException {
        assertThat(activeGuard().evaluate(
                "SELECT * FROM audit_log", "gov_admin", "10.0.0.1", LocalTime.of(12, 0)))
                .isEqualTo(AbacQueryGuard.Outcome.DENIED);
    }

    @Test
    @DisplayName("审计员读 L4 审计表 → ALLOWED")
    void auditorReadL4_shouldAllow() throws IOException {
        assertThat(activeGuard().evaluate(
                "SELECT * FROM audit_log", "auditor", "10.0.0.1", LocalTime.of(12, 0)))
                .isEqualTo(AbacQueryGuard.Outcome.ALLOWED);
    }

    @Test
    @DisplayName("混合分级查询取最高分级（公众用户 L1+L2 → DENIED）")
    void mixedLevelsTakeHighest_shouldDeny() throws IOException {
        assertThat(activeGuard().evaluate(
                "SELECT g.name, p.total FROM government_service g "
                        + "JOIN population_structure p ON g.id = p.service_id",
                "public_user", "10.0.0.1", LocalTime.of(12, 0)))
                .isEqualTo(AbacQueryGuard.Outcome.DENIED);
    }

    @Test
    @DisplayName("未登记分级的表 → DENIED（fail-closed）")
    void unregisteredTable_shouldDeny() throws IOException {
        assertThat(activeGuard().evaluate(
                "SELECT * FROM unknown_table", "gov_admin", "10.0.0.1", LocalTime.of(12, 0)))
                .isEqualTo(AbacQueryGuard.Outcome.DENIED);
    }

    @Test
    @DisplayName("无表 SQL（如 SELECT 1）→ ALLOWED")
    void tablelessSql_shouldAllow() throws IOException {
        assertThat(activeGuard().evaluate(
                "SELECT 1", "public_user", "10.0.0.1", LocalTime.of(12, 0)))
                .isEqualTo(AbacQueryGuard.Outcome.ALLOWED);
    }

    @Test
    @DisplayName("策略未配置 → SKIPPED（守卫不激活）")
    void unconfiguredPolicy_shouldSkip() throws IOException {
        AbacDecisionService unconfigured = new AbacDecisionService((String) null);
        AbacQueryGuard guard = new AbacQueryGuard(unconfigured, true, CLASSIFICATION);
        assertThat(guard.isActive()).isFalse();
        assertThat(guard.evaluate(
                "SELECT * FROM government_service", "public_user", "10.0.0.1", LocalTime.of(12, 0)))
                .isEqualTo(AbacQueryGuard.Outcome.SKIPPED);
    }

    @Test
    @DisplayName("部门属性：匹配部门 ALLOWED，不符 DENIED")
    void departmentMatch() {
        AbacPolicy.Policy deptPolicy = new AbacPolicy.Policy(
                "allow_finance_l2", "ALLOW", null,
                List.of("finance"), List.of("L2"), List.of("READ"),
                null, 10);
        AbacPolicy.AccessControl ac = new AbacPolicy.AccessControl(
                null, List.of(deptPolicy), null);
        AbacDecisionService svc = new AbacDecisionService(new AbacPolicy(ac));
        AbacQueryGuard guard = new AbacQueryGuard(svc, true, CLASSIFICATION);

        assertThat(guard.evaluate(
                "SELECT * FROM population_structure",
                "dept_user", "finance", "10.0.0.1", LocalTime.of(12, 0)))
                .isEqualTo(AbacQueryGuard.Outcome.ALLOWED);
        assertThat(guard.evaluate(
                "SELECT * FROM population_structure",
                "dept_user", "hr", "10.0.0.1", LocalTime.of(12, 0)))
                .isEqualTo(AbacQueryGuard.Outcome.DENIED);
    }
}
