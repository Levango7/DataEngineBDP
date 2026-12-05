package com.levango7.dataenginebdp.sqlgateway.model;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import lombok.Data;

/**
 * SQL 执行请求 POJO。
 *
 * <p>由客户端 POST 至 {@code /api/v1/sql/execute} 时提交。</p>
 *
 * @author shuqing-bigdata
 */
@Data
public class SqlExecuteRequest {

    /**
     * 待执行的 SQL 语句（必填）。
     */
    @NotBlank(message = "sql 不能为空")
    private String sql;

    /**
     * 目标引擎：{@code trino} 或 {@code doris}。
     * <p>若为空，则由路由规则或默认引擎决定。</p>
     */
    @Pattern(regexp = "trino|doris", message = "engine 只能为 trino 或 doris")
    private String engine;

    /**
     * 租户 ID，用于多租户隔离与审计。
     */
    private String tenantId;

    /**
     * 返回行数上限，{@code null} 表示不限制。
     */
    private Integer limit;

    /**
     * SQL 绑定参数，按 {@code ?} 占位符顺序绑定。
     *
     * <p>为空表示整段 SQL 文本执行；非空时 Doris 侧必须走 PreparedStatement，
     * Trino 侧当前仅做 AST 只读校验后透传文本（Trino Statement API 不接绑定参数）。</p>
     */
    private java.util.List<Object> params;

    /**
     * 请求来源 IP（ABAC 查询守卫 source_ip 条件用；可空）。
     *
     * <p>由 Controller 从 HTTP 请求 remote addr 填充；为空时 ABAC 策略中
     * 带 {@code source_ip NOT IN} 条件的规则按「条件不满足需 IP」处理。</p>
     */
    private String sourceIp;

    /**
     * 主体部门（ABAC 部门属性源用；可空）。
     *
     * <p>当前由调用方显式传入；Keycloak {@code department} claim 的
     * 自动解析属后续刀（如实登记未接）。</p>
     */
    private String department;
}