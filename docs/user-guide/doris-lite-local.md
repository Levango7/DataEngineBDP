# 轻量 Doris 本地实测环境（Windows + Docker Desktop / WSL2）

## 用途

- 验证 sql-gateway → Doris 查询链路（JDBC 真实提交）
- 验证 Doris 真实扫描字节采集（audit_log 指纹匹配，DorisScanStatsClient）
- 统一运维台 / 成本计费联调

## 一键启动（推荐）

```bash
bash scripts/doris-lite-up.sh
```

脚本幂等，按顺序完成：WSL2 内核参数 → 起 FE/BE → 等 BE 注册 → 开启审计插件
→ **修复 audit_log 分区** → 建测试表 → 触发查询并等待审计落盘校验 `scan_bytes`。

成功输出：

```
=== Doris Lite 就绪 ===
  FE MySQL 协议 : localhost:18030  (容器 9030)
  FE HTTP / UI  : http://localhost:18031
  测试表        : sq_test.scan_bytes_probe
```

---

## ⚠️ 三个必踩的坑

### 坑 1：WSL2 内核参数（BE 反复重启）

Doris BE 的 `start_be.sh` 在 `vm.max_map_count < 2000000` 或 swap 未关时**直接退出**，
容器表现为每 15 秒重启一次（`Exited(0)`），且不产生任何日志。

```bash
# 每次 Docker Desktop 启动后都要执行 —— docker-desktop 发行版重启会重置这两个值
wsl -d docker-desktop -u root -- sysctl -w vm.max_map_count=2000000
wsl -d docker-desktop -u root -- sysctl -w vm.swappiness=0
```

排查要点：`docker logs` 里只有 "Ready to start BE！" 就没有下文，说明是启动脚本的前置
检查拦下了，不是 BE 进程崩溃。

### 坑 2：audit_log 表没有分区 → 扫描字节永远采集不到（**最隐蔽**）

`__internal_schema.audit_log` 是内置动态分区表，且 `create_history_partition=false`。
全新容器里它**一个分区都没有**，导致审计 stream load 全部 ABORTED：

```
data cannot be inserted into table with empty partition.
Use `SHOW PARTITIONS FROM audit_log` to see the currently partitions of this table.
```

表现极具迷惑性：**查询本身完全正常**（能查出数据、能建表写入），
只有 `scan_bytes` 永远是 `null` / `0` → 计费永远回退估算 `est=true`。

**修复**（动态分区表禁止手工 ADD PARTITION，必须先关动态分区）：

```bash
docker exec sq-doris-lite-fe mysql -uroot -P9030 -h127.0.0.1 -e \
  'ALTER TABLE __internal_schema.audit_log SET ("dynamic_partition.enable" = "false");
   ALTER TABLE __internal_schema.audit_log ADD PARTITION p20261130 VALUES LESS THAN ("2026-12-01");
   ALTER TABLE __internal_schema.audit_log ADD PARTITION p20261201 VALUES LESS THAN ("2026-12-02");
   ALTER TABLE __internal_schema.audit_log ADD PARTITION p20270101 VALUES LESS THAN ("2027-01-01");'
```

语法注记：Doris 2.1.7 的 `ADD PARTITION` 只接受 `VALUES LESS THAN ("...")`，
文档里的 `VALUES [("a"), ("b"))]` 写法会报 `Syntax error`。

### 坑 3：两个 Doris 配置键不是同一个东西

sql-gateway 里有**两个**独立的 Doris 地址配置，只设一个会导致"看起来配了但没生效"：

| 配置键 | 用途 | 读取位置 |
|---|---|---|
| `sql-gateway.backends.doris.url` | **查询代理**（BackendProxyService 真正连的地方） | `application.yml` `app.backend` 之外的独立前缀 |
| `app.backend.doris.url` | **扫描字节采集**（DorisScanStatsClient） | 只有 `@Value` 默认值，application.yml 里没定义 |

只传 `--app.backend.doris.url=http://localhost:18030` 时，代理仍会去连默认的
`http://doris-fe-service:9030`（K8s 内部 DNS）→ `Communications link failure`。
**正确做法是用环境变量 `DORIS_URL` 同时喂两者**（两个键的默认值都引用了它）。

---

## 镜像与编排

编排文件：`design/deploy/dev/docker-compose-doris-lite.yml`（1 FE + 1 BE，Doris 2.1.7，FE 堆 1G）

| 端口 | 容器端口 | 用途 |
|---|---|---|
| 18030 | 9030 | FE MySQL 协议（JDBC/ODBC，Doris 对外服务口） |
| 18031 | 8030 | FE HTTP / Web UI / `/api/health` |
| 18032 | 8040 | BE HTTP（查询 profile） |
| 18035 | 9010 | FE edit_log |
| 18050 | 9050 | FE heartbeat（BE 心跳注册必需） |

BE 需要 `cap_add: [SYS_RESOURCE, SYS_ADMIN]` + `privileged: true`（容器内 `swapoff -a`）
以及宿主机侧的 `vm.max_map_count`。

---

## 验证链路

```bash
# 1. 健康（online_backend_num 必须 >= 1，否则建表会报 replication num 不足）
curl -s http://localhost:18031/api/health
# {"data":{"online_backend_num":1,"total_backend_num":1}}

# 2. 建表 + 查询
docker exec sq-doris-lite-fe mysql -uroot -P9030 -h127.0.0.1 \
  -e "SELECT * FROM sq_test.scan_bytes_probe;"

# 3. 扫描字节（审计异步批写，需等 2~3 分钟才可见）
docker exec sq-doris-lite-fe mysql -uroot -P9030 -h127.0.0.1 \
  -e "SELECT scan_bytes FROM __internal_schema.audit_log WHERE is_query=1 AND stmt LIKE 'SELECT city%' ORDER BY time DESC LIMIT 1;"
# 期望：scan_bytes=122880（真实扫描字节，供计费 est=false）
```

---

## sql-gateway 侧接入

```bash
DORIS_URL=http://localhost:18030 DORIS_USERNAME=root \
java -jar platform/sql-gateway/target/sql-gateway-0.1.0-exec.jar \
  --server.port=8081 \
  --app.backend.doris.scan-stats-enabled=true \
  --app.security.jwt.secret="<32字节以上>"
```

启动日志确认两处都指向本地：

```
BackendProxyService 初始化完成: trinoUrl=http://trino-service:8080 dorisUrl=http://localhost:18030
DorisScanStatsClient 初始化: jdbc=jdbc:mysql://localhost:18030, enabled=true
```

调用（需 JWT，`iss=shuqing-bigdata`、带 `tenantId` claim）：

```bash
curl -X POST http://localhost:8081/api/v1/sql/execute \
  -H "Authorization: Bearer $TOKEN" -H "X-Tenant-Id: 1" \
  -H "Content-Type: application/json" \
  -d '{"sql":"SELECT city, amount FROM sq_test.scan_bytes_probe WHERE amount > 50 ORDER BY amount DESC","engine":"doris","tenantId":"1"}'
```

---

## 🔴 实测结论：扫描字节采集在同步链路上不可用

2026-12-01 在本机（Windows + Docker Desktop 29.9.3 + Doris 2.1.7）实测，
sql-gateway → Doris 全链路查询**成功**（`status=SUCCESS`，数据正确返回），
但 `DorisScanStatsClient.fetchScanBytes()` 的时序假设不成立：

| 场景 | 计量结果 | 原因 |
|---|---|---|
| 全新 SQL 首次执行 | `bytes=4400000, estimated=true` | Doris 审计**异步批写**，查询返回后立即查 audit_log 必然 miss |
| 同一 SQL 立即重跑 | `bytes=2310000, estimated=true` | 审计尚未刷入，仍 miss |
| 同一 SQL 隔 3 分钟重跑 | `bytes=61440, estimated=false` | 命中了**上一次**执行的审计记录，不是本次 |

两个后果：

1. **首次执行必然回退估算**（`est=true`），真实扫描字节拿不到。
2. **重复 SQL 会误命中历史记录**，把上一次查询的 `scan_bytes` 记到本次账上（归属错配）。

实测审计落盘延迟：**2~3 分钟**（`audit_plugin_max_batch_interval_sec=60`，但 FE 的
AuditLoader 实际按批次刷入，观察到的可见延迟明显大于配置值）。

**根因**：同步查询链路依赖异步审计日志，二者时间尺度不匹配。指纹匹配也未绑定
本次 `queryId`，无法区分同 SQL 的多次执行。

**修复方向**（择一）：

- 改用 Doris 的 `EXPLAIN`/`query profile` 同步获取扫描字节（需确认 2.1 可用性）；
- 计量改为**异步补账**：先按估算入账，审计落盘后由后台任务回填真实值并打补丁；
- 若必须同步，则在查询后阻塞等待审计（不可接受，延迟 2~3 分钟）。

---

## 故障排查

| 症状 | 原因 | 处理 |
|------|------|------|
| BE 容器 Exited(0) 每 15s 重启 | max_map_count 不足 / swap 未关 | 见坑 1，执行 sysctl 修复后重启 BE |
| `Please disable swap memory` | swappiness 未归零 | `sysctl -w vm.swappiness=0` |
| `replication num ... available backend num is 0` | BE 未注册到 FE | 等 `online_backend_num >= 1` 再建表 |
| `data cannot be inserted into table with empty partition` | audit_log 无分区 | 见坑 2 |
| `Communications link failure`（走 sql-gateway） | 配置键搞错，见坑 3 | 用环境变量 `DORIS_URL` |
| 查询正常但 scan_bytes 恒为 0/null | 审计插件未开或审计未落盘 | 查 `SHOW VARIABLES LIKE '%audit%'` + 等 2~3 分钟 |
| BE 心跳 Connection refused | 容器 IP 变化 | compose 已用固定 IP；改动后重建 BE |
