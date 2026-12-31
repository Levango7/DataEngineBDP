# 灾备演练脚本证据边界修复（disaster-recovery-test.sh）

> 日期：2026-12-29 ｜ 归属：部署设计线（deveco）｜ 性质：**kind 1.29.2 实测（real 前置 fail-closed / simulate 报告口径）+ 静态校验**
> 关联：`docs/adr/ADR-DEPLOY-002-数据可靠性分级与容灾口径.md`（PR #1078 待合并）；`design/运维/灾备方案.md` 首部订正

## 背景

- `design/运维/灾备方案.md` §1.4 的「实测达标」来自 `simulate` 报告（ADR-DEPLOY-002 已订正其口径）。
- 原 `tests/disaster-recovery/disaster-recovery-test.sh` 实测问题：real 模式 `kubectl` 失败全部 `|| true` 吞掉；
  报告硬编码「✅ 通过 / 达标」与「本次演练已达标」；**空集群也能产出 `passed:true`**；simulate 报告无「非证据」标识，
  容易被继续引用为实测达标依据。

## 改动（仅 `tests/disaster-recovery/disaster-recovery-test.sh`）

1. **证据等级**：simulate 报告头与第 1 节环境表标注 `SIMULATE（非真实证据：不得作为 RTO/RPO 或 PR-1 P3 依据）`；
   报告结论不再硬编码 ✅ / 达标，改为 `模拟（非证据）` / `通过` / `未通过/未执行`。
2. **real 前置校验（fail-closed）**：新增 `preflight_real`——缺 `kubectl` / namespace 不可达 /
   缺 `app=postgres-primary` Pod / 缺 `Deployment api-gateway` 任一 ⇒ 写 `INCONCLUSIVE` 报告并 `exit 3`，
   不执行场景、不产 `passed:true`。
3. **real 场景不再吞错**：删除主库 Pod / apply·delete NetworkPolicy 失败标记未执行；
   等待 health 200 超时不算通过；场景3 磁盘满注入未实现 ⇒ 如实标 `executed:false, passed:false`。
4. **退出码**：simulate 完成 0；real 全场景通过 0 / 存在未通过或未执行 1 / 前置不满足 3。
5. 报告 §7 改为「说明（证据边界）」，删除「本次演练已达标」等无依据表述。

## 验证（kind 集群 `bdp-verify`，kindest/node v1.29.2，2026-12-29，在 kind 节点容器内运行 bash）

| 项 | 命令 | 结果 |
| --- | --- | --- |
| 语法 | `bash -n /tmp/dr-test.sh` | SYNTAX_OK |
| real 空 namespace（前置缺失） | `KUBECONFIG=/etc/kubernetes/admin.conf bash /tmp/dr-test.sh --mode real --namespace default --out-dir /tmp/dr-real` | `RC=3`；报告标题 `# 灾备演练报告（INCONCLUSIVE）`，列出「缺少 app=postgres-primary Pod」「缺少 Deployment api-gateway」，结论「演练未执行：不得据此报告任何 RTO/RPO 或通过结论。」 |
| simulate 口径 | `bash /tmp/dr-test.sh --mode simulate --url http://127.0.0.1:1 --out-dir /tmp/dr-sim` | `RC=0`；报告头「证据等级: SIMULATE（非真实证据…）」；三场景结论均「模拟（非证据）」；`grep -c "✅\|已达标"` = 0 |

**未验证项（如实登记）**：real 全路径（前置满足后的场景 1–3 实际执行）未在 kind 跑通——本机 kind 无法导入
busybox 镜像（`kind load docker-image` / `image-archive` 报 `content digest ... not found`；`docker cp` 到 kind 节点
文件未落地）⇒ real 场景执行分支仅经 `bash -n` 与代码审阅，未做端到端实测。

## 边界

- 仅修 `disaster-recovery-test.sh`；同类问题可能也存在于 `backup-restore-test.sh` / `failover-test.sh`
  （仍使用 `|| true` 与 simulate 口径），另批处理。
- 不宣称任何 RTO/RPO 达标；simulate 报告不得作为 PR-1 P3 证据。
- 不改其它脚本、代码、Chart、CI、`STATUS.yaml`、`docs/production-readiness.json`；不新增组件。
