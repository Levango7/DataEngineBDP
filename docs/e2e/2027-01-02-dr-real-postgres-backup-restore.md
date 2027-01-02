# 真实 PostgreSQL 备份恢复演练（backup-restore-test.sh real 场景，kind + PostgreSQL 16）

> 日期：2027-01-02 ｜ 归属：部署设计线（deveco）｜ 性质：**kind 真实集群上的 REAL 演练证据（单节点 / 非生产规模）**
> 关联：`docs/adr/ADR-DEPLOY-002-数据可靠性分级与容灾口径.md`；`tests/disaster-recovery/backup-restore-test.sh`（#1085 诚实化 → 本批实现真实恢复）

## 背景

- #1085 把 `backup-restore-test.sh` 的 real 分支从「未恢复即 `add_result true`」改为如实 `passed=false`（exit 1），并把 simulate 标为非证据。
- 这使得「real 场景可用但能力未实现」。本批在 **kind 集群 + 真实 PostgreSQL 16** 上把 PostgreSQL 场景做成闭环：
  **写探针行 → `pg_dump` 备份 → `DROP TABLE`（模拟数据丢失）→ 用备份 `psql` 恢复 → `SELECT` 校验恢复值**，全部 rc=0 才 `passed=true`。

## 改动（仅 `tests/disaster-recovery/backup-restore-test.sh`）

- postgres real 分支：实现 5 步闭环（probe / dump / drop / restore / verify），仅 `probe_rc==0 && dump_rc==0 && drop_rc==0 && restore_rc==0 && verify_rc==0 && verify_out=="dr-probe-$TIMESTAMP"` 才 `passed=true`；detail 记录各步 rc 与 verify 值。
- 证据等级文案同步：REAL = 「PostgreSQL 场景已实现真实恢复校验，其余场景恢复未实现」；报告 §4 结论同步（etcd / config / app 仍仅备份、恢复未实现 → `passed=false`）。
- 前置校验（`preflight_real`）与退出码不变（simulate 0 / real 有未通过 1 / 前置不满足 3）。

## 演练环境（本机，2027-01-02）

- kind 集群 `bdp-dr`（`kindest/node:v1.29.2`，经 `docker.m.daocloud.io` 镜像源创建，单节点，control-plane Ready）。
- 命名空间 `dr-lab`；Deployment `postgres`（**真实 PostgreSQL 16**，镜像 `docker.m.daocloud.io/library/postgres:16-alpine`；`POSTGRES_PASSWORD=postgres`，`POSTGRES_DB=platform`；1/1 Running）。

## 实测结果

在 kind 节点容器内执行（`KUBECONFIG=/etc/kubernetes/admin.conf`）：

```
bash /tmp/backup-restore-test.sh --mode real --type postgres --namespace dr-lab
→ RC=0
```

报告要点（`backup-restore-report-20270102-030552.md`）：

| 项 | 值 |
| --- | --- |
| 模式 / 证据等级 | `real` / `REAL（真实环境演练；PostgreSQL 场景已实现真实恢复校验，其余场景恢复未实现）` |
| 结果 | `postgres_backup_restore`：**通过**，2833 ms |
| 详情 | `backup=1251B, dump_rc=0, drop_rc=0, restore_rc=0, verify=dr-probe-20270102-030552` |
| 总耗时 | 3944 ms |

旁证（主机侧直接查库）：

```
kubectl -n dr-lab exec deploy/postgres -- psql -U postgres -d platform -tAc "SELECT id, payload FROM dr_probe;"
→ 1|dr-probe-20270102-030552
```

## 边界（如实登记）

- **单节点 kind / 非生产规模**：未验证多实例 HA、故障切换、生产容量、备份加密/异地传输、RPO/RTO 指标；不构成 PR-1 P3 通过，不宣称任何 RTO/RPO 达标。
- 仅 PostgreSQL 场景实现真实恢复校验；`etcd` / `config` / `app` 场景 real 仍仅备份、恢复未实现（`passed=false`, exit 1）。
- 不改其它脚本 / 代码 / Chart / CI / `STATUS.yaml`；不新增组件。
