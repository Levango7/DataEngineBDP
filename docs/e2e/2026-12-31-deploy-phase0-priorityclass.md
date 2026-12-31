# ADR-DEPLOY-001 Phase 0 第一批：平台级 PriorityClass 四档 + 7 核心 Chart priorityClassName 接入

> 日期：2026-12-31 ｜ 归属：部署设计线（deveco）｜ 性质：**helm 静态渲染 + kind API Server（v1.35.0）server dry-run 校验（非集群运行时实测）**
> 关联：`docs/adr/ADR-DEPLOY-001-部署拓扑与网络分区.md`（§3.4 优先级四档；PR #1078 → 已随 #1096 合入 main）

## 背景（实测缺口）

- ADR-DEPLOY-001 §3.4 立了 Phase 0 四档优先级（critical > streaming > batch > adhoc），但实测 `design/deploy/charts/` 下**没有任何 `kind: PriorityClass` 模板**
  （仅 istio 子 chart 的 traffic-policies 文本提及），各 Chart deployment 也不支持 `priorityClassName`；
- 结果：平台管控 / 流 / 批 / 即席任务之间没有优先级保护，资源紧张时批作业可与关键服务同权抢占。

## 改动

| 范围 | 改动 |
| --- | --- |
| `design/deploy/charts/dataenginebdp-umbrella/templates/priorityclass.yaml`（新增模板，既有 umbrella Chart 内） | 渲染 4 个 `scheduling.k8s.io/v1` PriorityClass：`platform-critical` 1000000 / `platform-streaming` 500000 / `platform-batch` 100000（**`globalDefault: true`**，集群默认档、非最高档）/ `platform-adhoc` 10000；均 `preemptionPolicy: PreemptLowerPriority` |
| `dataenginebdp-umbrella/values.yaml` | 新增 `platformPriorityClasses.enabled: true` + 四档 `classes`（名称/值/globalDefault/description） |
| 7 个核心 Chart（trino / doris / flink / kafka / spark / superset / iceberg-rest）的 `templates/deployment.yaml` | 新增 `priorityClassName` 透传（`with .Values.priorityClassName`，空串不渲染字段） |
| 同 7 Chart 的 `values.yaml` / `README.md` | 新增 `priorityClassName: ""` 默认值与参数表行 |
| `design/deploy/values/env/prod/` 6 个文件 + `design/deploy/values/iceberg-rest-values.yaml` | 追加显式分档：flink / kafka → `platform-streaming`；spark / trino / doris / superset → `platform-batch`；iceberg-rest → `platform-critical` |
| `docs/messageboard/board.md` | 本次 CLAIM 行 + 补 #1096 并批 DONE 销号行 |

设计取舍：

- PriorityClass 是 cluster-scoped，不能塞进按 namespace 多次安装的 `namespace-security` Chart；放既有 `dataenginebdp-umbrella`（既有 Chart 增模板，Chart 总数 102 不变，表面积零增长）。
- `platform-batch` 为 `globalDefault: true`（ADR 要求 globalDefault 不得为最高档；`system-*` 系统类仍更高 2000000000+）。
- `LimitRange` 复用既有 `namespace-security` Chart（已提供 default/defaultRequest/max/min），本批不重复造。
- 未改 `namespace-security` / 其它 Chart / 代码 / CI / `STATUS.yaml`。

## 验证（2026-12-31，helm 3.14.0 + kind v1.35.0 API Server server dry-run）

| 项 | 命令 / 结果 |
| --- | --- |
| `helm lint design/deploy/charts/dataenginebdp-umbrella` | 1 chart linted, 0 failed（rc=0） |
| umbrella 核心子集渲染（`-f deploy/local/values-local-core.yaml --set global.env=onprem`） | rc=0；输出含 **4 个 `kind: PriorityClass`**（name/value/globalDefault 与上表一致） |
| `helm lint` 七个 Chart（iceberg-rest / trino / doris / flink / kafka / spark / superset） | 全部 0 failed |
| 七个 Chart prod 渲染的 `priorityClassName` | trino/doris/spark/superset=`platform-batch`；flink/kafka=`platform-streaming`；iceberg-rest=`platform-critical`（均以 `priorityClassName: "..."` 出现在 Deployment） |
| kind API Server server dry-run（PriorityClass 4 个对象） | 4 个 `created (server dry run)`，rc=0 |
| kind server dry-run（flink prod 渲染，含 PDB/HPA/Deployment + priorityClassName） | 5 个资源 `created (server dry run)`，rc=0，0 warning |
| chart 门禁 | `check-chart-secret-hygiene.py` / `check-chart-env-default-parity.py` / `check-chart-asset-keys.py` / `check-deployable-coverage.py` / `check-deploy-surface-assets.py` 全 rc=0 |

## 边界（如实登记）

- **非集群运行时实测**：未在集群实际安装 umbrella 并观察抢占/调度行为；仅 helm 渲染 + K8s API Server dry-run。
- **`globalDefault: true` 的副作用**：`platform-batch` 会成为集群内未指定 priorityClassName 的 Pod 的默认优先级；回滚方式 = 将 `platformPriorityClasses.enabled` 置 false 并重装或 `kubectl delete priorityclass platform-*`。
- **未覆盖（后续批）**：管控面 Chart（encaps-layer / keycloak / apisix / rule-engine / catalog / 调度 / 观测）尚未显式设 `platform-critical`；按区 NetworkPolicy 默认拒绝模板、按区 namespace 标签仍待下一批。
- 不宣称生产就绪；不新增 Chart / 组件（surface budget 零增长）；不改 `STATUS.yaml` / `docs/production-readiness.json`。
