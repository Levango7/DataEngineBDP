package com.levango7.dataenginebdp.sqlgateway.semantic;

/**
 * 指标定义：业务方用指标名查询，门面展开为聚合表达式。
 *
 * <p>指标表达式引用逻辑列名（如 {@code SUM(营收)}），门面展开后
 * 由列级语义重写统一解析为物理列名；表达式可含任意 SQL 标量/聚合表达式
 * （如 {@code SUM(营收)/COUNT(*)}、{@code COUNT(DISTINCT user_id)}）。</p>
 *
 * @param name        指标名（如 总营收），大小写不敏感
 * @param expression  聚合表达式（引用逻辑列名；不可为空）
 * @param description 描述
 */
public record Metric(
        String name,
        String expression,
        String description) {

    /** 指标名为空时返回空串，避免调用方判空。 */
    public String name() {
        return name == null ? "" : name;
    }

    /** 表达式为空时返回空串；门面展开时 fail-closed 拦截。 */
    public String expression() {
        return expression == null ? "" : expression;
    }
}
