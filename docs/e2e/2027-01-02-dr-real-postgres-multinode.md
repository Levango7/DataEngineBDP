# 多节点 kind 上的真实 PostgreSQL 备份恢复演练 + 节点故障重调度（3 节点：1 control-plane + 2 worker）

> 日期：2027-01-02 ｜ 归属：部署设计线（deveco）｜ 性质：**kind 3 节点真实集群实测（非生产规模）**
> 关联：上一轮单节点证据 `docs/e2e/2027-01-02-dr-real-postgres-backup-restore.md`（PR #1107）；`docs/adr/ADR-DEPLOY-002-数据可靠性分级与容灾口径.md`

## 为什么要多节点

上一轮（#1107）在默认单节点 kind（control-plane 兼 worker）跑通 `backup-restore-test.sh --mode real --type postgres`；
单节点无法证明**多节点调度**与**节点故障后重调度**。本轮用 **3 节点 kind（1 control-plane + 2 worker）** 复跑并增加节点故障演练。

## 环境（2027-01-02）

- kind 集群 `bdp-dr3`（`kindest/node:v1.29.2`，经 `docker.m.daocloud.io` 镜像源创建）：`bdp-dr3-control-plane` / `bdp-dr3-worker` / `bdp-dr3-worker2`，3 节点均 Ready v1.29.2（kind 的 containerd 1.7.13 / Debian 12）。
- 命名空间 `dr-lab`；Deployment `postgres`（真实 PostgreSQL 16，`docker.m.daocloud.io/library/postgres:16-alpine`，`POSTGRES_PASSWORD=postgres`，`POSTGRES_DB=platform`，emptyDir 无 PVC）；调度到 **worker 节点** `bdp-dr3-worker2`（1/1 Running）。
- 镜像从镜像源拉取较慢：初次 Pod 从 `ContainerCreating` 到 `Running` 约 5 分钟（119 MB 镜像）。

## 演练 A：3 节点上重跑 real 备份恢复（数据级闭环）

在控制面节点容器内执行（`KUBECONFIG=/etc/kubernetes/admin.conf`）：

```
bash /tmp/backup-restore-test.sh --mode real --type postgres --namespace dr-lab
→ RC=0
```

报告要点（`backup-restore-report-20270102-075408.md`）：

| 项 | 值 |
| --- | --- |
| 模式 / 证据等级 | `real` / `REAL（真实环境演练；PostgreSQL 场景已实现真实恢复校验，其余场景恢复未实现）` |
| 结果 | `postgres_backup_restore`：**通过**（1074 ms） |
| 详情 | `backup=1251B, dump_rc=0, drop_rc=0, restore_rc=0, verify=dr-probe-20270102-075408` |
| 总耗时 | 1333 ms |

## 演练 B：节点故障 → Pod 重调度（停掉承载 Pod 的 worker 容器）

时间线（UTC；本地为 +08）：

| 时刻（UTC） | 事件 |
| --- | --- |
| 07:54:59 | `docker stop bdp-dr3-worker2`（模拟节点故障，承载 postgres Pod 的 worker） |
| 07:55:36 | 节点被加上 `node.kubernetes.io/unreachable:NoExecute`（约 +37s） |
| 08:01:06 | TaintManagerEviction 标记旧 Pod 删除（约 +367s，受默认 300s toleration 支配） |
| 08:01:07 | ReplicaSet 新建 Pod 并调度到剩余 worker（`bdp-dr3-worker`） |
| 08:10:50 | 新 Pod `Running` 且 `psql -tAc "SELECT 1"` 返回 `1`（自停节点起 **≈951s / 15.9 分钟**） |

耗时拆解（如实记录）：**≈6.1 分钟** 在节点失联检测 + 默认 `not-ready/unreachable:NoExecute` 300s 容忍；**≈9.7 分钟** 在新节点重新拉取镜像（剩余 worker 未预拉该镜像）。
⇒ 这不是 RTO 承诺：正式环境需镜像预热/本地缓存、缩短 `tolerations`、多副本 + PDB 才能把恢复时间压下。

## 演练 C：故障重调度后再次执行 real 备份恢复演练

重调度完成后在同一集群再次运行 `backup-restore-test.sh --mode real --type postgres --namespace dr-lab`：

- `RC=0`；报告 `backup-restore-report-20270102-081115.md`：证据等级 `REAL`，总耗时 2874ms（PostgreSQL 已在新节点可读写，探针表重新创建并验证通过）。
- 说明：新 Pod 为 emptyDir，**数据不跨节点持久**（重调度 = 空库）；这验证的是「故障后服务/演练可恢复运行」，不是数据持久性。

## 边界（如实登记）

- **kind 3 节点 / 非生产规模**：单副本 Deployment（emptyDir），无状态副本/HA、无生产容量/备份加密/异地复制；**不构成 PR-1 P3 通过**，不宣称任何 RTO/RPO 达标。
- 节点故障恢复 ≈15.9 分钟是 **kind + 慢镜像源 + 默认 toleration** 的结果，不代表生产 RTO；同时暴露「镜像未预热会拖垮恢复时间」这一真实教训。
- 未覆盖：PDB 阻断/放行语义、topologySpread 实调度、PV 跨节点、etcd/config/app 场景真实恢复（仍 `passed=false`）。
- 演练后已删除 `bdp-dr3` 集群并恢复原 kubectl context；不改脚本/代码/Chart/CI/`STATUS.yaml`。
