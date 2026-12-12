package com.levango7.dataenginebdp.sqlgateway.semantic;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.dataformat.yaml.YAMLFactory;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import jakarta.annotation.PostConstruct;
import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * 逻辑表注册表：从 YAML 逻辑表源加载并按逻辑名（小写）索引。
 *
 * <p>opt-in：仅当 {@code sql-gateway.semantic.enabled=true}
 * 且逻辑表源已配置时激活；未激活时门面原样透传。</p>
 */
@Component
public class LogicalTableRegistry {

    private static final Logger log = LoggerFactory.getLogger(LogicalTableRegistry.class);

    /** YAML 逻辑表条目。 */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record LogicalTableDef(
            @JsonProperty("logical_name") String logicalName,
            @JsonProperty("physical_table") String physicalTable,
            String engine,
            @JsonProperty("query_mode") String queryMode,
            @JsonProperty("latency_requirement_ms") Integer latencyRequirementMs,
            String description,
            @JsonProperty("columns") Map<String, String> columns) {
    }

    /** 逻辑表源根对象。 */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record LogicalTablePolicy(
            @JsonProperty("logical_tables") List<LogicalTableDef> logicalTables) {
    }

    @Value("${sql-gateway.semantic.enabled:false}")
    private boolean semanticEnabled;

    @Value("${sql-gateway.semantic.tables-path:}")
    private String tablesPath;

    private final Map<String, LogicalTable> tables = new LinkedHashMap<>();

    @PostConstruct
    void loadTables() {
        if (tablesPath == null || tablesPath.isBlank()) {
            log.warn("逻辑表语义层：逻辑表源路径未配置（sql-gateway.semantic.tables-path），门面不激活");
            return;
        }
        try {
            LogicalTablePolicy policy = load(tablesPath);
            if (policy.logicalTables() != null) {
                for (LogicalTableDef def : policy.logicalTables()) {
                    tables.put(def.logicalName().toLowerCase(Locale.ROOT),
                            new LogicalTable(def.logicalName(), def.physicalTable(),
                                    def.engine(), def.queryMode(),
                                    def.latencyRequirementMs(), def.description(),
                                    lowerCaseColumns(def.columns())));
                }
            }
            log.info("逻辑表语义层：逻辑表已加载 path={} tables={}", tablesPath, tables.size());
        } catch (IOException e) {
            log.error("逻辑表语义层：逻辑表源加载失败 path={}，门面不激活 err={}",
                    tablesPath, e.getMessage());
        }
    }

    private LogicalTablePolicy load(String path) throws IOException {
        ObjectMapper mapper = new ObjectMapper(new YAMLFactory());
        Path file = Path.of(path);
        if (Files.exists(file)) {
            return mapper.readValue(file.toFile(), LogicalTablePolicy.class);
        }
        try (InputStream in = getClass().getClassLoader().getResourceAsStream(path)) {
            if (in == null) {
                throw new IOException("logical tables not found: " + path);
            }
            return mapper.readValue(in, LogicalTablePolicy.class);
        }
    }

    /** 列映射键统一小写，保证大小写不敏感匹配；空映射归一为 null。 */
    private static Map<String, String> lowerCaseColumns(Map<String, String> columns) {
        if (columns == null || columns.isEmpty()) {
            return null;
        }
        Map<String, String> lowered = new LinkedHashMap<>();
        for (Map.Entry<String, String> e : columns.entrySet()) {
            if (e.getKey() == null || e.getValue() == null) {
                continue;
            }
            lowered.put(e.getKey().toLowerCase(Locale.ROOT), e.getValue());
        }
        return lowered.isEmpty() ? null : lowered;
    }

    /** 测试/直连构造。 */
    public LogicalTableRegistry(boolean semanticEnabled, List<LogicalTable> defs) {
        this.semanticEnabled = semanticEnabled;
        this.tables.clear();
        if (defs != null) {
            for (LogicalTable t : defs) {
                this.tables.put(t.logicalName().toLowerCase(Locale.ROOT), t);
            }
        }
    }

    public LogicalTableRegistry() {
    }

    /** 门面是否激活。 */
    public boolean isActive() {
        return semanticEnabled && !tables.isEmpty();
    }

    /** 按逻辑名（大小写不敏感）查找。 */
    public LogicalTable find(String logicalName) {
        return logicalName == null ? null : tables.get(logicalName.toLowerCase(Locale.ROOT));
    }
}
