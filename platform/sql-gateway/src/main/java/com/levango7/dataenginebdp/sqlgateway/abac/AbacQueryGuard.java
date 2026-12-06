package com.levango7.dataenginebdp.sqlgateway.abac;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.dataformat.yaml.YAMLFactory;
import com.levango7.dataenginebdp.sqlgateway.parser.SqlParserService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Component;

import jakarta.annotation.PostConstruct;
import org.springframework.beans.factory.annotation.Autowired;
import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalTime;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * SQL 查询路径的 ABAC 运行时守卫。
 *
 * <p>把第二刀落地的 {@link AbacDecisionService} 接入 SQL 主链路：
 * 对只读 SELECT 在下发后端前做一次属性基访问决策。</p>
 *
 * <p>属性来源：</p>
 * <ul>
 *   <li>subject/role：Spring Security 认证上下文（Keycloak {@code realm_access.roles}
 *       经 {@code JwtAuthFilter} 转为 {@code ROLE_xxx} 权限）；</li>
 *   <li>object/level：从 SQL 提取表名，按政务模板
 *       {@code data-classification.yaml} 的 {@code table_classification}
 *       映射到数据分级 L1-L4，取查询涉及的<b>最高</b>分级（最严格）；</li>
 *   <li>action：网关只读恒为 {@code READ}；</li>
 *   <li>condition：由策略源携带的 time / source_ip 条件，决策时由
 *       {@link AbacDecisionService} 求值。</li>
 * </ul>
 *
 * <p>边界（如实登记）：</p>
 * <ul>
 *   <li>守卫 opt-in：仅当 {@code sql-gateway.abac.query-guard-enabled=true}
 *       且策略源已配置时激活；未激活时查询主链路不受影响（跳过）；</li>
 *   <li>激活后 fail-closed：SQL 涉及任一未在分级映射中登记的表即拒绝；</li>
 *   <li>本守卫不解析 SQL 语义级对象（列/行级），只做表级分级；</li>
 *   <li>不宣称生产 ABAC 等保符合——部门/数据表分级映射的权威来源仍是
 *       行业模板与 Keycloak，本守卫只消费其运行时快照。</li>
 * </ul>
 */
@Component
public class AbacQueryGuard {

    private static final Logger log = LoggerFactory.getLogger(AbacQueryGuard.class);

    /** 表分级映射条目。 */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record TableClassification(
            @JsonProperty("table") String table,
            @JsonProperty("classification") String classification) {
    }

    /** 分级映射根对象。 */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record DataClassification(
            @JsonProperty("table_classification") List<TableClassification> tableClassification) {
    }

    /** 守卫判定结果。 */
    public enum Outcome {
        /** 守卫未激活（未启用/策略未配置/映射未加载），放行主链路。 */
        SKIPPED,
        /** 属性决策允许。 */
        ALLOWED,
        /** 属性决策拒绝。 */
        DENIED
    }

    private static final SqlParserService SQL_PARSER = new SqlParserService();

    private final AbacDecisionService abacDecisionService;

    @Value("${sql-gateway.abac.query-guard-enabled:false}")
    private boolean queryGuardEnabled;

    @Value("${sql-gateway.abac.classification-path:}")
    private String classificationPath;

    private final Map<String, String> tableClassification = new HashMap<>();

    @Autowired
    public AbacQueryGuard(AbacDecisionService abacDecisionService) {
        this.abacDecisionService = abacDecisionService;
    }

    /** 测试/直连构造。 */
    public AbacQueryGuard(AbacDecisionService abacDecisionService,
                          boolean queryGuardEnabled,
                          Map<String, String> tableClassification) {
        this.abacDecisionService = abacDecisionService;
        this.queryGuardEnabled = queryGuardEnabled;
        this.tableClassification.putAll(tableClassification);
    }

    @PostConstruct
    void loadClassification() {
        if (classificationPath == null || classificationPath.isBlank()) {
            log.warn("ABAC 查询守卫：表分级映射路径未配置（sql-gateway.abac.classification-path），守卫不激活");
            return;
        }
        try {
            DataClassification doc = load(classificationPath);
            if (doc.tableClassification() != null) {
                for (TableClassification tc : doc.tableClassification()) {
                    if (tc.table() != null && tc.classification() != null) {
                        tableClassification.put(tc.table().toLowerCase(Locale.ROOT),
                                tc.classification().toUpperCase(Locale.ROOT));
                    }
                }
            }
            log.info("ABAC 查询守卫：表分级映射已加载 path={} tables={}",
                    classificationPath, tableClassification.size());
        } catch (IOException e) {
            log.error("ABAC 查询守卫：表分级映射加载失败 path={}，守卫不激活 err={}",
                    classificationPath, e.getMessage());
        }
    }

    private DataClassification load(String path) throws IOException {
        ObjectMapper mapper = new ObjectMapper(new YAMLFactory());
        Path file = Path.of(path);
        if (Files.exists(file)) {
            return mapper.readValue(file.toFile(), DataClassification.class);
        }
        try (InputStream in = getClass().getClassLoader().getResourceAsStream(path)) {
            if (in == null) {
                throw new IOException("ABAC classification not found: " + path);
            }
            return mapper.readValue(in, DataClassification.class);
        }
    }

    /**
     * 守卫是否激活：启用开关 + 决策服务已配置 + 分级映射非空。
     */
    public boolean isActive() {
        return queryGuardEnabled
                && abacDecisionService != null
                && abacDecisionService.isConfigured()
                && !tableClassification.isEmpty();
    }

    /**
     * 对一条只读 SQL 做 ABAC 决策（角色内部解析，无部门属性）。
     *
     * @param sql      SQL（只读 SELECT）
     * @param sourceIp 请求来源 IP（可空）
     * @return 判定结果
     */
    public Outcome evaluate(String sql, String sourceIp) {
        return evaluate(sql, resolveRole(), null, sourceIp, LocalTime.now());
    }

    /**
     * 对一条只读 SQL 做 ABAC 决策（角色内部解析，显式部门属性）。
     *
     * @param sql        SQL（只读 SELECT）
     * @param department 主体部门（可空）
     * @param sourceIp   请求来源 IP（可空）
     * @return 判定结果
     */
    public Outcome evaluateWithDepartment(String sql, String department,
                                            String sourceIp) {
        return evaluate(sql, resolveRole(), department, sourceIp,
                LocalTime.now());
    }

    /**
     * 对一条只读 SQL 做 ABAC 决策（显式角色，供测试/直连）。
     */
    public Outcome evaluate(String sql, String role, String sourceIp) {
        return evaluate(sql, role, null, sourceIp, LocalTime.now());
    }

    /**
     * 对一条只读 SQL 做 ABAC 决策（显式角色与时间，确定性可测）。
     */
    public Outcome evaluate(String sql, String role, String sourceIp, LocalTime time) {
        return evaluate(sql, role, null, sourceIp, time);
    }

    /**
     * 对一条只读 SQL 做 ABAC 决策（显式角色/部门/时间，确定性可测）。
     */
    public Outcome evaluate(String sql, String role, String department,
                              String sourceIp, LocalTime time) {
        if (!isActive()) {
            return Outcome.SKIPPED;
        }
        List<String> tables;
        try {
            tables = SQL_PARSER.extractTables(sql);
        } catch (Exception e) {
            log.warn("ABAC 查询守卫：表提取失败，按拒绝处理 sql={} err={}",
                    abbreviate(sql, 60), e.getMessage());
            return Outcome.DENIED;
        }
        if (tables == null || tables.isEmpty()) {
            return Outcome.ALLOWED;
        }
        String highest = null;
        for (String table : tables) {
            String level = tableClassification.get(table.toLowerCase(Locale.ROOT));
            if (level == null) {
                log.warn("ABAC 查询守卫：表未登记分级，按拒绝处理 table={}", table);
                return Outcome.DENIED;
            }
            if (highest == null || rank(level) > rank(highest)) {
                highest = level;
            }
        }
        AbacDecisionResult result = abacDecisionService.decide(
                role, department, highest, "READ", time, sourceIp);
        log.info("ABAC 查询守卫：role={} dept={} level={} decision={} matched={}",
                role, department, highest, result.decision(),
                result.matchedPolicyId());
        return result.decision() == AbacDecision.ALLOW ? Outcome.ALLOWED : Outcome.DENIED;
    }

    /** 从 Spring Security 上下文解析角色（去 {@code ROLE_} 前缀）。 */
    private String resolveRole() {
        Authentication auth = SecurityContextHolder.getContext().getAuthentication();
        if (auth == null) {
            return null;
        }
        for (GrantedAuthority authority : auth.getAuthorities()) {
            String name = authority.getAuthority();
            if (name != null && name.startsWith("ROLE_")) {
                return name.substring("ROLE_".length());
            }
        }
        return null;
    }

    /** 分级排序：L4 > L3 > L2 > L1（未知排最末）。 */
    private static int rank(String level) {
        return switch (level.toUpperCase(Locale.ROOT)) {
            case "L4" -> 4;
            case "L3" -> 3;
            case "L2" -> 2;
            case "L1" -> 1;
            default -> 0;
        };
    }

    private static String abbreviate(String s, int maxLen) {
        if (s == null) {
            return "<null>";
        }
        return s.length() <= maxLen ? s : s.substring(0, maxLen) + "...";
    }
}
