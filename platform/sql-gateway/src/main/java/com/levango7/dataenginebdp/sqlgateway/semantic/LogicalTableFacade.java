package com.levango7.dataenginebdp.sqlgateway.semantic;

import com.levango7.dataenginebdp.sqlgateway.parser.ASTNode;
import com.levango7.dataenginebdp.sqlgateway.parser.SqlParserService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 逻辑表语义层门面：把查询 SQL 中的逻辑表名解析为物理表名，
 * 展开指标名，重写列级语义名，并对多表查询按表别名感知地
 * 重写限定列引用。
 *
 * <p>业务方用逻辑表名与指标名查询，门面在 SQL 下发后端前完成
 * 逻辑名→物理名替换与指标展开，使下游 ABAC 守卫、行列级访问、
 * 动态脱敏与查询缓存均在物理表上生效。</p>
 *
 * <p>解析口径：</p>
 * <ul>
 *   <li>用 ANTLR4 解析提取 FROM/JOIN 表引用（含表别名）；</li>
 *   <li>整 token、大小写不敏感匹配逻辑名（{@code \b} 边界，
 *       防止 {@code sales.daily} 误命中 {@code sales.daily_backup}）；</li>
 *   <li>指标名展开为登记的聚合表达式（表达式引用逻辑列名，由列级重写统一解析）；</li>
 *   <li>未命中逻辑表/指标 ⇒ 原样透传；</li>
 *   <li>逻辑表物理映射为空 ⇒ fail-closed（抛异常，不放行）；</li>
 *   <li>指标表达式为空 ⇒ fail-closed（抛异常，不放行）。</li>
 * </ul>
 *
 * <p>列级语义：逻辑表可登记列级映射（逻辑列名→物理列名），
 * 门面在表名重写后对命中的逻辑表做列名 token 重写。</p>
 *
 * <p>跨表 join 语义：join 关系在语义模型中声明（{@link JoinRegistry}）；
 * 门面解析 FROM/JOIN 建立「表别名→逻辑表」映射，对 SQL 中
 * <b>限定列引用</b>（{@code 别名.逻辑列}）按所属逻辑表的列映射做
 * 别名感知重写（解决同一逻辑列名跨表映射不同时的全局替换错误）；
 * 未限定列名仍按全局 token 边界替换（边界如实保留）。声明关系被
 * 实际 exercised 时登记日志。</p>
 *
 * <p>列级重写与指标展开均字符串字面量感知（单引号字符串与双引号/反引号
 * 标识符原样保留），逻辑列映射目标为空 ⇒ fail-closed（抛异常，不放行）。</p>
 *
 * <p>边界（如实登记）：未限定列名在多表共享逻辑列名时仍按全局映射替换
 * （不区分表别名）；指标表达式不支持嵌套引用其他指标名；自动补 JOIN
 * 与未限定 ON 键分侧重写属后续刀。</p>
 */
@Component
public class LogicalTableFacade {

    private static final Logger log = LoggerFactory.getLogger(LogicalTableFacade.class);

    /** 限定列引用：限定符（可含 db 前缀的表名或别名）+ 列名（支持中文标识符）。 */
    private static final Pattern QUALIFIED_COL = Pattern.compile(
            "([\\p{L}_][\\p{L}\\p{N}_]*(?:\\.[\\p{L}_][\\p{L}\\p{N}_]*)*)\\."
                    + "([\\p{L}_][\\p{L}\\p{N}_]*)");

    private final LogicalTableRegistry registry;
    private final MetricRegistry metricRegistry;
    private final JoinRegistry joinRegistry;
    private SqlParserService sqlParser = new SqlParserService();

    @org.springframework.beans.factory.annotation.Autowired
    public LogicalTableFacade(LogicalTableRegistry registry,
                              MetricRegistry metricRegistry,
                              JoinRegistry joinRegistry) {
        this(registry, metricRegistry, joinRegistry, new SqlParserService());
    }

    /** 测试/直连构造（无指标/join 注册表）。 */
    public LogicalTableFacade(LogicalTableRegistry registry, SqlParserService sqlParser) {
        this(registry, null, null, sqlParser);
    }

    /** 测试/直连构造（仅逻辑表注册表）。 */
    public LogicalTableFacade(LogicalTableRegistry registry) {
        this(registry, null, null, new SqlParserService());
    }

    /** 测试/直连构造（含指标注册表）。 */
    public LogicalTableFacade(LogicalTableRegistry registry,
                              MetricRegistry metricRegistry,
                              SqlParserService sqlParser) {
        this(registry, metricRegistry, null, sqlParser);
    }

    /** 测试/直连构造（含指标注册表，无 join 注册表）。 */
    public LogicalTableFacade(LogicalTableRegistry registry,
                              MetricRegistry metricRegistry) {
        this(registry, metricRegistry, null, new SqlParserService());
    }

    /** 测试/直连构造（含 join 注册表）。 */
    public LogicalTableFacade(LogicalTableRegistry registry,
                              JoinRegistry joinRegistry,
                              SqlParserService sqlParser) {
        this(registry, null, joinRegistry, sqlParser);
    }

    /** 测试/直连构造（含指标与 join 注册表）。 */
    public LogicalTableFacade(LogicalTableRegistry registry,
                              MetricRegistry metricRegistry,
                              JoinRegistry joinRegistry,
                              SqlParserService sqlParser) {
        this.registry = registry;
        this.metricRegistry = metricRegistry;
        this.joinRegistry = joinRegistry;
        this.sqlParser = sqlParser;
    }

    /**
     * 解析 SQL 中的逻辑表名为物理表名，展开指标名，做列级语义名重写，
     * 并对多表查询做别名感知的限定列引用重写。
     *
     * @param sql 原始查询 SQL
     * @return 重写后的 SQL；未激活或无逻辑表/指标命中时原样返回
     */
    public String resolve(String sql) {
        if (sql == null || sql.isBlank()) {
            return sql;
        }
        boolean tablesActive = registry.isActive();
        boolean metricsActive = metricRegistry != null && metricRegistry.isActive();
        if (!tablesActive && !metricsActive) {
            return sql;
        }
        String rewritten = sql;
        if (metricsActive) {
            rewritten = expandMetrics(rewritten);
        }
        if (!tablesActive) {
            return rewritten;
        }
        List<String> tables = sqlParser.extractTables(rewritten);
        if (tables == null || tables.isEmpty()) {
            return rewritten;
        }
        Map<String, LogicalTable> qualifierMap = buildQualifierMap(rewritten);
        if (!qualifierMap.isEmpty()) {
            rewritten = rewriteQualifiedColumns(rewritten, qualifierMap);
        }
        if (joinRegistry != null && joinRegistry.isActive()) {
            auditExercisedJoins(tables);
        }
        boolean any = false;
        for (String table : tables) {
            LogicalTable logical = registry.find(table);
            if (logical == null) {
                continue;
            }
            if (logical.physicalTable() == null || logical.physicalTable().isBlank()) {
                throw new IllegalStateException(
                        "logical table has no physical mapping: " + table);
            }
            rewritten = rewriteToken(rewritten, table, logical.physicalTable());
            any = true;
            rewritten = rewriteColumns(rewritten, logical);
        }
        if (any) {
            log.info("逻辑表语义层：已重写逻辑表引用（含指标展开与列级语义）");
        }
        return rewritten;
    }

    /** 建立「表别名/逻辑表名 → 逻辑表」映射（小写键）。 */
    private Map<String, LogicalTable> buildQualifierMap(String sql) {
        Map<String, LogicalTable> map = new java.util.LinkedHashMap<>();
        for (ASTNode.TableRef ref : sqlParser.extractTableRefs(sql)) {
            LogicalTable logical = registry.find(ref.name());
            if (logical == null) {
                continue;
            }
            if (ref.alias() != null && !ref.alias().isBlank()) {
                map.put(ref.alias().toLowerCase(Locale.ROOT), logical);
            }
            map.putIfAbsent(ref.name().toLowerCase(Locale.ROOT), logical);
        }
        return map;
    }

    /**
     * 对 SQL 中所有限定列引用 {@code 限定符.逻辑列} 按所属逻辑表的列映射
     * 做别名感知重写（字符串字面量感知）。限定符未命中逻辑表时原样保留。
     */
    private static String rewriteQualifiedColumns(String sql,
                                                   Map<String, LogicalTable> qualifierMap) {
        StringBuilder sb = new StringBuilder();
        int i = 0;
        int n = sql.length();
        while (i < n) {
            int next = nextLiteralStart(sql, i);
            String seg = sql.substring(i, next);
            Matcher m = QUALIFIED_COL.matcher(seg);
            StringBuffer out = new StringBuffer();
            while (m.find()) {
                String qualifier = m.group(1);
                String col = m.group(2);
                LogicalTable table = qualifierMap.get(qualifier.toLowerCase(Locale.ROOT));
                String replacement = null;
                if (table != null) {
                    String physical = table.columns().get(col.toLowerCase(Locale.ROOT));
                    if (physical != null && !physical.isBlank()) {
                        replacement = m.group(1) + "." + physical;
                    }
                }
                if (replacement != null) {
                    m.appendReplacement(out, Matcher.quoteReplacement(replacement));
                }
            }
            m.appendTail(out);
            sb.append(out);
            if (next >= n) {
                break;
            }
            char quote = sql.charAt(next);
            int j = next + 1;
            while (j < n) {
                if (sql.charAt(j) == quote) {
                    if (quote == '\'' && j + 1 < n && sql.charAt(j + 1) == '\'') {
                        j += 2;
                        continue;
                    }
                    j++;
                    break;
                }
                j++;
            }
            sb.append(sql, next, j);
            i = j;
        }
        return sb.toString();
    }

    /** 登记实际 exercised 的声明 join 关系（两逻辑表均在查询中出现）。 */
    private void auditExercisedJoins(List<String> tables) {
        for (JoinRelation rel : joinRegistry.all()) {
            if (containsLogical(tables, rel.leftLogical())
                    && containsLogical(tables, rel.rightLogical())) {
                log.info("逻辑表语义层：join 关系 exercised {} ⟕ {} (type={}, {}={})",
                        rel.leftLogical(), rel.rightLogical(),
                        rel.joinType(), rel.leftKey(), rel.rightKey());
            }
        }
    }

    private static boolean containsLogical(List<String> tables, String logical) {
        if (logical == null) {
            return false;
        }
        for (String t : tables) {
            if (logical.equalsIgnoreCase(t)) {
                return true;
            }
        }
        return false;
    }

    /** 展开 SQL 中的指标名为其聚合表达式（字符串字面量感知）。 */
    private String expandMetrics(String sql) {
        String result = sql;
        for (Metric metric : metricRegistry.all()) {
            String expression = metric.expression();
            if (expression == null || expression.isBlank()) {
                throw new IllegalStateException(
                        "metric has no expression: " + metric.name());
            }
            result = rewriteTokenLiteralAware(result, metric.name(), expression);
        }
        return result;
    }

    /** 整 token、大小写不敏感替换逻辑名为物理名。 */
    private static String rewriteToken(String sql, String logical, String physical) {
        // UNICODE_CHARACTER_CLASS：JDK 21+ 默认 \b/\w 不再把 CJK 视为 word char，
        // 不加此标志会导致中文逻辑列名整 token 边界失效（回归守卫见 LogicalTableFacadeTest）。
        String regex = "(?i)\\b" + Pattern.quote(logical) + "\\b";
        return Pattern.compile(regex, Pattern.UNICODE_CHARACTER_CLASS)
                .matcher(sql)
                .replaceAll(Matcher.quoteReplacement(physical));
    }

    /** 对命中的逻辑表做列级语义名重写（字符串字面量感知）。 */
    private static String rewriteColumns(String sql, LogicalTable logical) {
        Map<String, String> columns = logical.columns();
        if (columns.isEmpty()) {
            return sql;
        }
        String result = sql;
        for (Map.Entry<String, String> e : columns.entrySet()) {
            String logicalCol = e.getKey();
            String physicalCol = e.getValue();
            if (physicalCol == null || physicalCol.isBlank()) {
                throw new IllegalStateException(
                        "logical column has no physical mapping: " + logicalCol);
            }
            result = rewriteTokenLiteralAware(result, logicalCol, physicalCol);
        }
        return result;
    }

    /**
     * 字面量感知的整 token 替换：跳过单引号字符串与双引号/反引号标识符，
     * 仅对非字面量段做整 token、大小写不敏感替换。
     */
    private static String rewriteTokenLiteralAware(String sql, String logical, String physical) {
        // UNICODE_CHARACTER_CLASS：JDK 21+ 默认 \b/\w 不再把 CJK 视为 word char，
        // 不加此标志会导致中文逻辑列名整 token 边界失效（回归守卫见 LogicalTableFacadeTest）。
        Pattern p = Pattern.compile("(?i)\\b" + Pattern.quote(logical) + "\\b",
                Pattern.UNICODE_CHARACTER_CLASS);
        StringBuilder sb = new StringBuilder();
        int i = 0;
        int n = sql.length();
        while (i < n) {
            int next = nextLiteralStart(sql, i);
            String seg = sql.substring(i, next);
            sb.append(p.matcher(seg).replaceAll(Matcher.quoteReplacement(physical)));
            if (next >= n) {
                break;
            }
            char quote = sql.charAt(next);
            int j = next + 1;
            while (j < n) {
                if (sql.charAt(j) == quote) {
                    if (quote == '\'' && j + 1 < n && sql.charAt(j + 1) == '\'') {
                        j += 2;
                        continue;
                    }
                    j++;
                    break;
                }
                j++;
            }
            sb.append(sql, next, j);
            i = j;
        }
        return sb.toString();
    }

    /** 下一个字符串字面量/带引号标识符的起点（单引号/双引号/反引号），无则返回 n。 */
    private static int nextLiteralStart(String sql, int from) {
        int n = sql.length();
        for (int i = from; i < n; i++) {
            char c = sql.charAt(i);
            if (c == '\'' || c == '"' || c == '`') {
                return i;
            }
        }
        return n;
    }
}
