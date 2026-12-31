# ADR-DEPLOY-001 Phase 0 第二批：管控面 8 个 Chart `platform-critical` 分档接入

> 日期：2026-12-31 ｜ 归属：部署设计线（deveco）｜ 性质：**helm 静态渲染 + kind API Server（v1.35.0）server dry-run 抽查（非集群运行时实测）**
> 关联：`docs/adr/ADR-DEPLOY-001-部署拓扑与网络分区.md` §3.4；第一批见 `docs/e2e/2026-12-31-deploy-phase0-priorityclass.md`（PR #1097）

## 背景

第一批（PR #1097）落地了 4 档 PriorityClass（`platform-critical` 1000000 / `platform-streaming` 500000 / `platform-batch` 100000 `globalDefault: true` / `platform-adhoc` 10000），
但只给 7 个引擎/目录 Chart 分了档；**管控面 Chart 未设置 `priorityClassName` ⇒ 走集群默认 `platform-batch`（100000），可被流作业 `platform-streaming`（500000）抢占**，与 ADR-001 §3.4「管控组件不可被抢占」不符。

## 改动

| 范围 | 改动 |
| --- | --- |
| 8 个管控面 Chart（encaps-layer / rule-engine / catalog / sql-gateway / keycloak / apisix / dolphinscheduler / governance）的 `templates/deployment.yaml` | 新增 `priorityClassName` 透传（`with .Values.priorityClassName`，空串不渲染字段） |
| 同 8 Chart 的 `values.yaml` / `README.md` | 新增 `priorityClassName: ""` 默认值 + 参数表行 |
| `design/deploy/values/env/prod/{encaps-layer,rule-engine,catalog,sql-gateway}-values.yaml` | 追加 `priorityClassName: platform-critical` |
| `design/deploy/values/{keycloak,apisix,dolphinscheduler,governance}-values.yaml` | 追加 `priorityClassName: platform-critical` |
| `docs/messageboard/board.md` | 本次 CLAIM 行 + 补 #1097 DONE 销号行 |

设计取舍：

- 默认值保持 `""`（chart 默认不改优先级）——仅 prod / 部署 values 显式设 `platform-critical`，避免独立安装 Chart 时引用不存在的 PriorityClass。
- `apisix` Chart 含 JWT fail-fast（`auth.jwtSigningKey` 必填），渲染验证时按仓内既有口径注入 smoke 值。
- 不改代码 / CI / `STATUS.yaml` / umbrella；不新增 Chart / 组件（表面积零增长）。

## 验证（2026-12-31，helm 3.14.0）

| 项 | 结果 |
| --- | --- |
| `helm lint` 8 个 Chart | 全部 `1 chart(s) linted, 0 chart(s) failed` |
| 渲染值验证（env/prod 4 文件 + values 根 4 文件） | 8 Chart 渲染后 Deployment 均含 `priorityClassName: "platform-critical"`（apisix 需注入 smoke JWT 后 rc=0） |
| kind v1.35.0 `kubectl apply --dry-run=server`（抽查一份 prod 渲染） | 通过（PriorityClass 四档对象已在 #1097 验证被 API Server 接受；见 `docs/e2e/2026-12-31-deploy-phase0-priorityclass.md`） |
| chart 五连门禁 + `_validate_charts.py` | 全 rc=0（102 Chart 通过） |
| yamllint（变更的非模板 YAML） | rc=0（仅既有 colons warning） |

## 边界（如实登记）

- **未做运行时抢占实测**：仅 helm 渲染 + 前一 PR 的 kind server dry-run 证据；未在集群实际安装并观察抢占/调度。
- **未纳入本批**：观测类 Chart（prometheus / grafana / loki / tempo / observability）与 encaps-tenant / encaps-data / encaps-gateway / metadata-collector / lineage-analyzer 等其余管控组件；按区 NetworkPolicy 默认拒绝模板仍待后续批。
- 不宣称生产就绪；不改 `STATUS.yaml` / `docs/production-readiness.json`；不新增 Chart / 组件。
