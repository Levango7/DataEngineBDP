# 六个核心引擎 Chart HA/放置缺口修补（HPA/PDB 模板 + 拓扑分散）

> 日期：2026-12-29 ｜ 归属：部署设计线（deveco）｜ 性质：**helm 静态渲染 + kind 1.29.2 服务器端 dry-run 校验（非集群运行时实测）**
> 关联：`docs/adr/ADR-DEPLOY-001-部署拓扑与网络分区.md`、`docs/adr/ADR-DEPLOY-002-数据可靠性分级与容灾口径.md`（PR #1078 待合并）

## 背景（实测缺口）

- `design/deploy/charts/` 下 102 个含 `Chart.yaml` 的 Chart 中，79 个有 `templates/hpa.yaml`、78 个有 `templates/pdb.yaml`
  （约定键：`autoscaling.*` 74 个、`podDisruptionBudget.*` 72 个）。
- 本批 6 个核心引擎/数据 Chart（trino / doris / flink / kafka / spark / superset）**均没有** `hpa.yaml` 与 `pdb.yaml`
  （模板目录只有 configmap / deployment / networkpolicy / service / servicemonitor）；
  而它们在 `design/deploy/values/env/prod/*-values.yaml` 里均写了 `autoscaling.enabled: true`（6 处 **静默不生效的假 HPA**），
  且无 PDB、无 `topologySpreadConstraints` 支持（多副本可落同节点）。

## 改动

| 范围 | 改动 |
| --- | --- |
| 6 个 Chart 的 `templates/hpa.yaml`（新增） | 复用 74 个 Chart 的既有标准模板（`autoscaling.enabled` / min·maxReplicas / CPU·Memory 利用率） |
| 6 个 Chart 的 `templates/pdb.yaml`（新增） | 复用 72 个 Chart 的既有标准模板（`podDisruptionBudget.enabled` / minAvailable / maxUnavailable） |
| 6 个 Chart 的 `templates/deployment.yaml` | 在 `affinity` 之后新增 `topologySpreadConstraints` 透传块（`with .Values.topologySpreadConstraints`） |
| 6 个 Chart 的 `values.yaml` | 新增 `podDisruptionBudget: {enabled: false, minAvailable: 1}` 与 `topologySpreadConstraints: []` 默认值 |
| 6 个 Chart 的 `README.md` | 参数表补 `podDisruptionBudget.enabled` / `podDisruptionBudget.minAvailable` / `topologySpreadConstraints` 三行 |
| `values/env/prod/{trino,doris,flink,kafka,spark,superset}-values.yaml` | 追加 `podDisruptionBudget: {enabled: true, minAvailable: 2}` 与软拓扑分散（`maxSkew: 1` / `kubernetes.io/hostname` / `whenUnsatisfiable: ScheduleAnyway` / `labelSelector.matchLabels.app.kubernetes.io/name: <chart>`） |

设计取舍：

- 命名对齐既有 74/72 个 Chart 的约定（`autoscaling.*`、`podDisruptionBudget.*`），不新增别名。
- 默认值保守：Chart 默认 `podDisruptionBudget.enabled: false`、`topologySpreadConstraints: []`，dev/staging 渲染行为不变。
- prod 才开启 PDB（3 副本 / `minAvailable: 2`）与软拓扑分散（`ScheduleAnyway`，单节点/小集群不阻塞调度）。
- 不新增 HPA 值：只补模板让**既有** `autoscaling.enabled: true` 真正生效（不改 prod 语义）。

## 验证（2026-12-29，helm 3.14.0 + kind `bdp-verify` v1.29.2）

| 项 | 结果 |
| --- | --- |
| `helm lint` 六个 Chart | 全部 `1 chart(s) linted, 0 chart(s) failed`（rc=0） |
| `helm template` + `values/env/{dev,staging,prod}` | dev/staging：`hpa=0 pdb=0 spread=0`；prod：六 Chart 均 `hpa=1 pdb=1 spread=1`，rc=0 |
| kind `kubectl apply --dry-run=server -n sq-engine`（prod 渲染） | 六 Chart 全部 rc=0：PDB / Deployment / HPA 均 `created (server dry run)`；0 warning |
| 首轮 dry-run 捕捉并修复 | 首轮出现 `topologySpreadConstraints[0].labelSelector: a null labelSelector results in matching no pod` 警告 ⇒ 给 prod 的 spread 项补 `labelSelector.matchLabels.app.kubernetes.io/name: <chart>` 后复跑 0 warning |

## 边界（如实登记）

- **未做运行时实测**：未在集群启动这些引擎 Pod（镜像来源受限）；仅 helm 渲染 + K8s 1.29.2 API Server 校验。
- **HPA 对有状态引擎的语义风险**：doris / kafka / flink / spark 的 Chart 当前是单 Deployment 骨架；HPA 模板只让既有 prod values
  生效，不改变 prod 配置。真实有状态负载（Doris FE/BE、Kafka broker 等）是否适用 HPA 需在真机/真实引擎版本另行评估。
- **不在本 PR**：6 个 prod values 里的 `persistence:` 等仍未被模板消费的键（另一类缺口）未处理；其余 17 个无 HPA/PDB 模板的 Chart
  （apisix / keycloak / dolphinscheduler / iotdb / seatunnel / governance 等）未纳入本批。
- 不改其它 Chart / 代码 / CI / `STATUS.yaml`；不新增组件；不宣称生产就绪。
