# 采集层选型矩阵与三工程问题

> 版本 v1.0 · 2026-12-09 · Qoder
> 背景：通用数据平台设计把采集层按「时效性 × 源类型」矩阵选型，并要求采集层提前解决三个工程问题（背压 / Schema 演进 / 幂等 Exactly-Once）。本文件把该口径落到本产品（DataEngineBDP）的实际组件与配置，作为交付与评审依据。

## 1. 选型矩阵（时效性 × 源类型）

| 源类型 | 实时（CDC/流） | 批量（T+1/全量） | 本产品落点 |
| --- | --- | --- | --- |
| 关系型 DB | Flink CDC（首选） | SeaTunnel / DataX | `platform/flink-cdc`（库形态）；SeaTunnel 为部署 Chart |
| 日志/网关 | Filebeat / Vector → Kafka | — | 外部 agent + `kafka` Chart |
| 埋点/事件 | SDK → Kafka | — | `kafka` Chart + Schema Registry |
| IoT/时序 | MQTT/HTTP → Kafka | — | `kafka` Chart + IoTDB（L2.9） |
| 第三方 API | 定时拉取 → 对象存储 | 定时拉取 → 对象存储 | `batch-pipeline` / 行业模板 DAG |
| 文件/非结构化 | 直传对象存储 + 元数据注册 | 同左 | `storage-io` + `catalog` |

**Kafka 角色**：解耦、削峰、Schema 管控的缓冲区，**不是长期存储**；文件/非结构化不经过 Kafka，避免大文件堵死消息总线。

## 2. 三个工程问题（采集层必须提前解决）

| 问题 | 判据 | 本产品落点 | 门禁 |
| --- | --- | --- | --- |
| 背压 | 采集端按 Kafka 消费能力动态调整发送速率；checkpoint 间隔配置 | Flink CDC `job.checkpointIntervalMs` | `scripts/check-ingestion-contract.py` C1 |
| Schema 演进 | Avro/Protobuf + Schema Registry，上游加列/改类型下游平滑适配 | `schemaRegistry.compatibility`（BACKWARD/FORWARD/FULL） | 同上 C2 |
| 幂等 / Exactly-Once | Kafka 事务或写入端幂等，故障恢复不丢不重 | sink `deliveryGuarantee=EXACTLY_ONCE` + `transactionalIdPrefix` + `enable.idempotence` | 同上 C3 |

## 3. 采集模板清单

`platform/flink-cdc/src/main/resources/` 下四个模板均已通过三契约门禁：

- `cdc-mysql-template.yaml`
- `cdc-oracle-template.yaml`
- `cdc-postgres-template.yaml`
- `cdc-kafka-template.yaml`

门禁命令：`python3 scripts/check-ingestion-contract.py`（`--self-test` 离线自测）。接入 `ci.yml` 的 `bash-check` 作业。

## 4. 边界（如实登记）

- 本矩阵是**选型与契约口径**，不替代各源真实环境联调（Oracle LogMiner、PG logical slot、MySQL binlog 权限需目标环境验证）。
- 三契约门禁只覆盖 Flink CDC 模板；日志/IoT/第三方 API 采集的契约门禁属后续扩面。
- 不宣称生产采集合规或端到端 exactly-once 已在真实环境实测。
