package com.levango7.dataenginebdp.sqlgateway.masking;

import com.levango7.dataenginebdp.sqlgateway.masking.DynamicMaskingService.MaskingRule;
import com.levango7.dataenginebdp.sqlgateway.model.SqlExecuteResponse;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;

class DynamicMaskingServiceTest {

    private static MaskingRule rule(String name, String algorithm, String condition,
                                     List<String> fields, Integer priority,
                                     String pattern, String replacement,
                                     String maskChar, String separator,
                                     Integer unit, String hashAlgorithm) {
        return new MaskingRule(name, algorithm, pattern, replacement, maskChar,
                separator, unit, hashAlgorithm, fields, List.of("L3"),
                List.of("query"), condition, priority);
    }

    private static SqlExecuteResponse resp(String... cols) {
        List<List<Object>> rows = new ArrayList<>();
        rows.add(new ArrayList<>(List.of((Object) "110101199001011234", "张三", "13812345678")));
        return SqlExecuteResponse.builder()
                .status("SUCCESS").columns(List.of(cols)).rows(rows).build();
    }

    @Test
    @DisplayName("未启用 → 不激活，原样返回")
    void disabled_shouldSkip() {
        DynamicMaskingService svc = new DynamicMaskingService(false, List.of(
                rule("id_card_mask", "mask", "role != 'auditor' AND role != 'gov_admin'",
                        List.of("population_base.id_card_masked"), 10,
                        "(\\d{6})\\d{8}(\\d{4})", "$1********$2", null, null, null, null)));
        assertThat(svc.isActive()).isFalse();
        SqlExecuteResponse r = resp("id_card_masked", "name_masked", "phone");
        assertThat(svc.mask(r, "public_user")).isSameAs(r);
        assertThat(r.getRows().get(0).get(0)).isEqualTo("110101199001011234");
    }

    @Test
    @DisplayName("身份证号保留前6后4（公众用户）")
    void idCardMask_publicUser() {
        DynamicMaskingService svc = new DynamicMaskingService(true, List.of(
                rule("id_card_mask", "mask", "role != 'auditor' AND role != 'gov_admin'",
                        List.of("population_base.id_card_masked"), 10,
                        "(\\d{6})\\d{8}(\\d{4})", "$1********$2", null, null, null, null)));
        SqlExecuteResponse r = svc.mask(resp("id_card_masked", "name_masked", "phone"),
                "public_user");
        assertThat(r.getRows().get(0).get(0)).isEqualTo("110101********1234");
    }

    @Test
    @DisplayName("审计员/政务管理员不满足条件 → 身份证号不掩码")
    void idCardMask_auditorSeesRaw() {
        DynamicMaskingService svc = new DynamicMaskingService(true, List.of(
                rule("id_card_mask", "mask", "role != 'auditor' AND role != 'gov_admin'",
                        List.of("population_base.id_card_masked"), 10,
                        "(\\d{6})\\d{8}(\\d{4})", "$1********$2", null, null, null, null)));
        SqlExecuteResponse auditor = svc.mask(resp("id_card_masked", "name_masked", "phone"),
                "auditor");
        assertThat(auditor.getRows().get(0).get(0)).isEqualTo("110101199001011234");
        SqlExecuteResponse admin = svc.mask(resp("id_card_masked", "name_masked", "phone"),
                "gov_admin");
        assertThat(admin.getRows().get(0).get(0)).isEqualTo("110101199001011234");
    }

    @Test
    @DisplayName("姓名保留首字符")
    void nameKeepFirstChar() {
        DynamicMaskingService svc = new DynamicMaskingService(true, List.of(
                rule("name_mask", "keep_first_char", "role != 'auditor' AND role != 'gov_admin'",
                        List.of("population_base.name_masked"), 20,
                        null, null, "*", null, null, null)));
        SqlExecuteResponse r = svc.mask(resp("id_card_masked", "name_masked", "phone"),
                "public_user");
        assertThat(r.getRows().get(0).get(1)).isEqualTo("张*");
    }

    @Test
    @DisplayName("手机号保留前3后4")
    void phoneMask() {
        DynamicMaskingService svc = new DynamicMaskingService(true, List.of(
                rule("phone_mask", "mask", "role != 'auditor' AND role != 'gov_admin'",
                        List.of("service_transaction.applicant_phone_masked"), 30,
                        "(\\d{3})\\d{4}(\\d{4})", "$1****$2", null, null, null, null)));
        SqlExecuteResponse r = svc.mask(resp("id_card_masked", "name_masked",
                "applicant_phone_masked"), "public_user");
        assertThat(r.getRows().get(0).get(2)).isEqualTo("138****5678");
    }

    @Test
    @DisplayName("金额精度降级至千元（data_analyst/dept_user，OR 条件）")
    void amountRound() {
        DynamicMaskingService svc = new DynamicMaskingService(true, List.of(
                rule("amount_round", "round_to_n", "role == 'data_analyst' OR role == 'dept_user'",
                        List.of("fiscal_revenue.revenue_amount"), 50,
                        null, null, null, null, 1000, null)));
        SqlExecuteResponse analyst = svc.mask(resp("revenue_amount", "name_masked", "phone"),
                "data_analyst");
        assertThat(analyst.getRows().get(0).get(0)).isEqualTo("110101199001011000");
        SqlExecuteResponse other = svc.mask(resp("revenue_amount", "name_masked", "phone"),
                "public_user");
        assertThat(other.getRows().get(0).get(0)).isEqualTo("110101199001011234");
    }

    @Test
    @DisplayName("哈希脱敏（SHA-256，64 位十六进制）")
    void hashMask() {
        DynamicMaskingService svc = new DynamicMaskingService(true, List.of(
                rule("audit_hash", "hash", "role != 'auditor'",
                        List.of("audit_log.request_params"), 5,
                        null, null, null, null, null, "SHA-256")));
        SqlExecuteResponse r = svc.mask(resp("request_params", "name_masked", "phone"),
                "public_user");
        String v = (String) r.getRows().get(0).get(0);
        assertThat(v).hasSize(64).matches("[0-9a-f]+");
    }

    @Test
    @DisplayName("假名化：稳定 tok_ 前缀 + 16 位哈希，同值同假名")
    void tokenizeStable() {
        DynamicMaskingService svc = new DynamicMaskingService(true, List.of(
                rule("tok", "tokenize", "role != 'auditor' AND role != 'gov_admin'",
                        List.of("gov_permission.sql_expression"), 15,
                        null, null, null, null, null, null)));
        SqlExecuteResponse r1 = svc.mask(resp("sql_expression", "name_masked", "phone"),
                "public_user");
        SqlExecuteResponse r2 = svc.mask(resp("sql_expression", "name_masked", "phone"),
                "public_user");
        String v1 = (String) r1.getRows().get(0).get(0);
        String v2 = (String) r2.getRows().get(0).get(0);
        assertThat(v1).startsWith("tok_").hasSize(20);
        assertThat(v1).isEqualTo(v2);
    }

    @Test
    @DisplayName("保留前 2 段（按分隔符）")
    void keepPrefix2() {
        DynamicMaskingService svc = new DynamicMaskingService(true, List.of(
                rule("addr", "keep_prefix_2", "role != 'auditor' AND role != 'gov_admin'",
                        List.of("population_base.resident_address_masked"), 40,
                        null, null, "*", "/", null, null)));
        List<List<Object>> rows = new ArrayList<>();
        rows.add(new ArrayList<>(List.of((Object) "北京市/海淀区/中关村大街1号")));
        SqlExecuteResponse r = SqlExecuteResponse.builder()
                .status("SUCCESS").columns(List.of("resident_address_masked"))
                .rows(rows).build();
        SqlExecuteResponse out = svc.mask(r, "public_user");
        assertThat(out.getRows().get(0).get(0)).isEqualTo("北京市/海淀区/" + "*".repeat(7));
    }

    @Test
    @DisplayName("非 SUCCESS 响应不掩码")
    void nonSuccess_untouched() {
        DynamicMaskingService svc = new DynamicMaskingService(true, List.of(
                rule("id_card_mask", "mask", "role != 'auditor' AND role != 'gov_admin'",
                        List.of("population_base.id_card_masked"), 10,
                        "(\\d{6})\\d{8}(\\d{4})", "$1********$2", null, null, null, null)));
        SqlExecuteResponse failed = SqlExecuteResponse.builder()
                .status("FAILED").columns(List.of("id_card_masked"))
                .rows(List.of(List.of((Object) "110101199001011234"))).build();
        assertThat(svc.mask(failed, "public_user").getRows().get(0).get(0))
                .isEqualTo("110101199001011234");
    }

    @Test
    @DisplayName("列名后缀匹配（table.column 与裸 column 均命中）")
    void columnSuffixMatch() {
        DynamicMaskingService svc = new DynamicMaskingService(true, List.of(
                rule("id_card_mask", "mask", "role != 'auditor' AND role != 'gov_admin'",
                        List.of("population_base.id_card_masked"), 10,
                        "(\\d{6})\\d{8}(\\d{4})", "$1********$2", null, null, null, null)));
        SqlExecuteResponse full = svc.mask(resp("population_base.id_card_masked",
                "name_masked", "phone"), "public_user");
        assertThat(full.getRows().get(0).get(0)).isEqualTo("110101********1234");
        SqlExecuteResponse bare = svc.mask(resp("id_card_masked", "name_masked", "phone"),
                "public_user");
        assertThat(bare.getRows().get(0).get(0)).isEqualTo("110101********1234");
    }

    @Test
    @DisplayName("condition 原子无法解析 → 按不满足处理（不掩码）")
    void unparseableCondition_noMask() {
        DynamicMaskingService svc = new DynamicMaskingService(true, List.of(
                rule("bad", "mask", "department == 'x' AND unknown",
                        List.of("population_base.id_card_masked"), 10,
                        "(\\d{6})\\d{8}(\\d{4})", "$1********$2", null, null, null, null)));
        SqlExecuteResponse r = svc.mask(resp("id_card_masked", "name_masked", "phone"),
                "public_user");
        assertThat(r.getRows().get(0).get(0)).isEqualTo("110101199001011234");
    }

    @Test
    @DisplayName("同列多规则：优先级高（数值小）者生效")
    void priorityWins() {
        DynamicMaskingService svc = new DynamicMaskingService(true, List.of(
                rule("low", "mask", "role != 'auditor'",
                        List.of("population_base.id_card_masked"), 99,
                        "(\\d{6})\\d{8}(\\d{4})", "$1********$2", null, null, null, null),
                rule("high", "keep_first_char", "role != 'auditor'",
                        List.of("population_base.id_card_masked"), 1,
                        null, null, "#", null, null, null)));
        SqlExecuteResponse r = svc.mask(resp("id_card_masked", "name_masked", "phone"),
                "public_user");
        assertThat(r.getRows().get(0).get(0)).isEqualTo("1" + "#".repeat(17));
    }

    @Test
    @DisplayName("condition 求值器：AND/OR 组合")
    void conditionEvaluator() {
        DynamicMaskingService svc = new DynamicMaskingService(false, List.of());
        assertThat(svc.conditionHolds("role != 'auditor' AND role != 'gov_admin'",
                "public_user")).isTrue();
        assertThat(svc.conditionHolds("role != 'auditor' AND role != 'gov_admin'",
                "auditor")).isFalse();
        assertThat(svc.conditionHolds("role == 'data_analyst' OR role == 'dept_user'",
                "dept_user")).isTrue();
        assertThat(svc.conditionHolds("role == 'data_analyst' OR role == 'dept_user'",
                "public_user")).isFalse();
        assertThat(svc.conditionHolds(null, "public_user")).isTrue();
    }

    @Test
    @DisplayName("condition 求值器：括号嵌套（括号 > AND > OR）")
    void conditionEvaluator_parentheses() {
        DynamicMaskingService svc = new DynamicMaskingService(false, List.of());
        // (a OR b) AND c
        assertThat(svc.conditionHolds(
                "(role == 'a' OR role == 'b') AND role != 'c'", "a")).isTrue();
        assertThat(svc.conditionHolds(
                "(role == 'a' OR role == 'b') AND role != 'c'", "c")).isFalse();
        // a OR (b AND c)：AND 在括号内先结合，与无括号时 a OR b AND c 等价
        assertThat(svc.conditionHolds(
                "role == 'x' OR (role == 'b' AND role != 'c')", "b")).isTrue();
        assertThat(svc.conditionHolds(
                "role == 'x' OR (role == 'b' AND role != 'c')", "c")).isFalse();
        assertThat(svc.conditionHolds(
                "role == 'x' OR (role == 'b' AND role != 'c')", "x")).isTrue();
        // 多层嵌套
        assertThat(svc.conditionHolds(
                "((role == 'a' OR role == 'b') AND role != 'c') OR role == 'd'",
                "d")).isTrue();
        assertThat(svc.conditionHolds(
                "((role == 'a' OR role == 'b') AND role != 'c') OR role == 'd'",
                "a")).isTrue();
        assertThat(svc.conditionHolds(
                "((role == 'a' OR role == 'b') AND role != 'c') OR role == 'd'",
                "c")).isFalse();
        // 括号内仍可含 AND/OR 混合
        assertThat(svc.conditionHolds(
                "(role == 'a' AND role != 'b') OR (role == 'c' AND role != 'd')",
                "c")).isTrue();
        assertThat(svc.conditionHolds(
                "(role == 'a' AND role != 'b') OR (role == 'c' AND role != 'd')",
                "d")).isFalse();
    }

    @Test
    @DisplayName("condition 求值器：括号不配对 / 尾部残留 → 按不满足处理")
    void conditionEvaluator_malformed_false() {
        DynamicMaskingService svc = new DynamicMaskingService(false, List.of());
        assertThat(svc.conditionHolds("(role == 'a' AND role != 'b'", "a")).isFalse();
        assertThat(svc.conditionHolds("role == 'a' AND role != 'b')", "a")).isFalse();
        assertThat(svc.conditionHolds("(role == 'a'))", "a")).isFalse();
        assertThat(svc.conditionHolds("role == 'a' AND", "a")).isFalse();
        assertThat(svc.conditionHolds("role == 'a' OR", "a")).isFalse();
    }

    @Test
    @DisplayName("列别名解析：SELECT name_masked AS nm → 别名列被掩码")
    void aliasResolved_shouldMask() {
        DynamicMaskingService svc = new DynamicMaskingService(true, List.of(
                rule("name_mask", "keep_first_char", "role != 'auditor' AND role != 'gov_admin'",
                        List.of("population_base.name_masked"), 20,
                        null, null, "*", null, null, null)));
        // 结果列名是别名 nm，规则登记的是源列 name_masked
        SqlExecuteResponse r = SqlExecuteResponse.builder()
                .status("SUCCESS").columns(List.of("nm"))
                .rows(List.of(new ArrayList<>(List.of((Object) "张三"))))
                .build();
        java.util.Map<String, String> aliasMap = Map.of("nm", "name_masked");
        SqlExecuteResponse out = svc.mask(r, "public_user", aliasMap);
        assertThat(out.getRows().get(0).get(0)).isEqualTo("张*");
    }

    @Test
    @DisplayName("无别名映射时别名列不命中（保持原值，如实登记边界）")
    void aliasWithoutMap_unmatched() {
        DynamicMaskingService svc = new DynamicMaskingService(true, List.of(
                rule("name_mask", "keep_first_char", "role != 'auditor'",
                        List.of("population_base.name_masked"), 20,
                        null, null, "*", null, null, null)));
        SqlExecuteResponse r = SqlExecuteResponse.builder()
                .status("SUCCESS").columns(List.of("nm"))
                .rows(List.of(new ArrayList<>(List.of((Object) "张三"))))
                .build();
        // 未传别名映射 → 别名列不命中规则，原值返回
        SqlExecuteResponse out = svc.mask(r, "public_user");
        assertThat(out.getRows().get(0).get(0)).isEqualTo("张三");
    }

    @Test
    @DisplayName("无规则命中列 → 原样返回")
    void noRuleMatch_untouched() {
        DynamicMaskingService svc = new DynamicMaskingService(true, List.of(
                rule("id_card_mask", "mask", "role != 'auditor'",
                        List.of("population_base.id_card_masked"), 10,
                        "(\\d{6})\\d{8}(\\d{4})", "$1********$2", null, null, null, null)));
        SqlExecuteResponse r = svc.mask(resp("gdp_value", "industry_name", "year"),
                "public_user");
        assertThat(r.getRows().get(0)).containsExactly(
                "110101199001011234", "张三", "13812345678");
    }
}
