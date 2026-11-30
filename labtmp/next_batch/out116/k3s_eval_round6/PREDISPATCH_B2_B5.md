# PREREG v6 派发前登记（B2–B5）

- 登记时间（UTC）：2026-11-30T19:58:39Z
- 预注册文档：`out116/k3s_eval_round6/PREREG.md`
- **PREREG 自 B0/B1 派发以来保持字节不变**（本次派发前复核）：
  - 实测 SHA256 = `61294af5de758477a70d62643dd1d8075fd867302517567f8de175e825f4850e`
  - 旁文件 `PREREG.sha256` 记录值逐字相同；文件大小 42,437 B
- 实验分支：`exp/k3s-c-causal-v6`，HEAD = `2545c8001f3f34bb0ecd3f98d89ee5bb9c4c7c84`，
  `git ls-remote origin refs/heads/exp/k3s-c-causal-v6` 返回同一 SHA（**等待期不再 push**）
- 预算（PREREG §4.2 / §8）：总 `workflow_dispatch ≤ 7`。已用 B0、B1 共 2 次；
  本次派发 B2、B3、B4、B5 共 4 次 ⇒ 累计 **6/7**，余 1 个补证臂。

## 一、B0/B1 判定结论（PREREG §6 E0–E9 + §5.2）

判定器：`out116/k3s_eval_round6/judge_v6.py`（E0–E7 复用 v5 引擎 `out116/k3s_eval_round4/analyze_k3s_c.py`，口径不变；E8/E9 为 v6 新增）。
产出：`out116/k3s_eval_round6/judge_v6_B0B1/`、`out116/k3s_eval_round6/E8_mechanism_table_B0B1.md`。

| 臂 | 版本 | 动作 | E1 签名 | §5.2 归类 | M 规模 | E8.3 提前终局 verdict | E8 工件交叉核对 |
|---|---|---|---|---|---|---|---|
| B0 | v1.36.5+k3s1 | none | REFUSED（Pod 视角 5/5 refused） | K0（绿臂，非 §5.2 判定对象） | 81 | ACCEPT | PASS（570 条 delta 逐条一致） |
| B1 | v1.36.6+k3s1 | none | TIMEOUT（Pod 视角 5/5 timeout） | **K1** | 63 | ACCEPT | PASS（585 条 delta 逐条一致） |

**B1 = K1 ⇒ H-KR-A**：`M` 中 FORWARD 链**自身**命中的规则**恰为** kube-router netpol 跳转
（`FORWARD|-m comment --comment "kube-router netpol - TEMCG2JMHZYE7H7T" -j KUBE-ROUTER-FORWARD`，命中 5/5 目标），
且其下游子树 `KUBE-NWPLCY-TAIL` 的 `-m mark --mark 0x20000/0x20000 -j ACCEPT`（comment `accept netpol-ok`）**命中 5/5**。

## 二、本轮新测事实（B0/B1 直证，与 PREREG v6 §2.3 的旧表述有出入，如实登记）

1. **kube-router netpol 跳转在绿臂、红臂都存在，且都在 FORWARD 第 1 位**，comment 哈希两臂**同为**
   `TEMCG2JMHZYE7H7T`。⇒ PREREG v6 §5.1 假设 **H-KR-C 的旧表述**（「该跳转在红臂出现/前移而在绿臂不出现」）
   **被本次直接实测证伪**；H-KR-C 的其余部分（上游配置改动导致规则集形态变化）未被否证。
2. **绿臂与红臂的 FORWARD 链差异**：绿臂多一条第 6 位规则
   `-m comment --comment "KUBE-ROUTER rule to explicitly ACCEPT traffic that comply to network policies" -m mark --mark 0x20000/0x20000 -j ACCEPT`
   （绿臂 9 条 / 红臂 8 条）。该规则位于 KUBE-SERVICES（第 4 位）**之后**，故其本身不能解释绿臂为何拒连。
3. **真正的规则集形态差异在 kube-router 的 netpol 子树内**：
   - 红臂（B1）子树**有** `KUBE-NWPLCY-TAIL` 链，其 `-m mark --mark 0x20000/0x20000 -j ACCEPT` 命中 5/5；
   - 绿臂（B0）子树**无** `KUBE-NWPLCY-TAIL` 链（E8.4 表中该链零行）。
4. **`KUBE-SERVICES` 命中与否构成行为判别点**：
   - 绿臂：FORWARD 链的 `KUBE-SERVICES` 规则**命中 5/5** ⇒ 包到达 kube-proxy ⇒ REJECT 触发 ⇒ Pod 视角 refused；
   - 红臂：FORWARD 链的 `KUBE-SERVICES` 规则**未被命中**（delta = 0）⇒ 包在第 1 位的 netpol 子树内被终局 ACCEPT ⇒ timeout。

## 三、B4 的预注册预期（**先登记，再派发**，不做事后裁量）

PREREG v6 §4.4 把 B4 映射为 `insert_head_kube_router`，并规定「若与 v5 实测相反 ⇒ 记 INVALID 并如实报告，不改判据」。

由上面第 1 条的直接实测可知：红臂该跳转**已在第 1 位**，`insert_head` 在该前提下是**位置空操作**
⇒ 干预后 `before_ordinal == after_ordinal` ⇒ 触发 PREREG v6 §6 **E9.1**「不满足 ⇒ 该臂 INVALID，不计入判定」
（v5 §12.9.2 的 A3 教训）。

**预注册预期：B4 判 INVALID，不计入 E5d 判定。**
本次仍按 §4.4 **照常派发并如实记录结果**，**不做静默跳过**、不改判据、也不事后换臂。

## 四、本次派发映射（与 §4.4 逐行一致）

| 臂 | k3s 版本 | 动作 | 目的 |
|---|---|---|---|
| B2 | v1.36.6+k3s1 | `remove_kube_router` | 移除跳转 ⇒ 若 E1 翻回 REFUSED 则该跳转是红臂 timeout 的**必要条件**（E5b） |
| B3 | v1.36.6+k3s1 | `move_end_kube_router` | 跳转移到链尾 ⇒ 位置是否为充分因子（E5c） |
| B4 | v1.36.6+k3s1 | `insert_head_kube_router` | 位置方向性对照；**预期 INVALID（位置空操作）**（E5d） |
| B5 | v1.36.5+k3s1 | `remove_kube_router` | 绿臂正向充分性（E5e） |

并发隔离：`concurrency.group = nightly-e2e-${{ github.ref }}-${{ inputs.k3s_version }}-${{ inputs.forwards_chain_action }}`
⇒ 4 个臂的 (版本, 动作) 组合两两不同，**互不取消**。

## 五、判据口径未变更声明

本次登记**未改动任何判据口径**：E0–E7 仍用 v5 引擎原实现；E8/E9 按 PREREG v6 §6 原文实现。
唯一需要说明的实现澄清（不是口径变更）：

- **E1 的 PASS/FAIL 语义**：PREREG v6 §6 E1 只定义签名标签（REFUSED / TIMEOUT / OTHER / MIXED），未定义 PASS/FAIL。
  本实现取：**签名可判定且 ∈ {REFUSED, TIMEOUT} 且 Pod 视角样本 ≥ 3 ⇒ E1 PASS**；
  MIXED/OTHER ⇒ E1 FAIL（依 v5 实现澄清 7 的 §9.7 守卫，该签名不可作红/绿证据）。
  B0 = REFUSED（PASS）、B1 = TIMEOUT（PASS）。
- **§5.2「FORWARD 路径命中的规则」读法**：取 **FORWARD 链自身**命中的规则（与 PREREG v6 §2.3 表格
  「FORWARD = 1」及 §4.1「FORWARD 路径上唯一命中的规则」一致）；子树规则按其所在链单独计数。
  另一种宽读法（FORWARD 可达子图整体，v5 实现澄清 5 的口径）同时记录在 `judge_v6_B0B1/*.json` 的
  `classification_detail` 中，两种读法的差异已如实标注，未据此改判据。

## 六、盲区（沿用 PREREG v6 §9，不外推）

- 上游变更点归属（`pkg/agent/netpol/netpol.go` v1.36.5→v1.36.6 的 `NetPolDefaultDeny=false` 等）
  在因果层闭合前**只能标「机制推断」**；kube-router netpol 的版本区间对应关系仍未核实（§9.8）。
- 规则层干预 ≠ 更换 kube-router 版本：即使 B2/B3 翻转，**不得**据此断言「升级/降级 kube-router 即可修复」。
