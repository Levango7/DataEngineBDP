# ADR-DEPLOY-002：数据可靠性分级与容灾口径

> 版本：v1.0 ｜ 日期：2026-12-29 ｜ 状态：Proposed（待评审，未实施）
> 归属：部署设计线（deveco）｜ 范围：DataEngineBDP 本仓（维护模式内）
> 关联：`docs/PRODUCTION-READINESS.md`、`design/运维/灾备方案.md`、`design/deploy/charts/iceberg-rest/values.yaml`、`docs/STATUS.generated.md`、`docs/环境验证状态.md`
> 输入：外部湖仓部署蓝图的容灾结构（分层 RTO/RPO、切换/回切 Runbook、风险清单）。本 ADR **借结构，不借数值**。

---

## 1. 背景

- **可靠性口径缺失**：本仓没有定义“哪些数据丢了算事故、哪些可以重建、哪些是控制面状态”。PR-1（`docs/PRODUCTION-READINESS.md`）要求 P2（SLO / 容量 / 压测）、P3（HA / 恢复）、P4（数据生命周期），但 `docs/production-readiness.json` 的 `production_ready` 目前为**空**（0 个组件）。
- **已有“灾备设计”但数字不可用**：`design/运维/灾备方案.md` v1.1（2026-08-17）§1.4 写有“实测达标”，其依据 `tests/disaster-recovery/results/dr-report-20260817-194414.md` 的报告头部实测为 **`模式: simulate`**，正文为“模拟主库故障（单机环境，不真正停库）”“模拟主从切换… RTO=5021ms”“RPO=0ms（同步复制，无数据丢失）”。该报告不构成真实灾备切换的证据，不满足 PR-1 P3 的“带日期/路径的可验证证据”，不能把其中数字当作已证 RTO/RPO。
- **湖表目录默认是单点非持久**：`design/deploy/charts/iceberg-rest/values.yaml` 的 `catalog.uri` 默认为空（镜像内置 JdbcCatalog + 容器内 SQLite，注释实测“容器重启即丢表清单”），`catalogPersistence.enabled: false`，`replicaCount: 1`；多副本必须指向外部共享 JDBC（PostgreSQL / MySQL），否则表清单分叉。这意味着作为湖表 Catalog 的 `iceberg-rest` 当前默认不满足“控制面状态可恢复”。
- **数据面端到端未验证**：`docs/环境验证状态.md` 明确 `MySQL→Iceberg→Spark→Doris→BI` 端到端数据流仍为 ⏳ 未验证；四环境交付仅 1/4。
- **多集群路线已裁撤**：Karmada 控制面已于 2026-12-16 退役（`docs/karmada-federation.md`，台账 #90），跨集群/跨机房切换没有承载组件。
- **硬件约束**：当前可用资源有限，无法以真实双环境演练得到可信 RTO/RPO。

## 2. 决策：四类数据可靠性分级

每类数据的可丢失性不同，备份/恢复/HA 策略必须按类给出，而不是一刀切。

| 级别 | 定义 | 仓内落点（示例） | 丢失影响 | 最低要求（目标，非既成） |
| --- | --- | --- | --- | --- |
| SOT（源事实） | 丢失后不能从平台内其他位置重建 | 湖表数据（Iceberg 数据与快照，落对象存储 MinIO / Ceph / JuiceFS）；外部源系统数据 | 永久丢失或不可恢复 | 对象存储多副本或纠删码 + 快照/备份；本阶段只做单机房备份，不承诺跨机房 |
| CONTROL（控制面状态） | 丢了平台不可用，或表“消失”、无法找回定义 | 平台元数据库（encaps-layer / sql-gateway / rule-engine 已用 PostgreSQL 的证据）；Keycloak realm；APISIX 路由；`iceberg-rest` 的 Iceberg catalog 元数据；`hive-metastore`；调度与治理组件元数据 | 平台不可用、表清单丢失、租户与权限丢失 | 持久化到外部共享库（禁止默认容器内 SQLite 单点）；定期备份；恢复演练有证据 |
| DERIVED（可重建派生） | 可由 SOT 重算，但需要明确的重建路径与耗时预算 | 若某 OLAP 表、缓存（Redis）、检索索引（Elasticsearch）、向量集合（Milvus）、图索引（NebulaGraph）**被明确登记为从湖表派生** | 查询加速失效，可重建 | 必须先逐表/逐对象登记重建来源与重建脚本；**无登记则默认按不可重建对待** |
| TRANSIENT（瞬态） | 丢失只影响处理窗口或需重放 | Flink checkpoint / savepoint、Kafka 消息（retention 窗口内）、Spark 中间结果 / 事件日志 | 重放延迟，可能丢窗口 | checkpoint 与事件日志落共享对象存储桶；Kafka 副本与 `min.insync.replicas` 按 values 核实后登记；独立桶与生命周期 |

说明：

- **Doris 不做整体归类**：当前仓内没有“Doris 表只能是湖表派生物”的逐表声明（`tag-engine` 等存在 Doris 宽表用途），因此**默认不得假定可重建**；需 owner 按表登记为 DERIVED 后才适用重建策略。
- `iceberg-rest` 的 Catalog 元数据属 CONTROL，尚未满足上表“最低要求”，列入 §4 的 P0 待办。

## 3. RTO / RPO 口径（三级）

| 口径 | 定义 | 当前取值 / 状态 |
| --- | --- | --- |
| 已证口径 | 只承认非 `simulate`、带时间戳与可定位路径（最好绑定 commit / CI run）的演练或压测报告 | **本仓当前没有可对外承诺的 RTO / RPO 数值**（`production_ready` 为空，dr 报告为 simulate） |
| 目标口径 | 设计目标，引用时必须同时标注“目标、未验证” | 可引用 `design/运维/灾备方案.md` §1.2 的目标表（单节点故障 <30s、单机房故障 <4h 等），但**不得**写成达成 |
| 明确不承诺 | 现阶段不设计、不对外承诺 | 同城双活、跨机房切换、两地三中心、异地恢复时长（依据：Karmada 退役 + 硬件受限 + 无真机报告） |

引用纪律：任何文档或汇报引用 `design/运维/灾备方案.md` §1.4 的数字时，必须同时说明其来源报告 `模式: simulate` 且不满足 PR-1 P3；建议直接引用本 ADR 的“已证口径”结论。

## 4. 最小可靠闭环（P0，待排期，均为既有组件缺口修补）

以下事项均落在既有组件内、不新增 Chart / 组件，符合 `docs/维护模式口径说明.md` §2.2 的归类条件（仅本 ADR 记录，尚未实施）：

| # | 事项 | 验收（可证伪） |
| --- | --- | --- |
| 1 | `iceberg-rest` 元数据持久化：`catalog.uri` 指向外部 PostgreSQL（或 `catalogPersistence.enabled` + PVC）；在外部 JDBC 就绪前保持 `replicaCount: 1` | `helm template` 可见 `CATALOG_URI` 非空；Pod 重启后表清单仍在（真依赖测试或 k3s/kind 实测报告） |
| 2 | 元数据库备份与恢复演练由 `simulate` 升为 `real`（在 kind/k3s + PostgreSQL 上做 dump/restore，报告绑定时间戳与 commit） | 报告 `模式: real`；含备份、恢复、校验步骤与退出码；不得用 `simulate` 报告作为 PR-1 P3 证据 |
| 3 | Flink checkpoint / Spark 事件日志落共享对象存储桶，并与原始数据桶分离（生命周期、权限独立） | values 中路径指向共享桶；桶清单与生命周期规则可查 |
| 4 | `design/运维/灾备方案.md` 首部加订正横幅，指向本 ADR | 首部注记存在；正文不改写（保留历史） |

## 5. 与外部蓝图的关系（借与不借）

- **借**：分层 RTO/RPO 表结构；切换触发条件与“冻结 → 提升 → 恢复 → 校验 → 回切 → 复盘”的阶段划分；风险清单类别（脑裂、回切对账、checkpoint 位置、目录提升一致性）。
- **不借**：其 StarRocks“可重建派生物”断言（本仓是 Doris 且未逐表登记）；其“对象存储 EC 跨机房 0~15min 与整体 RPO ≤5min”互相矛盾的数值；其私有化环境下“20% → 100% 算力 30 分钟云上弹性扩容”；其“对象存储异步复制即容灾”（Iceberg 的 metadata / manifest / data 需按快照一致性校验，未来若做跨站复制必须按快照验证，不能默认 bucket 复制可用）。

## 6. 后果与边界

- 本 ADR 不修改 `STATUS.yaml`、`docs/production-readiness.json`、任何代码或 Chart；不宣称任何 SLO / RTO / RPO 达成。
- 跨机房/双机房方案必须在后续另立 ADR，并同时满足：台账 #90 复议、真实环境证据、PR-1 P3 门槛。
- 本 ADR 的“四类分级”是后续 PR-1 P3/P4 与备份策略的前置定义，后续补齐证据时直接引用本表。
