# ADR-DEPLOY-001 Phase 0 第三批：观测面 5 个 Chart `platform-critical` 分档接入

> 日期：2027-01-01 ｜ 归属：部署设计线（deveco）｜ 性质：**helm 静态渲染 + 解析（非集群运行时实测）**
> 关联：`docs/adr/ADR-DEPLOY-001-部署拓扑与网络分区.md` §3.4；第一/二批见 `docs/e2e/2026-12-31-deploy-phase0-priorityclass*.md`（PR #1097 / #1099）

## 背景

ADR-DEPLOY-001 §3.4 的 `platform-critical` 明确包含「观测」；前两批（#1097 / #1099）只覆盖引擎与管控面 Chart，
观测面 5 个 Chart（prometheus / grafana / loki / tempo / observability）**没有 `priorityClassName` 透传** ⇒ 在 umbrella 下即使启用也会走默认 `platform-batch`（100000），可被流作业 `platform-streaming`（500000）抢占，监控/日志/链路在资源紧张时最先被压掉。

## 改动

| 范围 | 改动 |
| --- | --- |
| 5 个观测 Chart（prometheus / grafana / loki / tempo / observability）的 `templates/deployment.yaml` | 新增 `priorityClassName` 透传（空串不渲染字段） |
| 同 5 Chart 的 `values.yaml` / `README.md` | 新增 `priorityClassName: ""` 默认值 + 参数表行 |
| `design/deploy/charts/dataenginebdp-umbrella/values.yaml` | 5 个子 chart 键下各加 `priorityClassName: platform-critical`（仅在对应子 chart 启用时生效） |
| `docs/messageboard/board.md` | 本次 CLAIM 行 + 补 #1099 DONE 销号行 |

设计取舍：

- 观测 Chart 没有单独的 prod values 文件（`env/prod` 仅 12 个组件），故通过 umbrella 子 chart values 传递（`.Values.<chart>.priorityClassName` → 子 chart 根值）；Chart 默认仍为空串，独立安装不受影响。
- 不改代码 / CI / `STATUS.yaml` / 其它 Chart / umbrella 模板；不新增 Chart / 组件（表面积零增长）。

## 验证（2027-01-01，helm 3.14.0）

| 项 | 结果 |
| --- | --- |
| `helm lint` 5 个观测 Chart + umbrella | 全部 `1 chart(s) linted, 0 chart(s) failed` |
| 独立渲染（默认 values） | 5 Chart 均 rc=0（`priorityClassName` 为空串时不渲染该字段，行为不变） |
| umbrella 重建依赖后启用观测子 chart 渲染（`helm dependency update` + `-f deploy/local/values-local-core.yaml --set global.env=onprem` + `--set prometheus.enabled=true ...`） | rc=0；输出含 **5 处 `priorityClassName: "platform-critical"`**（对应 grafana / loki / observability / prometheus / tempo 的 Deployment）；验证后恢复 `charts/*.tgz` 与 `Chart.lock`（无残留 diff） |
| `_validate_charts.py` | 102 Chart 通过（不改结构） |
| yamllint（变更非模板 YAML） | rc=0（仅既有 colons warning） |

## 边界（如实登记）

- **未做集群运行时实测**：仅 helm 静态渲染；未在集群实际验证观测组件 With priorityClassName 的调度/抢占行为。
- 通过 umbrella 子 chart values 赋值：仅在 umbrella 渲染并启用对应子 chart 时生效；独立 `helm install <chart>` 需自行 `--set priorityClassName=platform-critical`。
- 第一/二批及本批均未覆盖按区 NetworkPolicy 默认拒绝模板、ADR-002 真实 DR drill、外部 PG 多副本等剩余项。
- 不宣称生产就绪；不改 `STATUS.yaml` / `docs/production-readiness.json`。
