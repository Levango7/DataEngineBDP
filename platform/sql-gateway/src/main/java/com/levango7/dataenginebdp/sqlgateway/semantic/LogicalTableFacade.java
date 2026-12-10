package com.levango7.dataenginebdp.sqlgateway.semantic;

import com.levango7.dataenginebdp.sqlgateway.parser.SqlParserService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 逻辑表语义层门面：把查询 SQL 中的逻辑表名解析为物理表名。
 *
 * <p>业务方用逻辑表名查询，门面在 SQL 下发后端前完成逻辑名→物理名替换，
 * 使下游 ABAC 守卫、行列级访问、动态脱敏与查询缓存均在物理表上生效。</p>
 *
 * <p>解析口径：</p>
 * <ul>
 *   <li>用 ANTLR4 解析提取 FROM/JOIN 表引用；</li>
 *   <li>整 token、大小写不敏感匹配逻辑名（{@code \b} 边界，
 *       防止 {@code sales.daily} 误命中 {@code sales.daily_backup}）；</li>
 *   <li>未命中逻辑表 ⇒ 原样透传；</li>
 *   <li>逻辑表物理映射为空 ⇒ fail-closed（抛异常，不放行）。</li>
 * </ul>
 *
 * <p>边界（如实登记）：第一刀仅支持<b>表名级</b>逻辑映射，
 * 不含列级语义名、指标定义或跨表 join 的语义模型。</p>
 */
@Component
public class LogicalTableFacade {

    private static final Logger log = LoggerFactory.getLogger(LogicalTableFacade.class);

    private final LogicalTableRegistry registry;
    private SqlParserService sqlParser = new SqlParserService();

    @org.springframework.beans.factory.annotation.Autowired
    public LogicalTableFacade(LogicalTableRegistry registry) {
        this.registry = registry;
    }

    /** 测试/直连构造。 */
    public LogicalTableFacade(LogicalTableRegistry registry, SqlParserService sqlParser) {
        this.registry = registry;
        this.sqlParser = sqlParser;
    }

    /**
     * 解析 SQL 中的逻辑表名为物理表名。
     *
     * @param sql 原始查询 SQL
     * @return 重写后的 SQL；未激活或无逻辑表命中时原样返回
     */
    public String resolve(String sql) {
        if (sql == null || sql.isBlank() || !registry.isActive()) {
            return sql;
        }
        List<String> tables = sqlParser.extractTables(sql);
        if (tables == null || tables.isEmpty()) {
            return sql;
        }
        String rewritten = sql;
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
        }
        if (any) {
            log.info("逻辑表语义层：已重写逻辑表引用");
        }
        return rewritten;
    }

    /** 整 token、大小写不敏感替换逻辑名为物理名。 */
    private static String rewriteToken(String sql, String logical, String physical) {
        String regex = "(?i)\\b" + Pattern.quote(logical) + "\\b";
        return sql.replaceAll(regex, Matcher.quoteReplacement(physical));
    }
}
