package com.levango7.dataenginebdp.sqlgateway.abac;

import com.levango7.dataenginebdp.sqlgateway.abac.RowAccessGuard.RowAccessRule;
import com.levango7.dataenginebdp.sqlgateway.model.SqlExecuteResponse;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

class RowAccessGuardTest {

    private static SqlExecuteResponse resp() {
        List<List<Object>> rows = new ArrayList<>();
        rows.add(new ArrayList<>(List.of((Object) "finance", 100)));
        rows.add(new ArrayList<>(List.of((Object) "hr", 200)));
        rows.add(new ArrayList<>(List.of((Object) "finance", 300)));
        return SqlExecuteResponse.builder()
                .status("SUCCESS")
                .columns(List.of("department", "amount"))
                .rows(rows)
                .build();
    }

    private static RowAccessGuard guard() {
        return new RowAccessGuard(true, List.of(
                new RowAccessRule("population_base", "department",
                        "dept_user", List.of("finance"))));
    }

    @Test
    @DisplayName("未启用 → 不激活，原样返回")
    void disabled_shouldSkip() {
        RowAccessGuard g = new RowAccessGuard(false,
                List.of(new RowAccessRule("population_base", "department",
                        "dept_user", List.of("finance"))));
        assertThat(g.isActive()).isFalse();
        SqlExecuteResponse r = resp();
        assertThat(g.filter(r, "dept_user")).isSameAs(r);
        assertThat(r.getRows()).hasSize(3);
    }

    @Test
    @DisplayName("dept_user 仅见 finance 行")
    void deptUser_onlyFinance() {
        SqlExecuteResponse r = guard().filter(resp(), "dept_user");
        assertThat(r.getRows()).hasSize(2);
        assertThat(r.getRows()).allMatch(row ->
                "finance".equals(row.get(0)));
    }

    @Test
    @DisplayName("无策略角色 → 全放行")
    void noRuleRole_allKept() {
        SqlExecuteResponse r = guard().filter(resp(), "auditor");
        assertThat(r.getRows()).hasSize(3);
    }

    @Test
    @DisplayName("角色 null → 无策略匹配，全放行")
    void nullRole_allKept() {
        SqlExecuteResponse r = guard().filter(resp(), null);
        assertThat(r.getRows()).hasSize(3);
    }

    @Test
    @DisplayName("非 SUCCESS 响应不处理")
    void nonSuccess_untouched() {
        SqlExecuteResponse failed = SqlExecuteResponse.builder()
                .status("FAILED").columns(List.of("department"))
                .rows(List.of(new ArrayList<>(List.of((Object) "hr"))))
                .build();
        assertThat(guard().filter(failed, "dept_user").getRows())
                .hasSize(1);
    }

    @Test
    @DisplayName("行缺少规则列 → 保守移除（fail-closed）")
    void missingColumn_rowRemoved() {
        List<List<Object>> rows = new ArrayList<>();
        rows.add(new ArrayList<>(List.of((Object) "finance")));
        rows.add(new ArrayList<>(List.of())); // 缺列
        SqlExecuteResponse r = SqlExecuteResponse.builder()
                .status("SUCCESS").columns(List.of("department", "amount"))
                .rows(rows).build();
        SqlExecuteResponse out = guard().filter(r, "dept_user");
        assertThat(out.getRows()).hasSize(1);
    }

    @Test
    @DisplayName("裸列名（不带表前缀）也命中")
    void bareColumnMatch() {
        RowAccessGuard g = new RowAccessGuard(true, List.of(
                new RowAccessRule("population_base", "region",
                        "dept_user", List.of("east"))));
        List<List<Object>> rows = new ArrayList<>();
        rows.add(new ArrayList<>(List.of((Object) "east")));
        rows.add(new ArrayList<>(List.of((Object) "west")));
        SqlExecuteResponse r = SqlExecuteResponse.builder()
                .status("SUCCESS").columns(List.of("region"))
                .rows(rows).build();
        SqlExecuteResponse out = g.filter(r, "dept_user");
        assertThat(out.getRows()).hasSize(1);
        assertThat(out.getRows().get(0).get(0)).isEqualTo("east");
    }

    @Test
    @DisplayName("allowed_values 为空 → 视为全放行")
    void emptyAllowedValues_allAllowed() {
        RowAccessGuard g = new RowAccessGuard(true, List.of(
                new RowAccessRule("population_base", "department",
                        "dept_user", List.of())));
        assertThat(g.filter(resp(), "dept_user").getRows()).hasSize(3);
    }

    @Test
    @DisplayName("值大小写不敏感匹配")
    void valueCaseInsensitive() {
        List<List<Object>> rows = new ArrayList<>();
        rows.add(new ArrayList<>(List.of((Object) "Finance")));
        SqlExecuteResponse r = SqlExecuteResponse.builder()
                .status("SUCCESS").columns(List.of("department"))
                .rows(rows).build();
        assertThat(guard().filter(r, "dept_user").getRows()).hasSize(1);
    }
}
