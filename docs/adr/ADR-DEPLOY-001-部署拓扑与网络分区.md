# ADR-DEPLOY-001：部署拓扑与网络分区

> 版本：v1.0 ｜ 日期：2026-12-29 ｜ 状态：Proposed（待评审，未实施）
> 归属：部署设计线（deveco）｜ 范围：DataEngineBDP 本仓（维护模式内）
> 关联：`docs/architecture.md`、`docs/deployment-guide.md`、`docs/环境验证状态.md`、`docs/PRODUCTION-READINESS.md`、`docs/维护模式口径说明.md`、`design/deploy/README.md`
> 输入：外部湖仓部署蓝图的四维框架（网络分区 / K8s 集群划分 / 组件部署形态 / 容灾）。本 ADR **只借框架，不借组件选型与数值**。

---

## 1. 背景

本仓现有架构文档描述的是**逻辑五层 + X 横切层**（`docs/architecture.md`），缺失“物理部署拓扑”这一层：分区、节点角色、集群划分、放置约束与优先级。本轮实测的现状如下。

- `docs/deployment-guide.md` 的前提是**单机房**（“节点间网络互通，延迟低于 1 ms（同机房）”）与一张粗粒度硬件表（开发 1 台 → 生产 8+ 台），没有分区、节点池与放置约束。
- 实际部署形态是**单 K8s 集群混部**：SKE（kubeadm/kind 封装）拉起一个集群，`design/deploy/charts/` 下 **102 个**含 `Chart.yaml` 的目录预期装进同一集群（2026-12-29 实测）。
- `design/deploy/values/env/` 下有 6 套 Profile（dev / prod / staging / staging-xinchuang / staging-publiccloud / staging-privatecloud），但 `prod` 只有 **12 个** values 文件，对 102 个 Chart 的覆盖明显不足。
- 隔离与弹性已有底座：encaps-layer 以租户为粒度创建 Namespace + ResourceQuota + NetworkPolicy；Keycloak + APISIX 提供认证与网关；Chart 层已有 NetworkPolicy / PDB / HPA / 探针；但 `topologySpreadConstraints` 仅 7 处、`podAntiAffinity` 仅 1 处，`volcano` / `kueue` / `yunikorn` 全仓 0 命中（无 gang scheduling）。
- **多集群路线已裁撤**：`docs/karmada-federation.md` 记载 Karmada 控制面已于 2026-12-16 退役（台账 #90「不装」）。本仓不得以部署设计名义复活多集群/联邦。
- **硬件约束**：当前可用资源有限（单机或少量节点），任何多集群、多机房、200 节点弹性的设计在此阶段都不可验证。
- 四环境交付仅 1/4（`docs/环境验证状态.md`）；PR-1 生产就绪为 0（`docs/production-readiness.json`）。

## 2. 约束

1. **维护模式**（`docs/维护模式口径说明.md`）：不新增服务形态组件、不新增 Helm Chart、不改变 `docs/surface-budget.json` 的五项计数；确需增长须走 ADR 例外。
2. **不新增/替换引擎与治理栈**：不引入 StarRocks、Paimon、Gravitino、Nessie、DataHub、Ranger、Airbyte、Debezium 等外部蓝图组件（它们是另一套新平台路线）。
3. **不自称已验证**：B0 `verified` 仅是证据门槛（`docs/COMPLETION-CRITERIA.md`）；本 ADR 的 Phase 0/1 只承诺到**渲染与静态一致性**层，不外推为“生产可用”。
4. **不依赖新硬件做设计**：本 ADR 的 Phase 0 必须能在现有 k3s/kind 或单节点集群 + `helm template` 条件下验证。

## 3. 决策

### 3.1 目标逻辑分区（单集群内以 Namespace + 标签表达）

| 逻辑区 | 职责 | 代表组件 / Chart（仓内既有） | 入站来源 | 出站约束 |
| --- | --- | --- | --- | --- |
| 接入区（DMZ） | 外部唯一入口：认证、网关、SQL 入口、BI 入口 | apisix、keycloak、sql-gateway、superset、ingress-nginx | 用户 / 外部系统 | 仅到管控区与查询引擎 |
| 管控区 | 租户、元数据、调度、规则、目录、血缘、观测 | encaps-layer、encaps-tenant、rule-engine、catalog、metadata-collector、lineage-analyzer、real-time-pipeline、dolphinscheduler、observability、prometheus、grafana、loki、tempo | 接入区、运维网段 | 到元数据库与存储区 |
| 算力区 | 作业型 / 无状态计算 | spark、flink、trino、seatunnel、flink-cdc（库形态随作业镜像） | SQL 网关、管控区提交 | 仅访问存储区与元数据库；默认禁止外网 |
| 数据存储区 | 湖数据、对象存储、元数据库、消息与 OLAP | minio、csi-ceph、csi-juicefs、iceberg-rest、hive-metastore、postgresql、kafka、redis、doris、elasticsearch、nebula-graph、milvus、iotdb | 仅算力区 / 管控区 | 仅协议端口（S3 / JDBC / Kafka） |
| 观测区（可与管控区合并起步） | 指标 / 日志 / 链路 | prometheus、grafana、loki、tempo、otel-collector | 各区拉取 / 推送 | 无外网 |

口径说明：

- 这是**逻辑分区**，不承诺拆成 5 个 K8s 集群；Phase 0 用既有 Namespace 组织，不新增可部署单元。
- 租户隔离仍由 encaps-layer 的「租户 Namespace + Quota + NetworkPolicy」承担，与平台系统 Namespace 并存，两者不互相替代。
- 分区归属以 Chart 为单位记录，不复制第二套部署清单；`design/deploy/charts/` 仍是唯一 Chart 源。

### 3.2 分阶段（与硬件能力对齐）

| 阶段 | 前提 | 形态 | 可验证的验收（机器可判，非口头） |
| --- | --- | --- | --- |
| Phase 0（现在） | 现有 k3s/kind 或单节点 K8s | 单集群 + 按区组织 Namespace + 按区 NetworkPolicy（默认拒绝）+ 平台级 PriorityClass + LimitRange；无 gang scheduling | 四环境 `helm template` 渲染成功；按区 NetworkPolicy 存在；`kubeconform` 通过 |
| Phase 1（≥3 节点） | 节点角色标签可用 | 单集群内节点池分层：admin / compute / storage（label + taint/toleration + nodeSelector）；关键引擎补 topologySpreadConstraints + antiAffinity + PDB | 渲染产物含 toleration / nodeSelector / 放置约束；kind 多节点调度不越界（仅验证，不宣称生产） |
| Phase 2（多集群 / 多机房） | 独立 ADR + 硬件 + 台账 #90 复议 | 管控 / 算力拆集群或同城双 AZ | 不在本 ADR 承诺；必须先有 ADR 与真实环境证据 |

### 3.3 节点池角色（Phase 1 目标态）

| 角色 | 建议 label | 建议 taint | 承载 | 规格倾向 |
| --- | --- | --- | --- | --- |
| admin | `platform.shuqing.io/role=admin` | `dedicated=admin:NoSchedule` | 接入区 / 管控区 / 观测区 | CPU 中等、内存中高、稳定 |
| compute | `platform.shuqing.io/role=compute` | `dedicated=compute:NoSchedule` | spark / flink / trino 计算 | CPU / 内存高，可弹性 |
| storage | `platform.shuqing.io/role=storage` | `dedicated=storage:NoSchedule` | minio / ceph / PG / Kafka / Doris 等 | 磁盘大（本地盘或直通） |

### 3.4 优先级与放置（平台级，现状缺失）

- PriorityClass 四档：`platform-critical`（Keycloak / APISIX / encaps-layer / 元数据 / 调度 / 观测）> `platform-streaming`（Flink 常驻）> `platform-batch`（Spark / Trino 批）> `platform-adhoc`（即席与低优）；`globalDefault` 不得设为最高档。
- 有状态关键组件（Doris FE/BE、Kafka、PostgreSQL、MinIO/Ceph）必须补 `topologySpreadConstraints`（按 hostname）与 PDB；当前 `podAntiAffinity` 仅 1 处，属明显缺口。
- gang scheduling（Volcano / Kueue / YuniKorn）属新增组件，需另立 ADR + 表面积例外；本 ADR 只登记信号：当前 0 存在，Spark / Flink 多 Pod 并发存在部分调度与饥饿风险。

### 3.5 明确不做（Negative decisions）

1. 不做跨机房 / 双机房双活，不做两地三中心（依据：Karmada 退役、硬件不足、无证据）。
2. 不引入外部蓝图的新组件替换（见 §2.2）。
3. 不为分区复制一套新部署清单或新 Chart（避免第二套维护面）。
4. 不把本 ADR 的决策文案写成“已实施”：落地以后续 PR 的渲染产物与检查为准。

## 4. 后续落地清单（每项可独立成 PR，尚未开始）

| # | 事项 | 落点 | 备注 |
| --- | --- | --- | --- |
| 1 | 平台级 PriorityClass 与 LimitRange 模板 | 既有 Chart 或 umbrella 值覆盖 | 不新增 Chart 计数 |
| 2 | 按区 NetworkPolicy 模板（默认拒绝入站） | 既有 Chart 的 networkpolicy 模板与 values | 复用 `namespace-security` 的配额思路 |
| 3 | 关键引擎放置约束与 PDB 补齐 | trino / doris / flink / spark / kafka / minio / postgresql 等 Chart 抽查补 | 先补有状态组件 |
| 4 | prod Profile 覆盖清单 | `design/deploy/values/env/prod/` | 当前 12 个文件，需逐 Chart 核对 |
| 5 | 节点角色与 taint 规范 | `ske/` 与部署指南 | Phase 1 前提 |
| 6 | node-role 与渲染一致性检查 | 既有 `scripts/check-*` 体系 | 是否接 CI 另议 |

## 5. 后果与风险

- 不改变 `STATUS.yaml`、`docs/production-readiness.json` 或任何 B0 判据；不宣称生产就绪。
- Phase 0 的 NetworkPolicy/优先级改动可能影响现有 Chart 渲染，需逐 Chart `helm template` 验证后再谈接入 CI。
- 若不补放置约束，Phase 1 的多节点调度仍可能出现“多副本落同一节点”的假 HA；本 ADR 将其列为必须项而非可选优化。
- 外部蓝图中的双机房/20%~200 节点弹性等数字不适用于当前硬件条件，本 ADR 明确不承诺。
