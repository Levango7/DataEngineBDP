package com.levango7.dataenginebdp.sqlgateway.semantic;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class LogicalTableFacadeTest {

    private static LogicalTable lt(String logical, String physical) {
        return new LogicalTable(logical, physical, null, null, null, null, null);
    }

    private static LogicalTable lt(String logical, String physical,
                                   java.util.Map<String, String> columns) {
        return new LogicalTable(logical, physical, null, null, null, null, columns);
    }

    private static LogicalTableFacade facade(boolean enabled, LogicalTable... tables) {
        LogicalTableRegistry registry = new LogicalTableRegistry(enabled, List.of(tables));
        return new LogicalTableFacade(registry);
    }

    private static Metric metric(String name, String expression) {
        return new Metric(name, expression, null);
    }

    private static LogicalTableFacade facade(boolean enabled,
                                              MetricRegistry metrics,
                                              LogicalTable... tables) {
        LogicalTableRegistry registry = new LogicalTableRegistry(enabled, List.of(tables));
        return new LogicalTableFacade(registry, metrics);
    }

    private static MetricRegistry metrics(boolean enabled, Metric... defs) {
        return new MetricRegistry(enabled, List.of(defs));
    }

    private static JoinRegistry joins(boolean enabled, JoinRelation... defs) {
        return new JoinRegistry(enabled, List.of(defs));
    }

    private static LogicalTableFacade facade(boolean enabled,
                                              JoinRegistry joinRegistry,
                                              LogicalTable... tables) {
        LogicalTableRegistry registry = new LogicalTableRegistry(enabled, List.of(tables));
        return new LogicalTableFacade(registry, null, joinRegistry);
    }

    @Test
    @DisplayName("逻辑表名 → 物理表名替换")
    void resolve_replacesLogicalWithPhysical() {
        LogicalTableFacade f = facade(true, lt("sales.daily_revenue", "dw.fct_daily_revenue"));
        assertThat(f.resolve("SELECT * FROM sales.daily_revenue"))
                .isEqualTo("SELECT * FROM dw.fct_daily_revenue");
    }

    @Test
    @DisplayName("大小写不敏感匹配")
    void resolve_caseInsensitive() {
        LogicalTableFacade f = facade(true, lt("Sales.Daily_Revenue", "dw.fct_daily_revenue"));
        assertThat(f.resolve("SELECT * FROM SALES.DAILY_REVENUE"))
                .isEqualTo("SELECT * FROM dw.fct_daily_revenue");
    }

    @Test
    @DisplayName("多表 JOIN 全部替换")
    void resolve_joinReplacesAll() {
        LogicalTableFacade f = facade(true,
                lt("sales.daily_revenue", "dw.fct_daily_revenue"),
                lt("sales.daily_cost", "dw.fct_daily_cost"));
        assertThat(f.resolve(
                "SELECT r.amount, c.amount FROM sales.daily_revenue r JOIN sales.daily_cost c ON r.id = c.id"))
                .isEqualTo(
                        "SELECT r.amount, c.amount FROM dw.fct_daily_revenue r JOIN dw.fct_daily_cost c ON r.id = c.id");
    }

    @Test
    @DisplayName("token 边界：逻辑名不误命中更长标识符")
    void resolve_tokenBoundary_noPartialMatch() {
        LogicalTableFacade f = facade(true, lt("sales.daily", "dw.fct_daily"));
        // sales.daily_backup 不应被替换
        assertThat(f.resolve("SELECT * FROM sales.daily_backup"))
                .isEqualTo("SELECT * FROM sales.daily_backup");
        // sales.daily 单独出现才被替换
        assertThat(f.resolve("SELECT * FROM sales.daily"))
                .isEqualTo("SELECT * FROM dw.fct_daily");
    }

    @Test
    @DisplayName("无逻辑表命中 → 原样透传")
    void resolve_noLogicalMatch_passthrough() {
        LogicalTableFacade f = facade(true, lt("sales.daily_revenue", "dw.fct_daily_revenue"));
        assertThat(f.resolve("SELECT * FROM other.other_table"))
                .isEqualTo("SELECT * FROM other.other_table");
    }

    @Test
    @DisplayName("门面未激活 → 原样透传")
    void resolve_inactive_passthrough() {
        LogicalTableFacade f = facade(false, lt("sales.daily_revenue", "dw.fct_daily_revenue"));
        assertThat(f.resolve("SELECT * FROM sales.daily_revenue"))
                .isEqualTo("SELECT * FROM sales.daily_revenue");
    }

    @Test
    @DisplayName("空注册表 → 原样透传")
    void resolve_emptyRegistry_passthrough() {
        LogicalTableFacade f = facade(true);
        assertThat(f.resolve("SELECT * FROM sales.daily_revenue"))
                .isEqualTo("SELECT * FROM sales.daily_revenue");
    }

    @Test
    @DisplayName("物理映射为空 → fail-closed 抛异常")
    void resolve_blankPhysical_failClosed() {
        LogicalTableFacade f = facade(true, lt("sales.daily_revenue", ""));
        assertThatThrownBy(() -> f.resolve("SELECT * FROM sales.daily_revenue"))
                .isInstanceOf(IllegalStateException.class);
    }

    @Test
    @DisplayName("空 SQL → 原样返回")
    void resolve_blankSql_passthrough() {
        LogicalTableFacade f = facade(true, lt("sales.daily_revenue", "dw.fct_daily_revenue"));
        assertThat(f.resolve("")).isEqualTo("");
        assertThat(f.resolve(null)).isNull();
    }

    // ===================== 列级语义名（第二刀） =====================

    @Test
    @DisplayName("列级语义名替换：逻辑列→物理列")
    void resolve_columnLevel_rewrite() {
        LogicalTableFacade f = facade(true, lt("sales.daily_revenue", "dw.fct_daily_revenue",
                java.util.Map.of("营收", "revenue_amt")));
        assertThat(f.resolve("SELECT 营收 FROM sales.daily_revenue"))
                .isEqualTo("SELECT revenue_amt FROM dw.fct_daily_revenue");
    }

    @Test
    @DisplayName("列级语义名大小写不敏感")
    void resolve_columnLevel_caseInsensitive() {
        LogicalTableFacade f = facade(true, lt("sales.daily_revenue", "dw.fct_daily_revenue",
                java.util.Map.of("revenue", "revenue_amt")));
        assertThat(f.resolve("SELECT REVENUE FROM sales.daily_revenue"))
                .isEqualTo("SELECT revenue_amt FROM dw.fct_daily_revenue");
    }

    @Test
    @DisplayName("列级语义名带表别名限定 t.col 也被重写")
    void resolve_columnLevel_qualifiedByAlias() {
        LogicalTableFacade f = facade(true, lt("sales.daily_revenue", "dw.fct_daily_revenue",
                java.util.Map.of("营收", "revenue_amt")));
        assertThat(f.resolve("SELECT r.营收 FROM sales.daily_revenue r"))
                .isEqualTo("SELECT r.revenue_amt FROM dw.fct_daily_revenue r");
    }

    @Test
    @DisplayName("列级语义名不触碰字符串字面量")
    void resolve_columnLevel_stringLiteralPreserved() {
        LogicalTableFacade f = facade(true, lt("sales.daily_revenue", "dw.fct_daily_revenue",
                java.util.Map.of("营收", "revenue_amt")));
        assertThat(f.resolve("SELECT 营收 FROM sales.daily_revenue WHERE note = '营收说明'"))
                .isEqualTo("SELECT revenue_amt FROM dw.fct_daily_revenue WHERE note = '营收说明'");
    }

    @Test
    @DisplayName("列级语义名不触碰双引号标识符")
    void resolve_columnLevel_quotedIdentPreserved() {
        LogicalTableFacade f = facade(true, lt("sales.daily_revenue", "dw.fct_daily_revenue",
                java.util.Map.of("营收", "revenue_amt")));
        assertThat(f.resolve("SELECT \"营收\" FROM sales.daily_revenue"))
                .isEqualTo("SELECT \"营收\" FROM dw.fct_daily_revenue");
    }

    @Test
    @DisplayName("列级语义名多列全部重写")
    void resolve_columnLevel_multipleColumns() {
        LogicalTableFacade f = facade(true, lt("sales.daily_revenue", "dw.fct_daily_revenue",
                java.util.Map.of("营收", "revenue_amt", "成本", "cost_amt")));
        assertThat(f.resolve("SELECT 营收, 成本 FROM sales.daily_revenue"))
                .isEqualTo("SELECT revenue_amt, cost_amt FROM dw.fct_daily_revenue");
    }

    @Test
    @DisplayName("列级语义名 token 边界：不误命中更长列名")
    void resolve_columnLevel_tokenBoundary() {
        LogicalTableFacade f = facade(true, lt("sales.daily_revenue", "dw.fct_daily_revenue",
                java.util.Map.of("营收", "revenue_amt")));
        assertThat(f.resolve("SELECT 营收额 FROM sales.daily_revenue"))
                .isEqualTo("SELECT 营收额 FROM dw.fct_daily_revenue");
    }

    @Test
    @DisplayName("无列映射的逻辑表 → 列不重写")
    void resolve_columnLevel_noMapping_passthrough() {
        LogicalTableFacade f = facade(true, lt("sales.daily_revenue", "dw.fct_daily_revenue"));
        assertThat(f.resolve("SELECT 营收 FROM sales.daily_revenue"))
                .isEqualTo("SELECT 营收 FROM dw.fct_daily_revenue");
    }

    @Test
    @DisplayName("列级语义名映射目标为空 → fail-closed 抛异常")
    void resolve_columnLevel_blankPhysical_failClosed() {
        LogicalTableFacade f = facade(true, lt("sales.daily_revenue", "dw.fct_daily_revenue",
                java.util.Map.of("营收", "")));
        assertThatThrownBy(() -> f.resolve("SELECT 营收 FROM sales.daily_revenue"))
                .isInstanceOf(IllegalStateException.class);
    }

    // ===================== 指标定义（第三刀） =====================

    @Test
    @DisplayName("指标名展开为聚合表达式，并联动列级与表名重写")
    void resolve_metric_expandWithColumnAndTableRewrite() {
        LogicalTableFacade f = facade(true,
                metrics(true, metric("总营收", "SUM(营收)")),
                lt("sales.daily_revenue", "dw.fct_daily_revenue",
                        java.util.Map.of("营收", "revenue_amt")));
        assertThat(f.resolve("SELECT 总营收 FROM sales.daily_revenue"))
                .isEqualTo("SELECT SUM(revenue_amt) FROM dw.fct_daily_revenue");
    }

    @Test
    @DisplayName("指标名大小写不敏感展开")
    void resolve_metric_caseInsensitive() {
        LogicalTableFacade f = facade(true,
                metrics(true, metric("total_revenue", "SUM(revenue)")),
                lt("sales.daily_revenue", "dw.fct_daily_revenue",
                        java.util.Map.of("revenue", "revenue_amt")));
        assertThat(f.resolve("SELECT TOTAL_REVENUE FROM sales.daily_revenue"))
                .isEqualTo("SELECT SUM(revenue_amt) FROM dw.fct_daily_revenue");
    }

    @Test
    @DisplayName("指标展开不触碰字符串字面量")
    void resolve_metric_stringLiteralPreserved() {
        LogicalTableFacade f = facade(true,
                metrics(true, metric("总营收", "SUM(营收)")),
                lt("sales.daily_revenue", "dw.fct_daily_revenue",
                        java.util.Map.of("营收", "revenue_amt")));
        assertThat(f.resolve("SELECT 总营收 FROM sales.daily_revenue WHERE note = '总营收说明'"))
                .isEqualTo(
                        "SELECT SUM(revenue_amt) FROM dw.fct_daily_revenue WHERE note = '总营收说明'");
    }

    @Test
    @DisplayName("多指标全部展开")
    void resolve_metric_multipleMetrics() {
        LogicalTableFacade f = facade(true,
                metrics(true,
                        metric("总营收", "SUM(营收)"),
                        metric("订单数", "COUNT(*)")),
                lt("sales.daily_revenue", "dw.fct_daily_revenue",
                        java.util.Map.of("营收", "revenue_amt")));
        assertThat(f.resolve("SELECT 总营收, 订单数 FROM sales.daily_revenue"))
                .isEqualTo("SELECT SUM(revenue_amt), COUNT(*) FROM dw.fct_daily_revenue");
    }

    @Test
    @DisplayName("指标表达式含标量运算")
    void resolve_metric_scalarExpression() {
        LogicalTableFacade f = facade(true,
                metrics(true, metric("平均订单金额", "SUM(营收)/COUNT(*)")),
                lt("sales.daily_revenue", "dw.fct_daily_revenue",
                        java.util.Map.of("营收", "revenue_amt")));
        assertThat(f.resolve("SELECT 平均订单金额 FROM sales.daily_revenue"))
                .isEqualTo("SELECT SUM(revenue_amt)/COUNT(*) FROM dw.fct_daily_revenue");
    }

    @Test
    @DisplayName("指标表达式引用带别名限定的逻辑列")
    void resolve_metric_qualifiedColumn() {
        LogicalTableFacade f = facade(true,
                metrics(true, metric("总营收", "SUM(r.营收)")),
                lt("sales.daily_revenue", "dw.fct_daily_revenue",
                        java.util.Map.of("营收", "revenue_amt")));
        assertThat(f.resolve("SELECT 总营收 FROM sales.daily_revenue r"))
                .isEqualTo("SELECT SUM(r.revenue_amt) FROM dw.fct_daily_revenue r");
    }

    @Test
    @DisplayName("指标 token 边界：不误命中更长标识符")
    void resolve_metric_tokenBoundary() {
        LogicalTableFacade f = facade(true,
                metrics(true, metric("总营收", "SUM(营收)")),
                lt("sales.daily_revenue", "dw.fct_daily_revenue",
                        java.util.Map.of("营收", "revenue_amt")));
        assertThat(f.resolve("SELECT 总营收额 FROM sales.daily_revenue"))
                .isEqualTo("SELECT 总营收额 FROM dw.fct_daily_revenue");
    }

    @Test
    @DisplayName("指标注册表未激活 → 指标名不展开（表名仍重写）")
    void resolve_metric_inactive_passthrough() {
        LogicalTableFacade f = facade(true,
                metrics(false, metric("总营收", "SUM(营收)")),
                lt("sales.daily_revenue", "dw.fct_daily_revenue",
                        java.util.Map.of("营收", "revenue_amt")));
        assertThat(f.resolve("SELECT 总营收 FROM sales.daily_revenue"))
                .isEqualTo("SELECT 总营收 FROM dw.fct_daily_revenue");
    }

    @Test
    @DisplayName("无逻辑表命中时指标仍展开")
    void resolve_metric_withoutLogicalTable() {
        LogicalTableFacade f = facade(true,
                metrics(true, metric("总营收", "SUM(营收)")));
        assertThat(f.resolve("SELECT 总营收 FROM physical.orders"))
                .isEqualTo("SELECT SUM(营收) FROM physical.orders");
    }

    @Test
    @DisplayName("指标表达式为空 → fail-closed 抛异常")
    void resolve_metric_blankExpression_failClosed() {
        LogicalTableFacade f = facade(true,
                metrics(true, metric("总营收", "")),
                lt("sales.daily_revenue", "dw.fct_daily_revenue"));
        assertThatThrownBy(() -> f.resolve("SELECT 总营收 FROM sales.daily_revenue"))
                .isInstanceOf(IllegalStateException.class);
    }

    // ===================== 跨表 join 语义模型（第三刀） =====================

    private static final java.util.Map<String, String> REV_COLS =
            java.util.Map.of("营收", "revenue_amt", "日期", "dt", "客户ID", "cust_id");
    private static final java.util.Map<String, String> COST_COLS =
            java.util.Map.of("营收", "cost_amt", "日期", "dt", "客户ID", "cust_id");

    @Test
    @DisplayName("join 查询限定列引用按别名感知重写（同一逻辑列名跨表映射不同）")
    void resolve_join_qualifiedColumn_aliasAware() {
        LogicalTableFacade f = facade(true,
                lt("sales.daily_revenue", "dw.fct_daily_revenue", REV_COLS),
                lt("sales.daily_cost", "dw.fct_daily_cost", COST_COLS));
        assertThat(f.resolve(
                "SELECT r.营收, c.营收 FROM sales.daily_revenue r "
                        + "JOIN sales.daily_cost c ON r.日期 = c.日期"))
                .isEqualTo(
                        "SELECT r.revenue_amt, c.cost_amt "
                                + "FROM dw.fct_daily_revenue r "
                                + "JOIN dw.fct_daily_cost c ON r.dt = c.dt");
    }

    @Test
    @DisplayName("join 查询限定列引用以逻辑表名全名限定也被重写")
    void resolve_join_qualifiedByFullLogicalName() {
        LogicalTableFacade f = facade(true,
                lt("sales.daily_revenue", "dw.fct_daily_revenue", REV_COLS),
                lt("sales.daily_cost", "dw.fct_daily_cost", COST_COLS));
        assertThat(f.resolve(
                "SELECT sales.daily_revenue.营收, sales.daily_cost.营收 "
                        + "FROM sales.daily_revenue JOIN sales.daily_cost "
                        + "ON sales.daily_revenue.日期 = sales.daily_cost.日期"))
                .isEqualTo(
                        "SELECT dw.fct_daily_revenue.revenue_amt, dw.fct_daily_cost.cost_amt "
                                + "FROM dw.fct_daily_revenue JOIN dw.fct_daily_cost "
                                + "ON dw.fct_daily_revenue.dt = dw.fct_daily_cost.dt");
    }

    @Test
    @DisplayName("join 查询未限定列名仍按全局重写（边界保留）")
    void resolve_join_unqualifiedColumn_globalRewrite() {
        LogicalTableFacade f = facade(true,
                lt("sales.daily_revenue", "dw.fct_daily_revenue", REV_COLS),
                lt("sales.daily_cost", "dw.fct_daily_cost", COST_COLS));
        assertThat(f.resolve(
                "SELECT 营收 FROM sales.daily_revenue r JOIN sales.daily_cost c "
                        + "ON r.日期 = c.日期"))
                .isEqualTo(
                        "SELECT revenue_amt FROM dw.fct_daily_revenue r "
                                + "JOIN dw.fct_daily_cost c ON r.dt = c.dt");
    }

    @Test
    @DisplayName("无列映射的 join 查询限定列引用不重写")
    void resolve_join_noColumnMapping_passthrough() {
        LogicalTableFacade f = facade(true,
                lt("sales.daily_revenue", "dw.fct_daily_revenue"),
                lt("sales.daily_cost", "dw.fct_daily_cost"));
        assertThat(f.resolve(
                "SELECT r.amount, c.amount FROM sales.daily_revenue r "
                        + "JOIN sales.daily_cost c ON r.id = c.id"))
                .isEqualTo(
                        "SELECT r.amount, c.amount FROM dw.fct_daily_revenue r "
                                + "JOIN dw.fct_daily_cost c ON r.id = c.id");
    }

    @Test
    @DisplayName("join 限定列引用不触碰字符串字面量")
    void resolve_join_stringLiteralPreserved() {
        LogicalTableFacade f = facade(true,
                lt("sales.daily_revenue", "dw.fct_daily_revenue", REV_COLS));
        assertThat(f.resolve(
                "SELECT r.营收 FROM sales.daily_revenue r WHERE note = 'r.营收说明'"))
                .isEqualTo(
                        "SELECT r.revenue_amt FROM dw.fct_daily_revenue r "
                                + "WHERE note = 'r.营收说明'");
    }

    @Test
    @DisplayName("未声明 join 关系的跨逻辑表 join 仍透传重写（不硬阻断）")
    void resolve_join_undeclared_passthrough() {
        LogicalTableFacade f = facade(true,
                lt("sales.daily_revenue", "dw.fct_daily_revenue", REV_COLS),
                lt("sales.daily_cost", "dw.fct_daily_cost", COST_COLS));
        assertThat(f.resolve(
                "SELECT r.营收, c.营收 FROM sales.daily_revenue r "
                        + "JOIN sales.daily_cost c ON r.日期 = c.日期"))
                .isEqualTo(
                        "SELECT r.revenue_amt, c.cost_amt "
                                + "FROM dw.fct_daily_revenue r "
                                + "JOIN dw.fct_daily_cost c ON r.dt = c.dt");
    }

    @Test
    @DisplayName("声明 join 关系被 exercised 时查询正常重写")
    void resolve_join_declaredExercised_rewrite() {
        JoinRegistry jr = joins(true,
                new JoinRelation("sales.daily_revenue", "sales.daily_cost",
                        "LEFT", "日期", "日期"));
        LogicalTableFacade f = facade(true, jr,
                lt("sales.daily_revenue", "dw.fct_daily_revenue", REV_COLS),
                lt("sales.daily_cost", "dw.fct_daily_cost", COST_COLS));
        assertThat(f.resolve(
                "SELECT r.营收, c.营收 FROM sales.daily_revenue r "
                        + "LEFT JOIN sales.daily_cost c ON r.日期 = c.日期"))
                .isEqualTo(
                        "SELECT r.revenue_amt, c.cost_amt "
                                + "FROM dw.fct_daily_revenue r "
                                + "LEFT JOIN dw.fct_daily_cost c ON r.dt = c.dt");
    }

    @Test
    @DisplayName("join 注册表未激活 → 别名感知重写仍生效")
    void resolve_join_registryInactive_aliasAwareStillWorks() {
        LogicalTableFacade f = facade(true,
                lt("sales.daily_revenue", "dw.fct_daily_revenue", REV_COLS),
                lt("sales.daily_cost", "dw.fct_daily_cost", COST_COLS));
        assertThat(f.resolve(
                "SELECT r.营收, c.营收 FROM sales.daily_revenue r "
                        + "JOIN sales.daily_cost c ON r.日期 = c.日期"))
                .isEqualTo(
                        "SELECT r.revenue_amt, c.cost_amt "
                                + "FROM dw.fct_daily_revenue r "
                                + "JOIN dw.fct_daily_cost c ON r.dt = c.dt");
    }

    @Test
    @DisplayName("join 限定列引用 token 边界：不误命中更长列名")
    void resolve_join_qualifiedTokenBoundary() {
        LogicalTableFacade f = facade(true,
                lt("sales.daily_revenue", "dw.fct_daily_revenue", REV_COLS));
        assertThat(f.resolve(
                "SELECT r.营收额 FROM sales.daily_revenue r"))
                .isEqualTo(
                        "SELECT r.营收额 FROM dw.fct_daily_revenue r");
    }
}
