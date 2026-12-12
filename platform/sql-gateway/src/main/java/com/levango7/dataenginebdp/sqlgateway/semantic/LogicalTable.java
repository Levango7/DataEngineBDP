package com.levango7.dataenginebdp.sqlgateway.semantic;

import java.util.Map;

/**
 * 逻辑表定义：业务方用逻辑名查询，门面解析到物理表与执行属性。
 *
 * @param logicalName         逻辑表名（如 sales.daily_revenue），大小写不敏感
 * @param physicalTable       物理表全名（如 dw.fct_daily_revenue）
 * @param engine              目标引擎（trino/doris，可空表示沿用请求引擎）
 * @param queryMode           查询模式（OFFLINE/REALTIME/AUTO，可空表示沿用默认）
 * @param latencyRequirementMs 延迟要求毫秒（AUTO 路由依据，可空）
 * @param description         描述
 * @param columns             列级语义映射（逻辑列名→物理列名，键小写；可空表示无列映射）
 */
public record LogicalTable(
        String logicalName,
        String physicalTable,
        String engine,
        String queryMode,
        Integer latencyRequirementMs,
        String description,
        Map<String, String> columns) {

    /** 列级语义映射为空时返回空映射，避免调用方判空。 */
    public Map<String, String> columns() {
        return columns == null ? Map.of() : columns;
    }
}
