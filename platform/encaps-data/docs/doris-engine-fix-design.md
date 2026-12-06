# 设计方案：encaps-data Doris 引擎能力修复

> 变更目标：让 `/api/v1/doris/*` 端点在真实 Doris 集群上**完整可用**（含节点列表），
> 并让 `app.engine.*` 配置**真正生效**（当前是死配置）。
> 日期：2026-12-01　范围：2 个文件（+1 个新增测试）

---

## 现状（已实测，非推断）

### 问题 1：配置键错位 —— `app.engine.*` 是死配置

`platform/encaps-data/src/main/resources/application.yml` 配置的键
与各 Client 代码里 `@Value` 读取的键**无一匹配**：

| 引擎 | yml 里配的键 | 代码实际 `@Value` 读取的键 | 结果 |
|---|---|---|---|
| doris | `app.engine.doris.endpoint` | `app.engine.doris.fe-http-url` / `fe-jdbc-url` / `username` / `password` / `driver-class` | 全不匹配 |
| flink | `app.engine.flink.endpoint` | `app.engine.flink.rest-url` | 不匹配 |
| iotdb | `app.engine.iotdb.endpoint` | `app.engine.iotdb.jdbc-url` / `username` / `password` / `driver-class` | 不匹配 |
| kafka | `app.engine.kafka.bootstrap-servers` | 由 Controller 以方法参数传入（需单独确认） | 待核 |
| elasticsearch | `app.engine.elasticsearch.endpoint` | 未见对应 Client | 待核 |

后果：所有引擎 Client 永远拿到 `@Value` 里写死的默认值
（`http://localhost:8030` / `jdbc:mysql://localhost:9030` / `http://localhost:8081` …），
**设 `DORIS_ENDPOINT` 环境变量完全无效**。实测表现为 `/api/v1/doris/*` 返回 503。

补充事实：`design/deploy/charts/encaps-data/` 下**没有任何 `app.engine` 配置**
（grep 无命中）——即生产环境同样全靠默认值，K8s 部署侧没有覆盖过这些键。

### 问题 2：`DorisClient.listNodes` 解析格式不匹配

实现（`DorisClient.java:100-111`）用 HTTP 拉 `/api/show_proc?path=/frontends`，
然后按 `data.rows` + `data.column_names` 取值。

实测 Doris 2.1.7 的真实行为：

| 调用方式 | 返回 |
|---|---|
| `GET /api/show_proc?path=/frontends`（当前实现） | `data` 是**字符串**（文本表格），非 JSON 结构 → 解析不到行/列名 |
| `GET /api/show_proc?path=/frontends&format=json` | `data` 是**行数组、无列名**；且返回 **401 Unauthorized**（需 Basic Auth） |
| MySQL 协议 `SHOW PROC '/frontends'` | **标准结果集**，列名齐全：`Name, Host, EditLogPort, HttpPort, QueryPort, RpcPort, ArrowFlightSqlPort, Role, IsMaster, ClusterId, Join, Alive, ReplayedJournalId, LastStartTime, LastHeartbeat, IsHelper, ErrMsg, Version, CurrentConnected` |

即：**只有 JDBC（MySQL 协议）路线能同时拿到行和列名**。

### 问题 3：`mysql-connector-j` 依赖缺失（已修）

`DorisClient` 用 `DriverManager.getConnection(...)`，但 `platform/encaps-data/pom.xml`
依赖清单里没有 `mysql-connector-j` → `/doris/tables`、`/doris/query` 报
"Doris JDBC 驱动缺失: com.mysql.cj.jdbc.Driver"。
**本轮已在 pom 补上并重建镜像验证通过**（`/doris/databases` 返回真实库列表、
`/doris/tables` 返回真实表名）。

---

## 变更设计

### 变更 1：`application.yml` —— 配置键对齐

把 `app.engine` 下各块改成代码真实读取的键，保留环境变量占位与默认值：

```yaml
  engine:
    doris:
      fe-http-url: ${DORIS_HTTP_ENDPOINT:http://localhost:8030}
      fe-jdbc-url:  ${DORIS_JDBC_URL:jdbc:mysql://localhost:9030}
      username:      ${DORIS_USERNAME:root}
      password:      ${DORIS_PASSWORD:}
      driver-class:  ${DORIS_DRIVER_CLASS:com.mysql.cj.jdbc.Driver}
    flink:
      rest-url: ${FLINK_ENDPOINT:http://localhost:8081}
    iotdb:
      jdbc-url:     ${IOTDB_ENDPOINT:localhost:6667}
      username:     ${IOTDB_USERNAME:root}
      password:     ${IOTDB_PASSWORD:}
      driver-class: ${IOTDB_DRIVER_CLASS:org.apache.iotdb.jdbc.IoTDBDriver}
    kafka:
      bootstrap-servers: ${KAFKA_BOOTSTRAP_SERVERS:localhost:9092}
    elasticsearch:
      endpoint: ${ELASTICSEARCH_ENDPOINT:http://localhost:9200}
```

**为何改 yml 而非改代码 @Value**：

- yml 里的 `endpoint` 是**无人读取的死配置**，chart 也没覆盖 → 改 yml 只是让已有配置位变成有效的，不会破坏任何现有部署
- 改代码加回退链（`${a:${b:default}}`）会让 5 个引擎 × 5 个键的默认值散落在两处，更难维护

**兼容性**：`DORIS_ENDPOINT` 这个旧环境变量名会失效（改名 `DORIS_HTTP_ENDPOINT` / `DORIS_JDBC_URL`）。
处理方式：保留 `DORIS_ENDPOINT` 作为 `DORIS_HTTP_ENDPOINT` 的回退
`${DORIS_HTTP_ENDPOINT:${DORIS_ENDPOINT:http://localhost:8030}}`，
避免打断可能存在的外部部署脚本。

### 变更 2：`DorisClient.listNodes` —— 改用 JDBC 执行 `SHOW PROC`

```
listNodes(tenantId)
  └─ queryProc("/frontends", "FE")   ┐
  └─ queryProc("/backends",  "BE")   ┘→ 改为 queryProcViaJdbc()
```

`queryProcViaJdbc(String procPath)` 实现要点：

1. **路径白名单**：`procPath` 只允许 `/frontends`、`/backends` 两个常量，
   非白名单直接抛 `EngineUnavailableException`。
   —— 因为 `SHOW PROC '<path>'` 是拼接语句，必须杜绝路径注入
   （虽然当前只有两个内部常量，但白名单是纵深防御，避免将来被外部参数污染）。
2. 用 `PreparedStatement`？—— `SHOW PROC` 不支持占位符（它是 DDL 风格命令），
   因此**不能**用 PreparedStatement 绑定路径。改用**白名单校验 + 字符串拼接**，
   并在拼接前做严格等值匹配，确保最终 SQL 形如 `SHOW PROC '/frontends'`。
3. 复用已有的 `openConnection()`（已含 `JDBC_QUERY_TIMEOUT_SECONDS=30` 超时）。
4. 列名取自 `ResultSetMetaData.getColumnLabel(i)`；值按列类型取
   （字符串列用 `getString`，数值列用 `getObject` 保型）。
5. 保持返回结构与现有 HTTP 版一致：`List<Map<String,Object>>`，
   key 为列名（小驼峰化保持与前端兼容 —— 需核对前端是否依赖具体 key）。
6. **删除** `feHttpUrl` 字段、`getJson()` 方法与相关 import
   （HTTP 路径在 listNodes 里已无其他调用点，实测 `getJson` 仅被 `queryProc` 调用）。
   —— `fe-http-url` 配置项若确认无其他用途，一并移除；保留亦可（见"待确认"）。

### 变更 3：本地联调覆盖同步调整

`tests/integration/docker-compose.local-doris.yml` 目前用
`SPRING_APPLICATION_JSON` 注入 `app.engine.doris.fe-http-url` / `fe-jdbc-url`。
变更 1 生效后 yml 本身就能配对，该 JSON 注入可**简化为只保留必要项**，
或直接改为用 `DORIS_JDBC_URL` / `DORIS_HTTP_ENDPOINT` 环境变量（更干净）。
（本轮先保留 SPRING_APPLICATION_JSON 形式以确保行为确定，验证通过后再择机简化。）

---

## 验证计划

1. **单元测试不回归**：`mvn -pl platform/encaps-data test`（现有 `DorisControllerTest`
   mock 的是 `DorisClient` 本身，理论上不受内部实现变更影响）
2. **真机联调**（本地 Doris Lite 已在跑）：
   - `/api/v1/doris/nodes` → 返回 FE/BE 节点列表，**含 `Alive=true` 等字段**
   - `/api/v1/doris/databases` → 返回真实库列表
   - `/api/v1/doris/tables?database=sq_test` → 返回真实表名
   - `/api/v1/doris/query` → 执行一条 SELECT 成功
   - 前端 `/engine/doris` 页能看到节点与库表
3. **配置生效验证**：容器内 `env | grep DORIS` + 日志确认读到的 jdbc-url 是注入值
   而非默认值
4. **回归检查**：`/api/v1/flink/jobs` 等其他引擎端点的行为不变（仍应优雅降级 503，
   不因本次改动变成 500）

---

## 明确不做的事

- 不改 SSRF 防护策略（数据源登记指向内网被拦是**按设计**的正确行为）
- 不改 `DorisController` 的接口契约（前端已在用）
- 不动 `tests/integration/docker-compose.yml`（CI 门禁用）
- 不引入新依赖（`mysql-connector-j` 上一轮已加）

## 待确认（审核时重点看）

1. `listNodes` 返回 Map 的 key 命名：现有 HTTP 版是从 `column_names` 取的**原始大写列名**
   （如 `Name`/`Host`/`Alive`），改 JDBC 后是否需要小驼峰化？
   → **需核对前端 `EngDoris.vue` 实际读了哪些 key**，若前端按大写原名取值则**不能**改命名。
2. `app.engine.kafka.bootstrap-servers` 与 `elasticsearch.endpoint` 是否真的无人读取
   （需 grep KafkaController / ES Client 确认），确认后再决定 yml 是否改动它们。
3. `fe-http-url` 在 listNodes 改 JDBC 后是否彻底无人使用。

---

## 实施结果（2026-12-01）

## 子代理审核结论与处置

方案送审后被判定为「需修改后可实施」，3 个 P0 全部成立并已处置：

| P0 | 审核意见（已独立复核） | 处置 |
|---|---|---|
| 前端契约映射缺失 | 方案只说「按列名取」，但前端 `DorisNode`（`frontend/src/api/engine.ts:637`）要求 `host/port/role/status/cpuUsage/memUsage/diskUsage/alive`，而 Doris 原始列是 `Host/QueryPort/Role(FOLLOWER)/Alive/UsedPct` 等，**BE 甚至没有 Name/Role 列** | 新增显式映射层 `toDorisNode()`，只构造前端需要的 8 个 key，不透传原始列 |
| `SHOW PROC` 前提断言错误 | `prepareStatement("SHOW PROC ?")` + 绑定参数实测可用，方案称「不支持占位符」不成立 | 改用 **`SHOW FRONTENDS` / `SHOW BACKENDS`**（无参常量），零拼接零注入面，也不受 `useServerPrepStmts` 影响 |
| IoTDB 503→500 回归 | yml 键名一旦生效，`jdbc-url` 缺 `jdbc:iotdb://` 前缀会抛裸 SQLException 落到 500 | 复核后确认 `platform/encaps-data/pom.xml` **无 iotdb 驱动依赖**（`ensureDriver()` 必抛 ClassNotFound → 503），且新默认值与代码默认值逐字一致，行为零变化 |

另采纳：`DORIS_JDBC_URL` 与 `platform/tag-engine/src/main/resources/application.yml:73` **撞名** → encaps-data 改用 `ENCAPS_DORIS_*` 前缀。

## 实际改动（4 个文件 + 1 个新增）

| 文件 | 改动 |
|---|---|
| `platform/encaps-data/src/main/java/.../DorisClient.java` | `queryProc`（HTTP `/api/show_proc`）→ `queryNodes`（JDBC `SHOW FRONTENDS`/`SHOW BACKENDS`）；新增 `toDorisNode`/`resolvePort`/`resolveDiskUsage`/`getStringOrNull` 映射与容错；**删除** `feHttpUrl`、`getJson()` 及 HTTP 相关 import |
| `platform/encaps-data/src/main/resources/application.yml` | `app.engine.*` 键名对齐代码（doris: `fe-jdbc-url`/`username`/`password`/`driver-class`；flink: `rest-url`；iotdb: `jdbc-url`+凭证）；默认值与代码 @Value 默认值逐字一致，行为不变 |
| `platform/encaps-data/src/test/java/.../DorisClientTest.java` | **新增**：6 个用例覆盖 FE/BE 映射、alive/dead/decommission 归一、UsedPct→diskUsage、缺列容错、端口非数字回退 |
| `tests/integration/docker-compose.local-doris.yml` | 改用代码真正读取的 env 名（`ENCAPS_DORIS_JDBC_URL`），去掉 SPRING_APPLICATION_JSON 绕行 |

### 映射规则

| 前端字段 | FE（SHOW FRONTENDS） | BE（SHOW BACKENDS） |
|---|---|---|
| host | `Host` | `Host` |
| port | `QueryPort`(9030)，回退 `HttpPort` | `BePort`(9060)，回退 `HttpPort` |
| role | 常量 `FE`（Doris 的 Role 列值是 FOLLOWER/LEADER） | 常量 `BE` |
| status | `Alive`→alive/dead | `Alive`→alive/dead；`SystemDecommissioned=true`→decommission |
| cpuUsage / memUsage | 0（Doris 不提供，前端按 number 渲染进度条） | 0 |
| diskUsage | null（前端 `!= null` 判断后显示 `--`） | `UsedPct`("12.74 %")→12.74 |
| alive | boolean | boolean |

## 验证

### 静态与单元测试

- `mvn compile`：通过
- `DorisClientTest`：6 用例 / 0 失败 / 0 跳过
- `mvn test`（encaps-data 全量）：**102 用例 / 0 失败 / 0 错误 / 0 跳过**（9 个测试类）

### 真机联调（本地 Doris Lite 2.1.7，经前端代理 5173 → encaps-data:18104 → JDBC → sq-doris-lite-fe:9030）

`GET /api/v1/doris/nodes` → HTTP 200：

```json
[
  {"host":"172.31.88.2","port":9030,"role":"FE","status":"alive",
   "cpuUsage":0,"memUsage":0,"diskUsage":null,"alive":true},
  {"host":"172.31.88.3","port":9060,"role":"BE","status":"alive",
   "cpuUsage":0,"memUsage":0,"diskUsage":12.81,"alive":true}
]
```

契约校验：必需字段齐备、`role ∈ {FE,BE}`、`status ∈ {alive,dead}`、
`alive` 为 **boolean**（不是字符串 `"true"`）、`port` 为 **int**。

其余端点：

| 端点 | 结果 |
|---|---|
| `GET /api/v1/doris/databases` | 200 → `["__internal_schema","information_schema","mysql","sq_test","test_db"]` |
| `GET /api/v1/doris/tables?database=sq_test` | 200 → `["scan_bytes_probe"]` |
| `POST /api/v1/doris/query` | 200 → 9 行真实数据 |
| `GET /api/v1/flink/jobs` | 503 优雅降级（本机未部署 Flink）**无回归** |
| `GET /api/v1/kafka/{id}/brokers` | 503 优雅降级 **无回归** |
| `GET /api/v1/iotdb/{id}/storage-groups` | 503 优雅降级 **无回归** |

### 遗留（本次范围外，已确认但不修）

1. ES 检索仍 500：真正生效的键是 `app.elasticsearch.url`
   （`ElasticsearchIndexer.java:50`，默认 `http://127.0.0.1:9201`），yml 中不存在该键。
2. 节点 CPU/内存恒为 0：Doris 的 SHOW 输出不提供资源占用率，属数据源限制。
3. 前端 10 秒轮询（`EngDoris.vue:441`）会让 FE/BE 各新建一条 JDBC 连接，
   功能正常但存在连接 churn。
4. 数据源登记指向内网被 SSRF 拦截 —— 按设计工作，不改。
