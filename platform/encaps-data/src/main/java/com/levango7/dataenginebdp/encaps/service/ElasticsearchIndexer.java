package com.levango7.dataenginebdp.encaps.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.levango7.dataenginebdp.encaps.service.engine.EngineUnavailableException;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.stereotype.Service;
import org.springframework.web.client.HttpClientErrorException;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestTemplate;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.net.URI;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;

/**
 * Elasticsearch 全文检索索引器（真实 ES 链路）。
 *
 * <p>用轻量 RestTemplate 直连 ES REST API（无需 ES 客户端依赖）：
 * 文档写入（assets/apis/standards/templates 统一索引）+ 全文检索。
 * ES 不可用时 {@link #isAvailable()} 返回 false，调用方回退 LIKE 检索。</p>
 *
 * <p>配置：APP_ES_URL 环境变量（默认 http://127.0.0.1:9201，本地演示实例）。</p>
 */
@Slf4j
@Service
public class ElasticsearchIndexer {

    /** 统一索引名。 */
    public static final String INDEX = "shuqing_catalog";

    /** P3: query_string 最大长度限制（防 DoS，超长查询拒绝）。 */
    private static final int MAX_QUERY_LENGTH = 500;

    private final RestTemplate restTemplate;
    private final ObjectMapper objectMapper = new ObjectMapper();

    private final String esUrl;
    private volatile Boolean availableCache;
    private volatile long availableCheckedAt;

    public ElasticsearchIndexer(@Value("${app.elasticsearch.url:http://127.0.0.1:9201}") String esUrl) {
        this.esUrl = esUrl;
        // RestTemplate 必须设置超时（默认无超时会无限挂起，曾导致 /search 卡死）。
        // 用 JDK HttpURLConnection 工厂，零额外依赖。
        org.springframework.http.client.SimpleClientHttpRequestFactory factory =
                new org.springframework.http.client.SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(5000);
        factory.setReadTimeout(15000);
        this.restTemplate = new RestTemplate(factory);
    }

    /** ES 是否可用（探测 / 端点，缓存 10s 内结果）。 */
    public synchronized boolean isAvailable() {
        long now = System.currentTimeMillis();
        // 10s 缓存：缓存有效直接返回，避免每次请求都探测 ES
        if (availableCache != null && now - availableCheckedAt < 10_000) {
            return availableCache;
        }
        try {
            ResponseEntity<String> resp = restTemplate.getForEntity(esUrl + "/", String.class);
            availableCache = resp.getStatusCode().is2xxSuccessful();
        } catch (RestClientException e) {
            availableCache = false;
            log.debug("Elasticsearch 不可达: {}", e.getMessage());
        }
        availableCheckedAt = now;
        return availableCache;
    }

    /**
     * 确保索引存在。
     *
     * <p>2026-12-01 修正原实现的两处缺陷（实测 ES 8.14.1）：
     * <ol>
     *   <li>原实现用 {@code getForEntity} 判断索引是否存在，但 404 会抛
     *       {@code HttpClientErrorException}，被外层 {@code catch (RestClientException)}
     *       吞掉 → 永远走不到创建分支，索引根本建不出来（实测日志：
     *       "ensureIndex 失败: 404 Not Found ... index_not_found_exception"）。
     *       现改为按状态码判定 404。</li>
     *   <li>原 mapping 声明 IK 分词器（ik_max_word / ik_smart），但 ES 未安装 IK 插件时
     *       建索引会 400（"analyzer [ik_smart] has not been configured in mappings"）。
     *       现改用 standard 分词器，无插件依赖也能建索引；
     *       中文召回精度不足可另行安装 IK 插件后切换。</li>
     * </ol>
     *
     * <p><b>自愈语义</b>：每次调用都用一次轻量 {@code HEAD} 探测（只回状态码、不回 body，
     * 比 GET 少传一份索引元数据）。索引存在 → 不动它（重建会丢已写入的文档）；
     * 索引不存在 → 重建。因此索引被外部删除后下一次调用会自动重建，
     * 不依赖进程内的永久状态标记（早前版本用 {@code indexEnsured} 短路，
     * 索引被删后不会重建，tenantId 会退化成 dynamic mapping 的 text 类型、
     * 租户过滤随之失准）。</p>
     */
    public void ensureIndex() {
        try {
            try {
                // 轻量探测：HEAD 只回状态码不回 body
                restTemplate.exchange(esUrl + "/" + INDEX, HttpMethod.HEAD, null, Void.class);
                // 索引已存在：不动它（重建会丢已写入的文档）
                return;
            } catch (HttpClientErrorException e) {
                if (e.getStatusCode().value() != 404) {
                    log.warn("ensureIndex 探测失败: {}", e.getMessage());
                    return;
                }
                // 404 -> 索引不存在，继续创建
            }
            ObjectNode mapping = objectMapper.createObjectNode();
            ObjectNode props = mapping.putObject("mappings").putObject("properties");
            props.putObject("id").put("type", "keyword");
            props.putObject("docId").put("type", "keyword");
            // 中文检索用 standard 分词器（ES 无 IK 插件时唯一可用选项）
            props.putObject("name").put("type", "text");
            props.putObject("type").put("type", "keyword");
            props.putObject("source").put("type", "keyword");
            // tenantId 入索引并作为检索过滤条件：ES 文档不带租户标识会导致跨租户可见
            props.putObject("tenantId").put("type", "keyword");
            props.putObject("description").put("type", "text");
            props.putObject("tags").put("type", "keyword");
            props.putObject("owner").put("type", "keyword");
            props.putObject("sourceId").put("type", "keyword");
            props.putObject("sourceName").put("type", "keyword");
            props.putObject("createdAt").put("type", "date");
            props.putObject("updatedAt").put("type", "date");
            HttpHeaders headers = new HttpHeaders();
            headers.setContentType(MediaType.APPLICATION_JSON);
            restTemplate.put(esUrl + "/" + INDEX, new HttpEntity<>(mapping.toString(), headers));
            log.info("ES 索引 {} 已创建（standard 分词）", INDEX);
        } catch (RestClientException e) {
            log.warn("ensureIndex 失败: {}", e.getMessage());
        }
    }

    /**
     * 写入/更新一条文档。
     *
     * <p>2026-12-01 加固（原实现有两个静默丢文档的坑，实测 ES 8.14.1）：
     * <ul>
     *   <li>{@code createdAt} 传空字符串 → ES date 解析失败 → 400，整篇文档写不进去，
     *       而原实现只打一条 warn。现为空时回填当前时间。</li>
     *   <li>{@code tags} 传 Map（如资产 DTO 的 {@code tags:{}}）→ ES 400
     *       "Can't get text on a START_OBJECT"，整篇文档丢弃。现统一规范化为字符串数组。</li>
     * </ul>
     * </p>
     */
    public void indexDoc(Map<String, Object> doc) {
        String docId = String.valueOf(doc.get("docId"));
        try {
            ObjectNode body = objectMapper.createObjectNode();
            body.put("docId", docId);
            body.put("name", str(doc.get("name")));
            body.put("type", str(doc.get("type")));
            body.put("source", str(doc.get("source")));
            // tenantId 入文档：ES 路径按租户过滤，避免跨租户可见
            body.put("tenantId", str(doc.get("tenantId")));
            body.put("description", str(doc.get("description")));
            body.put("owner", str(doc.get("owner")));
            body.put("sourceId", str(doc.get("sourceId")));
            body.put("sourceName", str(doc.get("sourceName")));
            List<String> tags = normalizeTags(doc.get("tags"));
            if (!tags.isEmpty()) {
                body.set("tags", objectMapper.valueToTree(tags));
            }
            body.put("createdAt", isoOrNow(doc.get("createdAt")));
            body.put("updatedAt", isoOrNow(doc.get("updatedAt")));
            HttpHeaders headers = new HttpHeaders();
            headers.setContentType(MediaType.APPLICATION_JSON);
            // P3-19: 使用 URI builder 防 URL 注入（docId URL 编码）
            String encodedDocId = URLEncoder.encode(docId, StandardCharsets.UTF_8);
            URI uri = URI.create(esUrl + "/" + INDEX + "/_doc/" + encodedDocId);
            restTemplate.put(uri,
                    new HttpEntity<>(body.toString(), headers));
        } catch (RestClientException e) {
            log.warn("ES 写入失败 docId={}: {}", docId, e.getMessage());
        }
    }

    /** null 安全取字符串（null → 空串）。 */
    private String str(Object v) {
        return v == null ? "" : String.valueOf(v);
    }

    /**
     * 规范化为字符串数组：ES mapping 中 tags 是 keyword 数组，
     * 传 Map/对象会被 ES 拒收并丢弃整篇文档。
     */
    private List<String> normalizeTags(Object raw) {
        List<String> out = new ArrayList<>();
        if (raw == null) {
            return out;
        }
        if (raw instanceof java.util.Collection<?> c) {
            for (Object o : c) {
                if (o != null && !String.valueOf(o).isBlank()) {
                    out.add(String.valueOf(o));
                }
            }
        } else if (raw instanceof Map<?, ?> m) {
            // Map 形态（如资产 DTO 的 tags:{}）取其 value；空 Map 直接忽略
            for (Object o : m.values()) {
                if (o != null && !String.valueOf(o).isBlank()) {
                    out.add(String.valueOf(o));
                }
            }
        } else if (!String.valueOf(raw).isBlank()) {
            out.add(String.valueOf(raw));
        }
        return out;
    }

    /**
     * 规范化为 ES date 可接受的 ISO-8601 字符串；无法解析或缺失时回填当前时间。
     * （传空字符串会让 ES 返回 400，整篇文档写不进去。）
     */
    private String isoOrNow(Object raw) {
        if (raw != null) {
            String s = String.valueOf(raw);
            if (!s.isBlank()) {
                try {
                    return java.time.OffsetDateTime.parse(s).toString();
                } catch (Exception ignored) {
                    try {
                        return java.time.LocalDateTime.parse(s).atZone(java.time.ZoneId.systemDefault())
                                .toOffsetDateTime().toString();
                    } catch (Exception ignored2) {
                        // 不是可解析的时间格式，落到下面的当前时间
                    }
                }
            }
        }
        return java.time.OffsetDateTime.now().toString();
    }

    /**
     * ES 检索结果（命中列表 + 总数，供分页 hasMore 判断）。
     */
    public record SearchResult(List<Map<String, Object>> list, long total) {
    }

    /**
     * 全文检索（query_string），返回命中文档列表 + 总数。
     *
     * <p>2026-12-01 修正（原实现吞掉所有异常并返回空结果集，导致 SearchController 的
     * LIKE 降级分支永远不会被触发 —— ES 一挂，检索页就彻底搜不到东西）。
     * 现改为：ES 调用失败时抛出 {@link EngineUnavailableException}，
     * 由 SearchController 捕获后回退 LIKE 检索。</p>
     *
     * @param keyword  检索关键词
     * @param from     偏移
     * @param size     条数
     * @param tenantId 租户 ID（按租户过滤，避免跨租户可见；为空则不过滤）
     */
    public SearchResult search(String keyword, int from, int size, String tenantId) {
        // P3-1: query_string 长度限制，防 DoS
        if (keyword == null || keyword.length() > MAX_QUERY_LENGTH) {
            log.warn("ES 检索关键词过长 ({}), 拒绝查询", keyword == null ? 0 : keyword.length());
            return new SearchResult(new ArrayList<>(), 0);
        }
        // P3-18: from/size 上限校验
        int safeFrom = Math.max(0, Math.min(from, 10000));
        int safeSize = Math.max(0, Math.min(size, 100));
        List<Map<String, Object>> out = new ArrayList<>();
        long total = 0;
        try {
            ObjectNode query = objectMapper.createObjectNode();
            ObjectNode bool = query.putObject("query").putObject("bool");
            ObjectNode qs = bool.putArray("must").addObject().putObject("query_string");
            qs.put("query", keyword);
            qs.set("fields", objectMapper.valueToTree(new String[]{"name^3", "description^1", "tags^2"}));
            if (tenantId != null && !tenantId.isBlank()) {
                // 租户隔离：ES 文档按 tenantId keyword 过滤
                ObjectNode filter = bool.putArray("filter").addObject().putObject("term");
                filter.put("tenantId", tenantId);
            }
            query.put("from", safeFrom);
            query.put("size", safeSize);
            query.putObject("highlight").putObject("fields")
                    .putObject("name").put("number_of_fragments", 0);

            HttpHeaders headers = new HttpHeaders();
            headers.setContentType(MediaType.APPLICATION_JSON);
            ResponseEntity<String> resp = restTemplate.postForEntity(
                    esUrl + "/" + INDEX + "/_search",
                    new HttpEntity<>(query.toString(), headers), String.class);
            if (!resp.getStatusCode().is2xxSuccessful()) {
                throw new EngineUnavailableException(
                        "ES 检索返回 " + resp.getStatusCode().value() + ": " + resp.getBody());
            }
            JsonNode root = objectMapper.readTree(resp.getBody());
            total = root.path("hits").path("total").path("value").asLong(0);
            JsonNode hits = root.path("hits").path("hits");
            for (JsonNode hit : hits) {
                JsonNode src = hit.path("_source");
                Map<String, Object> m = new LinkedHashMap<>();
                m.put("id", src.path("docId").asText());
                m.put("name", src.path("name").asText());
                m.put("type", src.path("type").asText());
                m.put("source", src.path("source").asText());
                m.put("sourceId", src.path("sourceId").asText());
                m.put("sourceName", src.path("sourceName").asText());
                m.put("description", src.path("description").asText());
                m.put("owner", src.path("owner").asText());
                // tags 必须是数组：前端 SearchPortal 对 detailItem.tags 直接 join，
                // 缺失或非数组会抛 TypeError
                List<String> tags = new ArrayList<>();
                for (JsonNode t : src.path("tags")) {
                    tags.add(t.asText());
                }
                m.put("tags", tags);
                m.put("createdAt", src.path("createdAt").asText());
                m.put("updatedAt", src.path("updatedAt").asText());
                m.put("score", hit.path("_score").asDouble(0) / 10.0);
                // 高亮片段：ES highlight 未启用时给空 map，前端按空渲染
                Map<String, String> snippets = new LinkedHashMap<>();
                m.put("snippets", snippets);
                out.add(m);
            }
        } catch (EngineUnavailableException e) {
            throw e;
        } catch (RestClientException | java.io.IOException e) {
            // 仅「引擎不可用」类故障（ES 连不上 / HTTP 错误 / IO 异常）转成
            // EngineUnavailableException，交给上层回退 LIKE 检索。
            throw new EngineUnavailableException("ES 不可用: " + e.getMessage(), e);
        } catch (Exception e) {
            // 其余异常（参数非法、响应解析缺陷等）属代码缺陷，不降级、直接抛出，
            // 避免被上层 catch(Exception) 吞掉后静默退化成 LIKE、掩盖真实问题。
            throw new IllegalStateException("ES 检索异常: " + e.getMessage(), e);
        }
        return new SearchResult(out, total);
    }
}
