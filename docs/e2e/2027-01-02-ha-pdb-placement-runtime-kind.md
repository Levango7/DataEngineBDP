# HA 运行时验证（3 节点 kind）：PDB 阻断 eviction / topologySpread 实调度 / 预热镜像 + 短 toleration 节点故障恢复

> 日期：2027-01-02 ｜ 归属：部署设计线（deveco）｜ 性质：**kind 3 节点运行时实测（pause 占位镜像，非生产规模）**
> 关联：`docs/adr/ADR-DEPLOY-001-部署拓扑与网络分区.md` §3.4（放置/优先级）；`docs/e2e/2027-01-02-dr-real-postgres-multinode.md`（上一轮 951s 节点故障）；引擎 Chart 的 PDB/topologySpread 模板（#1083/#1096）

## 环境与配置（kind `bdp-ha`，v1.29.2）

- 3 节点：`bdp-ha-control-plane`（带 `node-role.kubernetes.io/control-plane:NoSchedule` 污点）+ `bdp-ha-worker` + `bdp-ha-worker2`。
- `ha-lab` 命名空间；Deployment `ha-demo`：`replicas: 3`，镜像 `registry.k8s.io/pause:3.7`（kind 节点**已缓存**，无需拉镜像），
  `tolerations`: `not-ready/unreachable:NoExecute` 均为 `tolerationSeconds: 5`（对比默认 300s），
  `topologySpreadConstraints`: `maxSkew: 1` / `topologyKey: kubernetes.io/hostname` / `whenUnsatisfiable: ScheduleAnyway` / `labelSelector app=ha-demo`；
  PDB `ha-demo`: `minAvailable: 2`。配置形态与引擎 Chart prod values 的 PDB/分散约束一致。

## 结果 1：topologySpread 实调度

- 3 个 Pod 分布：`bdp-ha-worker` ×2、`bdp-ha-worker2` ×1 ⇒ `maxSkew=1` 满足（软约束；控制面污点不可调度）；PDB `ALLOWED DISRUPTIONS=1`。

## 结果 2：PDB 在 drain 中生效

- `kubectl drain bdp-ha-worker --ignore-daemonsets --delete-emptydir-data --force --timeout=20s`：
  - 第 1 个 Pod 驱逐成功（`ALLOWED DISRUPTIONS=1`）；
  - 驱逐第 2 个 Pod 被拒：日志出现 `Cannot evict pod as it would violate the pod's disruption budget.`（PDB 生效的直接证据）；
  - 被驱逐后新 Pod 迅速在 worker2 就绪 → 允许中断数恢复 → 重试通过；**整次 drain 6.9s 完成**，随后 `uncordon` 恢复节点。
- 结论：PDB 会**约束同时驱逐数**（阻止一次腾空多副本节点），但在「有空余容量 + 快速重建」时不会永久阻塞 drain（PDB 不是维护禁区，而是并发驱逐上限）。

## 结果 3：预热镜像 + 短 toleration 的节点故障恢复对比

- 17:34:47 停掉承载全部 3 个 Pod 的 `bdp-ha-worker2`（`docker stop`）：
  - 约 +46s：新 3 个 Pod 已被创建（节点失联 taint 生效 + 自定义 5s toleration）；
  - 约 +51s：3 个 Pod 全部 `Running` 于 `bdp-ha-worker`；事件显示 `Container image "registry.k8s.io/pause:3.7" already present on machine`（**无拉镜像耗时**）。
- 对比上一轮 PostgreSQL 演练（默认 300s toleration + 新节点未预热镜像）：**≈951s → 本次 ≈51s**。
- 说明：恢复时间的两个主导项是（a）Node 失联检测 + `NoExecute` tolerationSeconds；（b）镜像预热；kubelet 重启容器本身只需 ~5s。

## 边界（如实登记）

- **pause 占位镜像**：只验证 K8s 调度/PDB/重调度语义，不含真实业务进程的启动/就绪/流量；kind 3 节点非生产规模。
- 节点故障属**非自愿驱逐**，PDB 不拦 TaintManager 驱逐（本轮现象符合此语义）；prometheus/etcd 等真实组件的 readiness/状态恢复未验证。
- 不宣称任何 RTO/RPO/SLA 达标或 PR-1 通过；演练后已删除 `bdp-ha` 并恢复原 kubectl context；不改脚本 / 代码 / Chart / CI / `STATUS.yaml`。
