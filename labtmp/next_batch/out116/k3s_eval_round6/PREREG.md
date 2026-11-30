# PREREG v6 —— 盲区 (c) 因果层闭合：kube-router netpol 的 FORWARD 跳转

- 版本：v6（**开跑前写死**；事后只允许「修判据不改事实」，见 §11）
- 写入时间：2026-11-30（UTC+8）
- 写入位置：`labtmp\next_batch\out116\k3s_eval_round6\PREREG.md`（仓外，不随任何 PR 落 main）
- 继承关系：本文档是 **PREREG v5**（`out116\k3s_eval_round4\PREREG.md`，v1–v5 SHA256 见其 §12.6）的**后继**，不是替代。v5 的 §1–§12 原文继续有效；本文档只做**追加**：新目标、新臂、新判据、新预算。
- 实验分支：`exp/k3s-c-causal-v6`，基座 `origin/main` = `ea8014be73174af050b4b5e4eed51755d3feea0a`（PR #905 merge commit）
- 实验 worktree：`F:\Nexus\bdp-k3s-c-v6-wt`（主 worktree `F:\Nexus\DataEngineBDP` 不动）
- 授权出处：主理人 2026-11-30「想办法都解决，除非是硬件层面的」；v5 台账要求「新开独立预注册（新预算 + 新 PREREG 版本 + 新干预臂）」。
- 纪律：本文件落盘并取 SHA256 后，方可触发任何实验臂；触发时刻的分支 commit 与本文件 SHA256 一并记入证据。

---

## 1. 目标与边界

### 1.1 目标

把 v5 的结论「**机制层已定位，因果层未闭合（干预臂 A2 无效）**」推进到**因果层闭合**，即回答：

> 红臂（v1.36.6+k3s1）中 Pod 视角访问无端点 Service 由 timeout 而非 refused，**是否**由 kube-router netpol 在 filter 表 FORWARD 链首位插入的 `-j KUBE-ROUTER-FORWARD` 跳转（及其下游 `KUBE-NWPLCY-*` 的终局 ACCEPT）所导致？若是，能否通过**移除或移动该跳转**使行为可逆？

### 1.2 为什么 v5 不能闭合因果层（**不得改写 v5 的判定**）

v5 四臂最终判定（逐字取自 `out116/k3s_eval_round4/judge_wave3/report.json`）：

`FINAL_VERDICT key=2-机制层已定位，因果层未闭合（干预臂 A2 无效）`；detail = `A1=M1；A2 的 E5a 未通过 ⇒ 干预未生效 ⇒ 因果层未测（不得读作机制被证伪）`。

v5 三臂实测（`out116/k3s_eval_round4/judge_wave3/{A0,A1,A2,A3}.json`）：

| 臂 | 版本 | 动作 | E1 签名 | 归类 | 有效性 | 关键判据 |
|---|---|---|---|---|---|---|
| A0 | v1.36.5+k3s1 | none | REFUSED（5/5） | M0 | INVALID | E4.1 FAIL（host 阳性对照未逐目标满足） |
| A1 | v1.36.6+k3s1 | none | TIMEOUT（5/5） | **M1** | VALID | E4.1 PASS（5/5）；E4.2 FAIL（pod 窗口 REJECT 未命中） |
| A2 | v1.36.5+k3s1 | insert_head | REFUSED（5/5） | M0 | INVALID | E5a FAIL（`detail=flannel_jump_not_found`）⇒ **干预未生效 ⇒ 因果层未测** |
| A3 | v1.36.6+k3s1 | move_end | TIMEOUT（5/5） | M1 | VALID | E5a PASS，但 `move_end` 在红臂是**位置空操作**（flannel 跳转本就在第 8/8 位） |

**v5 的因果缺口（逐字）**：
1. A2 的干预对象是 **flannel 的 FORWARD 跳转**，而 A1 实测 FORWARD 链命中的是 **kube-router netpol 的跳转** ⇒ **干预对象与命中对象不是同一条规则** ⇒ A2 的 INVALID 不构成对命中规则的证伪。
2. A3 的 `move_end` 作用于 flannel 跳转，同样不是命中对象 ⇒ 只能作**确认性证据**。
3. v5 §5.3 的 M1 归属陈述「变更点 = flannel 依赖 v0.28.4 → v0.28.10 ⇒ 改变 flannel 规则位置」**在 A1 实测下未成立**：A1 的 M 集合里 FORWARD 路径命中数 = **1**，且那一条是 kube-router netpol 的跳转，不是 flannel。

⇒ 因此 v6 **换干预对象**：`flannel 跳转` → `kube-router netpol 的 FORWARD 跳转`。

### 1.3 不在本轮范围（不得外推、不得顺手做）

1. 不升级 main 的 k3s pin（main 侧 `.github/workflows/nightly-e2e.yml:334` 的 `K3S_VERSION_PIN` 保持 `v1.36.5+k3s1`；本轮只在**实验分支**用 `workflow_dispatch` 的 `k3s_version` 输入覆盖）。
2. 不开 PR、不合并、不落台账/板面（落笔=改 main，需另行授权）。本轮产出＝实验分支代码 + 仓外证据 + 仓外结论报告。
3. 不对 v1.37.x 以外版本做任何外推；v1.37.2 不在臂空间内（沿用 v5 §9.3）。
4. 不修改业务部署、不改 k3s 配置（除 `INSTALL_K3S_VERSION` 与本轮显式定义的 FORWARD 链规则层干预外）。
5. **不重新验证 v5 已闭合的部分**（A0/A1 的 L1 签名、E4.1 阳性对照口径、marker 契约）；v5 的结论**一字不改**，v6 只做追加。
6. 不动 `docs/KNOWN-FAILURES.md`、不动板面、不动 CHANGELOG（与台账、板面相关的落笔另行授权）。

---

## 2. 已知事实基线（分层，每条带出处）

### 2.1 行为层（v5 已实测，v6 沿用）

| 事实 | 出处 |
|---|---|
| 绿臂 v1.36.5+k3s1：Pod 视角 `outcome=refused`，耗时 17.8–19.6ms | `out116/k3s_eval_round3/job_140828882103_all.txt` |
| 红臂B v1.36.6+k3s1：Pod 视角 `outcome=timeout`，耗时 10019.6–10026.2ms | `out116/k3s_eval_round3/job_140828991876_all.txt` |
| 红臂C v1.37.2+k3s1：Pod 视角 `outcome=timeout` | `out116/k3s_eval_round3/job_140829114538_all.txt` |
| 三臂 `KUBE-SERVICES` 链内「无端点 Service」的 REJECT 规则**文本完全一致** | 同上三份日志 `RULE_HIT source=iptables-save` 段 |
| 红臂 tcpdump：Pod 的 SYN 到达 `cni0 In`，**无任何 Out 帧、无 ICMP** ⇒ 包到宿主后被静默丢弃，且未被 DNAT | 上一轮 `ICMP_CAPTURE_SUMMARY scope=host total_lines=97 icmp_lines=0 syn_lines=20` |

### 2.2 测量污染（沿用 v5 §2.2，判据必须能区分）

- 绿臂首个 Pod 样本 delta=**-1**（BEFORE pkts=1/bytes=60 → AFTER pkts=0/bytes=0，时间戳 02:23:26.642→.647）：kube-proxy 在快照之间**重建了 KUBE-SERVICES 链**，计数器归零。
  出处：`job_140828882103_all.txt:594,596,598`。
- ⇒ **负 delta ≠ 未命中**，而是「计数器被重置」。判据必须区分 `counter_reset` 与 `no_hit`（§6 E4）。
- ⇒ 「宿主机视角 delta=+1」是本臂内的**阳性对照**：同臂、同规则、同服务，host 源命中 ⇒ 计数器体系有效。

### 2.3 规则层（本轮新增实测，v6 的设计依据）

**本节全部数字来自 `out116/k3s_eval_round4/judge_wave3/A1.json` 的本机复算**（复算脚本：`labtmp/next_batch/analyze_m_set.py`、`labtmp/next_batch/extract_kr_forward.py`）。

A1（R0，v1.36.6+k3s1，无干预）判定摘要：

| 判据 | 结果 | 原文 |
|---|---|---|
| E1 | TIMEOUT | `signature=TIMEOUT`（5/5 目标） |
| E3 | PASS | `flannel_jump_line=[8] kube_services_jump_line=[4] flannel_first=False policy=['DROP']` |
| E4.1 | PASS | `host_view REJECT delta>=1 for all 5 targets (positive control): probe-empty-svc,llm-gateway,infra-provider-cloud,infra-provider-private,catalog` |
| E4.2 | FAIL | `pod_window REJECT hit=False` |
| E4.3 | FAIL | `pod_window FLANNEL-FWD ACCEPT hit=False` |
| E4.4 | NA | `M size=63` |

**M 集合（Pod 窗口内 delta ≥ 1 的规则集合）规模 = 63**，按链名分布（本机复算实测）：

| 链名 | 命中规则数 |
|---|---|
| KUBE-ROUTER-INPUT | 12 |
| KUBE-ROUTER-OUTPUT | 12 |
| INPUT | 5 |
| KUBE-POD-FW-6XFLD3USPW6ZJNDT | 5 |
| OUTPUT | 4 |
| KUBE-POD-FW-CMFQ4I2IO2ZGMZL6 / DJRHVIL4WG4WUUTL / DTSVO66P54CFCVUB / PC7NVRYX65545TPY / PTHUJKB45GJTDZ52 / QHUHSFEODCMQEBBA / TSS2OSUJT57YNLLR / U46LGKMIXXFMB7WD / WNXJN56YPKGESDGC | 各 2 |
| **KUBE-ROUTER-FORWARD** | **2** |
| **FORWARD** | **1** |
| KUBE-NWPLCY-COMMON | 1 |
| KUBE-NWPLCY-DEFAULT | 1 |
| KUBE-NWPLCY-TAIL | 1 |
| KUBE-POD-FW-6ILDW5Q2IMDS5I57 | 1 |

**FORWARD 路径上命中的规则仅 1 条**（实测原文）：

```
FORWARD|-m comment --comment "kube-router netpol - TEMCG2JMHZYE7H7T" -j KUBE-ROUTER-FORWARD
```

命中目标 5/5（`probe-empty-svc` / `llm-gateway` / `infra-provider-cloud` / `infra-provider-private` / `catalog`）。

**命中链的完整机制顺序（实测，5/5 目标逐条命中）**：

```
FORWARD[1]  -j KUBE-ROUTER-FORWARD          （kube-router netpol 跳转，位于 FORWARD 第 1 位）
  └─ KUBE-ROUTER-FORWARD
       ├─ -s 10.42.0.20/32 -j KUBE-POD-FW-6XFLD3USPW6ZJNDT     （5/5）
       └─ -j KUBE-NWPLCY-TAIL                                   （5/5）
            ├─ KUBE-NWPLCY-COMMON  -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT   （5/5）
            ├─ KUBE-NWPLCY-DEFAULT -j MARK --set-xmark 0x10000/0x10000                    （5/5）
            └─ KUBE-NWPLCY-TAIL    -m mark --mark 0x20000/0x20000 -j ACCEPT                （5/5）
  └─ KUBE-POD-FW-6XFLD3USPW6ZJNDT
       ├─ -j KUBE-NWPLCY-COMMON    （5/5）
       ├─ -j KUBE-NWPLCY-DEFAULT   （5/5）
       ├─ -j MARK --set-xmark 0x0/0x10000      （5/5）
       ├─ -j MARK --set-xmark 0x20000/0x20000  （5/5）
       └─ -j ACCEPT                （5/5）★终局 verdict
```

**A1 实测的 FORWARD 链 8 条规则**（`judge_wave3/A3.json` 的 `e5.chain_before`，与 A1 同构，v5 §12.9.2 原文）：

```
FORWARD[1] -j KUBE-ROUTER-FORWARD   （kube-router netpol）
FORWARD[2] -j KUBE-PROXY-FIREWALL
FORWARD[3] -j KUBE-FORWARD
FORWARD[4] -j KUBE-SERVICES          （kube-proxy）
FORWARD[5] -j KUBE-EXTERNAL-SERVICES
FORWARD[6] -j DOCKER-USER
FORWARD[7] -j DOCKER-FORWARD
FORWARD[8] -j FLANNEL-FWD            （flanneld forward）
```

⇒ **kube-router netpol 的跳转在 FORWARD 第 1 位，kube-proxy 的 `KUBE-SERVICES` 在第 4 位** ⇒ Pod 源流量在第 1 位即进入 kube-router 的 netpol 子树，而该子树内存在命中 5/5 的 **`-j ACCEPT`**（filter 表终局 verdict）⇒ 流量**不再返回 FORWARD 链继续向后走** ⇒ **永远到不了第 4 位的 KUBE-SERVICES** ⇒ 无端点 Service 的 REJECT 永不触发 ⇒ Pod 视角表现为 timeout（包被 ACCEPT 后被静默丢弃，无 ICMP）。

**证据等级声明（强制）**：上段整条机制链是**机制推断**，不是机制直证。它由「规则顺序 + 逐规则命中计数器」推出，**尚未**经过「移除该跳转后行为可逆」的干预验证。v6 的全部目的就是把它升级为直证或证伪。

### 2.4 上游源码层（v5 §2.3 沿用 + 本轮新增 netpol 改动）

v5 已确立（沿用，不重复论证）：kube-proxy 用 `EnsureRule(Prepend, ...)` 把 `FORWARD → KUBE-SERVICES` 插到链首且仅在 full sync 时安装；kube-router / flannel / kube-proxy 均**不以独立镜像存在**（`k3s-images.txt` 仅 8 行，无三者）；k3s 无 `--flannel-arg` 透传。

**本轮新增（实测）**：k3s v1.36.5 → v1.36.6 的 `pkg/agent/netpol/netpol.go` 有实质改动（出处：`out116/k3s_eval_round4/k3s_1365_1366_pkg_diff.patch`、`k3s_1365_1366_core_diff.patch`）：

| 改动 | 内容 |
|---|---|
| 新增依赖 | `pkg/svcip` |
| `krConfig.NetPolDefaultDeny` | 改为 `false` |
| `krConfig.StrictExternalIPValidation` | 改为 `false` |
| `krConfig.UseNftablesForNetpol` | 改为 `false` |
| handler 构造 | `netpol.NewIPTablesHandlers(krConfig)` |
| NetworkPolicyController 签名 | `podInformer, npInformer, nsInformer` → `krInformers`（新增 `NetworkPolicies()` informer） |
| `krConfig.RunFirewall` / `RunRouter` / `RunServiceProxy` | 两版**一致**（`true` / `false` / `false`） |

**判定状态（不得越级）**：上述改动**是否导致** kube-router netpol 在红臂上于 FORWARD 链首插入跳转，**目前未判定**。v6 §5 的假设族 H-KR-C（配置改动）需要 E8/E9 的实测来定夺。本节只登记「改动存在且已定位到文件与符号」，**不写因果结论**。

**另一条上游线索（实测存在，本轮不作为依据）**：`out116/k3s_eval_round4/kuberouter_netpol_diff/` 存有 kube-router netpol 从 **v2.6.3-k3s1 → v2.11.1-k3s1** 的上游 diff。本轮**不据此下结论**——该版本区间与 k3s v1.36.5→v1.36.6 的版本对应关系尚未逐项核实（**盲区，见 §9**）。任何引用都必须先给出该区间对应关系的独立证据，否则不得写入结论。

---

## 3. 分层口径（结论必须分层陈述，不得跨层）

沿用 v5 §3 的四层定义，本轮补充「证据等级」标记：

| 层 | 含义 | 本轮取证 |
|---|---|---|
| L1 行为层 | Pod 内视角连无端点 Service 是 refused 还是 timeout | 探针 `PROBE_RESULT` |
| L2 规则层 | filter 表里有哪些规则、顺序如何、探测窗口内哪条规则命中 | 全表快照 + 逐规则计数器 |
| L3 机制层 | 哪个组件的哪条规则导致 L2 的差异 | 分类判定树 + 组件清单 + 日志时序 |
| L4 因果层 | 干预该规则后行为是否可逆（该规则是否必要/充分） | **本轮干预臂（kube-router netpol 跳转）** |

**证据等级（每条结论必须带标记）**：

- **直证**：有干预臂翻转/证伪的直接实验证据。
- **机制推断**：由规则顺序 + 计数器推出，未经干预验证。
- **事实**：原始可回溯的观测值（不涉及因果）。

**纪律**：L1 差异 ≠ L4 因果。L2/L3 未经干预臂验证时，只能称「机制推断」；只有干预臂翻转成功才升级为「机制直证」。

---

## 4. 臂设计

### 4.1 干预对象的选择依据（**先写死，不做事后自由裁量**）

v6 选 kube-router netpol 的 FORWARD 跳转，依据三条**已实测**事实：

1. A1 实测 FORWARD 路径上命中的规则**只有 1 条**，就是它（§2.3）。
2. 它位于 FORWARD **第 1 位**，而 `KUBE-SERVICES` 在第 4 位（§2.3）。
3. 它的下游子树里有命中 5/5 的 **`-j ACCEPT`**（终局 verdict）（§2.3）。

⇒ 干预它，是唯一能直接检验「流量被提前 ACCEPT、到不了 KUBE-SERVICES」这条机制推断的动作。

### 4.2 臂表

| 臂 ID | k3s 版本 | 干预动作 | 目的 | 预注册预期 |
|---|---|---|---|---|
| **B0 (G0')** | v1.36.5+k3s1 | none | 绿臂基线 + 新取证通道（kube-router 跳转在绿臂是否存在、位于何处） | L1=REFUSED；记录绿臂 FORWARD 链是否含 kube-router 跳转 |
| **B1 (R0')** | v1.36.6+k3s1 | none | 红臂基线 + **E8 规则集取证** | L1=TIMEOUT；`KUBE-ROUTER-FORWARD` 链规则集与逐规则 delta 完整可取 |
| **B2 (R2a)** | v1.36.6+k3s1 | `remove_kube_router` | **移除** kube-router netpol 跳转 ⇒ 流量应能到达第 4 位 KUBE-SERVICES | 若 L1 翻回 REFUSED ⇒ **该跳转是红臂 timeout 的必要条件**（因果直证） |
| **B3 (R2b)** | v1.36.6+k3s1 | `move_end_kube_router` | 把该跳转**移到链尾**（仍在链内，位置改变） | 若 L1 翻回 REFUSED ⇒ **位置是充分因子**；若仍 TIMEOUT ⇒ 位置非充分因子，但「链内存在」可能是必要条件 |
| **B4 (R2c)** | v1.36.6+k3s1 | `insert_head_kube_router` | 把该跳转**移到链首**（对照 B3，检验位置方向性） | 若仍 TIMEOUT ⇒ 排除「位置在链首」单独为充分因子 |
| **B5 (G2)** | v1.36.5+k3s1 | `remove_kube_router` | 在**绿版本**上移除同一跳转（若存在） | 若 L1 翻为 TIMEOUT ⇒ **该跳转是 refused 的充分因子**（正向充分性） |

**预算**：B0–B5 共 **6 臂**，加补证臂 ≤ **1** 个 ⇒ **总 workflow_dispatch ≤ 7**（**新预算，不沿用 v5 §8 的 6/6**；v5 的 6/6 已用满，见 §1.2）。

### 4.3 干预语义（只改 filter 表 FORWARD 链的 kube-router netpol 跳转）

新增 4 个动作（实现：`scripts/k3s-forward-chain-intervention.sh`，常量 `KUBE_ROUTER_TARGET="KUBE-ROUTER-FORWARD"`、`KUBE_ROUTER_COMMENT_PREFIX="kube-router netpol"`）：

| 动作 | 语义 | 脚本分支 |
|---|---|---|
| `remove_kube_router` | 删除 FORWARD 链中该跳转 | `do_kube_router_intervention` 的 remove 分支 |
| `move_end_kube_router` | 删除后 `-A FORWARD` 重建到链尾 | move 分支（`-A`） |
| `insert_head_kube_router` | 删除后 `-I FORWARD 1` 重建到链首 | move 分支（`-I`） |
| `prepend_kube_router` | 目标集群上该跳转**不存在**时，用预注册 fallback 哈希新建到链首 | prepend 分支 |

**定位口径（防误匹配）**：按 **target 精确匹配**（`-j KUBE-ROUTER-FORWARD$`）**＋ comment 前缀校验**（`--comment "kube-router netpol`）双重条件；**不**按完整 comment 原文匹配（哈希逐集群可能不同，按原文匹配会误判「不存在」）。

**哈希纪律（强制）**：移动/重建必须**原样沿用**原文 comment 里的哈希。换哈希 ⇒ kube-router 的 `EnsureRule` 认为「规则不存在」而再插一条它自己的 ⇒ 出现 **2 条跳转** ⇒ E5a 判 INVALID。脚本已实现 `kube_router_hash()` 取原值并回填。

**fallback 哈希（仅 prepend 用）**：`TEMCG2JMHZYE7H7T`，来源 = v1.36.6 的 A1r 与 A3 两臂实测同值（v5 §12.9.2 与本轮 §2.3）。若目标集群实际哈希不同 ⇒ kube-router 会再插一条 ⇒ 重复跳转 ⇒ E5a 判 INVALID。

**remove 的多重集自检口径**：before 集合**减去**被删那一条（≠ 整个 before 集合必须保持）。

**已知副作用（如实声明）**：
1. 删除+重建会**清零该规则自身计数器**；干预窗口内若 kube-router 的 netpol resync 恰好落在「已删未建」的空隙，会产生重复规则 ⇒ 脚本自检并判该臂无效（见 §6 E5a）。
2. `remove` 之后 kube-router 的 netpol controller 可能在下一轮 sync 把跳转**重新建回链首** ⇒ 干预窗口可能被自动撤销 ⇒ **必须**在探针前记录 `INTERVENTION_RESULT` 并在探针后复查链状态（见 §6 E9）。
3. kube-router 的跳转 comment 哈希由 NetworkPolicy 内容决定 ⇒ **不同集群/不同 Policy 集合下哈希可能不同** ⇒ `prepend` 只能作为**补证臂**，不能作为主臂（哈希不符即 INVALID）。

### 4.4 动作的预注册映射（不做事后自由裁量）

B0/B1 之外的臂在**开跑前**已由 §2.3 的实测事实唯一确定，不依赖任何待测结果：

| 臂 | 动作 | 理由（开跑前已定） |
|---|---|---|
| B2 | `remove_kube_router` | §2.3：FORWARD 路径命中仅此一条规则；其下游有终局 ACCEPT |
| B3 | `move_end_kube_router` | §2.3：它在第 1 位、KUBE-SERVICES 在第 4 位 ⇒ 位置是可干预变量 |
| B4 | `insert_head_kube_router` | B3 的方向性对照 |
| B5 | `remove_kube_router` | 绿臂正向充分性检验 |

**若 B0 实测绿臂的 FORWARD 链中不存在该跳转** ⇒ B5 的 `remove_kube_router` 无可删对象 ⇒ B5 判 **INVALID**（E5a），**不得**改用 `prepend_kube_router` 补救（那会改变臂的语义）。B5 的 INVALID 已在预注册中**事先接受**。

### 4.5 为什么必须新开干预臂（v5 教训，不可省）

v5 §12.9.2 原文：A3 的 `move_end` 在红臂是**位置空操作**（flannel 跳转本就在第 8/8 位），E5a 之所以 PASS，是因为判据只要求「`flannel_jump_line` == FORWARD 链规则总数」，**空操作同样满足该条件**。

⇒ v6 的 E5a **必须**额外要求 `before_ordinal != after_ordinal`（位置真的变了）或「规则确实被移除」，否则该臂 INVALID、不计入判定。干预脚本已配套输出 `before_ordinal`（实测：`INTERVENTION_RESULT action=... detail=... before_ordinal=<n>`）。

---

## 5. 预注册假设族与分类判定树

### 5.1 假设

沿用 v5 §5.1 的 H-A/H-B/H-C/H-D，并**新增**：

- **H-KR-A（kube-router 提前 ACCEPT 类）**：红臂中 Pod 源流量在 FORWARD 第 1 位的 kube-router netpol 跳转处被其下游的 `-j ACCEPT` 提前接受 ⇒ 永不到达第 4 位 KUBE-SERVICES ⇒ REJECT 不触发。
- **H-KR-B（kube-router 跳转缺失类）**：红臂中该跳转**不存在** ⇒ 流量直接走到 KUBE-SERVICES ⇒ 不应由本轮机制解释（此时红臂成因在别处）。
- **H-KR-C（上游配置改动类）**：k3s v1.36.5→v1.36.6 的 `pkg/agent/netpol/netpol.go` 改动（`NetPolDefaultDeny=false` 等）改变了 kube-router netpol 在红臂上的规则集形态 ⇒ 该跳转在红臂出现/前移而在绿臂不出现。

### 5.2 分类判定树（**由实测数据机械判定，不靠推理填空**）

在 B1（R0'）的 **Pod 视角探测窗口**内，用全 filter 表逐规则 pkts 增量集合 `M` 判定：

| 实测条件 | 归类 | 含义 |
|---|---|---|
| `M` 中 FORWARD 路径命中的规则**恰为** kube-router netpol 跳转（target=KUBE-ROUTER-FORWARD），且其下游子树内存在命中 ≥1 的 `-j ACCEPT` | **K1 ⇒ H-KR-A** | 提前终局 ACCEPT 成立 |
| FORWARD 链中**不存在** `-j KUBE-ROUTER-FORWARD` 跳转 | **K2 ⇒ H-KR-B** | 跳转缺失，红臂成因在别处 |
| 该跳转存在但 `M` 中 FORWARD 路径命中数为 0 | **K3 ⇒ H-C** | 包未命中 filter 表任何规则 |
| 该跳转存在、`M` 非空但 FORWARD 路径命中的**不是**它 | **K4 ⇒ H-A（其他规则先命中）** | 有别的规则先命中 |
| 该跳转存在、FORWARD 路径命中的是它、但其下游子树内**无**任何命中 ACCEPT | **K5 ⇒ H-KR-A 的弱化形态** | 提前接受未成立，机制待细化 |
| 上述均不成立（数据不足/矛盾） | **K0** | 该臂不产出机制结论，只产出事实 |

**多分类并存时的优先级（预注册）**：K2 > K1 > K3 > K4 > K5。

（K2 优先于 K1 的理由：若跳转根本不存在，「移除它」类干预无从谈起，H-KR-A 的前提就不成立。）

### 5.3 机制归属与上游变更点的对应（仅在分类成立后陈述）

若归类为 **K1**，机制陈述候选为（按 §6 E9 的干预结果选择其一）：

- 若 B2（remove）**翻转**（E1 翻回 REFUSED）⇒ 机制陈述＝「**kube-router netpol 的 FORWARD 跳转及其下游提前 ACCEPT 是红臂 timeout 的必要条件**」，证据等级＝**直证**。
- 若 B3（move_end）**翻转** ⇒ 机制陈述＝「**FORWARD 链内该跳转的位置**是充分因子」，证据等级＝**直证**（仅针对位置，不针对「链内存在」）。
- 若 B2/B3 **均不翻转** ⇒ 机制陈述＝「该跳转**不是**唯一成因 / 其存在不充分」，证据等级＝**直证（证伪方向）**；此时不得再宣称 H-KR-A 成立，须按 §6 E9 的映射给出「排除到哪一层」的边界。

**上游变更点归属（仅在因果层闭合后才可陈述）**：若因果层闭合，则可进一步对照 §2.4 的 `pkg/agent/netpol/netpol.go` 改动集，提出「变更点 = k3s `pkg/agent/netpol/netpol.go` 的 `krConfig.NetPolDefaultDeny=false` / `UseNftablesForNetpol=false` / `krInformers` 替换」等**候选**归属。
**该归属仍标「机制推断」**，除非能给出「改动 → 规则集形态」的直接实测因果证据（如 kube-router 自身的 EnsureRule 路径与该配置项的对应关系）。v5 §9.5 的纪律同样适用于此：**规则层干预不等价于「换一个 kube-router 版本」**，即使翻转，也不得据此断言「升级/降级 kube-router 到某版本即可修复」。

---

## 6. 判据（逐条、机械可判）

### E0 臂有效性（不满足 ⇒ 该臂 `INVALID`，不得计入判定）

- E0.1 k3s 实际版本 == 臂指定版本（安装步骤已有断言）。
- E0.2 节点 Ready，且 Pod 视角探针样本数 ≥ 3。
- E0.3 存在成对的 `pod_before_*` / `pod_after_*` 全 filter 表快照，且 filter 表非空。

### E1 行为签名（L1）

样本取 Pod 视角 `PROBE_RESULT` 行（outcome ∈ {refused, timeout, connected, oserror:*}）：
- REFUSED 样本：`outcome=refused` 且 `elapsed_ms < 1000`
- TIMEOUT 样本：`outcome=timeout` 且 `elapsed_ms >= 9000`
- 签名：
  - `REFUSED`：refused ≥ 3 且 timeout = 0
  - `TIMEOUT`：timeout ≥ 3 且 refused = 0
  - `OTHER`：connected ≥ 1，或 oserror:* ≥ 1，或 refused/timeout 均 < 3
  - `MIXED`：其余（同时存在 refused 与 timeout，且各自 < 3）

### E2 取证完整性（L2）

- E2.1 filter 全表快照（带计数器）在 Pod 视角窗口前后各存在 1 份，来源 `source=` 已记录。
- E2.2 FORWARD 链顺序（`FORWARD_ORDER`）在 BEFORE/AFTER 两份都有。
- E2.3 nft 原生 ruleset（`nft list ruleset`）至少落盘 1 份。

### E3 FORWARD 链顺序（L2）

从 `FORWARD_ORDER`（只数 `-A FORWARD` 行，序号 1-based）：
- `flannel_jump_line` = 第一条 `-j FLANNEL-FWD` 的序号（无则 `absent`）
- `kube_services_jump_line` = 第一条 `-j KUBE-SERVICES` 的序号（无则 `absent`）
- `kube_router_jump_line` = 第一条 `-j KUBE-ROUTER-FORWARD` 的序号（无则 `absent`）★**v6 新增**
- `flannel_first` = (flannel_jump_line 存在) AND (kube_services_jump_line = absent OR flannel_jump_line < kube_services_jump_line)
- `kube_router_first` = (kube_router_jump_line = 1) ★**v6 新增**

### E4 命中规则（L2，含阳性对照与污染识别）

逐规则 delta 计算：按「链名 + 规则原文」匹配 BEFORE/AFTER 两份全表快照。
- `delta_pkts = after - before`；**delta < 0 ⇒ 判定 `counter_reset`（该规则不可用于命中判定）**，不得记为「未命中」。
- E4.1 **阳性对照**：同臂同目标的 **host 视角** delta 对 KUBE-SERVICES 的 REJECT 规则应 ≥ 1；若不满足 ⇒ 计数器体系不可信，该臂 E4 全部作废（`INVALID`）。
- E4.2 `reject_hit` = KUBE-SERVICES 链中 target=REJECT 的规则在 Pod 窗口内 delta ≥ 1。
- E4.3 `flannel_accept_hit` = FLANNEL-FWD 链中 `-s <flannelNetwork> -j ACCEPT` 规则在 Pod 窗口内 delta ≥ 1。
- E4.4 `M` = Pod 窗口内 delta ≥ 1 的规则集合（排除 counter_reset 项）。

### E5 干预有效性与因果（L4）

- E5a **干预自检**（v6 收紧，v5 教训见 §4.5）：干预后 `INTERVENTION_RESULT status=ok`，且：
  - `remove_kube_router`：该跳转在 AFTER 链中**不存在**（`kube_router_jump_line == absent`），且其余规则**多重集不变**（before 集合减去被删那一条 == after 集合）。
  - `move_end_kube_router` / `insert_head_kube_router`：该跳转在 AFTER 链中的序号符合动作语义（链尾 / 第 1 位），且 **`before_ordinal != after_ordinal`**，且其余规则多重集不变。
  - `prepend_kube_router`：该跳转在 AFTER 链中**恰有 1 条**且位于第 1 位，且其 comment 哈希 == 预注册 fallback 哈希。
  - `none`：无干预，设计如此。
  - 任一条不满足 ⇒ 该臂 `INVALID`（干预未生效），不计入判定。
- E5b **B2（R2a）因果判据**：E5a 通过且 E1 签名 `= REFUSED` ⇒ 「**kube-router netpol 的 FORWARD 跳转是红臂 timeout 的必要条件**」得证（**直证**）；E5a 通过且 E1 签名 `= TIMEOUT` ⇒ 「该跳转的**存在**单独不是充分因子」得证（**直证，证伪方向**）。
- E5c **B3（R2b）因果判据**：E5a 通过且 E1 签名 `= REFUSED` ⇒ 「**FORWARD 链内该跳转的位置**是充分因子」得证（**直证**）；E5a 通过且 E1 签名 `= TIMEOUT` ⇒ 「位置因子被证伪」得证（**直证**）。
- E5d **B4（R2c）方向性对照**：E5a 通过且 E1 签名 `= TIMEOUT` ⇒ 「该跳转位于链首**本身**不是充分因子」得证；若 `= REFUSED` ⇒ 说明位置方向本身可致翻转（与 B3 矛盾 ⇒ 记 `INVALID` 并如实报告，不改判据）。
- E5e **B5（G2）充分性判据**：E5a 通过且 E1 签名 `≠ REFUSED` ⇒ 「该跳转是绿臂 refused→timeout 的**充分因子**」得证（**直证**）；E5a 通过且 E1 签名 `= REFUSED` ⇒ 「该跳转对绿臂行为无影响」得证（**直证**）。
- E5f **同形性**（次级，不替代 E5b/E5c/E5d/E5e）：某臂翻转后的签名恰为 `TIMEOUT` ⇒ 与红臂签名同形（更强的同形证据）。

### E6 组件归属（L3）

- E6.1 `kubectl -n kube-system get pods -o wide` 中是否存在 kube-router / kube-proxy Pod（记录原文）。
- E6.2 `crictl images` 中是否存在 flannel / kube-proxy / kube-router 镜像（记录原文，预期为空 ⇒ 佐证「组件在进程内」）。
- E6.3 k3s 日志中 flannel bootstrap / kube-proxy sync / kube-router netpol 的时序（记录原文行）。

### E7 跨臂一致性

- E7.1 B0 的 E1 签名必须是 `REFUSED`、B1 的必须是 `TIMEOUT`（若与 v5 实测相反 ⇒ 记 `INVALID` 并如实报告，不改判据）。
- E7.2 B0 与 B1 的 E6.1/E6.2 组件清单必须一致（若不同 ⇒ 因变量不纯，如实报告并在该臂标注）。

### E8 机制规则集取证（**v6 新增，机制层闭合的必要条件**）

仅适用于 B1（红臂基线），但 B2–B5 须复用同一套解析器。

- E8.1 **完整规则集**：必须取到 `KUBE-ROUTER-FORWARD` 链的**全部规则**（不只是 `M` 中命中的），逐条记录「链名 + 规则原文 + BEFORE pkts/bytes + AFTER pkts/bytes + delta」。
- E8.2 **逐规则 delta**：对 `KUBE-ROUTER-FORWARD` 的**每一条**规则计算 delta，并标注 `hit` / `no_hit` / `counter_reset`。
- E8.3 **提前终局 verdict 判定**：沿 `FORWARD → KUBE-ROUTER-FORWARD → …` 的可达子图，判定是否存在**命中**的 `-j ACCEPT` 或 `-j DROP`：
  - `early_verdict = ACCEPT` ⇒ 流量在该点终止，不再回到 FORWARD 链继续。
  - `early_verdict = DROP` ⇒ 流量在该点被丢弃（对应 timeout）。
  - `early_verdict = NONE` ⇒ 未命中任何终局 verdict。
- E8.4 **KUBE-NWPLCY 三段链条**：必须取到并逐条 delta 记录 `KUBE-NWPLCY-COMMON`（ACCEPT RELATED,ESTABLISHED）、`KUBE-NWPLCY-DEFAULT`（MARK 0x10000）、`KUBE-NWPLCY-TAIL`（MARK 0x20000 + ACCEPT）三条链的规则集与命中情况。
- E8.5 **终局 ACCEPT 的可达性**：对 E8.3 找到的 ACCEPT 规则，必须给出「从 FORWARD 第 1 位可达该规则的链路径」与「该规则在 Pod 窗口内 delta ≥ 1」的**逐目标**证据（5/5 目标逐个列出）。

**E8 的产出物**：一张「机制规则集表」（链路径 × 规则原文 × delta × 命中目标集）。**该表是机制层结论的唯一依据**；没有 E8 的表，不得写任何机制层陈述（只能写事实）。

### E9 干预动作生效性（**v6 新增，与 E5a 并列、不可互相替代**）

E5a 判「干预脚本自检通过」；E9 判「干预**真的**改变了探测窗口内包走的路径」。

- E9.1 **位置非空操作检查**（强制）：干预臂必须满足 `before_ordinal != after_ordinal`（move/insert 类）或「跳转在 AFTER 中不存在」（remove 类）。
  **不满足 ⇒ 该臂 `INVALID`，不计入判定**（v5 §12.9.2 的 A3 教训）。
- E9.2 **探针前后链状态复查**：探针（`PROBE_RESULT` 窗口）结束后必须**再次**读取 FORWARD 链状态，确认干预**在探测窗口内仍然生效**：
  - 若干预在窗口内被 kube-router 的 netpol controller 自动撤销（跳转被重建回链首）⇒ 该臂 `INVALID`（干预未能持续），**不得**把该臂读作「翻转」或「未翻转」。
- E9.3 **跳转计数一致**：干预后 `KUBE-ROUTER-FORWARD` 跳转在 FORWARD 链中的出现次数必须**恰为 1**（remove 类为 0）。>1 ⇒ 重复跳转 ⇒ `INVALID`（重复会让「移除」语义失效，也让多重集自检不可靠）。

### 判定汇总（预注册）

- 每个臂输出：`VALID/INVALID` + E1..E9 逐条 PASS/FAIL/NA + 机制归类（§5.2）+ 证据等级标记（§3）。
- 总体结论按以下预注册映射给出：

  | # | 条件 | 结论键 | 证据等级 |
  |---|---|---|---|
  | 1 | B1 归类 K1（或 K5）**且** B2（remove）翻转 ⇒ E5b 得证 | `3-因果层已闭合：kube-router netpol 的 FORWARD 跳转为必要条件（机制直证）` | 直证 |
  | 2 | B1 归类 K1 **且** B2 未翻转、但 B3（move_end）翻转 ⇒ E5c 得证 | `4-因果层已闭合到「位置因子」：该跳转位于链首为充分因子（机制直证）` | 直证 |
  | 3 | B1 归类 K1 **且** B2/B3 **均未翻转** ⇒ | `5-因果层证伪：kube-router netpol 跳转的「存在」与「位置」均非充分因子（机制直证·证伪方向）` | 直证（证伪） |
  | 4 | B1 归类 **K2**（跳转缺失）⇒ | `6-机制指向变更：红臂成因不在该跳转（机制层未闭合，须另定位）` | 机制推断 |
  | 5 | B1 归类 K3/K4/K0 ⇒ | `7-机制层未闭合：归类为 K3/K4/K0（机制层未闭合，按实测指向继续定位）` | 机制推断 |
  | 6 | 全部臂 E0/E2 失效（取证通道不可用）⇒ | `8-取证通道不可用` | 无 |

  **优先级**：1 > 2 > 3 > 4 > 5 > 6（自上而下首次匹配）。
  **硬约束**：结论键 3/4/5 都**不得**写成「已定位完整变更点」；只有键 1 或 2 允许把「k3s v1.36.5→v1.36.6 的 `pkg/agent/netpol/netpol.go` 改动」写成**候选**变更点，且仍标「机制推断」（§5.3）。

---

## 7. 取证通道与 marker 契约

沿用 v5 §7 的全部 marker（`DIAG_INVENTORY_*` / `DIAG_K3S_VERSION` / `DIAG_SNAPSHOT_*` / `FILTER_SAVE_*` / `FORWARD_ORDER_*` / `FORWARD_POLICY` / `NAT_RULES_IP_*` / `NFT_RULESET_*` / `INTERVENTION_*`），**不新增、不改名、不删除**。

v6 唯一新增的**输出字段**（不是新 marker）：

```
INTERVENTION_RESULT action=<a> status=<ok|failed> detail=... before_ordinal=<n>
```

- `before_ordinal` = 干预前该跳转在 FORWARD 链中的序号（remove 类为被删规则的序号）。
- E9.1 的「位置非空操作」判定**只依赖** `before_ordinal` 与 AFTER 链实测序号，不依赖脚本自述。

**E8 的规则集表由后处理工具从 `FILTER_SAVE_*` 块解析**（全表快照已含 `KUBE-ROUTER-FORWARD` 与 `KUBE-NWPLCY-*` 的全部规则与计数器），**不需要新的 runner 步骤** ⇒ 不增加取证面。

---

## 8. 预算与停止规则

- **判据臂 6 个**：B0、B1、B2、B3、B4、B5。
- **补证臂 ≤ 1 个**：仅允许用于 (i) 某判据臂因 E0/E2/E9 失效而无效；(ii) 归类为 K3/K4 时做**最小追加取证**（不改变判据口径）。补证臂须在本文件登记其目的（追加登记，不改判据）。
- **总 workflow_dispatch ≤ 7**（**新预算**；v5 §8 的 6/6 已用满，本轮**不沿用**）。
- **停止规则**：
  - S1：B0 与 B1 两臂都出现 E0.3 失败（filter 快照不可用）⇒ 立即停止本轮，结论＝键 8「取证通道不可用」，不再追加臂。
  - S2：B1 判为 `INVALID`（非基础设施原因）⇒ 只跑 B0，不追加补证臂。
  - S3：任一臂出现版本断言失败 ⇒ 该臂 `INVALID`，不重跑同臂超过 1 次。
  - S4（**v6 新增**）：B2/B3/B4 三臂**全部**因 E9.1/E9.2/E9.3 判 `INVALID`（干预未持续 / 位置空操作 / 重复跳转）⇒ **立即停止**，结论＝「kube-router netpol 跳转的干预在本环境下不可持续」＋ 如实给出三臂各自的失败原因；**不得**改判据、放宽 E9、或换非预注册动作重试。
  - S5（**v6 新增**）：若 B2 翻转但 E8 表缺失 ⇒ 不得写「机制直证」，只能写「行为层因果直证、机制层待 E8 补证」，并允许用那 1 个补证臂**只补 E8 表**（不改行为判定）。

---

## 9. 盲区与不外推（写死）

1. 本机无真集群 ⇒ 全部证据只能来自 GitHub Actions；本地只做脚本自测与夹具验证。
2. 上一轮 41 轮红轮 pytest 断言原文因工件 retention（7 天）过期**永久不可回溯**；36 轮 cancelled 无日志、524 轮未取日志 ⇒ 不外推。
   （**v6 追加注记**：台账 ⑫ 的 452/36 与本轮复算的 453/35 差 1 轮归类，success 侧与 cancelled 侧的表述已被实测推翻；台账 #35 续十二为该结论的落笔处，详见台账。本节此处的「36 轮 cancelled 无日志、524 轮未取日志」**沿用 v5 原文不动**，其纠正以台账续十二为准，不回改 v5 预注册。）
3. 本轮只覆盖 v1.36.5+k3s1 与 v1.36.6+k3s1；**v1.37.2 不在臂空间**，不外推。
4. 单节点集群 ⇒ 多节点/跨节点转发路径不在覆盖范围。
5. 干预臂改变的是**规则层**，不等价于「换一个 kube-router / flannel 版本」；即使翻转，也只能证明「该规则（或其位置）对行为是必要/充分条件」，**不能**由此断言「升级/降级某组件到某版本即可修复」。
6. `nft list ruleset` 若不含计数器，H-C 归类只能到「指向 nft 表」层，不能给到具体规则。
7. 若某臂的 Pod 视角样本 < 3 或出现 MIXED 签名，该臂 L1 结论记 `INDETERMINATE`，不得当作红/绿证据。
8. **（v6 新增）kube-router 上游版本对应关系未核实**：`kuberouter_netpol_diff/` 覆盖 **v2.6.3-k3s1 → v2.11.1-k3s1**，与 k3s v1.36.5 → v1.36.6 的对应关系**本轮未逐项核实** ⇒ 不得用该 diff 直接支持任何因果结论（§2.4）。
9. **（v6 新增）kube-router netpol controller 的重同步周期未实测**：本轮假设干预在探测窗口内可持续（E9.2 负责验证），但**未预注册**该周期的具体值 ⇒ 若某臂因 E9.2 失效，不得据此推断「周期是 X 秒」，只能如实报「干预未持续，原因未定位」。
10. **（v6 新增）规则层干预不排除副作用**：移除 kube-router 跳转同时移除了 netpol 的 DROP 语义（若该链内有命中 DROP）⇒ 若某臂在翻转的同时出现异常（非 refused/timeout 的签名），按 E1 记 `OTHER`/`MIXED`，**不得**读作「已闭合」。

---

## 10. 落笔边界

- 实验分支 `exp/k3s-c-causal-v6` 上新增/修改：`.github/workflows/nightly-e2e.yml`、`scripts/probe-endpointless-service.sh`、`scripts/k3s-forward-chain-diag.sh`、`scripts/k3s-forward-chain-intervention.sh`、`scripts/selftest_k3s_forward_chain.sh`。
- **main 与主 worktree 一律不动**；不 push main；不开 PR；不合并。
- 结论报告落仓外 `labtmp\next_batch\out116\k3s_eval_round6\`，随本轮交付。
- 本轮**不改** `docs/KNOWN-FAILURES.md`、板面、CHANGELOG（与台账、板面相关的落笔另行授权）。

---

## 11. 判据缺陷处理规程（只修判据，不改事实）

沿用 v5 §11 全文，补充一条：

- **判据实现缺陷的修前事实必须原样保留**（v5 §12.1–§12.9 的登记格式）；若某条 E 判据在实现层与本文件原文不一致，**以本文件原文为准**并按 v5 §11 的流程登记修复。

---

## 12. 变更记录（§11 强制项：判据口径的任何变更必须在此登记）

### 12.1 v6 的性质（**开跑前登记**）

**登记时刻**：2026-11-30（UTC+8），**在任何 v6 实验臂被触发之前**（本轮尚未触发任何臂）。

**性质**：本文件是 **v6 新预注册**，相对 v5 的变化**全部是「新增」而非「放宽」**：

| 变化 | 性质 | 说明 |
|---|---|---|
| 干预对象从 flannel 跳转换为 kube-router netpol 跳转 | **换对象，不换口径** | 依据是 v5 实测（A1 的 FORWARD 路径命中只有 kube-router 那一条） |
| 新增 E3 的 `kube_router_jump_line` / `kube_router_first` | 向下（更严：多两个必须实测的量） | 均为**新增**判据，不替代任何 v5 判据 |
| 新增 E8（机制规则集取证） | 向下（更严：无 E8 表不得写机制层结论） | v5 无此要求 |
| 新增 E9（动作生效性） | 向下（更严：v5 的 E5a 允许位置空操作，v6 不允许） | 直接源于 v5 §12.9.2 的 A3 教训 |
| 新增 E5b/E5c/E5d/E5e 四个因果判据 | 向下（更严：新增可判定的证伪方向） | v5 的 E5b/E5c/E5d 原文保留有效 |
| 新增分类 K1–K5（与 v5 的 M1–M4 并存） | 新增，不替换 | v6 判据只对 v6 的臂生效 |
| 预算 6/6 → 6 臂 + ≤1 补证 + 总 dispatch ≤7 | **新预算**（v5 的 6/6 已用满，无法沿用） | 沿用即无法开跑 |
| 新增停止规则 S4/S5 | 向下（更严：明确「不可持续 ⇒ 停止」） | — |
| 新增盲区 8/9/10 | 向下（更严：明确不可外推项） | — |

**未改动**：v5 的 §1–§12 原文**一字不动**；v5 的 E0–E7 口径**一字不动**（v6 的 E0–E7 在其基础上**追加** E3 两个量与 E8/E9 两节）；v5 的实测事实**一字不改**。

### 12.2 脚本与自测的预跑验证（**开跑前**）

| 验证 | 命令 | 结果 |
|---|---|---|
| 4 个 shell 脚本语法检查 | `bash -n` ×4 | 全部通过（`SYNTAX_ALL_OK`） |
| 离线自测（正常模式） | `bash scripts/selftest_k3s_forward_chain.sh` | **`SELFTEST_SUMMARY pass=76 fail=0`**（`SELFTEST_OK`，EXIT=0）★v5 为 52 ⇒ 新增 24 条断言 |
| 变异对照 1（重建换哈希） | `SELFTEST_MUTATE=kr_wrong_hash bash …` | **`MUT_detected status=PASS`**、`SELFTEST_SUMMARY pass=78 fail=0`、rc=0 |
| 变异对照 2（remove 误删别的规则） | `SELFTEST_MUTATE=kr_drop_extra bash …` | **`MUT_detected status=PASS`**、`SELFTEST_SUMMARY pass=78 fail=0`、rc=0 |
| 证据落盘 | `bash labtmp/next_batch/run_v6_selftest_evidence.sh` | 三组 `expect_rc_match=yes`（fixed_normal rc=0 / 两个变异组 rc=0），证据在 `out116/k3s_eval_round6/selftest_evidence/` |

**变异组的 rc 语义（登记，避免误读）**：变异组是「**断言检出变异 ⇒ 自测本身仍通过**」⇒ rc=**0**；只有「修前实现 + 修后自测」那种组合才会 rc=1（参照 v5 §12.9.6 的 `buggy_newtest`）。本文件的证据脚本 `run_v6_selftest_evidence.sh` 最初把两个变异组的 `expect_rc` 写成 1（脚本期望值写错、**非变异失败**），已修正为 0 并重跑，三组 `expect_rc_match=yes`。

**变异检测的一次真实缺陷（登记）**：首次跑 `kr_wrong_hash` 时 `MUT_detected` **未**被检出（假阴性）。根因：桩的 `move_end` 走 `-A` 分支，而变异只挂在 `-I` 分支 ⇒ 已给桩的 `-A` 分支补上同一变异，重跑后检出。**登记此事实是因为它证明「变异对照必须覆盖实现的所有分支」**，不是判据变更。

### 12.3 SHA256

| 版本 | 时刻 | SHA256 | 说明 |
|---|---|---|---|
| v6（本文档首次落盘） | 2026-11-30（UTC+8），**v6 任何实验臂触发前** | 见同目录 `PREREG.sha256`（实测落盘；`sha256sum PREREG.md` 可复核） | 派发前须实测复核 |

**为何不把哈希写进本文档**：自指悖论（写入即改变内容）。沿用 v5 §12.6 的同一做法：哈希落同目录旁文件 `PREREG.sha256`。

### 12.4 纪律声明

- §12.1–§12.3 全部发生在 **v6 任何实验臂触发之前**。
- 本文件**未改动** v5 的任何实测事实、阈值、分类树分支或预算。
- 派发任何 v6 臂之前，必须先确认：本文件 SHA256 == `PREREG.sha256` 的实测值，且实验分支的 commit 已包含本文件所述的全部脚本改动。
