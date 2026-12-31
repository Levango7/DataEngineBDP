# 兄弟灾备脚本证据边界修复（第二批：failover-test.sh / backup-restore-test.sh）

> 日期：2026-12-30 ｜ 归属：部署设计线（deveco）｜ 性质：**kind 1.29.2 实测（real 前置 fail-closed / simulate 报告口径）+ 静态校验**
> 关联：PR #1080（disaster-recovery-test.sh 同型修复，待合并）；`docs/adr/ADR-DEPLOY-002-数据可靠性分级与容灾口径.md`（PR #1078，待合并）

## 背景

同 #1080 同型缺陷，第二批两个脚本：

- `tests/disaster-recovery/failover-test.sh`：simulate 报告输出 `✅ 通过` / `达标 ✅`；real 模式 `kubectl delete/cordon/drain/uncordon` 均静默吞错；
  **场景3 实战分支硬编码 `add_result "multi_replica_failover" true ...`**（未做任何删除动作即报通过）。
- `tests/disaster-recovery/backup-restore-test.sh`：simulate 报告表头 `✅ 通过`、结论写「所有备份恢复测试均通过」；
  real 模式 `etcdctl snapshot save ... || true` + `add_result true`、配置备份 `kubectl get ... || true` + `add_result true`、
  PostgreSQL 仅 `pg_dump` 未做恢复即 `add_result true`。

## 改动

### failover-test.sh

- 证据等级：simulate 报告头/环境表标 `SIMULATE（非真实证据：不得作为 RTO/RPO 或 PR-1 P3 依据）`；结果表/汇总表不再输出 `✅`，
  改为 `模拟（非证据）` / `通过` / `未通过/未执行`；补 §7 证据边界说明。
- `preflight_real`：缺 `kubectl` / namespace 不可达 / 缺 `app=api-gateway` Pod / 节点列表不可达 任一 ⇒ INCONCLUSIVE 报告 + `exit 3`。
- 场景1 real：删除 Pod 失败不再吞错（`add_result false`）；场景2 real：cordon / drain / uncordon 失败计入 `passed=false`；
  场景3 real：改为真实逐个删除最多 3 个 `app=api-gateway` Pod（无 Pod 标未执行、删除失败/健康非 200 标未通过），移除硬编码 true。
- 退出码：simulate 0；real 存在 `passed:false` ⇒ 1；前置不满足 ⇒ 3。

### backup-restore-test.sh

- 证据等级：simulate 报告头/环境表标 `SIMULATE（非真实证据…）`；结果表不再输出 `✅ 通过`；结论段改写为「证据边界」
  （删除「所有备份恢复测试均通过」断言）。
- `preflight_real`：缺 `kubectl` / namespace 不可达 / `postgres` 场景缺 `Deployment postgres` / `etcd` 场景缺 `etcdctl` ⇒ INCONCLUSIVE 报告 + `exit 3`。
- real 分支不再 `add_result true`：pg_dump / etcdctl snapshot save / kubectl get 仅做备份，**真实恢复未实现 ⇒ 如实标 `passed=false`**（detail 注明 restore 未实现）；
  应用数据场景在 real 模式下如实标 `passed=false`（仅 API 导出 + 本地拷贝）。
- 退出码：simulate 0；real 存在 `passed:false` ⇒ 1；前置不满足 ⇒ 3。

## 验证（kind 集群 `bdp-verify` v1.29.2，2026-12-30，kind 节点容器内 bash）

| 项 | 命令 | 结果 |
| --- | --- | --- |
| 语法 | `bash -n /tmp/failover-test.sh && bash -n /tmp/backup-restore-test.sh` | SYNTAX_OK |
| failover real（空 namespace） | `KUBECONFIG=/etc/kubernetes/admin.conf bash /tmp/failover-test.sh --mode real --namespace default` | `RC=3`；报告 `# 故障转移测试报告（INCONCLUSIVE）` + 缺 `app=api-gateway` Pod |
| failover simulate（pod） | `bash /tmp/failover-test.sh --mode simulate --target pod --url http://127.0.0.1:1` | `RC=0`；报告头 `证据等级: SIMULATE（非真实证据…）`；汇总列 `模拟（非证据）`；无 `✅` / 达标 |
| backup-restore real（postgres 空 ns） | `KUBECONFIG=/etc/kubernetes/admin.conf bash /tmp/backup-restore-test.sh --mode real --type postgres --namespace default` | `RC=3`；报告 `# 备份恢复测试报告（INCONCLUSIVE）` + 缺 `Deployment postgres` |
| backup-restore simulate（config） | `bash /tmp/backup-restore-test.sh --mode simulate --type config` | `RC=0`；报告头 SIMULATE 非证据；结果 `模拟（非证据）`；结论段为证据边界说明 |

## 边界（如实登记）

- **未做真实运行时演练**：failover real 的场景 1–3 实际执行路径（Pod 删除 / 节点 drain / 多副本滚动）未在集群实测
  （kind 内无 `app=api-gateway` 工作负载）；仅验证空 namespace 的前置 fail-closed 与 simulate 报告口径；其余分支经 `bash -n` 与代码审阅。
- **backup-restore real 的真实恢复未实现**：结果固定 `passed=false` + exit 1（诚实信号，不代表已经做过恢复验证）。
- 不宣称任何 RTO/RPO 达标；simulate 报告不作 PR-1 P3 证据；不改其它脚本 / 代码 / Chart / CI / `STATUS.yaml`；不新增组件。
