package com.levango7.dataenginebdp.sqlgateway.service;

import com.levango7.dataenginebdp.sqlgateway.crosssource.CatalogBasedSourceResolver;
import com.levango7.dataenginebdp.sqlgateway.model.RouteRule;
import com.levango7.dataenginebdp.sqlgateway.model.SqlExecuteRequest;
import com.levango7.dataenginebdp.sqlgateway.model.SqlExecuteResponse;
import com.levango7.dataenginebdp.sqlgateway.repository.RouteRuleRepository;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import reactor.core.publisher.Mono;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.when;

/**
 * SqlRoutingService 单元测试。
 *
 * <p>使用 Mockito 模拟依赖，测试路由解析和规则管理逻辑。</p>
 */
@ExtendWith(MockitoExtension.class)
class SqlRoutingServiceTest {

    @Mock
    private BackendProxyService backendProxyService;

    @Mock
    private RouteRuleRepository routeRuleRepository;

    @Mock
    private org.springframework.cache.CacheManager cacheManager;

    @InjectMocks
    private SqlRoutingService sqlRoutingService;

    @Test
    @DisplayName("execute — 指定trino引擎时路由到Trino后端")
    void execute_withTrinoEngine_shouldProxyToTrino() {
        SqlExecuteRequest request = new SqlExecuteRequest();
        request.setSql("SELECT 1");
        request.setEngine("trino");
        request.setTenantId("t1");

        SqlExecuteResponse mockResponse = SqlExecuteResponse.builder()
                .queryId("q-001")
                .status("SUCCESS")
                .columns(List.of("1"))
                .rows(List.of(List.of(1)))
                .durationMs(50L)
                .engine("trino")
                .build();

        when(backendProxyService.proxyToTrino(anyString(), anyString(), any())).thenReturn(Mono.just(mockResponse));

        SqlExecuteResponse result = sqlRoutingService.execute(request);

        assertThat(result).isNotNull();
        assertThat(result.getStatus()).isEqualTo("SUCCESS");
        assertThat(result.getEngine()).isEqualTo("trino");
    }

    @Test
    @DisplayName("execute — 指定doris引擎时路由到Doris后端")
    void execute_withDorisEngine_shouldProxyToDoris() {
        SqlExecuteRequest request = new SqlExecuteRequest();
        request.setSql("SELECT 1");
        request.setEngine("doris");
        request.setTenantId("t1");

        SqlExecuteResponse mockResponse = SqlExecuteResponse.builder()
                .queryId("q-002")
                .status("SUCCESS")
                .columns(List.of("1"))
                .rows(List.of(List.of(1)))
                .durationMs(60L)
                .engine("doris")
                .build();

        when(backendProxyService.proxyToDoris(anyString(), anyString(), any(), any())).thenReturn(Mono.just(mockResponse));

        SqlExecuteResponse result = sqlRoutingService.execute(request);

        assertThat(result).isNotNull();
        assertThat(result.getStatus()).isEqualTo("SUCCESS");
        assertThat(result.getEngine()).isEqualTo("doris");
    }

    @Test
    @DisplayName("execute — 后端返回null时降级")
    void execute_backendReturnsNull_shouldFallback() {
        SqlExecuteRequest request = new SqlExecuteRequest();
        request.setSql("SELECT 1");
        request.setEngine("trino");

        when(backendProxyService.proxyToTrino(anyString(), any(), any())).thenReturn(Mono.empty());

        SqlExecuteResponse result = sqlRoutingService.execute(request);

        assertThat(result).isNotNull();
        assertThat(result.getStatus()).isEqualTo("DEGRADED");
    }

    @Test
    @DisplayName("execute — 后端超时时降级")
    void execute_backendTimeout_shouldFallback() {
        SqlExecuteRequest request = new SqlExecuteRequest();
        request.setSql("SELECT 1");
        request.setEngine("trino");

        when(backendProxyService.proxyToTrino(anyString(), any(), any()))
                .thenReturn(Mono.error(new IllegalStateException("Timeout on blocking read")));

        SqlExecuteResponse result = sqlRoutingService.execute(request);

        assertThat(result).isNotNull();
        assertThat(result.getStatus()).isEqualTo("DEGRADED");
    }

    @Test
    @DisplayName("listRoutes — 按优先级升序排列")
    void listRoutes_shouldSortByPriority() {
        RouteRule r1 = new RouteRule("INSERT", "doris", 10, true);
        r1.setId(1L);
        RouteRule r2 = new RouteRule("SELECT", "trino", 1, true);
        r2.setId(2L);

        // 使用 ArrayList 确保列表可修改（排序需要）
        when(routeRuleRepository.findAll()).thenReturn(new ArrayList<>(List.of(r1, r2)));

        List<RouteRule> result = sqlRoutingService.listRoutes();

        assertThat(result).hasSize(2);
        assertThat(result.get(0).getPriority()).isEqualTo(1);
        assertThat(result.get(1).getPriority()).isEqualTo(10);
    }

    @Test
    @DisplayName("addRoute — 新增规则设置默认enabled和priority")
    void addRoute_shouldSetDefaults() {
        RouteRule input = new RouteRule();
        input.setPattern("DELETE");
        input.setEngine("doris");
        // 不设置 id，让 id 为 null

        when(routeRuleRepository.save(any(RouteRule.class))).thenAnswer(invocation -> {
            RouteRule r = invocation.getArgument(0);
            r.setId(1L);
            return r;
        });

        RouteRule result = sqlRoutingService.addRoute(input);

        assertThat(result.getEnabled()).isTrue();
        assertThat(result.getPriority()).isEqualTo(100);
    }
    /* ==================== 任务 D：查询结果缓存 ==================== */

    private SqlExecuteResponse okResponse() {
        return SqlExecuteResponse.builder()
                .queryId("q-x")
                .status("SUCCESS")
                .columns(List.of("1"))
                .rows(List.of(List.of(1)))
                .durationMs(50L)
                .engine("trino")
                .build();
    }

    private SqlRoutingService withRealCache() {
        // 用真实 Caffeine CacheManager 替代 mock（验证缓存行为）
        com.github.benmanes.caffeine.cache.Caffeine<Object, Object> caffeine =
                com.github.benmanes.caffeine.cache.Caffeine.newBuilder().maximumSize(100);
        org.springframework.cache.caffeine.CaffeineCacheManager mgr =
                new org.springframework.cache.caffeine.CaffeineCacheManager("sqlQuery");
        mgr.setCaffeine(caffeine);
        return new SqlRoutingService(backendProxyService, routeRuleRepository,
                null, null, mgr);
    }

    @Test
    @DisplayName("缓存 — 相同只读 SQL 二次查询命中（cached=true）")
    void cache_readOnlySql_secondQueryHits() {
        SqlRoutingService svc = withRealCache();
        SqlExecuteRequest req = new SqlExecuteRequest();
        req.setSql("SELECT 1 AS id");
        req.setEngine("trino");
        req.setTenantId("t1");

        when(backendProxyService.proxyToTrino(anyString(), anyString(), any()))
                .thenAnswer(inv -> Mono.just(okResponse())); // 每次新实例

        SqlExecuteResponse first = svc.execute(req);
        SqlExecuteResponse second = svc.execute(req);

        assertThat(first.isCached()).isFalse(); // 首次执行
        assertThat(second.isCached()).isTrue(); // 二次命中缓存
        // 后端只被调用一次（第二次走缓存）
        org.mockito.Mockito.verify(backendProxyService, org.mockito.Mockito.times(1))
                .proxyToTrino(anyString(), anyString(), any());
    }

    @Test
    @DisplayName("缓存 — 缓存命中 copy 路径 rowCount 保留（与 rows 计数自洽，台账 #125）")
    void cache_hit_rowCount_matchesRowsSize() {
        SqlRoutingService svc = withRealCache();
        SqlExecuteRequest req = new SqlExecuteRequest();
        req.setSql("SELECT 1 AS id");
        req.setEngine("trino");
        req.setTenantId("t1");

        // 两行结果：派生 getter 应得 rowCount == rows.size() == 2
        SqlExecuteResponse twoRows = SqlExecuteResponse.builder()
                .queryId("q-rowcount")
                .status("SUCCESS")
                .columns(List.of("id"))
                .rows(List.of(List.of(1), List.of(2)))
                .durationMs(50L)
                .engine("trino")
                .build();

        when(backendProxyService.proxyToTrino(anyString(), anyString(), any()))
                .thenAnswer(inv -> Mono.just(twoRows)); // 每次新实例

        SqlExecuteResponse first = svc.execute(req);
        assertThat(first.isCached()).isFalse();
        assertThat(first.getRowCount()).isEqualTo(2);

        SqlExecuteResponse second = svc.execute(req);
        assertThat(second.isCached()).isTrue();
        // 缓存命中路径经 copyResponse，rowCount 由 rows 派生 ⇒ 计数不丢
        assertThat(second.getRowCount()).isEqualTo(2);
        org.mockito.Mockito.verify(backendProxyService, org.mockito.Mockito.times(1))
                .proxyToTrino(anyString(), anyString(), any());
    }

    @Test
    @DisplayName("缓存 — 不同租户同 SQL 不互相命中（隔离）")
    void cache_differentTenant_isolated() {
        SqlRoutingService svc = withRealCache();
        SqlExecuteRequest reqA = new SqlExecuteRequest();
        reqA.setSql("SELECT secret FROM t");
        reqA.setEngine("trino");
        reqA.setTenantId("tenant-a");

        SqlExecuteRequest reqB = new SqlExecuteRequest();
        reqB.setSql("SELECT secret FROM t");
        reqB.setEngine("trino");
        reqB.setTenantId("tenant-b");

        when(backendProxyService.proxyToTrino(anyString(), anyString(), any()))
                .thenAnswer(inv -> Mono.just(okResponse()));

        svc.execute(reqA);
        SqlExecuteResponse respB = svc.execute(reqB);

        // 租户 B 查询不应命中 A 的缓存（缓存键含 tenantId）
        assertThat(respB.isCached()).isFalse();
    }

    @Test
    @DisplayName("缓存 — DML 写入型 SQL 永不缓存")
    void cache_dmlSql_neverCached() {
        SqlRoutingService svc = withRealCache();
        SqlExecuteRequest req = new SqlExecuteRequest();
        req.setSql("UPDATE t SET x = 1");
        req.setEngine("trino");
        req.setTenantId("t1");

        when(backendProxyService.proxyToTrino(anyString(), anyString(), any()))
                .thenAnswer(inv -> Mono.just(okResponse()));

        svc.execute(req);
        svc.execute(req); // 再次执行同 SQL

        // DML 永不缓存 → 后端被调用 2 次
        org.mockito.Mockito.verify(backendProxyService, org.mockito.Mockito.times(2))
                .proxyToTrino(anyString(), anyString(), any());
    }

    /* ==================== 安全加固：只读门禁 / 租户绑定 / limit ==================== */

    private SqlRoutingService withReadOnlyGate() {
        SqlRoutingService svc = withRealCache();
        com.levango7.dataenginebdp.sqlgateway.config.ExecuteProperties props =
                new com.levango7.dataenginebdp.sqlgateway.config.ExecuteProperties();
        props.setReadOnlyOnly(true);
        svc.setExecuteProperties(props);
        return svc;
    }

    @Test
    @DisplayName("只读门禁 — read-only-only=true 时拒绝 UPDATE，不下发后端")
    void readOnlyGate_rejectsDml() {
        SqlRoutingService svc = withReadOnlyGate();
        SqlExecuteRequest req = new SqlExecuteRequest();
        req.setSql("DELETE FROM t WHERE id = 1");
        req.setEngine("doris");
        req.setTenantId("t1");

        SqlExecuteResponse resp = svc.execute(req);

        assertThat(resp.getStatus()).isEqualTo("FAILED");
        assertThat(resp.getMessage()).contains("只读模式");
        org.mockito.Mockito.verifyNoInteractions(backendProxyService);
    }

    @Test
    @DisplayName("只读门禁 — read-only-only=false 时 DML 照常下发（兼容）")
    void readOnlyOff_allowsDml() {
        SqlRoutingService svc = withRealCache(); // 类内默认 readOnlyOnly=false
        SqlExecuteRequest req = new SqlExecuteRequest();
        req.setSql("UPDATE t SET x = 1");
        req.setEngine("trino");

        when(backendProxyService.proxyToTrino(anyString(), any(), any()))
                .thenReturn(Mono.just(okResponse()));

        SqlExecuteResponse resp = svc.execute(req);
        assertThat(resp.getStatus()).isEqualTo("SUCCESS");
    }

    @Test
    @DisplayName("租户绑定 — JWT 上下文存在时覆盖 body 中的伪造 tenantId")
    void tenantBinding_jwtOverridesBody() {
        SqlRoutingService svc = withRealCache();
        try {
            com.levango7.dataenginebdp.common.security.TenantContext.setTenantId("jwt-tenant");
            SqlExecuteRequest req = new SqlExecuteRequest();
            req.setSql("SELECT secret FROM t");
            req.setEngine("trino");
            req.setTenantId("forged-tenant"); // body 伪造

            when(backendProxyService.proxyToTrino(anyString(), anyString(), any()))
                    .thenAnswer(inv -> Mono.just(okResponse()));

            svc.execute(req);

            // 后端收到的 tenantId 必须是 JWT 值而非 body 值
            org.mockito.Mockito.verify(backendProxyService)
                    .proxyToTrino(org.mockito.ArgumentMatchers.eq("SELECT secret FROM t"),
                            org.mockito.ArgumentMatchers.eq("jwt-tenant"), any());
        } finally {
            com.levango7.dataenginebdp.common.security.TenantContext.clear();
        }
    }

    @Test
    @DisplayName("limit 生效 — 请求 limit 与 maxRows 取小后传给后端")
    void limit_effectivePassedToBackend() {
        SqlRoutingService svc = withRealCache();
        com.levango7.dataenginebdp.sqlgateway.config.ExecuteProperties props =
                new com.levango7.dataenginebdp.sqlgateway.config.ExecuteProperties();
        props.setMaxRows(100);
        props.setDefaultLimit(50);
        svc.setExecuteProperties(props);

        SqlExecuteRequest req = new SqlExecuteRequest();
        req.setSql("SELECT * FROM big_table");
        req.setEngine("trino");
        req.setLimit(5000); // > defaultLimit(50) → 生效值应为 50
        req.setTenantId("t1");

        when(backendProxyService.proxyToTrino(anyString(), anyString(), any()))
                .thenReturn(Mono.just(okResponse()));

        svc.execute(req);

        org.mockito.Mockito.verify(backendProxyService).proxyToTrino(
                org.mockito.ArgumentMatchers.eq("SELECT * FROM big_table"),
                org.mockito.ArgumentMatchers.eq("t1"),
                org.mockito.ArgumentMatchers.eq(50));
    }

    @Test
    @DisplayName("缓存 — 同 SQL 不同 limit 不互相命中（缓存键含 limit）")
    void cache_differentLimit_notShared() {
        SqlRoutingService svc = withRealCache();

        SqlExecuteRequest small = new SqlExecuteRequest();
        small.setSql("SELECT * FROM t");
        small.setEngine("trino");
        small.setTenantId("t1");
        small.setLimit(5);

        SqlExecuteRequest large = new SqlExecuteRequest();
        large.setSql("SELECT * FROM t");
        large.setEngine("trino");
        large.setTenantId("t1");
        large.setLimit(500);

        SqlExecuteResponse truncatedResp = SqlExecuteResponse.builder()
                .queryId("q-s").status("SUCCESS").columns(List.of("id"))
                .rows(new java.util.ArrayList<>(List.of(List.of(1))))
                .durationMs(10L).engine("trino").truncated(true)
                .message("结果集超过行数上限 5，已截断")
                .build();
        SqlExecuteResponse fullResp = okResponse();

        when(backendProxyService.proxyToTrino(anyString(), anyString(), any()))
                .thenReturn(Mono.just(truncatedResp), Mono.just(fullResp));

        SqlExecuteResponse rSmall = svc.execute(small);
        SqlExecuteResponse rLarge = svc.execute(large);

        // 不同 limit 必须各自真实执行（后端被调用 2 次），不得共享缓存
        assertThat(rSmall.getRows()).hasSize(1);
        assertThat(rSmall.getTruncated()).isTrue();
        assertThat(rLarge.isCached()).isFalse();
        org.mockito.Mockito.verify(backendProxyService, org.mockito.Mockito.times(2))
                .proxyToTrino(anyString(), anyString(), any());
    }

    /* ==================== 任务 D12：tableToSource 表→源映射（契约 docs/SQL-EXECUTE-LINEAGE-CONTRACT.md） ==================== */

    private SqlRoutingService withSourceResolver() {
        SqlRoutingService svc = withRealCache();
        CatalogBasedSourceResolver resolver = new CatalogBasedSourceResolver(backendProxyService);
        // @Value 字段在单测上下文中为 null，反射注入默认源（与 application.yml 默认 trino 一致）
        org.springframework.test.util.ReflectionTestUtils.setField(resolver, "defaultSource", "trino");
        svc.setSourceResolver(resolver);
        return svc;
    }

    @Test
    @DisplayName("tableToSource — catalog 前缀表按映射解析（hive.orders→trino，doris.dw→doris）")
    void tableToSource_catalogPrefix_mapped() {
        SqlRoutingService svc = withSourceResolver();
        SqlExecuteRequest req = new SqlExecuteRequest();
        req.setSql("SELECT * FROM hive.orders JOIN doris.dw");
        req.setEngine("trino");
        req.setTenantId("t1");

        when(backendProxyService.proxyToTrino(anyString(), anyString(), any()))
                .thenReturn(Mono.just(okResponse()));

        SqlExecuteResponse resp = svc.execute(req);

        assertThat(resp.getTableToSource()).isEqualTo(
                Map.of("hive.orders", "trino", "doris.dw", "doris"));
    }

    @Test
    @DisplayName("tableToSource — 无前缀表落到默认源（sql-gateway.default-source）")
    void tableToSource_noPrefix_defaultSource() {
        SqlRoutingService svc = withSourceResolver();
        SqlExecuteRequest req = new SqlExecuteRequest();
        req.setSql("SELECT * FROM dim_user");
        req.setEngine("trino");
        req.setTenantId("t1");

        when(backendProxyService.proxyToTrino(anyString(), anyString(), any()))
                .thenReturn(Mono.just(okResponse()));

        SqlExecuteResponse resp = svc.execute(req);

        assertThat(resp.getTableToSource()).isEqualTo(Map.of("dim_user", "trino"));
    }

    @Test
    @DisplayName("tableToSource — 未知 catalog 回退默认源（resolveSource 实际行为）")
    void tableToSource_unknownCatalog_fallbackDefaultSource() {
        SqlRoutingService svc = withSourceResolver();
        SqlExecuteRequest req = new SqlExecuteRequest();
        req.setSql("SELECT * FROM nosuch.t");
        req.setEngine("trino");
        req.setTenantId("t1");

        when(backendProxyService.proxyToTrino(anyString(), anyString(), any()))
                .thenReturn(Mono.just(okResponse()));

        SqlExecuteResponse resp = svc.execute(req);

        assertThat(resp.getTableToSource()).isEqualTo(Map.of("nosuch.t", "trino"));
    }

    @Test
    @DisplayName("tableToSource — 无表 SQL（如 SELECT 1）返回空 map 而非 null（规则 3）")
    void tableToSource_noTables_emptyMap() {
        SqlRoutingService svc = withSourceResolver();
        SqlExecuteRequest req = new SqlExecuteRequest();
        req.setSql("SELECT 1");
        req.setEngine("trino");
        req.setTenantId("t1");

        when(backendProxyService.proxyToTrino(anyString(), anyString(), any()))
                .thenReturn(Mono.just(okResponse()));

        SqlExecuteResponse resp = svc.execute(req);

        assertThat(resp.getTableToSource()).isNotNull().isEmpty();
    }

    @Test
    @DisplayName("tableToSource — AST 解析失败降为 null（规则 4），查询结果不受影响")
    void tableToSource_parseFailure_nullButQuerySucceeds() {
        SqlRoutingService svc = withSourceResolver();
        SqlExecuteRequest req = new SqlExecuteRequest();
        req.setSql("FOO BAR");
        req.setEngine("trino");
        req.setTenantId("t1");

        when(backendProxyService.proxyToTrino(anyString(), anyString(), any()))
                .thenReturn(Mono.just(okResponse()));

        SqlExecuteResponse resp = svc.execute(req);

        assertThat(resp.getStatus()).isEqualTo("SUCCESS");
        assertThat(resp.getTableToSource()).isNull();
        // 契约降级：解析失败 → message 追加注记
        assertThat(resp.getMessage()).contains("表源映射提取失败");
    }

    @Test
    @DisplayName("tableToSource — 执行降级（DEGRADED）不填充（规则 4）")
    void tableToSource_executeFailed_null() {
        SqlRoutingService svc = withSourceResolver();
        SqlExecuteRequest req = new SqlExecuteRequest();
        req.setSql("SELECT * FROM hive.orders");
        req.setEngine("trino");
        req.setTenantId("t1");

        when(backendProxyService.proxyToTrino(anyString(), anyString(), any()))
                .thenReturn(Mono.error(new IllegalStateException("backend down")));

        SqlExecuteResponse resp = svc.execute(req);

        assertThat(resp.getStatus()).isEqualTo("DEGRADED");
        assertThat(resp.getTableToSource()).isNull();
    }

    @Test
    @DisplayName("tableToSource — 解析器未注入（未启用）时恒为 null，主链路不受影响")
    void tableToSource_notWired_null() {
        SqlRoutingService svc = withRealCache();
        SqlExecuteRequest req = new SqlExecuteRequest();
        req.setSql("SELECT * FROM dim_user");
        req.setEngine("trino");
        req.setTenantId("t1");

        when(backendProxyService.proxyToTrino(anyString(), anyString(), any()))
                .thenReturn(Mono.just(okResponse()));

        SqlExecuteResponse resp = svc.execute(req);

        assertThat(resp.getStatus()).isEqualTo("SUCCESS");
        assertThat(resp.getTableToSource()).isNull();
    }

    @Test
    @DisplayName("tableToSource — 缓存命中透传（copyResponse 不丢字段）")
    void tableToSource_cacheHit_passthrough() {
        SqlRoutingService svc = withSourceResolver();
        SqlExecuteRequest req = new SqlExecuteRequest();
        req.setSql("SELECT * FROM hive.orders");
        req.setEngine("trino");
        req.setTenantId("t1");

        when(backendProxyService.proxyToTrino(anyString(), anyString(), any()))
                .thenReturn(Mono.just(okResponse()));

        SqlExecuteResponse first = svc.execute(req);
        SqlExecuteResponse second = svc.execute(req);

        assertThat(first.getTableToSource()).isEqualTo(Map.of("hive.orders", "trino"));
        assertThat(second.isCached()).isTrue();
        assertThat(second.getTableToSource()).isEqualTo(first.getTableToSource());
    }

    @Test
    @DisplayName("execute — 非白名单引擎显式拒绝且不下发后端")
    void execute_withUnsupportedEngine_shouldFailWithoutBackend() {
        SqlExecuteRequest request = new SqlExecuteRequest();
        request.setSql("SELECT 1");
        request.setEngine("mysql");
        request.setTenantId("t1");

        SqlExecuteResponse result = sqlRoutingService.execute(request);

        assertThat(result).isNotNull();
        assertThat(result.getStatus()).isEqualTo("FAILED");
        assertThat(result.getMessage()).contains("unsupported engine: mysql");
        assertThat(result.getMessage()).contains("trino, doris");
        org.mockito.Mockito.verifyNoInteractions(backendProxyService);
    }

    @Test
    @DisplayName("execute — 引擎白名单大小写不敏感（TRINO 放行）")
    void execute_withUpperCaseTrino_shouldPassWhitelist() {
        SqlExecuteRequest request = new SqlExecuteRequest();
        request.setSql("SELECT 1");
        request.setEngine("TRINO");
        request.setTenantId("t1");

        SqlExecuteResponse mockResponse = SqlExecuteResponse.builder()
                .queryId("q-upper")
                .status("SUCCESS")
                .columns(List.of("1"))
                .rows(List.of(List.of(1)))
                .durationMs(50L)
                .engine("trino")
                .build();
        when(backendProxyService.proxyToTrino(anyString(), anyString(), any())).thenReturn(Mono.just(mockResponse));

        SqlExecuteResponse result = sqlRoutingService.execute(request);

        assertThat(result).isNotNull();
        assertThat(result.getStatus()).isEqualTo("SUCCESS");
    }
}
