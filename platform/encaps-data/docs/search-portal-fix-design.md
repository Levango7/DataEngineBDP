# 检索页（SearchPortal）打通 —— 审核结论与最终实施

> 目标：`/api/v1/search` 不只是"不报错"，而是**真能搜到东西**，且 ES 全文检索路径可用。
> 日期：2026-12-01　状态：**已实施并实测通过**
> 范围：2 个 Java 文件 + 1 个 yml + 1 个本地 compose override + 1 个测试文件

---

## 一、现状（全部实测，非推断）

### 实测 1：检索端点本来就通

`POST /api/v1/search` → **HTTP 200**，`engine: "like"`，但 `total: 0`。

> 早期排查出现的 500 是**探测方式错误**（端点是 POST，用 GET 探测 →
> `HttpRequestMethodNotSupportedException` 被 `EncapsDataExceptionHandler` 兜底成 500）。非服务缺陷。

### 实测 2：配置键错位

| 位置 | 键 |
|---|---|
| `ElasticsearchIndexer.java:50` 实际读取 | `app.elasticsearch.url`（默认 `http://127.0.0.1:9201`） |
| `application.yml` 原来配的 | `app.engine.elasticsearch.endpoint`（**无任何读取方**） |

→ ES 地址永远是代码默认值；容器内该地址指向自己 → 连不上 → 一直走 LIKE。

### 实测 3：ES 索引写入方**根本不存在**

全仓 grep `indexDoc` 只有 3 处：`ElasticsearchIndexer` 定义、`SearchController` 的**注释**
（"改为依赖各 Controller 写入时同步"）、`ElasticsearchIndexerIkTest`。
**没有任何生产代码调用它** → ES 索引永远是空的。

### 实测 4：跨服务库隔离

`SearchController` 用的是 encaps-layer 的实体/Repository，但两个服务各有独立 H2：

| 服务 | H2 | 内容 |
|---|---|---|
| `encaps-layer` | `encaps-layer-db.mv.db`（90 KB） | **有数据**：5 资产 + 3 标准 |
| `encaps-data` | `encaps-data-db.mv.db`（73 KB） | 空 |

→ LIKE 降级查的是 encaps-data 自己的空库 → 也搜不到东西。

---

## 二、方案送审结论：**原方案被推翻**

原方案打算做「跨服务 HTTP 同步 + 新端点 + 服务间鉴权 + DTO 映射」。审核判定
**"需修改后可实施"，且执行路径选错**——用它解决"8 行数据没进本地库"是本末倒置。

### 审核指出的 3 个致命缺陷（均已独立复核成立）

1. **`ensureIndex()` 永远建不了索引**（原实现 `getForEntity` 判 404，但 404 抛
   `HttpClientErrorException` 被外层 catch 吞掉 → 走不到创建分支）。
   实测日志：`ensureIndex 失败: 404 Not Found ... index_not_found_exception`
2. **`search()` 吞掉所有异常并返回空结果集** → `SearchController` 的 LIKE 降级分支
   **是死代码**。**只修配置键 = 把检索页彻底打死**（ES 一空/一报错就是 0 结果）。
3. **IK 插件未安装**（本机 ES 8.14.1，`_cat/plugins` 为空）→ 声明 ik_max_word/ik_smart 的
   mapping 建索引会 400。

### 审核的其他关键结论

- ES 文档**不含 tenantId** → ES 路径对所有租户返回同一批资产（越权）。
- `indexDoc` 有两个**静默丢文档**的坑：`createdAt` 空串 → 400；`tags` 传 Map → 400，
  而资产 DTO 的 `tags` 正是 `{}` → 每篇资产都进不了 ES。
- 前端 `SearchResultItem` 要 12 个字段，两条路径都缺 `tags` →
  `SearchPortal.vue` 的 `detailItem.tags.join(', ')` 会 **TypeError，详情抽屉崩**。
- `docId` 不带来源前缀 → 资产 id=2 与标准 id=2 互相覆盖。
- 资产/标准接口**服务间调用需要 Bearer + X-Tenant-Id**，且**按 tenantId 过滤拿不到全量**。

### 审核的推荐（已采纳）

> 不要做 sync 端点。改为：**共享同一个 H2 文件**（0 行 Java 代码）+ **修 ES 三处硬伤**。
> ES 侧从 encaps-data **自己的 repository** 读出行再 indexDoc —— 无需任何 HTTP，
> 租户 ID 也天然正确（行里本来就带 `platform-admin`）。

---

## 三、最终实施

### 变更 1：`ElasticsearchIndexer`（核心）

| 改动 | 原实现的问题 | 现在的做法 |
|---|---|---|
| `ensureIndex()` | 404 抛异常被吞 → 索引建不出来 | 按状态码判 404；**每次调用做一次轻量 `HEAD` 探测**（只回状态码、不回 body，比 GET 少传一份索引元数据）：索引存在 → 不动它（重建会丢已写入的文档）；索引不存在 → 重建。**不设进程内永久状态标记**，因此索引被外部删除后下一次调用即自动重建（见「自愈验证」） |
| mapping | 依赖 IK 插件 → 建索引 400 | 改用 standard 分词器，无插件依赖；补 `tenantId`/`owner`/`sourceId`/`sourceName`/`updatedAt` |
| `search()` | 吞异常 → LIKE 兜底是死代码 | **失败抛异常**，由 SearchController 捕获后回退 LIKE；并按异常性质分层（见下方「catch 分层」） |
| `search()` 租户隔离 | 无 → 跨租户越权 | 加 `bool.filter` 的 `term: {tenantId}` |
| `search()` 返回字段 | 缺 tags/createdAt 等 → 前端崩 | 补齐 12 个字段，`tags` 恒为数组 |
| `indexDoc()` | `createdAt` 空串 / `tags` 为 Map → 整篇文档被 ES 拒收 | 规范化：空时间回填当前时间、tags 统一转字符串数组 |

`search()` 签名由 `(keyword, from, size)` 改为 `(keyword, from, size, tenantId)`。

#### catch 分层（两处必须一起改，否则无效）

「失败就抛异常」如果只改 `ElasticsearchIndexer` 而不动上层的 `catch (Exception)`，是**无效改动**——
上层的宽 catch 会照样把异常吞掉并静默降级。因此两处同时按异常性质收窄：

| 层 | 捕获范围 | 语义 |
|---|---|---|
| `ElasticsearchIndexer.search()` | `EngineUnavailableException` | 已是引擎不可用，原样抛 |
| | `RestClientException \| IOException` | ES 连不上 / HTTP 错误 / IO 异常 → 转 `EngineUnavailableException`（**可降级**） |
| | 其余 `Exception` | 参数非法、响应解析缺陷等 → 抛 `IllegalStateException`（**不降级**，暴露真实问题） |
| `SearchController.search()` | `EngineUnavailableException` | 仅此类降级 LIKE；其余异常不再捕获，冒泡到 `EncapsDataExceptionHandler` → 500 |

> 分类理由：**只有「引擎不可用」才是可预期的降级场景**（ES 临时抖动、索引被删、ES 重启）；
> 参数非法与解析缺陷属代码缺陷，降级成 LIKE 会把它们伪装成"正常的空结果/弱结果"，掩盖问题。

### 变更 2：`SearchController`

- `search()` 的 ES 调用传入 `tenantId`（租户隔离）。
- LIKE 降级路径补齐前端要的 12 个字段（新增 `likeItem()` 辅助方法）。
- **catch 范围由 `catch (Exception)` 收窄为 `catch (EngineUnavailableException)`**（见上方「catch 分层」）。
- **修复 `usedEs` 降级标记**：原实现进入 ES 分支即置 `usedEs = true`，降级后未改回，
  导致响应里 `engine` 仍报 `elasticsearch`，而实际数据来自 LIKE
  （`score` 是 LIKE 的固定 0.5，不是 ES 真实相关度）——前端会把它当成 ES 排序，语义错误。
  现于 catch 块中置 `usedEs = false`。
- **新增 `POST /api/v1/search/reindex`**（`@PreAuthorize("hasRole('SUPER_ADMIN')")`）：
  从 encaps-data **自己的 repository** 读资产/API/标准 → 逐条 `indexDoc`。
  `docId` 带来源前缀（`asset-`/`api-`/`standard-`）避免互相覆盖。
  不需要任何跨服务 HTTP 调用。

### 变更 3：`application.yml`

```yaml
app:
  elasticsearch:
    url: ${ELASTICSEARCH_URL:http://127.0.0.1:9201}
```

（放在 `app:` 下 2 空格缩进，与 `app.engine:` 同级。`app.engine.elasticsearch.endpoint`
保留原样——无读取方，留作兼容。）

### 变更 4：本地 compose override

- **共享 H2**：两个服务挂同一 named volume，`DB_URL` 统一为
  `jdbc:h2:file:/app/data/catalog-db;AUTO_SERVER=TRUE;DB_CLOSE_DELAY=-1;MODE=PostgreSQL`
  （`AUTO_SERVER=TRUE` 是 H2 官方多进程模式，项目里 stream-batch-scheduler 已在用）。
- **ES 地址用容器名** `http://elasticsearch-mcp:9200`（**不写死 IP**：实测 ES 容器
  重启后 IP 从 172.17.0.6 变成 172.17.0.5，写死必失效）。
- 需把 `elasticsearch-mcp` 接入 `integration_it-net`（`dev-stack-up.sh` 已自动做，
  只加网络不动用户容器本身）。

### 变更 5：测试

`ElasticsearchIndexerIkTest` 随 `search()` 签名变化更新为 4 参数（tenantId 传 null =
不做租户过滤），并把注释从"IK 分词"改为"standard 分词（ES 未装 IK 插件）"。

---

## 四、验证结果

### 静态与单元测试

`mvn test`（encaps-data 全量）：**102 用例 / 0 失败 / 0 错误 / 0 跳过**（9 个测试类）

### 真机（本地 Doris Lite + 本机 ES 8.14.1）

```
POST /api/v1/search/reindex  → 200 {"indexed":8,"index":"shuqing_catalog","tenantId":"platform-admin"}
POST /api/v1/search {"query":"订单"} → 200 engine=elasticsearch total=4
   asset-2 dwd_order_wide   score=0.1597
   asset-1 ods_orders       score=0.1597
   asset-5 dag-order-etl    score=0.1501
```

- `engine` 由 `like` 变为 **`elasticsearch`**，score 是真实相关度（不再是 LIKE 的固定 0.5）。
- ES 索引 `_count` = **8**；文档含 `tenantId=platform-admin`（租户隔离字段在索引里），
  `_id` 带 `asset-` 前缀（无覆盖冲突）。
- H2 共享生效：两个服务挂同一 volume `integration_catalog-h2`，reindex 能读到
  encaps-layer 写入的 5 资产 + 3 标准。

### 自愈验证（2026-12-01 补测）

初版实现里 `ensureIndex()` 带一个进程内永久短路标记（`indexEnsured`），一旦确认索引存在
就不再探测。**问题**：索引若被外部删除（运维手动删、重建索引、换 ES 实例），
服务不会重建索引 —— ES 8 会用 dynamic mapping 自动建出索引，但 `tenantId` 会退化成
`text` 而非我们声明的 `keyword`，**租户过滤随之失准**（term 查询作用在 text 字段上不精确）。
且这是**静默失准**：不报错，只是过滤边界变松。

改为**每次调用做一次轻量 HEAD 探测**（无状态、可自愈）后实测：

```
① 删索引    DELETE /shuqing_catalog → 200 {"acknowledged":true}     HEAD → 404
② 调 search → 服务日志: "ES 索引 shuqing_catalog 已创建（standard 分词）"
③ 重建后 mapping:
   {'tenantId':'keyword', 'name':'text', 'tags':'keyword',
    'createdAt':'date', 'docId':'keyword'}
④ reindex → indexed:8  →  search → engine=elasticsearch total=4
```

**第 ③ 条是本次改动的核心证据**：自动重建出来的 `tenantId` 仍是声明的 `keyword`，
而非 dynamic mapping 的 `text` —— 租户过滤不会因索引丢失而失准。

代价：每次 search 多一次 HEAD 请求（只回状态码、不回 body）。相比"永久失准"可接受。

### 降级路径实测（2026-12-01 补测）

构造「ES 可达但查询失败」的场景：把 `ELASTICSEARCH_URL` 指向 ES 的
`/_cluster/health`（真实端点，根路径 2xx → `isAvailable()` 为 true），
于是 HEAD 探测得 405、查询 POST 得 400 —— 正好落在**新建的 catch 分层**上。

```
WARN ElasticsearchIndexer - ensureIndex 探测失败: 405 Method Not Allowed on HEAD request ...
WARN SearchController     - ES 检索异常，回退 LIKE: ES 不可用: 400 Bad Request on POST request ...
```

两条路径的实测结果：

| 场景 | engine | total | score | 说明 |
|---|---|---|---|---|
| ES 可达但查询失败 | **`like`** | 4 | 0.5 | 走 catch 分支降级成功；`engine` 标记正确（未被误报成 elasticsearch） |
| ES 正常 | **`elasticsearch`** | 4 | 0.1597 | 真实 ES 相关度 |

> 降级场景下的 `engine=like` 是**修复后**的正确值：修复前 catch 块未把 `usedEs` 改回 false，
> 响应会误报 `engine=elasticsearch` 而实际数据来自 LIKE（`score=0.5` 的固定值）。
> 本次验证同时暴露并修掉了该问题。

### 回归

- LIKE 降级路径保留（ES 故障时 `search()` 抛异常 → SearchController catch → 回退 LIKE）。
- 其他引擎端点行为不变（Flink/Kafka/IoTDB 仍 503 优雅降级）。

---

## 五、遗留（已确认，本轮范围外）

1. **中文召回精度**：standard 分析器按单字切分，召回偏噪。安装 IK 插件后把 mapping
   切回 `ik_max_word`/`ik_smart` 即可（代码里已留注释说明）。
2. **`suggestions` 恒为空**：`SearchController` 里写死 `List.of()`，前端搜索建议框
   不会出现内容。
3. **ES 可用性有 10s 缓存**（`isAvailable()`）：ES 恢复后最多 10s 才切回 ES 路径。
4. **数据源登记指向内网被 SSRF 拦**：按设计工作，未动。
5. **共享 H2 的取舍**：两个服务共享全部 16 张表，encaps-data 的写入会出现在
   encaps-layer 的目录里 —— 本地演示可接受，生产不可。
6. **⚠️ 生产升级必须重建 ES 索引**：本变更给 ES 文档加了 `tenantId` 字段并按它做租户过滤，
   而**升级前建的索引里没有这个字段** —— `term` 过滤会把那些老文档全部滤掉，
   表现为"上线后检索结果突然变空"（不报错、静默降级）。
   升级步骤：先建新索引 → 全量 reindex → 切别名（或直接删旧索引重建 + 调
   `POST /api/v1/search/reindex`）。本机因索引是新建的，未触发此问题。
