package com.levango7.dataenginebdp.sqlgateway.abac;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.dataformat.yaml.YAMLFactory;
import com.levango7.dataenginebdp.sqlgateway.model.SqlExecuteResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import jakarta.annotation.PostConstruct;
import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * 行级 ABAC 访问守卫。
 *
 * <p>把第三刀的表级、第四刀②的列级进一步细化到行级：
 * 对成功响应按行访问策略移除当前角色无权访问的行
 * （行级 DENY＝整行移除）。</p>
 *
 * <p>策略源为 YAML：</p>
 * <pre>
 * row_access:
 *   - table: population_base
 *     column: department
 *     role: dept_user
 *     allowed_values: [finance]   # 角色仅见本部门行
 * </pre>
 *
 * <p>匹配：</p>
 * <ul>
 *   <li>规则按 table + column + role 登记；</li>
 *   <li>结果行按列名（后缀匹配 table.column 或裸 column）取值，
 *       值不在 allowed_values 内 → 该行移除；</li>
 *   <li>行缺少该列 → 保守移除（fail-closed）；</li>
 *   <li>无策略登记的角色/列 → 行级守卫不约束（放行）。</li>
 * </ul>
 *
 * <p>边界（如实登记）：</p>
 * <ul>
 *   <li>opt-in：仅当 {@code sql-gateway.abac.row-access-enabled=true}
 *       且策略源已配置时激活；未激活时结果集原样返回；</li>
 *   <li>行级守卫按列值白名单匹配，不解析 SQL 语义级行属性
 *       （如行级部门归属由业务列承载）；</li>
 *   <li>列名后缀匹配（同列级守卫），别名/表达式列可能漏匹配；</li>
 *   <li>不宣称生产 ABAC 等保符合——策略源权威维护仍在行业模板。</li>
 * </ul>
 */
@Component
public class RowAccessGuard {

    private static final Logger log = LoggerFactory.getLogger(RowAccessGuard.class);

    /** 行访问策略条目。 */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record RowAccessRule(
            String table,
            String column,
            String role,
            @JsonProperty("allowed_values") List<String> allowedValues) {
    }

    /** 策略源根对象。 */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record RowAccessPolicy(
            @JsonProperty("row_access") List<RowAccessRule> rowAccess) {
    }

    @Value("${sql-gateway.abac.row-access-enabled:false}")
    private boolean rowAccessEnabled;

    @Value("${sql-gateway.abac.row-access-path:}")
    private String rowAccessPath;

    private final List<RowAccessRule> rules = new ArrayList<>();

    @PostConstruct
    void loadRules() {
        if (rowAccessPath == null || rowAccessPath.isBlank()) {
            log.warn("行级访问守卫：策略源路径未配置（sql-gateway.abac.row-access-path），守卫不激活");
            return;
        }
        try {
            RowAccessPolicy policy = load(rowAccessPath);
            if (policy.rowAccess() != null) {
                rules.addAll(policy.rowAccess());
            }
            log.info("行级访问守卫：策略已加载 path={} rules={}",
                    rowAccessPath, rules.size());
        } catch (IOException e) {
            log.error("行级访问守卫：策略源加载失败 path={}，守卫不激活 err={}",
                    rowAccessPath, e.getMessage());
        }
    }

    private RowAccessPolicy load(String path) throws IOException {
        ObjectMapper mapper = new ObjectMapper(new YAMLFactory());
        Path file = Path.of(path);
        if (Files.exists(file)) {
            return mapper.readValue(file.toFile(), RowAccessPolicy.class);
        }
        try (InputStream in = getClass().getClassLoader().getResourceAsStream(path)) {
            if (in == null) {
                throw new IOException("row access policy not found: " + path);
            }
            return mapper.readValue(in, RowAccessPolicy.class);
        }
    }

    /** 测试/直连构造。 */
    public RowAccessGuard(boolean rowAccessEnabled,
                            List<RowAccessRule> rules) {
        this.rowAccessEnabled = rowAccessEnabled;
        this.rules.clear();
        if (rules != null) {
            this.rules.addAll(rules);
        }
    }

    public RowAccessGuard() {
    }

    /** 守卫是否激活。 */
    public boolean isActive() {
        return rowAccessEnabled && !rules.isEmpty();
    }

    /**
     * 对成功响应按角色移除无权访问的行（行级 DENY）。
     *
     * @param response 查询响应（原地修改 rows）
     * @param role     当前角色
     * @return 过滤后的响应（同一对象）
     */
    public SqlExecuteResponse filter(SqlExecuteResponse response, String role) {
        if (!isActive() || response == null || !"SUCCESS".equals(response.getStatus())
                || response.getColumns() == null || response.getColumns().isEmpty()
                || response.getRows() == null || response.getRows().isEmpty()) {
            return response;
        }
        // 列名（下标）→ 生效规则（按角色）
        Map<Integer, RowAccessRule> columnRule = new LinkedHashMap<>();
        List<String> columns = response.getColumns();
        for (RowAccessRule rule : rules) {
            if (rule.role() == null || !rule.role().equalsIgnoreCase(role)) {
                continue;
            }
            String colPart = rule.column() == null ? null
                    : rule.column().toLowerCase(Locale.ROOT);
            if (colPart == null) {
                continue;
            }
            for (int i = 0; i < columns.size(); i++) {
                String col = columns.get(i).toLowerCase(Locale.ROOT);
                if (col.equals(colPart) || col.endsWith("." + colPart)) {
                    columnRule.putIfAbsent(i, rule);
                }
            }
        }
        if (columnRule.isEmpty()) {
            return response;
        }
        List<List<Object>> kept = new ArrayList<>();
        for (List<Object> row : response.getRows()) {
            if (rowAllowed(row, columnRule)) {
                kept.add(row);
            }
        }
        response.setRows(kept);
        log.info("行级访问守卫：已过滤 role={} 保留行={}/总行={}",
                role, kept.size(), response.getRows() == null ? 0
                        : kept.size());
        return response;
    }

    private boolean rowAllowed(List<Object> row,
                                 Map<Integer, RowAccessRule> columnRule) {
        for (Map.Entry<Integer, RowAccessRule> entry : columnRule.entrySet()) {
            int idx = entry.getKey();
            RowAccessRule rule = entry.getValue();
            if (idx >= row.size()) {
                // 行缺少该列 → 保守移除（fail-closed）
                return false;
            }
            Object value = row.get(idx);
            if (value == null) {
                return false;
            }
            if (rule.allowedValues() == null || rule.allowedValues().isEmpty()) {
                continue;
            }
            boolean matched = false;
            for (String allowed : rule.allowedValues()) {
                if (value.toString().equalsIgnoreCase(allowed)) {
                    matched = true;
                    break;
                }
            }
            if (!matched) {
                return false;
            }
        }
        return true;
    }

    /** 仅用于直连测试的规则视图。 */
    Map<String, RowAccessRule> debugRules() {
        Map<String, RowAccessRule> m = new HashMap<>();
        for (RowAccessRule rule : rules) {
            m.put(rule.table() + "." + rule.column(), rule);
        }
        return m;
    }
}
