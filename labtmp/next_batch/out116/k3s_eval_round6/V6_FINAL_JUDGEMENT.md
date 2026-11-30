# PREREG v6 六臂最终判定

> 判据来源：`out116/k3s_eval_round6/PREREG.md` §6（SHA256 见同目录 `PREREG.sha256`）。
> 机制规则集表：`E8_mechanism_table_all.md`（E8 的唯一依据）。

## 1. 判定汇总

| 臂 | 版本 | 动作 | run | E1 签名 | §5.2 归类 | E0 | E2 | E5a | E9.1 | E9.2 | E9.3 | E4.1 | E8 | 臂状态 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B0 | v1.36.5+k3s1 | none | 46489369394 | REFUSED | K0 | PASS | PASS | NA | NA | NA | NA | PASS | PASS | **VALID** |
| B1 | v1.36.6+k3s1 | none | 46489422235 | TIMEOUT | K1 | PASS | PASS | NA | NA | NA | NA | PASS | PASS | **VALID** |
| B2 | v1.36.6+k3s1 | remove_kube_router | 46501241882 | REFUSED | K2 | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **VALID** |
| B3 | v1.36.6+k3s1 | move_end_kube_router | 46501258007 | REFUSED | K4 | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **VALID** |
| B4 | v1.36.6+k3s1 | insert_head_kube_router | 46501273550 | TIMEOUT | K1 | PASS | PASS | PASS | FAIL | PASS | PASS | PASS | PASS | **INVALID** |
| B5 | v1.36.5+k3s1 | remove_kube_router | 46501291306 | REFUSED | K2 | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | **VALID** |

- **命中预注册结论行：#1**
- **结论键：`3-因果层已闭合：kube-router netpol 的 FORWARD 跳转为必要条件（机制直证）`**
- **证据等级：直证**

### 1.1 机制陈述（PREREG §5.3，仅在 K1 时陈述）

- kube-router netpol 的 FORWARD 跳转及其下游提前 ACCEPT 是红臂 timeout 的必要条件 —— **直证**（依据：PREREG §5.3 第 1 支（B2 remove 翻转））
- FORWARD 链内该跳转的位置（位于链首）是充分因子 —— **直证**（依据：PREREG §5.3 第 2 支（B3 move_end 翻转））

- **硬约束**：结论键「3-…」不得写成「已定位完整变更点」；上游变更点（k3s v1.36.5→v1.36.6 的 pkg/agent/netpol/netpol.go 改动）只能作为**候选**且仍标「机制推断」（PREREG §6 硬约束 + §5.3）。
- **上游变更点**：机制推断：上游变更点未独立取证（PREREG §9.8：kube-router 上游版本对应关系未核实）；规则层干预不等于「换一个 kube-router 版本」（PREREG §9.5）⇒ 不得断言「升级/降级 kube-router 到某版本即可修复」。

### 1.2 因果判据 E5b–E5f

| 判据 | 状态 | 依据 |
|---|---|---|
| E5b | **PASS** | B2（remove_kube_router）E1 签名=REFUSED（红臂 B1=TIMEOUT）⇒ 「kube-router netpol 的 FORWARD 跳转是红臂 timeout 的必要条件」得证（直证） |
| E5c | **PASS** | B3（move_end_kube_router，位置 1→链尾）E1 签名=REFUSED ⇒ 「FORWARD 链内该跳转的位置」是充分因子（直证） |
| E5d | **INVALID** | B4 判 INVALID（E9.1 位置空操作：before_ordinal=1 == after_ordinal=before_ordinal=1（marker 实测 BEFORE 链=1）vs after_ordinal=1 ⇒ 位置未改变 ⇒ 空操作）⇒ 按 PREREG §4.4 事先接受，不得读作「未翻转」证据，也不计入判定 |
| E5e | **PASS** | B5（绿臂 remove）E1 签名=REFUSED ⇒ 「该跳转对绿臂行为无影响」得证（直证） |
| E5f | **NA** | 无 VALID 臂翻转为 TIMEOUT ⇒ 无同形性证据 |

### 1.3 跨臂一致性 E7

| 判据 | 状态 | 依据 |
|---|---|---|
| E7.1 | **PASS** | B0 签名=REFUSED（须 REFUSED）、B1 签名=TIMEOUT（须 TIMEOUT） |
| E7.2 | **PASS** | B0/B1 组件清单（kube-system Pod 行）逐字一致: True |

## 2. 逐臂明细

### B0（v1.36.5+k3s1 / action=none / run=46489369394）—— VALID

- 行为签名：**REFUSED** {"refused": 5, "timeout": 0, "connected": 0, "oserror": 0, "other": 0, "samples": 5}
- §5.2 归类：**K0** —— 数据不足/矛盾：FORWARD 链命中数=6，命中 ACCEPT 规则数=1，但未满足 K1 的「恰为」条件
- E3 FORWARD 链顺序（pod_before 快照）：flannel=9 / kube-services=4 / **kube-router=1** / 链长=9 / flannel_first=False / kube_router_first=True
- E4.2 KUBE-SERVICES REJECT 命中（Pod 窗口）：**PASS** —— Pod 窗口内 KUBE-SERVICES REJECT 命中目标数=5/5
- E4.3 FLANNEL-FWD ACCEPT 命中（Pod 窗口）：**FAIL** —— Pod 窗口内 FLANNEL-FWD ACCEPT 命中目标数=0/5
- E4.1 阳性对照（host 视角）：**PASS** —— host 视角阳性对照 5 目标全命中: True；快照齐全: True
- E5a 干预自检：**NA** —— action=none，设计如此
- E9.1：**NA** —— action=none，设计如此，无干预可比对
- E9.2：**NA** —— action=none，无干预
- E9.3：**NA** —— action=none，无干预
- E8：**PASS** —— E8.1/E8.2/E8.4 规则集表见 E8_mechanism_table_all.md；E8.3 提前终局 verdict=ACCEPT；工件交叉核对=PASS
- before_ordinal：marker 报=None / BEFORE 链实测=1

### B1（v1.36.6+k3s1 / action=none / run=46489422235）—— VALID

- 行为签名：**TIMEOUT** {"refused": 0, "timeout": 5, "connected": 0, "oserror": 0, "other": 0, "samples": 5}
- §5.2 归类：**K1** —— M 中 FORWARD 链自身命中的规则恰为 kube-router netpol 跳转（FORWARD|-m comment --comment "kube-router netpol - TEMCG2JMHZYE7H7T" -j KUBE-ROUTER-FORWARD），且其下游子树内存在命中 ≥1 的 -j ACCEPT
- E3 FORWARD 链顺序（pod_before 快照）：flannel=8 / kube-services=4 / **kube-router=1** / 链长=8 / flannel_first=False / kube_router_first=True
- E4.2 KUBE-SERVICES REJECT 命中（Pod 窗口）：**FAIL** —— Pod 窗口内 KUBE-SERVICES REJECT 命中目标数=0/5
- E4.3 FLANNEL-FWD ACCEPT 命中（Pod 窗口）：**FAIL** —— Pod 窗口内 FLANNEL-FWD ACCEPT 命中目标数=0/5
- E4.1 阳性对照（host 视角）：**PASS** —— host 视角阳性对照 5 目标全命中: True；快照齐全: True
- E5a 干预自检：**NA** —— action=none，设计如此
- E9.1：**NA** —— action=none，设计如此，无干预可比对
- E9.2：**NA** —— action=none，无干预
- E9.3：**NA** —— action=none，无干预
- E8：**PASS** —— E8.1/E8.2/E8.4 规则集表见 E8_mechanism_table_all.md；E8.3 提前终局 verdict=ACCEPT；工件交叉核对=PASS
- before_ordinal：marker 报=None / BEFORE 链实测=1

### B2（v1.36.6+k3s1 / action=remove_kube_router / run=46501241882）—— VALID

- 行为签名：**REFUSED** {"refused": 5, "timeout": 0, "connected": 0, "oserror": 0, "other": 0, "samples": 5}
- §5.2 归类：**K2** —— FORWARD 链中不存在 -j KUBE-ROUTER-FORWARD 跳转 ⇒ H-KR-B（跳转缺失）
- E3 FORWARD 链顺序（pod_before 快照）：flannel=7 / kube-services=3 / **kube-router=absent** / 链长=7 / flannel_first=False / kube_router_first=False
- E4.2 KUBE-SERVICES REJECT 命中（Pod 窗口）：**PASS** —— Pod 窗口内 KUBE-SERVICES REJECT 命中目标数=5/5
- E4.3 FLANNEL-FWD ACCEPT 命中（Pod 窗口）：**FAIL** —— Pod 窗口内 FLANNEL-FWD ACCEPT 命中目标数=0/5
- E4.1 阳性对照（host 视角）：**PASS** —— host 视角阳性对照 5 目标全命中: True；快照齐全: True
- E5a 干预自检：**PASS** —— status=ok? True；多重集自检：before 集合减去被删那一条 vs AFTER ⇒ 相等；动作语义: AFTER 链中跳转 ordinals=[]（remove 要求 0 条）
- E9.1：**PASS** —— AFTER 链中 -j KUBE-ROUTER-FORWARD 出现 0 次（remove 类要求 0 次）⇒ 非空操作成立
- E9.2：**PASS** —— 探针前（pod_before_*）干预状态全部保持: True；探针后（pod_after_*）干预状态全部保持: True；5 个目标快照齐全: True
- E9.3：**PASS** —— 干预后 FORWARD 链中 -j KUBE-ROUTER-FORWARD 出现 0 次（期望 0）
- E8：**PASS** —— E8.1/E8.2/E8.4 规则集表见 E8_mechanism_table_all.md；E8.3 提前终局 verdict=ACCEPT；工件交叉核对=PASS
- before_ordinal：marker 报=1 / BEFORE 链实测=1

### B3（v1.36.6+k3s1 / action=move_end_kube_router / run=46501258007）—— VALID

- 行为签名：**REFUSED** {"refused": 5, "timeout": 0, "connected": 0, "oserror": 0, "other": 0, "samples": 5}
- §5.2 归类：**K4** —— 跳转存在、M 非空，但 FORWARD 链命中的不是它 ⇒ H-A（其他规则先命中）
- E3 FORWARD 链顺序（pod_before 快照）：flannel=7 / kube-services=3 / **kube-router=8** / 链长=8 / flannel_first=False / kube_router_first=False
- E4.2 KUBE-SERVICES REJECT 命中（Pod 窗口）：**PASS** —— Pod 窗口内 KUBE-SERVICES REJECT 命中目标数=5/5
- E4.3 FLANNEL-FWD ACCEPT 命中（Pod 窗口）：**FAIL** —— Pod 窗口内 FLANNEL-FWD ACCEPT 命中目标数=0/5
- E4.1 阳性对照（host 视角）：**PASS** —— host 视角阳性对照 5 目标全命中: True；快照齐全: True
- E5a 干预自检：**PASS** —— status=ok? True；多重集自检：before vs AFTER ⇒ 相等；动作语义: 跳转在链尾 ordinal=8/8
- E9.1：**PASS** —— before_ordinal=1（marker 实测 BEFORE 链=1）vs after_ordinal=8 ⇒ 位置确实改变（非空操作）
- E9.2：**PASS** —— 探针前（pod_before_*）干预状态全部保持: True；探针后（pod_after_*）干预状态全部保持: True；5 个目标快照齐全: True
- E9.3：**PASS** —— 干预后 FORWARD 链中 -j KUBE-ROUTER-FORWARD 出现 1 次（期望 1）
- E8：**PASS** —— E8.1/E8.2/E8.4 规则集表见 E8_mechanism_table_all.md；E8.3 提前终局 verdict=ACCEPT；工件交叉核对=PASS
- before_ordinal：marker 报=1 / BEFORE 链实测=1

### B4（v1.36.6+k3s1 / action=insert_head_kube_router / run=46501273550）—— INVALID

- 行为签名：**TIMEOUT** {"refused": 0, "timeout": 5, "connected": 0, "oserror": 0, "other": 0, "samples": 5}
- §5.2 归类：**K1** —— M 中 FORWARD 链自身命中的规则恰为 kube-router netpol 跳转（FORWARD|-m comment --comment "kube-router netpol - TEMCG2JMHZYE7H7T" -j KUBE-ROUTER-FORWARD），且其下游子树内存在命中 ≥1 的 -j ACCEPT
- E3 FORWARD 链顺序（pod_before 快照）：flannel=8 / kube-services=4 / **kube-router=1** / 链长=8 / flannel_first=False / kube_router_first=True
- E4.2 KUBE-SERVICES REJECT 命中（Pod 窗口）：**FAIL** —— Pod 窗口内 KUBE-SERVICES REJECT 命中目标数=0/5
- E4.3 FLANNEL-FWD ACCEPT 命中（Pod 窗口）：**FAIL** —— Pod 窗口内 FLANNEL-FWD ACCEPT 命中目标数=0/5
- E4.1 阳性对照（host 视角）：**PASS** —— host 视角阳性对照 5 目标全命中: True；快照齐全: True
- E5a 干预自检：**PASS** —— status=ok? True；多重集自检：before vs AFTER ⇒ 相等；动作语义: 跳转在链首 ordinal=1
- E9.1：**FAIL** —— before_ordinal=1（marker 实测 BEFORE 链=1）vs after_ordinal=1 ⇒ 位置未改变 ⇒ 空操作
- E9.2：**PASS** —— 探针前（pod_before_*）干预状态全部保持: True；探针后（pod_after_*）干预状态全部保持: True；5 个目标快照齐全: True
- E9.3：**PASS** —— 干预后 FORWARD 链中 -j KUBE-ROUTER-FORWARD 出现 1 次（期望 1）
- E8：**PASS** —— E8.1/E8.2/E8.4 规则集表见 E8_mechanism_table_all.md；E8.3 提前终局 verdict=ACCEPT；工件交叉核对=PASS
- before_ordinal：marker 报=1 / BEFORE 链实测=1

### B5（v1.36.5+k3s1 / action=remove_kube_router / run=46501291306）—— VALID

- 行为签名：**REFUSED** {"refused": 5, "timeout": 0, "connected": 0, "oserror": 0, "other": 0, "samples": 5}
- §5.2 归类：**K2** —— FORWARD 链中不存在 -j KUBE-ROUTER-FORWARD 跳转 ⇒ H-KR-B（跳转缺失）
- E3 FORWARD 链顺序（pod_before 快照）：flannel=8 / kube-services=3 / **kube-router=absent** / 链长=8 / flannel_first=False / kube_router_first=False
- E4.2 KUBE-SERVICES REJECT 命中（Pod 窗口）：**PASS** —— Pod 窗口内 KUBE-SERVICES REJECT 命中目标数=5/5
- E4.3 FLANNEL-FWD ACCEPT 命中（Pod 窗口）：**FAIL** —— Pod 窗口内 FLANNEL-FWD ACCEPT 命中目标数=0/5
- E4.1 阳性对照（host 视角）：**PASS** —— host 视角阳性对照 5 目标全命中: True；快照齐全: True
- E5a 干预自检：**PASS** —— status=ok? True；多重集自检：before 集合减去被删那一条 vs AFTER ⇒ 相等；动作语义: AFTER 链中跳转 ordinals=[]（remove 要求 0 条）
- E9.1：**PASS** —— AFTER 链中 -j KUBE-ROUTER-FORWARD 出现 0 次（remove 类要求 0 次）⇒ 非空操作成立
- E9.2：**PASS** —— 探针前（pod_before_*）干预状态全部保持: True；探针后（pod_after_*）干预状态全部保持: True；5 个目标快照齐全: True
- E9.3：**PASS** —— 干预后 FORWARD 链中 -j KUBE-ROUTER-FORWARD 出现 0 次（期望 0）
- E8：**PASS** —— E8.1/E8.2/E8.4 规则集表见 E8_mechanism_table_all.md；E8.3 提前终局 verdict=ACCEPT；工件交叉核对=PASS
- before_ordinal：marker 报=1 / BEFORE 链实测=1

## 3. 盲区与不外推（PREREG §9 原文适用）

- §9.8：kube-router 上游版本对应关系（v2.6.3-k3s1 → v2.11.1-k3s1）与 k3s v1.36.5→v1.36.6 的对应关系**本轮未核实** ⇒ 不得用 `kuberouter_netpol_diff/` 直接支持任何因果结论。
- §9.5：规则层干预 ≠ 换一个 kube-router 版本 ⇒ 即使翻转，也不得断言「升级/降级 kube-router 到某版本即可修复」。
- §9.4：单节点集群，多节点/跨节点转发路径不在覆盖范围。
- §9.9：kube-router netpol controller 重同步周期未实测。
