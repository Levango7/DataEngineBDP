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
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * 列级访问守卫（ABAC 列级细化）。
 *
 * <p>把第三刀的表级 ABAC 细化到列级：对成功响应，
 * 按列访问策略移除当前角色无权访问的整列（列级 DENY），
 * 区别于 {@code DynamicMaskingService} 的值掩码（列保留、值掩码）。</p>
 *
 * <p>策略源为 YAML：</p>
 * <pre>
 * column_access:
 *   - column: population_base.id_card_masked
 *     allowed_roles: [auditor, gov_admin]
 *   - column: population_base.name_masked
 *     allowed_roles: [auditor, gov_admin, data_analyst]
 * </pre>
 *
 * <p>匹配：</p>
 * <ul>
 *   <li>列名按后缀匹配（{@code table.column} 或裸 {@code column} 均命中结果列）；</li>
 *   <li>无策略登记的列默认放行（列级守卫只约束显式登记的敏感列）；</li>
 *   <li>角色为 null（无认证上下文）时按未授权处理，登记列一律移除。</li>
 * </ul>
 *
 * <p>边界（如实登记）：</p>
 * <ul>
 *   <li>opt-in：仅当 {@code sql-gateway.abac.column-access-enabled=true}
 *       且策略源已配置时激活；未激活时结果集原样返回；</li>
 *   <li>列级守卫不做行级过滤（行级按部门/属性过滤属后续刀，如实登记未做）；</li>
 *   <li>不宣称生产 ABAC 等保符合——策略源权威维护仍在行业模板。</li>
 * </ul>
 */
@Component
public class ColumnAccessGuard {

    private static final Logger log = LoggerFactory.getLogger(ColumnAccessGuard.class);

    /** 列访问策略条目。 */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record ColumnAccessRule(
            @JsonProperty("column") String column,
            @JsonProperty("allowed_roles") List<String> allowedRoles) {
    }

    /** 策略源根对象。 */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record ColumnAccessPolicy(
            @JsonProperty("column_access") List<ColumnAccessRule> columnAccess) {
    }

    @Value("${sql-gateway.abac.column-access-enabled:false}")
    private boolean columnAccessEnabled;

    @Value("${sql-gateway.abac.column-access-path:}")
    private String columnAccessPath;

    private final Map<String, ColumnAccessRule> columnRules = new LinkedHashMap<>();

    @PostConstruct
    void loadRules() {
        if (columnAccessPath == null || columnAccessPath.isBlank()) {
            log.warn("列级访问守卫：策略源路径未配置（sql-gateway.abac.column-access-path），守卫不激活");
            return;
        }
        try {
            ColumnAccessPolicy policy = load(columnAccessPath);
            if (policy.columnAccess() != null) {
                for (ColumnAccessRule rule : policy.columnAccess()) {
                    if (rule.column() != null) {
                        columnRules.put(rule.column().toLowerCase(Locale.ROOT), rule);
                    }
                }
            }
            log.info("列级访问守卫：策略已加载 path={} rules={}",
                    columnAccessPath, columnRules.size());
        } catch (IOException e) {
            log.error("列级访问守卫：策略源加载失败 path={}，守卫不激活 err={}",
                    columnAccessPath, e.getMessage());
        }
    }

    private ColumnAccessPolicy load(String path) throws IOException {
        ObjectMapper mapper = new ObjectMapper(new YAMLFactory());
        Path file = Path.of(path);
        if (Files.exists(file)) {
            return mapper.readValue(file.toFile(), ColumnAccessPolicy.class);
        }
        try (InputStream in = getClass().getClassLoader().getResourceAsStream(path)) {
            if (in == null) {
                throw new IOException("column access policy not found: " + path);
            }
            return mapper.readValue(in, ColumnAccessPolicy.class);
        }
    }

    /** 测试/直连构造。 */
    public ColumnAccessGuard(boolean columnAccessEnabled,
                               List<ColumnAccessRule> rules) {
        this.columnAccessEnabled = columnAccessEnabled;
        this.columnRules.clear();
        if (rules != null) {
            List<ColumnAccessRule> mutable = new ArrayList<>(rules);
            mutable.sort(Comparator.comparing(ColumnAccessRule::column));
            for (ColumnAccessRule rule : mutable) {
                if (rule.column() != null) {
                    columnRules.put(rule.column().toLowerCase(Locale.ROOT), rule);
                }
            }
        }
    }

    public ColumnAccessGuard() {
    }

    /** 守卫是否激活。 */
    public boolean isActive() {
        return columnAccessEnabled && !columnRules.isEmpty();
    }

    /**
     * 对成功响应按角色移除无权访问的列（列级 DENY）。
     *
     * @param response 查询响应（原地修改 columns/rows）
     * @param role     当前角色
     * @return 过滤后的响应（同一对象）
     */
    public SqlExecuteResponse filter(SqlExecuteResponse response, String role) {
        if (!isActive() || response == null || !"SUCCESS".equals(response.getStatus())
                || response.getColumns() == null || response.getColumns().isEmpty()
                || response.getRows() == null) {
            return response;
        }
        List<String> columns = response.getColumns();
        // 列下标 → 是否保留
        List<Integer> keepIdx = new ArrayList<>();
        List<String> removed = new ArrayList<>();
        for (int i = 0; i < columns.size(); i++) {
            String col = columns.get(i);
            ColumnAccessRule rule = findRule(col);
            if (rule != null && !isAllowed(rule, role)) {
                removed.add(col);
            } else {
                keepIdx.add(i);
            }
        }
        if (removed.isEmpty()) {
            return response;
        }
        List<String> newColumns = new ArrayList<>(keepIdx.size());
        for (int idx : keepIdx) {
            newColumns.add(columns.get(idx));
        }
        response.setColumns(newColumns);
        // 行按列下标移除（rows 为 List<List<Object>> 形态）
        for (List<Object> row : response.getRows()) {
            if (row == null) {
                continue;
            }
            List<Object> kept = new ArrayList<>(keepIdx.size());
            for (int idx : keepIdx) {
                kept.add(idx < row.size() ? row.get(idx) : null);
            }
            row.clear();
            row.addAll(kept);
        }
        log.info("列级访问守卫：已移除 role={} columns={}", role, removed);
        return response;
    }

    /** 按后缀匹配列访问策略（table.column 或裸 column 均命中）。 */
    private ColumnAccessRule findRule(String column) {
        String col = column.toLowerCase(Locale.ROOT);
        ColumnAccessRule exact = columnRules.get(col);
        if (exact != null) {
            return exact;
        }
        for (Map.Entry<String, ColumnAccessRule> entry : columnRules.entrySet()) {
            String key = entry.getKey();
            // 规则键形如 table.column，取其列名部分与结果列匹配
            String colPart = key.substring(key.lastIndexOf('.') + 1);
            if (col.equals(colPart) || col.equals(key)
                    || col.endsWith("." + colPart)) {
                return entry.getValue();
            }
        }
        return null;
    }

    private boolean isAllowed(ColumnAccessRule rule, String role) {
        if (rule.allowedRoles() == null || rule.allowedRoles().isEmpty()) {
            return true;
        }
        if (role == null) {
            return false;
        }
        for (String allowed : rule.allowedRoles()) {
            if (role.equalsIgnoreCase(allowed)) {
                return true;
            }
        }
        return false;
    }
}
