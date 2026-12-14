package com.levango7.dataenginebdp.sqlgateway.semantic;

import com.levango7.dataenginebdp.sqlgateway.parser.SqlParserService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 逻辑表语义层门面：把查询 SQL 中的逻辑表名解析为物理表名，
 * 并展开指标名、重写列级语义名。
 *
 * <p>业务方用逻辑表名与指标名查询，门面在 SQL 下发后端前完成
 * 逻辑名→物理名替换与指标展开，使下游 ABAC 守卫、行列级访问、
 * 动态脱敏与查询缓存均在物理表上生效。</p>
 *
 * <p>解析口径：</p>
 * <ul>
 *   <li>用 ANTLR4 解析提取 FROM/JOIN 表引用；</li>
 *   <li>整 token、大小写不敏感匹配逻辑名（{@code \b} 边界，
 *       防止 {@code sales.daily} 误命中 {@code sales.daily_backup}）；</li>
 *   <li>指标名展开为登记的聚合表达式（表达式引用逻辑列名，由列级重写统一解析）；</li>
 *   <li>未命中逻辑表/指标 ⇒ 原样透传；</li>
 *   <li>逻辑表物理映射为空 ⇒ fail-closed（抛异常，不放行）；</li>
 *   <li>指标表达式为空 ⇒ fail-closed（抛异常，不放行）。</li>
 * </ul>
 *
 * <p>列级语义：逻辑表可登记列级映射（逻辑列名→物理列名），
 * 门面在表名重写后对命中的逻辑表做列名 token 重写。
 * 列重写与指标展开均字符串字面量感知（单引号字符串与双引号/反引号
 * 标识符原样保留），逻辑列映射目标为空 ⇒ fail-closed（抛异常，不放行）。</p>
 *
 * <p>边界（如实登记）：列级重写与指标展开按全局 token 边界替换，
 * 不区分列所属表别名（同一逻辑列名跨表共享时按登记映射统一替换）；
 * 指标表达式不支持嵌套引用其他指标名；跨表 join 语义模型属后续刀。</p>
 */
@Component
public class LogicalTableFacade {

    private static final Logger log = LoggerFactory.getLogger(LogicalTableFacade.class);

    private final LogicalTableRegistry registry;
    private final MetricRegistry metricRegistry;
    private SqlParserService sqlParser = new SqlParserService();

    @org.springframework.beans.factory.annotation.Autowired
    public LogicalTableFacade(LogicalTableRegistry registry,
                              MetricRegistry metricRegistry) {
        this(registry, metricRegistry, new SqlParserService());
    }

    /** 测试/直连构造（无指标注册表）。 */
    public LogicalTableFacade(LogicalTableRegistry registry, SqlParserService sqlParser) {
        this(registry, null, sqlParser);
    }

    /** 测试/直连构造（仅逻辑表注册表）。 */
    public LogicalTableFacade(LogicalTableRegistry registry) {
        this(registry, null, new SqlParserService());
    }

    /** 测试/直连构造（含指标注册表）。 */
    public LogicalTableFacade(LogicalTableRegistry registry,
                              MetricRegistry metricRegistry,
                              SqlParserService sqlParser) {
        this.registry = registry;
        this.metricRegistry = metricRegistry;
        this.sqlParser = sqlParser;
    }

    /**
     * 解析 SQL 中的逻辑表名为物理表名，展开指标名，并做列级语义名重写。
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
        String regex = "(?i)\\b" + Pattern.quote(logical) + "\\b";
        return sql.replaceAll(regex, Matcher.quoteReplacement(physical));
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
        Pattern p = Pattern.compile("(?i)\\b" + Pattern.quote(logical) + "\\b");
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
