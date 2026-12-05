package com.levango7.dataenginebdp.sqlgateway.abac;

import com.levango7.dataenginebdp.sqlgateway.abac.ColumnAccessGuard.ColumnAccessRule;
import com.levango7.dataenginebdp.sqlgateway.model.SqlExecuteResponse;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

class ColumnAccessGuardTest {

    private static SqlExecuteResponse resp() {
        List<List<Object>> rows = new ArrayList<>();
        rows.add(new ArrayList<>(List.of(
                (Object) "110101199001011234", "张三", "13812345678", 5000)));
        return SqlExecuteResponse.builder()
                .status("SUCCESS")
                .columns(List.of("id_card_masked", "name_masked",
                        "applicant_phone_masked", "gdp_value"))
                .rows(rows)
                .build();
    }

    private static ColumnAccessGuard guard() {
        return new ColumnAccessGuard(true, List.of(
                new ColumnAccessRule("population_base.id_card_masked",
                        List.of("auditor", "gov_admin")),
                new ColumnAccessRule("population_base.name_masked",
                        List.of("auditor", "gov_admin", "data_analyst")),
                new ColumnAccessRule("service_transaction.applicant_phone_masked",
                        List.of("auditor"))));
    }

    @Test
    @DisplayName("未启用 → 不激活，原样返回")
    void disabled_shouldSkip() {
        ColumnAccessGuard g = new ColumnAccessGuard(false,
                List.of(new ColumnAccessRule("population_base.id_card_masked",
                        List.of("auditor"))));
        assertThat(g.isActive()).isFalse();
        SqlExecuteResponse r = resp();
        assertThat(g.filter(r, "public_user")).isSameAs(r);
        assertThat(r.getColumns()).hasSize(4);
    }

    @Test
    @DisplayName("公众用户：身份证/姓名/电话列被移除，GDP 保留")
    void publicUser_restrictedColumnsRemoved() {
        SqlExecuteResponse r = guard().filter(resp(), "public_user");
        assertThat(r.getColumns()).containsExactly("gdp_value");
        assertThat(r.getRows().get(0)).containsExactly(5000);
    }

    @Test
    @DisplayName("数据分析师：姓名列保留，身份证/电话列被移除")
    void analyst_nameKept() {
        SqlExecuteResponse r = guard().filter(resp(), "data_analyst");
        assertThat(r.getColumns()).containsExactly("name_masked", "gdp_value");
        assertThat(r.getRows().get(0)).containsExactly("张三", 5000);
    }

    @Test
    @DisplayName("审计员：全部列保留")
    void auditor_allKept() {
        SqlExecuteResponse r = guard().filter(resp(), "auditor");
        assertThat(r.getColumns()).hasSize(4);
        assertThat(r.getRows().get(0)).hasSize(4);
    }

    @Test
    @DisplayName("政务管理员：身份证列保留（allowed_roles 含 gov_admin）")
    void admin_idCardKept() {
        SqlExecuteResponse r = guard().filter(resp(), "gov_admin");
        assertThat(r.getColumns()).containsExactly(
                "id_card_masked", "name_masked", "gdp_value");
    }

    @Test
    @DisplayName("角色为 null → 登记列一律移除")
    void nullRole_restrictedRemoved() {
        SqlExecuteResponse r = guard().filter(resp(), null);
        assertThat(r.getColumns()).containsExactly("gdp_value");
    }

    @Test
    @DisplayName("裸列名（不带表前缀）也命中")
    void bareColumnMatch() {
        ColumnAccessGuard g = new ColumnAccessGuard(true, List.of(
                new ColumnAccessRule("secret_col", List.of("auditor"))));
        SqlExecuteResponse r = SqlExecuteResponse.builder()
                .status("SUCCESS").columns(List.of("secret_col", "ok_col"))
                .rows(List.of(new ArrayList<>(List.of((Object) "s", "o"))))
                .build();
        SqlExecuteResponse out = g.filter(r, "public_user");
        assertThat(out.getColumns()).containsExactly("ok_col");
        assertThat(out.getRows().get(0)).containsExactly("o");
    }

    @Test
    @DisplayName("未登记列默认放行")
    void unregisteredColumn_kept() {
        ColumnAccessGuard g = new ColumnAccessGuard(true, List.of(
                new ColumnAccessRule("secret_col", List.of("auditor"))));
        SqlExecuteResponse r = SqlExecuteResponse.builder()
                .status("SUCCESS").columns(List.of("other_col"))
                .rows(List.of(new ArrayList<>(List.of((Object) "v"))))
                .build();
        assertThat(g.filter(r, "public_user").getColumns())
                .containsExactly("other_col");
    }

    @Test
    @DisplayName("非 SUCCESS 响应不处理")
    void nonSuccess_untouched() {
        SqlExecuteResponse failed = SqlExecuteResponse.builder()
                .status("FAILED").columns(List.of("id_card_masked"))
                .rows(List.of(new ArrayList<>(List.of((Object) "x"))))
                .build();
        assertThat(guard().filter(failed, "public_user").getColumns())
                .containsExactly("id_card_masked");
    }

    @Test
    @DisplayName("allowed_roles 为空 → 视为全放行")
    void emptyAllowedRoles_allAllowed() {
        ColumnAccessGuard g = new ColumnAccessGuard(true, List.of(
                new ColumnAccessRule("open_col", List.of())));
        SqlExecuteResponse r = SqlExecuteResponse.builder()
                .status("SUCCESS").columns(List.of("open_col"))
                .rows(List.of(new ArrayList<>(List.of((Object) "v"))))
                .build();
        assertThat(g.filter(r, "public_user").getColumns())
                .containsExactly("open_col");
    }
}
