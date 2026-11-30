# PREREG v6 因果层证据归档

本目录是 **PREREG v6 因果层实验** 的证据归档，**只读副本**：内容自 `labtmp/next_batch/out116/k3s_eval_round6/`
逐字节复制而来，**未做任何改写**。每个文件的 SHA256 见 `MANIFEST.sha256`（388 行）。

- 所属分支：`exp/k3s-c-causal-v6`（实验分支，**不进 main**）
- 六臂派发基线 head：`2545c8001f3f34bb0ecd3f98d89ee5bb9c4c7c84`（六臂 run 均在该 SHA 上派发）
- 预注册文档：`PREREG.md`，42,437 B，SHA256 = `61294af5de758477a70d62643dd1d8075fd867302517567f8de175e825f4850e`
  （与 `PREREG.sha256` 旁文件逐字一致；**自 B0 派发起保持字节不变**，跨臂可比性成立）
- 本归档由**归档提交**追加，追加提交**未改动** `PREREG.md` 的任何字节

## 六臂与 run id

| 臂 | k3s 版本 | 干预动作 | run id | 终态 |
|---|---|---|---|---|
| B0 | v1.36.5+k3s1 | none | 46489369394 | success |
| B1 | v1.36.6+k3s1 | none | 46489422235 | failure |
| B2 | v1.36.6+k3s1 | remove_kube_router | 46501241882 | failure |
| B3 | v1.36.6+k3s1 | move_end_kube_router | 46501258007 | success |
| B4 | v1.36.6+k3s1 | insert_head_kube_router | 46501273550 | failure |
| B5 | v1.36.5+k3s1 | remove_kube_router | 46501291306 | success |

## 结论（判定器输出，非人工转述）

- 命中预注册结论行 **#1**
- 结论键：`3-因果层已闭合：kube-router netpol 的 FORWARD 跳转为必要条件（机制直证）`
- 证据等级：**直证**
- 出处：`V6_FINAL_JUDGEMENT.md`（六臂 E0–E9 全量）与 `V6_FINAL_JUDGEMENT.json`（结构化）

## 目录内容

| 文件/目录 | 内容 |
|---|---|
| `PREREG.md` / `PREREG.sha256` | 预注册全文与旁校验文件（判据口径事后未改） |
| `PREDISPATCH_B2_B5.md` | B2–B5 派发前登记（含 B4 预期 INVALID 的事前登记） |
| `V6_FINAL_JUDGEMENT.md` / `.json` | 六臂最终判定 |
| `E8_mechanism_table_all.md` | E8 机制规则集表（1119 行，六臂） |
| `judge_v6_all/` | 逐臂判定输出（14 个 JSON） |
| `B0..B5/diag/` | 六臂诊断工件（各 59 entries：`filter.save` / `forward.order` 原文） |
| `selftest_evidence/` | v6 脚本自测与三组变异证据 |
| `judge_v6*.py` / `judge_config_all.json` | 判定器实现与六臂配置 |
| `make_e8_table.py` / `print_mech_facts.py` / `fetch_upstream_kr_version.py` | E8 表生成 / 机制事实取数 / 上游版本对应取证 |
| `upstream_kuberouter_version.json` | k3s 两个 tag 的 `go.mod` replace 指令实测（status = MEASURED） |

## 加注（2026-12-01，**不改写上方原件**）

`V6_FINAL_JUDGEMENT.md` §1.1 与 §3 中关于 PREREG §9.8 的表述「kube-router 上游版本对应关系未核实」，
是**判定器产出时刻**的状态（判定器先生成、后取上游版本证据）。其后的独立取证结论为：

- k3s `go.mod` 的 replace 指令实测：`v1.36.5+k3s1` → kube-router `v2.6.3-k3s1`；`v1.36.6+k3s1` → `v2.11.1-k3s1`
  ⇒ §9.8「版本对应关系未核实」这一**盲区已闭合**，证据见 `upstream_kuberouter_version.json`（status = MEASURED）。
- 但**归属等级仍为「机制推断」**：PREREG §9.5 规定「规则层干预 ≠ 更换组件版本」，
  且规则层干预实验**没有**做组件版本替换对照 ⇒ **不得**断言「升级/降级 kube-router 到某版本即可修复」，
  结论键**不得**写成「已定位完整变更点」。

本加注只补齐状态，**不改写任何判定原件**。
