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
 * 指标注册表：从 YAML 指标源加载并按指标名（小写）索引。
 *
 * <p>opt-in：仅当 {@code sql-gateway.semantic.enabled=true}
 * 且指标源已配置时激活；未激活时门面不展开指标名。</p>
 */
@Component
public class MetricRegistry {

    private static final Logger log = LoggerFactory.getLogger(MetricRegistry.class);

    /** YAML 指标条目。 */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record MetricDef(
            @JsonProperty("name") String name,
            @JsonProperty("expression") String expression,
            String description) {
    }

    /** 指标源根对象。 */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record MetricPolicy(
            @JsonProperty("metrics") List<MetricDef> metrics) {
    }

    @Value("${sql-gateway.semantic.enabled:false}")
    private boolean semanticEnabled;

    @Value("${sql-gateway.semantic.metrics-path:}")
    private String metricsPath;

    private final Map<String, Metric> metrics = new LinkedHashMap<>();

    @PostConstruct
    void loadMetrics() {
        if (metricsPath == null || metricsPath.isBlank()) {
            log.warn("逻辑表语义层：指标源路径未配置（sql-gateway.semantic.metrics-path），指标展开不激活");
            return;
        }
        try {
            MetricPolicy policy = load(metricsPath);
            if (policy.metrics() != null) {
                for (MetricDef def : policy.metrics()) {
                    metrics.put(def.name().toLowerCase(Locale.ROOT),
                            new Metric(def.name(), def.expression(), def.description()));
                }
            }
            log.info("逻辑表语义层：指标已加载 path={} metrics={}", metricsPath, metrics.size());
        } catch (IOException e) {
            log.error("逻辑表语义层：指标源加载失败 path={}，指标展开不激活 err={}",
                    metricsPath, e.getMessage());
        }
    }

    private MetricPolicy load(String path) throws IOException {
        ObjectMapper mapper = new ObjectMapper(new YAMLFactory());
        Path file = Path.of(path);
        if (Files.exists(file)) {
            return mapper.readValue(file.toFile(), MetricPolicy.class);
        }
        try (InputStream in = getClass().getClassLoader().getResourceAsStream(path)) {
            if (in == null) {
                throw new IOException("metrics not found: " + path);
            }
            return mapper.readValue(in, MetricPolicy.class);
        }
    }

    /** 测试/直连构造。 */
    public MetricRegistry(boolean semanticEnabled, List<Metric> defs) {
        this.semanticEnabled = semanticEnabled;
        this.metrics.clear();
        if (defs != null) {
            for (Metric m : defs) {
                this.metrics.put(m.name().toLowerCase(Locale.ROOT), m);
            }
        }
    }

    public MetricRegistry() {
    }

    /** 指标展开是否激活。 */
    public boolean isActive() {
        return semanticEnabled && !metrics.isEmpty();
    }

    /** 按指标名（大小写不敏感）查找。 */
    public Metric find(String name) {
        return name == null ? null : metrics.get(name.toLowerCase(Locale.ROOT));
    }

    /** 全部指标定义。 */
    public List<Metric> all() {
        return List.copyOf(metrics.values());
    }
}
