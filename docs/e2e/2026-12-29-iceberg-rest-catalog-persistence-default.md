# iceberg-rest catalog 持久化默认值订正（静态渲染证据）

> 日期：2026-12-29 ｜ 归属：部署设计线（deveco）｜ 性质：**静态渲染证据（非集群实测，不构成 c1/c4 或 PR-1 证据）**
> 关联：`docs/adr/ADR-DEPLOY-002-数据可靠性分级与容灾口径.md`（PR #1078 待合并）；台账 #126 残余（chart 侧 catalog 持久化默认关闭）

## 背景

`design/deploy/charts/iceberg-rest/values.yaml` 此前 `catalogPersistence.enabled: false` 且 `catalog.uri: ""`
⇒ 裸 `helm install`（chart README §3.1 第一条）落镜像内置容器内 SQLite（`/tmp/iceberg_rest_mode=memory`，
实测为真实 sqlite 文件，**容器重启即丢表清单**）。`design/deploy/values/iceberg-rest-values.yaml`
虽已开启持久化，但那只是“带 `-f` 的安装路径”，chart 默认路径仍不安全（台账 #126 残余原文所指）。

## 本次改动

- `design/deploy/charts/iceberg-rest/values.yaml`：`catalogPersistence.enabled` 默认 `false` → **`true`**（挂 PVC 5Gi）；
  补写 `CATALOG_URI` 优先级口径：`catalog.uri`（非空）> `catalogPersistence.enabled`（chart 推导
  `jdbc:sqlite:file:<mountPath>/catalog.db`）> 镜像内置默认（容器内 `/tmp`，重启即丢）。
- `design/deploy/charts/iceberg-rest/templates/NOTES.txt`：当 `catalogPersistence.enabled=false` 且 `catalog.uri` 为空时
  打印「容器重启丢表清单」警告（仅 NOTES 展示，不影响模板 YAML）。
- `design/deploy/charts/iceberg-rest/README.md`：参数表默认值、安装说明（PVC 需默认 StorageClass 或显式
  `storageClassName` / `existingClaim`）、§4.1 副本数约束与默认值口径同步。
- `design/deploy/values/iceberg-rest-values.yaml`：`catalog.uri` 注释与 chart 优先级口径同步（行为未变）。

## 验证（本机 2026-12-29，helm 3.14.0 + Python 3.14.3）

| 项 | 命令 | 结果 |
| --- | --- | --- |
| Chart lint | `helm lint design/deploy/charts/iceberg-rest` | 1 chart linted, 0 failed（rc=0） |
| 默认 values 渲染 | `helm template iceberg-rest design/deploy/charts/iceberg-rest -n sq-engine` | 含 PVC `iceberg-rest-catalog`、`claimName: iceberg-rest-catalog`、`mountPath: "/data"`、`CATALOG_URI=jdbc:sqlite:file:/data/catalog.db`、`replicas: 1` |
| 生产 values 渲染 | 同上 `-f design/deploy/values/iceberg-rest-values.yaml` | 同上（PVC/挂载/CATALOG_URI 一致，rc=0） |
| 外部 JDBC 覆盖 | 同上 `--set catalog.uri=jdbc:postgresql://pg:5432/iceberg_catalog` | `CATALOG_URI=jdbc:postgresql://pg:5432/iceberg_catalog`（`catalog.uri` 优先） |
| NOTES 条件（禁用且空 uri） | 临时将 NOTES 移入 templates 以 `helm template --debug --set catalogPersistence.enabled=false` 验证后还原 | 渲染出 `WARNING: catalogPersistence.enabled=false 且 catalog.uri 为空` 段 |
| NOTES 条件（默认启用） | 同上默认 values | 不出现 WARNING 段 |
| Chart 敏感信息卫生 | `python scripts/check-chart-secret-hygiene.py` | OK：102 个 Chart 通过（rc=0） |
| Chart env 默认值一致 | `python scripts/check-chart-env-default-parity.py` | OK：102 个 Chart 无漂移（rc=0） |
| 资产键名规则 | `python scripts/check-chart-asset-keys.py` | OK（rc=0） |
| 部署单元覆盖 | `python scripts/check-deployable-coverage.py` | OK：38 个组件均有部署单元（rc=0） |
| 部署面资产自检 | `python scripts/check-deploy-surface-assets.py` | OK（rc=0） |

## 边界（未验证项如实登记）

- **非集群实测**：未验证 PVC 在真实集群实际绑定（依赖默认 StorageClass 或显式 `storageClassName` / `existingClaim`），
  也未验证 Pod 重启后表清单留存（需在 kind/k3s + StorageClass 环境补真依赖测试或实测报告后才可作 c4 / PR-1 证据）。
- 未引入外部共享 JDBC：`replicaCount: 1`、`autoscaling.enabled: false`、`podDisruptionBudget.enabled: false` 默认值保持不变；
  多副本与 HPA/PDB 仍以 `catalog.uri` 指向外部 PostgreSQL/MySQL 为前提。
- 仅改 `iceberg-rest` 既有 Chart 与注释/文档；不改其它 Chart、代码、`STATUS.yaml`、`docs/production-readiness.json` 或 CI。
