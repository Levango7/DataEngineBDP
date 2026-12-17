# PostgreSQL 链路验证报告（k3s / WSL2，B-2 / B-5）

> 日期：2026-12-18 ｜ 集群：WSL2 Ubuntu-24.04 内 k3s v1.37.2+k3s1（单节点 vanguardlea）
> 命名空间：`dataengine-staging`
> 结论：**核心 Java 服务在真实 PostgreSQL 16 上跑通**，B-5 的 PG 通路在**集群内**也得到验证（此前 B-5 用的是 docker-compose 泳道，本次换成 k3s 同命名空间部署）。

## 1. PG 部署

在 `dataengine-staging` 命名空间内部署真实 `postgres:16`（自建 Deployment/Service `postgresql:5432`，`local-path` 存储）：

- 凭据 Secret `pg-credentials`（user=it / password=it-test-password / db=catalog）
- 初始化脚本 ConfigMap `pg-init-b5`（`pg-init-b5.sql` 内容）：显式建 4 个独立 schema
  `encaps_layer` / `encaps_tenant` / `sql_gateway` / `rule_engine`
  （currentSchema 只是搜索路径，不自动建 schema，故必须显式建——与 tests/integration/pg-init-b5.sql 同口径）
- Pod 1/1 Running，`pg_isready` 探针通过

## 2. 服务切换到 PG

4 套 env values（staging + staging-{xinchuang,publiccloud,privatecloud}）的
encaps-layer / sql-gateway / rule-engine 增加 `DB_URL` / `DB_USERNAME` / `DB_PASSWORD` /
`DB_DRIVER` / `DB_DIALECT`，指向集群内 `postgresql:5432`：

| 服务 | DB_URL |
|---|---|
| encaps-layer | `jdbc:postgresql://postgresql:5432/catalog?currentSchema=encaps_layer` |
| sql-gateway | `jdbc:postgresql://postgresql:5432/catalog?currentSchema=sql_gateway` |
| rule-engine | `jdbc:postgresql://postgresql:5432/catalog?currentSchema=rule_engine` |

启动后 `kubectl exec` 检查容器内 `DB_URL` 环境变量确为上述 PG URL（非 H2 默认值），且 `./data` 下无 H2 文件（无静默回退）。

## 3. 验证结果

### 3.1 建表（绕过 API，直接查 PG）

```
table_schema | count
encaps_layer | 18
rule_engine  | 1
sql_gateway  | 5
```

建在各自的 schema 内（不是 H2）：encaps_layer.api_definition/tenants/datasource…、
rule_engine.rules、sql_gateway.route_rules/virtual_table_definitions…

### 3.2 业务写→读回（API）

- `POST /api/v1/tenants` → **201**（创建租户 `pg-k3s-probe-1797540103`，id=1）
- `GET /api/v1/tenants` → **200**，列表包含刚创建的租户

### 3.3 独立举证（绕过 API 查库）

```
id | name | display_name | status | created_at
1  | pg-k3s-probe-1797540103 | k3s PG probe | ACTIVE | 2026-12-17 20:41:48.171838
```

行真实落在 `encaps_layer.tenants`。

### 3.4 服务健康

port-forward 后 `/api/v1/health` 全部 **200**：
catalog 200、encaps-layer 200、sql-gateway 200、rule-engine 200。

### 3.5 部署就绪

| Deployment | READY |
|---|---|
| catalog | 2/2 |
| encaps-layer | 2/2 |
| rule-engine | 2/2 |
| sql-gateway | 2/2 |
| postgresql | 1/1 |

## 4. 本轮为打通 PG 链路做的修复

| # | 现象 | 根因 | 处置 |
|---|---|---|---|
| 1 | sql-gateway/rule-engine 启动 ~60s+ 后被 liveness 掐死（旧 encaps-layer 同型） | chart 只有 liveness，无 startupProbe；JVM 启动 60s+，`initialDelay 30s + period 10s × failureThreshold 3 ≈ 60s` 判死 | 给 **sql-gateway / rule-engine chart 模板加 `startupProbe`**（chart 默认 disabled，4 套 env values 里 `probes.startup.enabled: true`）；encaps-layer 上一轮已开 |
| 2 | PG 连不上 / 起不来 | 此前无 PG 服务，DB_URL 缺省走 H2 | 部署 postgres:16 + 4 套 env values 注入 `DB_URL` 等 PG 参数（各独立 schema） |

## 5. 边界（如实说明）

- 仍为 x86_64 WSL2 k3s 自建集群，**不是信创真机**（无鲲鹏/国产 OS/国密证书/TLCP）。
- PG 用的是空 emptyDir（非持久卷），重启后数据丢失；本次验证的是链路连通与写读，不是持久化可靠性。
- 其余数据组件（doris/flink/kafka/spark/superset/trino）本次未部署，未验证 PG→Doris/Trino 等下游链路。
