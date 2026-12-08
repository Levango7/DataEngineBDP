package com.levango7.dataenginebdp.sqlgateway.masking;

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
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 查询结果动态脱敏服务。
 *
 * <p>把政务模板 {@code desensitize-rules.yaml} 的预置脱敏规则接入 SQL
 * 查询主链路：对成功响应按角色 + 字段分级做结果集掩码，
 * 应用层不可绕过（策略下推 L2.7 统一 SQL 网关）。</p>
 *
 * <p>规则匹配：</p>
 * <ul>
 *   <li>scope 含 {@code query}；</li>
 *   <li>condition 对当前角色求值为真；</li>
 *   <li>applicable_fields 的 {@code table.column} 按列名后缀匹配结果列。</li>
 * </ul>
 *
 * <p>边界（如实登记）：</p>
 * <ul>
 *   <li>opt-in：仅当 {@code sql-gateway.masking.enabled=true}
 *       且规则源已配置时激活；未激活时结果集原样返回；</li>
 *   <li>列名后缀匹配（不解析 SQL 语义级表别名），别名/表达式列可能漏匹配；</li>
 *   <li>condition 求值器支持 {@code role == 'x'} / {@code role != 'x'}
 *       与 {@code AND}/{@code OR}/括号组合（优先级：括号 &gt; AND &gt; OR），
 *       不支持其他属性与比较运算；</li>
 *   <li>不宣称生产脱敏合规——规则源的权威维护仍在行业模板。</li>
 * </ul>
 */
@Component
public class DynamicMaskingService {

    private static final Logger log = LoggerFactory.getLogger(DynamicMaskingService.class);

    /** 脱敏规则条目。 */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record MaskingRule(
            String name,
            String algorithm,
            String pattern,
            String replacement,
            @JsonProperty("mask_char") String maskChar,
            String separator,
            Integer unit,
            @JsonProperty("hash_algorithm") String hashAlgorithm,
            @JsonProperty("applicable_fields") List<String> applicableFields,
            @JsonProperty("data_level") List<String> dataLevel,
            List<String> scope,
            String condition,
            Integer priority) {
    }

    /** 规则源根对象。 */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record MaskingPolicy(
            @JsonProperty("desensitize_rules") List<MaskingRule> rules) {
    }

    private static final String MASK_CHAR = "*";

    @Value("${sql-gateway.masking.enabled:false}")
    private boolean maskingEnabled;

    @Value("${sql-gateway.masking.rules-path:}")
    private String rulesPath;

    private final List<MaskingRule> rules = new ArrayList<>();

    @PostConstruct
    void loadRules() {
        if (rulesPath == null || rulesPath.isBlank()) {
            log.warn("动态脱敏：规则源路径未配置（sql-gateway.masking.rules-path），脱敏不激活");
            return;
        }
        try {
            MaskingPolicy policy = load(rulesPath);
            if (policy.rules() != null) {
                rules.addAll(policy.rules());
                rules.sort(Comparator.comparingInt(
                        r -> r.priority() == null ? Integer.MAX_VALUE : r.priority()));
            }
            log.info("动态脱敏：规则已加载 path={} rules={}", rulesPath, rules.size());
        } catch (IOException e) {
            log.error("动态脱敏：规则源加载失败 path={}，脱敏不激活 err={}",
                    rulesPath, e.getMessage());
        }
    }

    private MaskingPolicy load(String path) throws IOException {
        ObjectMapper mapper = new ObjectMapper(new YAMLFactory());
        Path file = Path.of(path);
        if (Files.exists(file)) {
            return mapper.readValue(file.toFile(), MaskingPolicy.class);
        }
        try (InputStream in = getClass().getClassLoader().getResourceAsStream(path)) {
            if (in == null) {
                throw new IOException("masking rules not found: " + path);
            }
            return mapper.readValue(in, MaskingPolicy.class);
        }
    }

    /** 测试/直连构造。 */
    public DynamicMaskingService(boolean maskingEnabled, List<MaskingRule> rules) {
        this.maskingEnabled = maskingEnabled;
        this.rules.clear();
        if (rules != null) {
            this.rules.addAll(rules);
            this.rules.sort(Comparator.comparingInt(
                    r -> r.priority() == null ? Integer.MAX_VALUE : r.priority()));
        }
    }

    public DynamicMaskingService() {
    }

    /** 守卫是否激活。 */
    public boolean isActive() {
        return maskingEnabled && !rules.isEmpty();
    }

    /**
     * 对成功响应做结果集掩码（角色从 Spring Security 上下文解析）。
     *
     * @param response 查询响应（原地修改 rows）
     * @return 脱敏后的响应（同一对象）
     */
    public SqlExecuteResponse mask(SqlExecuteResponse response) {
        return mask(response, resolveRole(), null);
    }

    /**
     * 对成功响应按角色做结果集掩码。
     *
     * @param response 查询响应（原地修改 rows）
     * @param role     当前角色
     * @return 脱敏后的响应（同一对象）
     */
    public SqlExecuteResponse mask(SqlExecuteResponse response, String role) {
        return mask(response, role, null);
    }

    /**
     * 对成功响应按角色做结果集掩码（显式别名映射）。
     *
     * @param response  查询响应（原地修改 rows）
     * @param role      当前角色
     * @param aliasMap  SELECT 别名 → 源列名映射（小写键，可空）
     * @return 脱敏后的响应（同一对象）
     */
    public SqlExecuteResponse mask(SqlExecuteResponse response, String role,
                                     Map<String, String> aliasMap) {
        if (!isActive() || response == null || !"SUCCESS".equals(response.getStatus())
                || response.getRows() == null || response.getRows().isEmpty()
                || response.getColumns() == null || response.getColumns().isEmpty()) {
            return response;
        }
        List<String> columns = response.getColumns();
        // 列下标 → 生效规则（按优先级升序，先生效的优先）
        Map<Integer, MaskingRule> columnRule = new HashMap<>();
        for (MaskingRule rule : rules) {
            if (rule.scope() == null || !rule.scope().contains("query")) {
                continue;
            }
            if (!conditionHolds(rule.condition(), role)) {
                continue;
            }
            if (rule.applicableFields() == null) {
                continue;
            }
            for (String field : rule.applicableFields()) {
                String colPart = field.substring(field.lastIndexOf('.') + 1)
                        .toLowerCase(Locale.ROOT);
                for (int i = 0; i < columns.size(); i++) {
                    // 别名解析：结果列若是别名，先解析到源列再匹配
                    String col = resolveColumn(columns.get(i), aliasMap)
                            .toLowerCase(Locale.ROOT);
                    if (col.equals(colPart) || col.endsWith("." + colPart)) {
                        // 同列多规则：优先级高（数值小）者已先占位
                        columnRule.putIfAbsent(i, rule);
                    }
                }
            }
        }
        if (columnRule.isEmpty()) {
            return response;
        }
        for (List<Object> row : response.getRows()) {
            for (Map.Entry<Integer, MaskingRule> entry : columnRule.entrySet()) {
                int idx = entry.getKey();
                if (idx >= row.size()) {
                    continue;
                }
                Object value = row.get(idx);
                if (value == null) {
                    continue;
                }
                row.set(idx, apply(entry.getValue(), value.toString()));
            }
        }
        log.info("动态脱敏：已掩码 role={} columns={}", role, columnRule.size());
        return response;
    }

    /** 应用单条规则算法。 */
    private String apply(MaskingRule rule, String value) {
        if (value == null || value.isEmpty()) {
            return value;
        }
        String algo = rule.algorithm() == null ? "" : rule.algorithm().toLowerCase(Locale.ROOT);
        return switch (algo) {
            case "mask" -> maskRegex(value, rule.pattern(), rule.replacement());
            case "keep_first_char" -> keepFirstChar(value, charOr(rule.maskChar()));
            case "keep_prefix_2" -> keepPrefixN(value, 2,
                    rule.separator() == null ? "/" : rule.separator(),
                    charOr(rule.maskChar()));
            case "round_to_n", "round_to4" -> roundToUnit(value,
                    rule.unit() == null ? 1000 : rule.unit());
            case "hash" -> hash(value,
                    rule.hashAlgorithm() == null ? "SHA-256" : rule.hashAlgorithm());
            case "tokenize" -> tokenize(value);
            default -> {
                log.warn("动态脱敏：未支持算法，按原值返回 algorithm={}", rule.algorithm());
                yield value;
            }
        };
    }

    private static String maskRegex(String value, String pattern, String replacement) {
        if (pattern == null || pattern.isBlank()) {
            return repeat(MASK_CHAR, value.length());
        }
        try {
            return Pattern.compile(pattern).matcher(value)
                    .replaceAll(replacement == null ? "" : replacement);
        } catch (Exception e) {
            log.warn("动态脱敏：正则替换失败，按全掩码处理 pattern={} err={}", pattern, e.getMessage());
            return repeat(MASK_CHAR, value.length());
        }
    }

    private static String keepFirstChar(String value, char maskChar) {
        if (value.length() <= 1) {
            return value;
        }
        return value.charAt(0) + repeat(String.valueOf(maskChar), value.length() - 1);
    }

    private static String keepPrefixN(String value, int n, String separator, char maskChar) {
        String[] parts = value.split(java.util.regex.Pattern.quote(separator), -1);
        if (parts.length <= n) {
            return value;
        }
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < n; i++) {
            if (i > 0) {
                sb.append(separator);
            }
            sb.append(parts[i]);
        }
        for (int i = n; i < parts.length; i++) {
            sb.append(separator).append(repeat(String.valueOf(maskChar), parts[i].length()));
        }
        return sb.toString();
    }

    private static String roundToUnit(String value, int unit) {
        try {
            long num = Long.parseLong(value.trim());
            long rounded = Math.round((double) num / unit) * unit;
            return String.valueOf(rounded);
        } catch (NumberFormatException e) {
            log.warn("动态脱敏：精度降级失败（非数值），按原值返回 value={}", value);
            return value;
        }
    }

    private static String hash(String value, String algorithm) {
        try {
            MessageDigest md = MessageDigest.getInstance(algorithm);
            byte[] digest = md.digest(value.getBytes(StandardCharsets.UTF_8));
            StringBuilder hex = new StringBuilder();
            for (byte b : digest) {
                hex.append(String.format("%02x", b));
            }
            return hex.toString();
        } catch (NoSuchAlgorithmException e) {
            log.warn("动态脱敏：哈希算法不可用，按全掩码处理 algorithm={}", algorithm);
            return repeat(MASK_CHAR, value.length());
        }
    }

    /** 假名化：用稳定哈希替换原值，保持引用关系。 */
    private static String tokenize(String value) {
        return "tok_" + hash(value, "SHA-256").substring(0, 16);
    }

    private static char charOr(String c) {
        return (c == null || c.isEmpty()) ? '*' : c.charAt(0);
    }

    private static String repeat(String s, int n) {
        return s.repeat(Math.max(0, n));
    }

    /**
     * 对 {@code role == 'x'} / {@code role != 'x'} 与 AND/OR/括号组合求值。
     * 优先级：括号 &gt; AND &gt; OR。任一原子无法解析 ⇒ 整体按不满足处理。
     */
    boolean conditionHolds(String condition, String role) {
        if (condition == null || condition.isBlank()) {
            return true;
        }
        try {
            CondParser p = new CondParser(condition);
            boolean result = p.parseOr(role);
            p.skipWs();
            if (p.pos < p.text.length()) {
                log.warn("动态脱敏：条件存在无法解析的尾部，按不满足处理 condition={}", condition);
                return false;
            }
            return result;
        } catch (RuntimeException e) {
            log.warn("动态脱敏：条件解析失败，按不满足处理 condition={} err={}",
                    condition, e.getMessage());
            return false;
        }
    }

    /** 条件表达式递归下降求值器（括号 &gt; AND &gt; OR）。 */
    private static final class CondParser {
        private final String text;
        private int pos;

        CondParser(String text) {
            this.text = text;
        }

        boolean parseOr(String role) {
            boolean value = parseAnd(role);
            while (true) {
                skipWs();
                if (matchKeyword("OR")) {
                    skipWs();
                    boolean rhs = parseAnd(role);
                    value = value || rhs;
                } else {
                    return value;
                }
            }
        }

        boolean parseAnd(String role) {
            boolean value = parseAtom(role);
            while (true) {
                skipWs();
                if (matchKeyword("AND")) {
                    skipWs();
                    boolean rhs = parseAtom(role);
                    value = value && rhs;
                } else {
                    return value;
                }
            }
        }

        boolean parseAtom(String role) {
            skipWs();
            if (pos < text.length() && text.charAt(pos) == '(') {
                pos++;
                boolean value = parseOr(role);
                skipWs();
                if (pos >= text.length() || text.charAt(pos) != ')') {
                    throw new IllegalArgumentException("missing ')'");
                }
                pos++;
                return value;
            }
            return parseRoleComp(role);
        }

        boolean parseRoleComp(String role) {
            skipWs();
            if (!text.startsWith("role", pos)) {
                throw new IllegalArgumentException("expected 'role' at " + pos);
            }
            pos += "role".length();
            skipWs();
            boolean equals;
            if (pos + 1 < text.length() && text.charAt(pos) == '='
                    && text.charAt(pos + 1) == '=') {
                equals = true;
                pos += 2;
            } else if (pos + 1 < text.length() && text.charAt(pos) == '!'
                    && text.charAt(pos + 1) == '=') {
                equals = false;
                pos += 2;
            } else {
                throw new IllegalArgumentException("expected '==' or '!=' at " + pos);
            }
            skipWs();
            if (pos >= text.length() || text.charAt(pos) != '\'') {
                throw new IllegalArgumentException("expected quoted value at " + pos);
            }
            pos++;
            int end = text.indexOf('\'', pos);
            if (end < 0) {
                throw new IllegalArgumentException("unterminated quoted value");
            }
            String value = text.substring(pos, end);
            pos = end + 1;
            if (equals) {
                return role != null && role.equalsIgnoreCase(value);
            }
            return role == null || !role.equalsIgnoreCase(value);
        }

        void skipWs() {
            while (pos < text.length() && Character.isWhitespace(text.charAt(pos))) {
                pos++;
            }
        }

        boolean matchKeyword(String keyword) {
            int save = pos;
            skipWs();
            if (text.regionMatches(false, pos, keyword, 0, keyword.length())) {
                int after = pos + keyword.length();
                if (after >= text.length()
                        || Character.isWhitespace(text.charAt(after))
                        || text.charAt(after) == ')') {
                    pos = after;
                    return true;
                }
            }
            pos = save;
            return false;
        }
    }

    /** 别名解析：结果列若是 SELECT 别名，解析到源列名；否则原样返回。 */
    private static String resolveColumn(String column,
                                            Map<String, String> aliasMap) {
        if (aliasMap == null || aliasMap.isEmpty() || column == null) {
            return column;
        }
        String source = aliasMap.get(column.toLowerCase(Locale.ROOT));
        return source == null ? column : source;
    }

    /** 从 Spring Security 上下文解析角色（去 {@code ROLE_} 前缀）。 */
    private String resolveRole() {
        org.springframework.security.core.Authentication auth =
                org.springframework.security.core.context.SecurityContextHolder.getContext()
                        .getAuthentication();
        if (auth == null) {
            return null;
        }
        for (org.springframework.security.core.GrantedAuthority authority : auth.getAuthorities()) {
            String name = authority.getAuthority();
            if (name != null && name.startsWith("ROLE_")) {
                return name.substring("ROLE_".length());
            }
        }
        return null;
    }

    /** 仅用于直连测试的列→规则映射视图。 */
    Map<Integer, MaskingRule> debugColumnRule(SqlExecuteResponse response, String role) {
        Map<Integer, MaskingRule> m = new LinkedHashMap<>();
        if (!isActive() || response == null || response.getColumns() == null) {
            return m;
        }
        List<String> columns = response.getColumns();
        for (MaskingRule rule : rules) {
            if (rule.scope() == null || !rule.scope().contains("query")) {
                continue;
            }
            if (!conditionHolds(rule.condition(), role)) {
                continue;
            }
            if (rule.applicableFields() == null) {
                continue;
            }
            for (String field : rule.applicableFields()) {
                String colPart = field.substring(field.lastIndexOf('.') + 1).toLowerCase(Locale.ROOT);
                for (int i = 0; i < columns.size(); i++) {
                    String col = columns.get(i).toLowerCase(Locale.ROOT);
                    if (col.equals(colPart) || col.endsWith("." + colPart)) {
                        m.putIfAbsent(i, rule);
                    }
                }
            }
        }
        return m;
    }
}
