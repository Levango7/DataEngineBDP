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
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * join 关系注册表：从 YAML join 源加载逻辑表间关联，按
 * （左逻辑表, 右逻辑表）小写键索引。
 *
 * <p>opt-in：仅当 {@code sql-gateway.semantic.enabled=true}
 * 且 join 源已配置时激活；未激活时门面不做 join 校验。</p>
 */
@Component
public class JoinRegistry {

    private static final Logger log = LoggerFactory.getLogger(JoinRegistry.class);

    /** YAML join 条目。 */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record JoinDef(
            @JsonProperty("left") String left,
            @JsonProperty("right") String right,
            String type,
            @JsonProperty("left_key") String leftKey,
            @JsonProperty("right_key") String rightKey) {
    }

    /** join 源根对象。 */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record JoinPolicy(
            @JsonProperty("joins") List<JoinDef> joins) {
    }

    @Value("${sql-gateway.semantic.enabled:false}")
    private boolean semanticEnabled;

    @Value("${sql-gateway.semantic.joins-path:}")
    private String joinsPath;

    private final Map<String, List<JoinRelation>> joins = new LinkedHashMap<>();

    @PostConstruct
    void loadJoins() {
        if (joinsPath == null || joinsPath.isBlank()) {
            log.warn("逻辑表语义层：join 源路径未配置（sql-gateway.semantic.joins-path），join 校验不激活");
            return;
        }
        try {
            JoinPolicy policy = load(joinsPath);
            if (policy.joins() != null) {
                for (JoinDef def : policy.joins()) {
                    JoinRelation rel = new JoinRelation(def.left(), def.right(),
                            def.type(), def.leftKey(), def.rightKey());
                    joins.computeIfAbsent(pairKey(rel.leftLogical(), rel.rightLogical()),
                            k -> new ArrayList<>()).add(rel);
                }
            }
            log.info("逻辑表语义层：join 关系已加载 path={} relations={}",
                    joinsPath, joins.values().stream().mapToInt(List::size).sum());
        } catch (IOException e) {
            log.error("逻辑表语义层：join 源加载失败 path={}，join 校验不激活 err={}",
                    joinsPath, e.getMessage());
        }
    }

    private JoinPolicy load(String path) throws IOException {
        ObjectMapper mapper = new ObjectMapper(new YAMLFactory());
        Path file = Path.of(path);
        if (Files.exists(file)) {
            return mapper.readValue(file.toFile(), JoinPolicy.class);
        }
        try (InputStream in = getClass().getClassLoader().getResourceAsStream(path)) {
            if (in == null) {
                throw new IOException("joins not found: " + path);
            }
            return mapper.readValue(in, JoinPolicy.class);
        }
    }

    /** 关系键（左,右）小写。 */
    private static String pairKey(String left, String right) {
        return left.toLowerCase(Locale.ROOT) + "→" + right.toLowerCase(Locale.ROOT);
    }

    /** 测试/直连构造。 */
    public JoinRegistry(boolean semanticEnabled, List<JoinRelation> defs) {
        this.semanticEnabled = semanticEnabled;
        this.joins.clear();
        if (defs != null) {
            for (JoinRelation r : defs) {
                joins.computeIfAbsent(pairKey(r.leftLogical(), r.rightLogical()),
                        k -> new ArrayList<>()).add(r);
            }
        }
    }

    public JoinRegistry() {
    }

    /** join 校验是否激活。 */
    public boolean isActive() {
        return semanticEnabled && !joins.isEmpty();
    }

    /** 查两逻辑表间（单向）声明关系；无则空列表。 */
    public List<JoinRelation> find(String leftLogical, String rightLogical) {
        if (leftLogical == null || rightLogical == null) {
            return List.of();
        }
        List<JoinRelation> rels = joins.get(pairKey(leftLogical, rightLogical));
        return rels == null ? List.of() : List.copyOf(rels);
    }

    /** 两逻辑表间是否存在声明关系（任一方向）。 */
    public boolean declared(String a, String b) {
        return !find(a, b).isEmpty() || !find(b, a).isEmpty();
    }

    /** 全部 join 关系。 */
    public List<JoinRelation> all() {
        List<JoinRelation> all = new ArrayList<>();
        joins.values().forEach(all::addAll);
        return List.copyOf(all);
    }
}
