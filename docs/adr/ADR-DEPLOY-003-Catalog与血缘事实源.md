# ADR-DEPLOY-003：Catalog 与血缘的事实源裁决

> 版本：v1.0 ｜ 日期：2026-12-29 ｜ 状态：Proposed（待评审，未实施）
> 归属：部署设计线（deveco）｜ 范围：DataEngineBDP 本仓（维护模式内）
> 关联：`docs/STATUS.generated.md`、`docs/architecture.md`、`docs/adr/ADR-DEPLOY-002-数据可靠性分级与容灾口径.md`
> 输入：外部湖仓蓝图同时引入 HMS + Gravitino + Nessie 三 Catalog、DataHub 与 Ranger，并把“写 Catalog / 打 label”当作自动血缘。本 ADR 对此做反面校验并裁决本仓事实源。

---

## 1. 背景

本仓与“目录 / 元数据 / 血缘”相关的既有组件（以 `STATUS.yaml` 与源码目录为准）：

- `iceberg-rest` Chart：湖表 Iceberg REST Catalog（JdbcCatalog 后端；默认容器内 SQLite 且单副本，可靠性问题见 ADR-DEPLOY-002）。
- `hive-metastore` Chart：Hive 兼容元数据服务。
- `platform/catalog`（Go，B0 verified）：资产目录 / 数据地图 API；`known_gaps` 写明“Elasticsearch 倒排检索加速未接入；生产规模、高可用未验证”。
- `platform/governance/metadata-collector`：多源采集器（类名可见 JDBC / Doris / Hive / Iceberg REST / Kafka / 文件系统采集器），属 `governance` 组件（B0 partial，c3 统一 down 不成立）。
- `platform/governance/lineage-analyzer`：表级 / 列级血缘、OpenLineage 事件接入、NebulaGraph 图存储（可降级为内存图）。
- `platform/governance/real-time-pipeline` 与 `platform/batch-pipeline`：前者有实时血缘解析与摄入，后者产出 OpenLineage v1 事件（可 HTTP 上报至 `lineage-analyzer`）。
- `platform/rule-engine`：质量规则的单一事实源（`batch-pipeline` 是批量执行方言，`dqctl` 为 CLI）。

外部蓝图的做法会带来**多事实源与重复建设**：三套 Catalog（HMS / Gravitino / Nessie）并存、DataHub 与现有 `catalog` 重叠、Ranger 与 `rule-engine` 重叠；并且“在调度对象上打 label / 写 Catalog 即自动生成血缘”并不是血缘采集机制（需要 OpenLineage 或 SQL 解析事件）。同时，维护模式禁止新增组件（`docs/维护模式口径说明.md` §2.1、`docs/surface-budget.json`）。

## 2. 决策：事实源裁决

| 关注对象 | 唯一事实源（SoT） | 消费 / 派生面 | 边界（禁止） |
| --- | --- | --- | --- |
| 湖表元数据（表 / 分区 / 快照） | `iceberg-rest`（Iceberg REST Catalog） | Trino、Spark、Flink 等经 REST 访问；`metadata-collector` 采集进资产目录 | HMS 不作为湖表权威；不引入 Gravitino / Nessie |
| Hive 兼容表 | `hive-metastore`（legacy 兼容） | Hive 兼容场景 | 不扩新职责，不接湖表权威 |
| 资产目录 / 数据地图（面向用户检索） | `platform/catalog` | 由 `metadata-collector` 供给；ES 检索属于可选扩展（当前未接入） | 不反向写入或修改湖表 Catalog |
| 血缘 | `lineage-analyzer`（以 OpenLineage 事件为输入形成的血缘图） | `batch-pipeline`、`real-time-pipeline` 发 OpenLineage；NebulaGraph 为派生索引，可重建 | 不靠写 Catalog 自动产生血缘；不靠 K8s label 声明血缘 |
| 质量规则 | `rule-engine` | `batch-pipeline`（批量执行方言）、`dqctl` CLI | 不在多处各存一份规则模板 |
| 租户与访问控制 | `encaps-layer` / `encaps-tenant` + Keycloak / APISIX（现状） | 各组件经 JWT 与租户上下文消费 | 不引入 Ranger 作为第二套授权事实源 |

### 2.1 被拒绝 / 暂缓的备选

| 备选 | 处置 | 理由 |
| --- | --- | --- |
| Gravitino | 拒绝（维护模式内） | 新增服务形态组件 + 与 `iceberg-rest` 概念重叠；无硬件/证据做联调 |
| Nessie | 暂缓 | 分支/实验需求未立项；当前没有证据表明需要多版本 Catalog 分支语义 |
| DataHub | 拒绝 | 与 `catalog` / `metadata-collector` / `lineage-analyzer` 重叠，且属新增组件 |
| Ranger | 拒绝 | 与 `rule-engine` + 既有认证/ABAC 重叠；Trino / Flink 侧 Ranger 插件并非官方成熟能力，不能当现成方案 |
| 用 K8s label 或“写 Catalog”自动产出字段级血缘 | 拒绝 | 机制不成立；血缘必须来自 OpenLineage 事件或 SQL 解析 |

## 3. 落地与待验证（现状如实登记，不宣称）

- **已具备**：`batch-pipeline` 已有 OpenLineage 事件产出；`lineage-analyzer` 已有 OpenLineage 接入端点；`metadata-collector` 已有多种采集器类；`catalog` 已 B0 verified（范围见 `docs/STATUS.generated.md`）。
- **已知缺口（来自 `STATUS.yaml` / `docs/STATUS.generated.md`）**：
  - `governance` 为 B0 partial（c3 不成立：三子模块无统一 down 脚本；NebulaGraph 生产路径未验证）。
  - `catalog` 的 ES 倒排检索未接入；生产规模与高可用未验证。
  - `iceberg-rest` 的 Catalog 元数据默认非持久（见 ADR-DEPLOY-002），是“湖表 SoT”的前提缺口。
- **待验证（需后续 PR 给证据，不在本 ADR 声称已接线）**：`metadata-collector` 对各引擎（iceberg-rest / Doris / HMS / Kafka）的采集接线端到端证据；`real-time-pipeline` 实时血缘到 `lineage-analyzer` 的端到端证据。

## 4. 后果

- 阻止在维护模式内再引入第二套 Catalog / 血缘 / 授权栈，避免元数据漂移与重复维护。
- 现有 `catalog` / `lineage-analyzer` 的已知缺口成为后续 PR-1 与验收的真实待办，而不是被新组件掩盖。
- 任何未来要引入新 Catalog 组件或改变本裁决的提案，必须先修订本 ADR 并提供硬件与验证证据。
