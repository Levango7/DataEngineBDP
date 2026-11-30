# PREREG v6 §6 E8 机制规则集表

> 数据源：run 工件 `k3s-forward-diag-*` 的 `pod_before_*/pod_after_*.filter.save`；
> 与日志内嵌快照逐条交叉核对结果见每节的「工件交叉核对」。
> delta 口径与 v5 `analyze_k3s_c.py:delta_map` 一致：按「链名 + 规则原文」匹配；
> `delta < 0` ⇒ `counter_reset`（不计入命中）；AFTER 才有 ⇒ `new_after`。

## B0（v1.36.5+k3s1 / action=none / run=46489369394）

- 行为签名：**REFUSED** {"refused": 5, "timeout": 0, "connected": 0, "oserror": 0, "other": 0, "samples": 5}
- E1（v6 口径）：**PASS** —— signature=REFUSED {"refused": 5, "timeout": 0, "connected": 0, "oserror": 0, "other": 0, "samples": 5}（v6 §6 E1：签名 ∈ {REFUSED,TIMEOUT} 且样本 ≥3 ⇒ 可作 L1 证据；MIXED/OTHER ⇒ 不可用）
- §5.2 归类：**K0** —— 数据不足/矛盾：FORWARD 链命中数=6，命中 ACCEPT 规则数=1，但未满足 K1 的「恰为」条件
- M 规模：81
- E8.3 提前终局 verdict：**ACCEPT**
- E8 交叉核对（工件 filter.save vs 日志内嵌快照）：**PASS** —— 工件 filter.save 与日志内嵌快照交叉核对：比对 570 条规则 delta，不一致 0 条

### FORWARD 链顺序（探针时点，pod_before 快照）

1. `-m comment --comment "kube-router netpol - TEMCG2JMHZYE7H7T" -j KUBE-ROUTER-FORWARD`
2. `-m conntrack --ctstate NEW -m comment --comment "kubernetes load balancer firewall" -j KUBE-PROXY-FIREWALL`
3. `-m comment --comment "kubernetes forwarding rules" -j KUBE-FORWARD`
4. `-m conntrack --ctstate NEW -m comment --comment "kubernetes service portals" -j KUBE-SERVICES`
5. `-m conntrack --ctstate NEW -m comment --comment "kubernetes externally-visible service portals" -j KUBE-EXTERNAL-SERVICES`
6. `-m comment --comment "KUBE-ROUTER rule to explicitly ACCEPT traffic that comply to network policies" -m mark --mark 0x20000/0x20000 -j ACCEPT`
7. `-j DOCKER-USER`
8. `-j DOCKER-FORWARD`
9. `-m comment --comment "flanneld forward" -j FLANNEL-FWD`

### E8.1/E8.2/E8.4 机制规则集（链 × 规则原文 × BEFORE/AFTER × delta × 命中目标集）

| 链 | 规则原文 | BEFORE pkts/bytes | AFTER pkts/bytes | delta | 状态 | 命中目标集 |
|---|---|---|---|---|---|---|
| KUBE-ROUTER-FORWARD | `-d 10.42.0.22/32 -m comment --comment "rule to jump traffic destined to POD name:metadata-collector-6fdcdb5bd4-dsdp2 namespace: shuqing to chain KUBE-POD-FW-YKC4375Q5Z4IJKB2" -j KUBE-POD-FW-YKC4375Q5Z4IJKB2` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.22/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:metadata-collector-6fdcdb5bd4-dsdp2 namespace: shuqing to chain KUBE-POD-FW-YKC4375Q5Z4IJKB2" -j KUBE-POD-FW-YKC4375Q5Z4IJKB2` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.22/32 -m comment --comment "rule to jump traffic from POD name:metadata-collector-6fdcdb5bd4-dsdp2 namespace: shuqing to chain KUBE-POD-FW-YKC4375Q5Z4IJKB2" -j KUBE-POD-FW-YKC4375Q5Z4IJKB2` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.22/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:metadata-collector-6fdcdb5bd4-dsdp2 namespace: shuqing to chain KUBE-POD-FW-YKC4375Q5Z4IJKB2" -j KUBE-POD-FW-YKC4375Q5Z4IJKB2` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.5/32 -m comment --comment "rule to jump traffic destined to POD name:metrics-server-6dc596dfb8-m8h5m namespace: kube-system to chain KUBE-POD-FW-4M7BVSVALU3GIRFH" -j KUBE-POD-FW-4M7BVSVALU3GIRFH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.5/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:metrics-server-6dc596dfb8-m8h5m namespace: kube-system to chain KUBE-POD-FW-4M7BVSVALU3GIRFH" -j KUBE-POD-FW-4M7BVSVALU3GIRFH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.5/32 -m comment --comment "rule to jump traffic from POD name:metrics-server-6dc596dfb8-m8h5m namespace: kube-system to chain KUBE-POD-FW-4M7BVSVALU3GIRFH" -j KUBE-POD-FW-4M7BVSVALU3GIRFH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.5/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:metrics-server-6dc596dfb8-m8h5m namespace: kube-system to chain KUBE-POD-FW-4M7BVSVALU3GIRFH" -j KUBE-POD-FW-4M7BVSVALU3GIRFH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.10/32 -m comment --comment "rule to jump traffic destined to POD name:infra-orchestrator-769f988576-dqsmp namespace: shuqing to chain KUBE-POD-FW-CGKLK6M3LN7GUCLN" -j KUBE-POD-FW-CGKLK6M3LN7GUCLN` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.10/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:infra-orchestrator-769f988576-dqsmp namespace: shuqing to chain KUBE-POD-FW-CGKLK6M3LN7GUCLN" -j KUBE-POD-FW-CGKLK6M3LN7GUCLN` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.10/32 -m comment --comment "rule to jump traffic from POD name:infra-orchestrator-769f988576-dqsmp namespace: shuqing to chain KUBE-POD-FW-CGKLK6M3LN7GUCLN" -j KUBE-POD-FW-CGKLK6M3LN7GUCLN` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.10/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:infra-orchestrator-769f988576-dqsmp namespace: shuqing to chain KUBE-POD-FW-CGKLK6M3LN7GUCLN" -j KUBE-POD-FW-CGKLK6M3LN7GUCLN` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.14/32 -m comment --comment "rule to jump traffic destined to POD name:catalog-7878d69c6d-x2fsj namespace: shuqing to chain KUBE-POD-FW-DEEG2YVIDF2URYLM" -j KUBE-POD-FW-DEEG2YVIDF2URYLM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.14/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:catalog-7878d69c6d-x2fsj namespace: shuqing to chain KUBE-POD-FW-DEEG2YVIDF2URYLM" -j KUBE-POD-FW-DEEG2YVIDF2URYLM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.14/32 -m comment --comment "rule to jump traffic from POD name:catalog-7878d69c6d-x2fsj namespace: shuqing to chain KUBE-POD-FW-DEEG2YVIDF2URYLM" -j KUBE-POD-FW-DEEG2YVIDF2URYLM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.14/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:catalog-7878d69c6d-x2fsj namespace: shuqing to chain KUBE-POD-FW-DEEG2YVIDF2URYLM" -j KUBE-POD-FW-DEEG2YVIDF2URYLM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.29/32 -m comment --comment "rule to jump traffic destined to POD name:tag-engine-54bdd457fd-ftwlg namespace: shuqing to chain KUBE-POD-FW-4C3B46H5YTKJ76GO" -j KUBE-POD-FW-4C3B46H5YTKJ76GO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.29/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:tag-engine-54bdd457fd-ftwlg namespace: shuqing to chain KUBE-POD-FW-4C3B46H5YTKJ76GO" -j KUBE-POD-FW-4C3B46H5YTKJ76GO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.29/32 -m comment --comment "rule to jump traffic from POD name:tag-engine-54bdd457fd-ftwlg namespace: shuqing to chain KUBE-POD-FW-4C3B46H5YTKJ76GO" -j KUBE-POD-FW-4C3B46H5YTKJ76GO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.29/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:tag-engine-54bdd457fd-ftwlg namespace: shuqing to chain KUBE-POD-FW-4C3B46H5YTKJ76GO" -j KUBE-POD-FW-4C3B46H5YTKJ76GO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.4/32 -m comment --comment "rule to jump traffic destined to POD name:local-path-provisioner-77b9867795-nbhc5 namespace: kube-system to chain KUBE-POD-FW-MMCPMCRRTMINEG5A" -j KUBE-POD-FW-MMCPMCRRTMINEG5A` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.4/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:local-path-provisioner-77b9867795-nbhc5 namespace: kube-system to chain KUBE-POD-FW-MMCPMCRRTMINEG5A" -j KUBE-POD-FW-MMCPMCRRTMINEG5A` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.4/32 -m comment --comment "rule to jump traffic from POD name:local-path-provisioner-77b9867795-nbhc5 namespace: kube-system to chain KUBE-POD-FW-MMCPMCRRTMINEG5A" -j KUBE-POD-FW-MMCPMCRRTMINEG5A` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.4/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:local-path-provisioner-77b9867795-nbhc5 namespace: kube-system to chain KUBE-POD-FW-MMCPMCRRTMINEG5A" -j KUBE-POD-FW-MMCPMCRRTMINEG5A` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.13/32 -m comment --comment "rule to jump traffic destined to POD name:asset-exchange-8668c6b998-m85wm namespace: shuqing to chain KUBE-POD-FW-FDBPO36TH673OMEJ" -j KUBE-POD-FW-FDBPO36TH673OMEJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.13/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:asset-exchange-8668c6b998-m85wm namespace: shuqing to chain KUBE-POD-FW-FDBPO36TH673OMEJ" -j KUBE-POD-FW-FDBPO36TH673OMEJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.13/32 -m comment --comment "rule to jump traffic from POD name:asset-exchange-8668c6b998-m85wm namespace: shuqing to chain KUBE-POD-FW-FDBPO36TH673OMEJ" -j KUBE-POD-FW-FDBPO36TH673OMEJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.13/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:asset-exchange-8668c6b998-m85wm namespace: shuqing to chain KUBE-POD-FW-FDBPO36TH673OMEJ" -j KUBE-POD-FW-FDBPO36TH673OMEJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.17/32 -m comment --comment "rule to jump traffic destined to POD name:knowledge-engine-6cdf6c4bcb-ghpwd namespace: shuqing to chain KUBE-POD-FW-4XIAIXABLF3G7ABB" -j KUBE-POD-FW-4XIAIXABLF3G7ABB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.17/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:knowledge-engine-6cdf6c4bcb-ghpwd namespace: shuqing to chain KUBE-POD-FW-4XIAIXABLF3G7ABB" -j KUBE-POD-FW-4XIAIXABLF3G7ABB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.17/32 -m comment --comment "rule to jump traffic from POD name:knowledge-engine-6cdf6c4bcb-ghpwd namespace: shuqing to chain KUBE-POD-FW-4XIAIXABLF3G7ABB" -j KUBE-POD-FW-4XIAIXABLF3G7ABB` | 0/0 | 1/60 | 1 | ok | probe-empty-svc,llm-gateway,infra-provider-cloud,infra-provider-private,catalog |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.17/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:knowledge-engine-6cdf6c4bcb-ghpwd namespace: shuqing to chain KUBE-POD-FW-4XIAIXABLF3G7ABB" -j KUBE-POD-FW-4XIAIXABLF3G7ABB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.28/32 -m comment --comment "rule to jump traffic destined to POD name:rule-engine-69d49fc694-kqcz4 namespace: shuqing to chain KUBE-POD-FW-SWPMPYNDU2XTORH6" -j KUBE-POD-FW-SWPMPYNDU2XTORH6` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.28/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:rule-engine-69d49fc694-kqcz4 namespace: shuqing to chain KUBE-POD-FW-SWPMPYNDU2XTORH6" -j KUBE-POD-FW-SWPMPYNDU2XTORH6` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.28/32 -m comment --comment "rule to jump traffic from POD name:rule-engine-69d49fc694-kqcz4 namespace: shuqing to chain KUBE-POD-FW-SWPMPYNDU2XTORH6" -j KUBE-POD-FW-SWPMPYNDU2XTORH6` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.28/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:rule-engine-69d49fc694-kqcz4 namespace: shuqing to chain KUBE-POD-FW-SWPMPYNDU2XTORH6" -j KUBE-POD-FW-SWPMPYNDU2XTORH6` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.8/32 -m comment --comment "rule to jump traffic destined to POD name:traefik-7c8544f77-xk22v namespace: kube-system to chain KUBE-POD-FW-2URHBTPPPDNLVMHQ" -j KUBE-POD-FW-2URHBTPPPDNLVMHQ` | 32/1728 | 108/5832 | 76 | ok | probe-empty-svc,infra-provider-cloud,infra-provider-private |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.8/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:traefik-7c8544f77-xk22v namespace: kube-system to chain KUBE-POD-FW-2URHBTPPPDNLVMHQ" -j KUBE-POD-FW-2URHBTPPPDNLVMHQ` | 8/480 | 27/1620 | 19 | ok | probe-empty-svc,infra-provider-cloud,infra-provider-private |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.8/32 -m comment --comment "rule to jump traffic from POD name:traefik-7c8544f77-xk22v namespace: kube-system to chain KUBE-POD-FW-2URHBTPPPDNLVMHQ" -j KUBE-POD-FW-2URHBTPPPDNLVMHQ` | 16/896 | 56/3128 | 40 | ok | probe-empty-svc,infra-provider-cloud,infra-provider-private |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.8/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:traefik-7c8544f77-xk22v namespace: kube-system to chain KUBE-POD-FW-2URHBTPPPDNLVMHQ" -j KUBE-POD-FW-2URHBTPPPDNLVMHQ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.24/32 -m comment --comment "rule to jump traffic destined to POD name:ml-platform-7786d8fb8c-tk5xw namespace: shuqing to chain KUBE-POD-FW-UABFJK5DGGR4X3O4" -j KUBE-POD-FW-UABFJK5DGGR4X3O4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.24/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:ml-platform-7786d8fb8c-tk5xw namespace: shuqing to chain KUBE-POD-FW-UABFJK5DGGR4X3O4" -j KUBE-POD-FW-UABFJK5DGGR4X3O4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.24/32 -m comment --comment "rule to jump traffic from POD name:ml-platform-7786d8fb8c-tk5xw namespace: shuqing to chain KUBE-POD-FW-UABFJK5DGGR4X3O4" -j KUBE-POD-FW-UABFJK5DGGR4X3O4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.24/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:ml-platform-7786d8fb8c-tk5xw namespace: shuqing to chain KUBE-POD-FW-UABFJK5DGGR4X3O4" -j KUBE-POD-FW-UABFJK5DGGR4X3O4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.7/32 -m comment --comment "rule to jump traffic destined to POD name:svclb-traefik-821f052a-q24n6 namespace: kube-system to chain KUBE-POD-FW-E3B2A35OTP6IF7N5" -j KUBE-POD-FW-E3B2A35OTP6IF7N5` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.7/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:svclb-traefik-821f052a-q24n6 namespace: kube-system to chain KUBE-POD-FW-E3B2A35OTP6IF7N5" -j KUBE-POD-FW-E3B2A35OTP6IF7N5` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.7/32 -m comment --comment "rule to jump traffic from POD name:svclb-traefik-821f052a-q24n6 namespace: kube-system to chain KUBE-POD-FW-E3B2A35OTP6IF7N5" -j KUBE-POD-FW-E3B2A35OTP6IF7N5` | 8/480 | 27/1620 | 19 | ok | probe-empty-svc,infra-provider-cloud,infra-provider-private |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.7/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:svclb-traefik-821f052a-q24n6 namespace: kube-system to chain KUBE-POD-FW-E3B2A35OTP6IF7N5" -j KUBE-POD-FW-E3B2A35OTP6IF7N5` | 8/480 | 27/1620 | 19 | ok | probe-empty-svc,infra-provider-cloud,infra-provider-private |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.9/32 -m comment --comment "rule to jump traffic destined to POD name:encaps-layer-6fdd84b66-hkfh7 namespace: shuqing to chain KUBE-POD-FW-ZEOKJBP3NM46TEPT" -j KUBE-POD-FW-ZEOKJBP3NM46TEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.9/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:encaps-layer-6fdd84b66-hkfh7 namespace: shuqing to chain KUBE-POD-FW-ZEOKJBP3NM46TEPT" -j KUBE-POD-FW-ZEOKJBP3NM46TEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.9/32 -m comment --comment "rule to jump traffic from POD name:encaps-layer-6fdd84b66-hkfh7 namespace: shuqing to chain KUBE-POD-FW-ZEOKJBP3NM46TEPT" -j KUBE-POD-FW-ZEOKJBP3NM46TEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.9/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:encaps-layer-6fdd84b66-hkfh7 namespace: shuqing to chain KUBE-POD-FW-ZEOKJBP3NM46TEPT" -j KUBE-POD-FW-ZEOKJBP3NM46TEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.23/32 -m comment --comment "rule to jump traffic destined to POD name:llmops-df66c84c-fj6tm namespace: shuqing to chain KUBE-POD-FW-HUSXGLS73T46HTEH" -j KUBE-POD-FW-HUSXGLS73T46HTEH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.23/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:llmops-df66c84c-fj6tm namespace: shuqing to chain KUBE-POD-FW-HUSXGLS73T46HTEH" -j KUBE-POD-FW-HUSXGLS73T46HTEH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.23/32 -m comment --comment "rule to jump traffic from POD name:llmops-df66c84c-fj6tm namespace: shuqing to chain KUBE-POD-FW-HUSXGLS73T46HTEH" -j KUBE-POD-FW-HUSXGLS73T46HTEH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.23/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:llmops-df66c84c-fj6tm namespace: shuqing to chain KUBE-POD-FW-HUSXGLS73T46HTEH" -j KUBE-POD-FW-HUSXGLS73T46HTEH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.15/32 -m comment --comment "rule to jump traffic destined to POD name:infra-provider-cloud-655696f6c-lzrvv namespace: shuqing to chain KUBE-POD-FW-BY52OVCCY7HPEX4D" -j KUBE-POD-FW-BY52OVCCY7HPEX4D` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.15/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:infra-provider-cloud-655696f6c-lzrvv namespace: shuqing to chain KUBE-POD-FW-BY52OVCCY7HPEX4D" -j KUBE-POD-FW-BY52OVCCY7HPEX4D` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.15/32 -m comment --comment "rule to jump traffic from POD name:infra-provider-cloud-655696f6c-lzrvv namespace: shuqing to chain KUBE-POD-FW-BY52OVCCY7HPEX4D" -j KUBE-POD-FW-BY52OVCCY7HPEX4D` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.15/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:infra-provider-cloud-655696f6c-lzrvv namespace: shuqing to chain KUBE-POD-FW-BY52OVCCY7HPEX4D" -j KUBE-POD-FW-BY52OVCCY7HPEX4D` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.20/32 -m comment --comment "rule to jump traffic destined to POD name:llm-gateway-6b5c6c699d-hbprz namespace: shuqing to chain KUBE-POD-FW-I7I23WERUFZG7LQ6" -j KUBE-POD-FW-I7I23WERUFZG7LQ6` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.20/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:llm-gateway-6b5c6c699d-hbprz namespace: shuqing to chain KUBE-POD-FW-I7I23WERUFZG7LQ6" -j KUBE-POD-FW-I7I23WERUFZG7LQ6` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.20/32 -m comment --comment "rule to jump traffic from POD name:llm-gateway-6b5c6c699d-hbprz namespace: shuqing to chain KUBE-POD-FW-I7I23WERUFZG7LQ6" -j KUBE-POD-FW-I7I23WERUFZG7LQ6` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.20/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:llm-gateway-6b5c6c699d-hbprz namespace: shuqing to chain KUBE-POD-FW-I7I23WERUFZG7LQ6" -j KUBE-POD-FW-I7I23WERUFZG7LQ6` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.16/32 -m comment --comment "rule to jump traffic destined to POD name:infra-provider-baremetal-74b6446c47-f9wqq namespace: shuqing to chain KUBE-POD-FW-MVZWXM2RMPKLU2AI" -j KUBE-POD-FW-MVZWXM2RMPKLU2AI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.16/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:infra-provider-baremetal-74b6446c47-f9wqq namespace: shuqing to chain KUBE-POD-FW-MVZWXM2RMPKLU2AI" -j KUBE-POD-FW-MVZWXM2RMPKLU2AI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.16/32 -m comment --comment "rule to jump traffic from POD name:infra-provider-baremetal-74b6446c47-f9wqq namespace: shuqing to chain KUBE-POD-FW-MVZWXM2RMPKLU2AI" -j KUBE-POD-FW-MVZWXM2RMPKLU2AI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.16/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:infra-provider-baremetal-74b6446c47-f9wqq namespace: shuqing to chain KUBE-POD-FW-MVZWXM2RMPKLU2AI" -j KUBE-POD-FW-MVZWXM2RMPKLU2AI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.25/32 -m comment --comment "rule to jump traffic destined to POD name:open-api-catalog-74b69b6df9-mmjsp namespace: shuqing to chain KUBE-POD-FW-BUQNJZQ5CWNNUNDP" -j KUBE-POD-FW-BUQNJZQ5CWNNUNDP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.25/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:open-api-catalog-74b69b6df9-mmjsp namespace: shuqing to chain KUBE-POD-FW-BUQNJZQ5CWNNUNDP" -j KUBE-POD-FW-BUQNJZQ5CWNNUNDP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.25/32 -m comment --comment "rule to jump traffic from POD name:open-api-catalog-74b69b6df9-mmjsp namespace: shuqing to chain KUBE-POD-FW-BUQNJZQ5CWNNUNDP" -j KUBE-POD-FW-BUQNJZQ5CWNNUNDP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.25/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:open-api-catalog-74b69b6df9-mmjsp namespace: shuqing to chain KUBE-POD-FW-BUQNJZQ5CWNNUNDP" -j KUBE-POD-FW-BUQNJZQ5CWNNUNDP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.11/32 -m comment --comment "rule to jump traffic destined to POD name:business-portal-745f9f48f5-9fdqr namespace: shuqing to chain KUBE-POD-FW-CTLGFPQYH6PJLIEJ" -j KUBE-POD-FW-CTLGFPQYH6PJLIEJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.11/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:business-portal-745f9f48f5-9fdqr namespace: shuqing to chain KUBE-POD-FW-CTLGFPQYH6PJLIEJ" -j KUBE-POD-FW-CTLGFPQYH6PJLIEJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.11/32 -m comment --comment "rule to jump traffic from POD name:business-portal-745f9f48f5-9fdqr namespace: shuqing to chain KUBE-POD-FW-CTLGFPQYH6PJLIEJ" -j KUBE-POD-FW-CTLGFPQYH6PJLIEJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.11/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:business-portal-745f9f48f5-9fdqr namespace: shuqing to chain KUBE-POD-FW-CTLGFPQYH6PJLIEJ" -j KUBE-POD-FW-CTLGFPQYH6PJLIEJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.26/32 -m comment --comment "rule to jump traffic destined to POD name:nl2sql-68d49c7db4-dpb2z namespace: shuqing to chain KUBE-POD-FW-M6FEQ4DBX7QOLW5P" -j KUBE-POD-FW-M6FEQ4DBX7QOLW5P` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.26/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:nl2sql-68d49c7db4-dpb2z namespace: shuqing to chain KUBE-POD-FW-M6FEQ4DBX7QOLW5P" -j KUBE-POD-FW-M6FEQ4DBX7QOLW5P` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.26/32 -m comment --comment "rule to jump traffic from POD name:nl2sql-68d49c7db4-dpb2z namespace: shuqing to chain KUBE-POD-FW-M6FEQ4DBX7QOLW5P" -j KUBE-POD-FW-M6FEQ4DBX7QOLW5P` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.26/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:nl2sql-68d49c7db4-dpb2z namespace: shuqing to chain KUBE-POD-FW-M6FEQ4DBX7QOLW5P" -j KUBE-POD-FW-M6FEQ4DBX7QOLW5P` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.6/32 -m comment --comment "rule to jump traffic destined to POD name:coredns-7cfb7bc9c7-htrlr namespace: kube-system to chain KUBE-POD-FW-YRYAR2TCOBOQOTSA" -j KUBE-POD-FW-YRYAR2TCOBOQOTSA` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.6/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:coredns-7cfb7bc9c7-htrlr namespace: kube-system to chain KUBE-POD-FW-YRYAR2TCOBOQOTSA" -j KUBE-POD-FW-YRYAR2TCOBOQOTSA` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.6/32 -m comment --comment "rule to jump traffic from POD name:coredns-7cfb7bc9c7-htrlr namespace: kube-system to chain KUBE-POD-FW-YRYAR2TCOBOQOTSA" -j KUBE-POD-FW-YRYAR2TCOBOQOTSA` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.6/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:coredns-7cfb7bc9c7-htrlr namespace: kube-system to chain KUBE-POD-FW-YRYAR2TCOBOQOTSA" -j KUBE-POD-FW-YRYAR2TCOBOQOTSA` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.30/32 -m comment --comment "rule to jump traffic destined to POD name:vector-engine-f854c8969-f9b9d namespace: shuqing to chain KUBE-POD-FW-3FXLJPX42LWBNMMY" -j KUBE-POD-FW-3FXLJPX42LWBNMMY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.30/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:vector-engine-f854c8969-f9b9d namespace: shuqing to chain KUBE-POD-FW-3FXLJPX42LWBNMMY" -j KUBE-POD-FW-3FXLJPX42LWBNMMY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.30/32 -m comment --comment "rule to jump traffic from POD name:vector-engine-f854c8969-f9b9d namespace: shuqing to chain KUBE-POD-FW-3FXLJPX42LWBNMMY" -j KUBE-POD-FW-3FXLJPX42LWBNMMY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.30/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:vector-engine-f854c8969-f9b9d namespace: shuqing to chain KUBE-POD-FW-3FXLJPX42LWBNMMY" -j KUBE-POD-FW-3FXLJPX42LWBNMMY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.12/32 -m comment --comment "rule to jump traffic destined to POD name:industry-templates-9bcd7fdc8-8zghd namespace: shuqing to chain KUBE-POD-FW-Y3AKDZGORU4FVVZW" -j KUBE-POD-FW-Y3AKDZGORU4FVVZW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.12/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:industry-templates-9bcd7fdc8-8zghd namespace: shuqing to chain KUBE-POD-FW-Y3AKDZGORU4FVVZW" -j KUBE-POD-FW-Y3AKDZGORU4FVVZW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.12/32 -m comment --comment "rule to jump traffic from POD name:industry-templates-9bcd7fdc8-8zghd namespace: shuqing to chain KUBE-POD-FW-Y3AKDZGORU4FVVZW" -j KUBE-POD-FW-Y3AKDZGORU4FVVZW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.12/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:industry-templates-9bcd7fdc8-8zghd namespace: shuqing to chain KUBE-POD-FW-Y3AKDZGORU4FVVZW" -j KUBE-POD-FW-Y3AKDZGORU4FVVZW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.21/32 -m comment --comment "rule to jump traffic destined to POD name:infra-provider-private-d9c9b6cb9-vc8ch namespace: shuqing to chain KUBE-POD-FW-APTDDZCWGK66MDVZ" -j KUBE-POD-FW-APTDDZCWGK66MDVZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.21/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:infra-provider-private-d9c9b6cb9-vc8ch namespace: shuqing to chain KUBE-POD-FW-APTDDZCWGK66MDVZ" -j KUBE-POD-FW-APTDDZCWGK66MDVZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.21/32 -m comment --comment "rule to jump traffic from POD name:infra-provider-private-d9c9b6cb9-vc8ch namespace: shuqing to chain KUBE-POD-FW-APTDDZCWGK66MDVZ" -j KUBE-POD-FW-APTDDZCWGK66MDVZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.21/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:infra-provider-private-d9c9b6cb9-vc8ch namespace: shuqing to chain KUBE-POD-FW-APTDDZCWGK66MDVZ" -j KUBE-POD-FW-APTDDZCWGK66MDVZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.18/32 -m comment --comment "rule to jump traffic destined to POD name:infra-provider-xinchang-7dc994dc4-gbf5w namespace: shuqing to chain KUBE-POD-FW-XHWIFQVBVKYQYECX" -j KUBE-POD-FW-XHWIFQVBVKYQYECX` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.18/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:infra-provider-xinchang-7dc994dc4-gbf5w namespace: shuqing to chain KUBE-POD-FW-XHWIFQVBVKYQYECX" -j KUBE-POD-FW-XHWIFQVBVKYQYECX` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.18/32 -m comment --comment "rule to jump traffic from POD name:infra-provider-xinchang-7dc994dc4-gbf5w namespace: shuqing to chain KUBE-POD-FW-XHWIFQVBVKYQYECX" -j KUBE-POD-FW-XHWIFQVBVKYQYECX` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.18/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:infra-provider-xinchang-7dc994dc4-gbf5w namespace: shuqing to chain KUBE-POD-FW-XHWIFQVBVKYQYECX" -j KUBE-POD-FW-XHWIFQVBVKYQYECX` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.27/32 -m comment --comment "rule to jump traffic destined to POD name:sql-gateway-5b4d9d4c77-db5sq namespace: shuqing to chain KUBE-POD-FW-MUOR2FCSPYJBSSLJ" -j KUBE-POD-FW-MUOR2FCSPYJBSSLJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.27/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:sql-gateway-5b4d9d4c77-db5sq namespace: shuqing to chain KUBE-POD-FW-MUOR2FCSPYJBSSLJ" -j KUBE-POD-FW-MUOR2FCSPYJBSSLJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.27/32 -m comment --comment "rule to jump traffic from POD name:sql-gateway-5b4d9d4c77-db5sq namespace: shuqing to chain KUBE-POD-FW-MUOR2FCSPYJBSSLJ" -j KUBE-POD-FW-MUOR2FCSPYJBSSLJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.27/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:sql-gateway-5b4d9d4c77-db5sq namespace: shuqing to chain KUBE-POD-FW-MUOR2FCSPYJBSSLJ" -j KUBE-POD-FW-MUOR2FCSPYJBSSLJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.19/32 -m comment --comment "rule to jump traffic destined to POD name:lineage-analyzer-77fb7698cd-kcfqf namespace: shuqing to chain KUBE-POD-FW-BHGRECEGCNTQWZ36" -j KUBE-POD-FW-BHGRECEGCNTQWZ36` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.19/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:lineage-analyzer-77fb7698cd-kcfqf namespace: shuqing to chain KUBE-POD-FW-BHGRECEGCNTQWZ36" -j KUBE-POD-FW-BHGRECEGCNTQWZ36` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.19/32 -m comment --comment "rule to jump traffic from POD name:lineage-analyzer-77fb7698cd-kcfqf namespace: shuqing to chain KUBE-POD-FW-BHGRECEGCNTQWZ36" -j KUBE-POD-FW-BHGRECEGCNTQWZ36` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.19/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:lineage-analyzer-77fb7698cd-kcfqf namespace: shuqing to chain KUBE-POD-FW-BHGRECEGCNTQWZ36" -j KUBE-POD-FW-BHGRECEGCNTQWZ36` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule to drop invalid state for pod\"" -m conntrack --ctstate INVALID -j DROP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 386/64649 | 1255/198745 | 869 | ok | probe-empty-svc,llm-gateway,infra-provider-cloud,infra-provider-private,catalog |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp echo requests" -m icmp --icmp-type 8 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp destination unreachable messages" -m icmp --icmp-type 3 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp time exceeded messages" -m icmp --icmp-type 11 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-DEFAULT | `-m comment --comment "rule to mark traffic matching a network policy" -j MARK --set-xmark 0x10000/0x10000` | 32/1920 | 109/6540 | 77 | ok | probe-empty-svc,llm-gateway,infra-provider-cloud,infra-provider-private,catalog |

### E8.3/E8.5 提前终局 verdict 的逐目标可达性证据

| 目标 | verdict | 链路径 | 规则原文 | delta |
|---|---|---|---|---|
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-YKC4375Q5Z4IJKB2 → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 869 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-2URHBTPPPDNLVMHQ | `-d 10.42.0.8/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 4 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-4M7BVSVALU3GIRFH | `-d 10.42.0.5/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 11 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-4XIAIXABLF3G7ABB | `-d 10.42.0.17/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-BHGRECEGCNTQWZ36 | `-d 10.42.0.19/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-CGKLK6M3LN7GUCLN | `-d 10.42.0.10/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-E3B2A35OTP6IF7N5 | `-d 10.42.0.7/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 19 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-M6FEQ4DBX7QOLW5P | `-d 10.42.0.26/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-MUOR2FCSPYJBSSLJ | `-d 10.42.0.27/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-Y3AKDZGORU4FVVZW | `-d 10.42.0.12/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-YRYAR2TCOBOQOTSA | `-d 10.42.0.6/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 11 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-ZEOKJBP3NM46TEPT | `-d 10.42.0.9/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-YKC4375Q5Z4IJKB2 → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 12 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-4XIAIXABLF3G7ABB | `-d 10.42.0.17/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-YKC4375Q5Z4IJKB2 → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 39 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-4M7BVSVALU3GIRFH | `-d 10.42.0.5/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-E3B2A35OTP6IF7N5 | `-d 10.42.0.7/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-YKC4375Q5Z4IJKB2 → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 60 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-2URHBTPPPDNLVMHQ | `-d 10.42.0.8/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-4XIAIXABLF3G7ABB | `-d 10.42.0.17/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-BHGRECEGCNTQWZ36 | `-d 10.42.0.19/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-E3B2A35OTP6IF7N5 | `-d 10.42.0.7/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-MUOR2FCSPYJBSSLJ | `-d 10.42.0.27/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-YKC4375Q5Z4IJKB2 → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 11 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-YRYAR2TCOBOQOTSA | `-d 10.42.0.6/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |

### E9 干预动作生效性

- E9.1 **NA** — action=none，设计如此，无干预可比对（E9.1 位置非空操作检查不适用）
- E9.2 **NA** — action=none，无干预可被自动撤销
- E9.3 **PASS** — FORWARD 链中 -j KUBE-ROUTER-FORWARD 跳转出现次数=1（before 探针时点）

## B1（v1.36.6+k3s1 / action=none / run=46489422235）

- 行为签名：**TIMEOUT** {"refused": 0, "timeout": 5, "connected": 0, "oserror": 0, "other": 0, "samples": 5}
- E1（v6 口径）：**PASS** —— signature=TIMEOUT {"refused": 0, "timeout": 5, "connected": 0, "oserror": 0, "other": 0, "samples": 5}（v6 §6 E1：签名 ∈ {REFUSED,TIMEOUT} 且样本 ≥3 ⇒ 可作 L1 证据；MIXED/OTHER ⇒ 不可用）
- §5.2 归类：**K1** —— M 中 FORWARD 链自身命中的规则恰为 kube-router netpol 跳转（FORWARD|-m comment --comment "kube-router netpol - TEMCG2JMHZYE7H7T" -j KUBE-ROUTER-FORWARD），且其下游子树内存在命中 ≥1 的 -j ACCEPT
- M 规模：63
- E8.3 提前终局 verdict：**ACCEPT**
- E8 交叉核对（工件 filter.save vs 日志内嵌快照）：**PASS** —— 工件 filter.save 与日志内嵌快照交叉核对：比对 585 条规则 delta，不一致 0 条

### FORWARD 链顺序（探针时点，pod_before 快照）

1. `-m comment --comment "kube-router netpol - TEMCG2JMHZYE7H7T" -j KUBE-ROUTER-FORWARD`
2. `-m conntrack --ctstate NEW -m comment --comment "kubernetes load balancer firewall" -j KUBE-PROXY-FIREWALL`
3. `-m comment --comment "kubernetes forwarding rules" -j KUBE-FORWARD`
4. `-m conntrack --ctstate NEW -m comment --comment "kubernetes service portals" -j KUBE-SERVICES`
5. `-m conntrack --ctstate NEW -m comment --comment "kubernetes externally-visible service portals" -j KUBE-EXTERNAL-SERVICES`
6. `-j DOCKER-USER`
7. `-j DOCKER-FORWARD`
8. `-m comment --comment "flanneld forward" -j FLANNEL-FWD`

### E8.1/E8.2/E8.4 机制规则集（链 × 规则原文 × BEFORE/AFTER × delta × 命中目标集）

| 链 | 规则原文 | BEFORE pkts/bytes | AFTER pkts/bytes | delta | 状态 | 命中目标集 |
|---|---|---|---|---|---|---|
| KUBE-ROUTER-FORWARD | `-d 10.42.0.9/32 -m comment --comment "shuqing/asset-exchange-8668c6b998-7ttns in" -j KUBE-POD-FW-XPLNFCWE5LU4YAOR` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.9/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/asset-exchange-8668c6b998-7ttns in" -j KUBE-POD-FW-XPLNFCWE5LU4YAOR` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.9/32 -m comment --comment "shuqing/asset-exchange-8668c6b998-7ttns out" -j KUBE-POD-FW-XPLNFCWE5LU4YAOR` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.9/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/asset-exchange-8668c6b998-7ttns out" -j KUBE-POD-FW-XPLNFCWE5LU4YAOR` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.20/32 -m comment --comment "shuqing/knowledge-engine-6cdf6c4bcb-zz5lz in" -j KUBE-POD-FW-AVH2EY6F4Z2LNXEJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.20/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/knowledge-engine-6cdf6c4bcb-zz5lz in" -j KUBE-POD-FW-AVH2EY6F4Z2LNXEJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.20/32 -m comment --comment "shuqing/knowledge-engine-6cdf6c4bcb-zz5lz out" -j KUBE-POD-FW-AVH2EY6F4Z2LNXEJ` | 0/0 | 7/420 | 7 | ok | probe-empty-svc,llm-gateway,infra-provider-cloud,infra-provider-private,catalog |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.20/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/knowledge-engine-6cdf6c4bcb-zz5lz out" -j KUBE-POD-FW-AVH2EY6F4Z2LNXEJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.19/32 -m comment --comment "shuqing/lineage-analyzer-77fb7698cd-9nlg6 in" -j KUBE-POD-FW-3K3QTAKBOXHWG7BO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.19/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/lineage-analyzer-77fb7698cd-9nlg6 in" -j KUBE-POD-FW-3K3QTAKBOXHWG7BO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.19/32 -m comment --comment "shuqing/lineage-analyzer-77fb7698cd-9nlg6 out" -j KUBE-POD-FW-3K3QTAKBOXHWG7BO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.19/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/lineage-analyzer-77fb7698cd-9nlg6 out" -j KUBE-POD-FW-3K3QTAKBOXHWG7BO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.8/32 -m comment --comment "kube-system/traefik-7c8677d4d9-88wcb in" -j KUBE-POD-FW-XAMYN7DGHZQARNEK` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.8/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/traefik-7c8677d4d9-88wcb in" -j KUBE-POD-FW-XAMYN7DGHZQARNEK` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.8/32 -m comment --comment "kube-system/traefik-7c8677d4d9-88wcb out" -j KUBE-POD-FW-XAMYN7DGHZQARNEK` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.8/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/traefik-7c8677d4d9-88wcb out" -j KUBE-POD-FW-XAMYN7DGHZQARNEK` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.12/32 -m comment --comment "shuqing/industry-templates-9bcd7fdc8-lfm2x in" -j KUBE-POD-FW-OCNMG23XEQRXMUAZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.12/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/industry-templates-9bcd7fdc8-lfm2x in" -j KUBE-POD-FW-OCNMG23XEQRXMUAZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.12/32 -m comment --comment "shuqing/industry-templates-9bcd7fdc8-lfm2x out" -j KUBE-POD-FW-OCNMG23XEQRXMUAZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.12/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/industry-templates-9bcd7fdc8-lfm2x out" -j KUBE-POD-FW-OCNMG23XEQRXMUAZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.4/32 -m comment --comment "kube-system/local-path-provisioner-5598c9cb4c-4db7c in" -j KUBE-POD-FW-7JSCH4KNSP33MLQJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.4/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/local-path-provisioner-5598c9cb4c-4db7c in" -j KUBE-POD-FW-7JSCH4KNSP33MLQJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.4/32 -m comment --comment "kube-system/local-path-provisioner-5598c9cb4c-4db7c out" -j KUBE-POD-FW-7JSCH4KNSP33MLQJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.4/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/local-path-provisioner-5598c9cb4c-4db7c out" -j KUBE-POD-FW-7JSCH4KNSP33MLQJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.11/32 -m comment --comment "shuqing/catalog-7878d69c6d-nqk2c in" -j KUBE-POD-FW-3HKNZ4CAJZAYSXXN` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.11/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/catalog-7878d69c6d-nqk2c in" -j KUBE-POD-FW-3HKNZ4CAJZAYSXXN` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.11/32 -m comment --comment "shuqing/catalog-7878d69c6d-nqk2c out" -j KUBE-POD-FW-3HKNZ4CAJZAYSXXN` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.11/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/catalog-7878d69c6d-nqk2c out" -j KUBE-POD-FW-3HKNZ4CAJZAYSXXN` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.26/32 -m comment --comment "shuqing/sql-gateway-5b4d9d4c77-k8g2s in" -j KUBE-POD-FW-RB5K5XMLKCQ5GWSW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.26/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/sql-gateway-5b4d9d4c77-k8g2s in" -j KUBE-POD-FW-RB5K5XMLKCQ5GWSW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.26/32 -m comment --comment "shuqing/sql-gateway-5b4d9d4c77-k8g2s out" -j KUBE-POD-FW-RB5K5XMLKCQ5GWSW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.26/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/sql-gateway-5b4d9d4c77-k8g2s out" -j KUBE-POD-FW-RB5K5XMLKCQ5GWSW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.13/32 -m comment --comment "shuqing/encaps-layer-6fdd84b66-lh2lc in" -j KUBE-POD-FW-SEHXVOXHOGRYPJCH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.13/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/encaps-layer-6fdd84b66-lh2lc in" -j KUBE-POD-FW-SEHXVOXHOGRYPJCH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.13/32 -m comment --comment "shuqing/encaps-layer-6fdd84b66-lh2lc out" -j KUBE-POD-FW-SEHXVOXHOGRYPJCH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.13/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/encaps-layer-6fdd84b66-lh2lc out" -j KUBE-POD-FW-SEHXVOXHOGRYPJCH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.30/32 -m comment --comment "shuqing/tag-engine-54bdd457fd-tvhfs in" -j KUBE-POD-FW-IZZLURLLTJNX5UEY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.30/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/tag-engine-54bdd457fd-tvhfs in" -j KUBE-POD-FW-IZZLURLLTJNX5UEY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.30/32 -m comment --comment "shuqing/tag-engine-54bdd457fd-tvhfs out" -j KUBE-POD-FW-IZZLURLLTJNX5UEY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.30/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/tag-engine-54bdd457fd-tvhfs out" -j KUBE-POD-FW-IZZLURLLTJNX5UEY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.16/32 -m comment --comment "shuqing/infra-provider-cloud-655696f6c-nfbb5 in" -j KUBE-POD-FW-NP6D2JNSW2B65SZ5` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.16/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-cloud-655696f6c-nfbb5 in" -j KUBE-POD-FW-NP6D2JNSW2B65SZ5` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.16/32 -m comment --comment "shuqing/infra-provider-cloud-655696f6c-nfbb5 out" -j KUBE-POD-FW-NP6D2JNSW2B65SZ5` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.16/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-cloud-655696f6c-nfbb5 out" -j KUBE-POD-FW-NP6D2JNSW2B65SZ5` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.18/32 -m comment --comment "shuqing/infra-provider-xinchang-7dc994dc4-pxcth in" -j KUBE-POD-FW-5BQS62HW3TXWOG7E` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.18/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-xinchang-7dc994dc4-pxcth in" -j KUBE-POD-FW-5BQS62HW3TXWOG7E` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.18/32 -m comment --comment "shuqing/infra-provider-xinchang-7dc994dc4-pxcth out" -j KUBE-POD-FW-5BQS62HW3TXWOG7E` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.18/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-xinchang-7dc994dc4-pxcth out" -j KUBE-POD-FW-5BQS62HW3TXWOG7E` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.3/32 -m comment --comment "kube-system/coredns-7cfb7bc9c7-z966l in" -j KUBE-POD-FW-CATEPN6G6H5NOZTI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.3/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/coredns-7cfb7bc9c7-z966l in" -j KUBE-POD-FW-CATEPN6G6H5NOZTI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.3/32 -m comment --comment "kube-system/coredns-7cfb7bc9c7-z966l out" -j KUBE-POD-FW-CATEPN6G6H5NOZTI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.3/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/coredns-7cfb7bc9c7-z966l out" -j KUBE-POD-FW-CATEPN6G6H5NOZTI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.7/32 -m comment --comment "kube-system/svclb-traefik-26aab7b0-bx9n4 in" -j KUBE-POD-FW-HPGRK2JHB2MK44IG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.7/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/svclb-traefik-26aab7b0-bx9n4 in" -j KUBE-POD-FW-HPGRK2JHB2MK44IG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.7/32 -m comment --comment "kube-system/svclb-traefik-26aab7b0-bx9n4 out" -j KUBE-POD-FW-HPGRK2JHB2MK44IG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.7/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/svclb-traefik-26aab7b0-bx9n4 out" -j KUBE-POD-FW-HPGRK2JHB2MK44IG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.28/32 -m comment --comment "shuqing/open-api-catalog-74b69b6df9-rvv78 in" -j KUBE-POD-FW-P4T7G6XXF6O5BKRE` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.28/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/open-api-catalog-74b69b6df9-rvv78 in" -j KUBE-POD-FW-P4T7G6XXF6O5BKRE` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.28/32 -m comment --comment "shuqing/open-api-catalog-74b69b6df9-rvv78 out" -j KUBE-POD-FW-P4T7G6XXF6O5BKRE` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.28/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/open-api-catalog-74b69b6df9-rvv78 out" -j KUBE-POD-FW-P4T7G6XXF6O5BKRE` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.17/32 -m comment --comment "shuqing/infra-provider-baremetal-74b6446c47-fm72l in" -j KUBE-POD-FW-DJ5VIBH73NPBMKAF` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.17/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-baremetal-74b6446c47-fm72l in" -j KUBE-POD-FW-DJ5VIBH73NPBMKAF` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.17/32 -m comment --comment "shuqing/infra-provider-baremetal-74b6446c47-fm72l out" -j KUBE-POD-FW-DJ5VIBH73NPBMKAF` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.17/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-baremetal-74b6446c47-fm72l out" -j KUBE-POD-FW-DJ5VIBH73NPBMKAF` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.15/32 -m comment --comment "shuqing/infra-orchestrator-769f988576-qx2wz in" -j KUBE-POD-FW-EEYDY5SJPVAHYFUP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.15/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-orchestrator-769f988576-qx2wz in" -j KUBE-POD-FW-EEYDY5SJPVAHYFUP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.15/32 -m comment --comment "shuqing/infra-orchestrator-769f988576-qx2wz out" -j KUBE-POD-FW-EEYDY5SJPVAHYFUP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.15/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-orchestrator-769f988576-qx2wz out" -j KUBE-POD-FW-EEYDY5SJPVAHYFUP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.21/32 -m comment --comment "shuqing/llm-gateway-6b5c6c699d-88jnt in" -j KUBE-POD-FW-OEKY3A24CJAZM4VB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.21/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/llm-gateway-6b5c6c699d-88jnt in" -j KUBE-POD-FW-OEKY3A24CJAZM4VB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.21/32 -m comment --comment "shuqing/llm-gateway-6b5c6c699d-88jnt out" -j KUBE-POD-FW-OEKY3A24CJAZM4VB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.21/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/llm-gateway-6b5c6c699d-88jnt out" -j KUBE-POD-FW-OEKY3A24CJAZM4VB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.25/32 -m comment --comment "shuqing/nl2sql-68d49c7db4-46n8f in" -j KUBE-POD-FW-X3ARXIM3LOKYHR4Q` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.25/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/nl2sql-68d49c7db4-46n8f in" -j KUBE-POD-FW-X3ARXIM3LOKYHR4Q` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.25/32 -m comment --comment "shuqing/nl2sql-68d49c7db4-46n8f out" -j KUBE-POD-FW-X3ARXIM3LOKYHR4Q` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.25/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/nl2sql-68d49c7db4-46n8f out" -j KUBE-POD-FW-X3ARXIM3LOKYHR4Q` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.24/32 -m comment --comment "shuqing/ml-platform-7786d8fb8c-xq7cb in" -j KUBE-POD-FW-ODNJ5WVV2SWJ3NKJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.24/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/ml-platform-7786d8fb8c-xq7cb in" -j KUBE-POD-FW-ODNJ5WVV2SWJ3NKJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.24/32 -m comment --comment "shuqing/ml-platform-7786d8fb8c-xq7cb out" -j KUBE-POD-FW-ODNJ5WVV2SWJ3NKJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.24/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/ml-platform-7786d8fb8c-xq7cb out" -j KUBE-POD-FW-ODNJ5WVV2SWJ3NKJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.10/32 -m comment --comment "shuqing/business-portal-745f9f48f5-7mr5n in" -j KUBE-POD-FW-N3DZ5IVU2SKSH2JY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.10/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/business-portal-745f9f48f5-7mr5n in" -j KUBE-POD-FW-N3DZ5IVU2SKSH2JY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.10/32 -m comment --comment "shuqing/business-portal-745f9f48f5-7mr5n out" -j KUBE-POD-FW-N3DZ5IVU2SKSH2JY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.10/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/business-portal-745f9f48f5-7mr5n out" -j KUBE-POD-FW-N3DZ5IVU2SKSH2JY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.22/32 -m comment --comment "shuqing/metadata-collector-6fdcdb5bd4-t822g in" -j KUBE-POD-FW-CVXWCTYM3RN6UUFG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.22/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/metadata-collector-6fdcdb5bd4-t822g in" -j KUBE-POD-FW-CVXWCTYM3RN6UUFG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.22/32 -m comment --comment "shuqing/metadata-collector-6fdcdb5bd4-t822g out" -j KUBE-POD-FW-CVXWCTYM3RN6UUFG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.22/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/metadata-collector-6fdcdb5bd4-t822g out" -j KUBE-POD-FW-CVXWCTYM3RN6UUFG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.27/32 -m comment --comment "shuqing/vector-engine-f854c8969-f2qmt in" -j KUBE-POD-FW-57PUWH6TM3KLJXVO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.27/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/vector-engine-f854c8969-f2qmt in" -j KUBE-POD-FW-57PUWH6TM3KLJXVO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.27/32 -m comment --comment "shuqing/vector-engine-f854c8969-f2qmt out" -j KUBE-POD-FW-57PUWH6TM3KLJXVO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.27/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/vector-engine-f854c8969-f2qmt out" -j KUBE-POD-FW-57PUWH6TM3KLJXVO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.29/32 -m comment --comment "shuqing/rule-engine-69d49fc694-x88nh in" -j KUBE-POD-FW-Y34MQEB65TCG3BSJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.29/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/rule-engine-69d49fc694-x88nh in" -j KUBE-POD-FW-Y34MQEB65TCG3BSJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.29/32 -m comment --comment "shuqing/rule-engine-69d49fc694-x88nh out" -j KUBE-POD-FW-Y34MQEB65TCG3BSJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.29/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/rule-engine-69d49fc694-x88nh out" -j KUBE-POD-FW-Y34MQEB65TCG3BSJ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.14/32 -m comment --comment "shuqing/infra-provider-private-d9c9b6cb9-8mb7p in" -j KUBE-POD-FW-XUZSQUYQEOW7RMUO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.14/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-private-d9c9b6cb9-8mb7p in" -j KUBE-POD-FW-XUZSQUYQEOW7RMUO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.14/32 -m comment --comment "shuqing/infra-provider-private-d9c9b6cb9-8mb7p out" -j KUBE-POD-FW-XUZSQUYQEOW7RMUO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.14/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-private-d9c9b6cb9-8mb7p out" -j KUBE-POD-FW-XUZSQUYQEOW7RMUO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.23/32 -m comment --comment "shuqing/llmops-df66c84c-2qt5m in" -j KUBE-POD-FW-3WJ47KQSF5PK53U6` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.23/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/llmops-df66c84c-2qt5m in" -j KUBE-POD-FW-3WJ47KQSF5PK53U6` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.23/32 -m comment --comment "shuqing/llmops-df66c84c-2qt5m out" -j KUBE-POD-FW-3WJ47KQSF5PK53U6` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.23/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/llmops-df66c84c-2qt5m out" -j KUBE-POD-FW-3WJ47KQSF5PK53U6` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.6/32 -m comment --comment "kube-system/metrics-server-6dc596dfb8-r8b6h in" -j KUBE-POD-FW-ZA72TUX6II5GGSXE` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.6/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/metrics-server-6dc596dfb8-r8b6h in" -j KUBE-POD-FW-ZA72TUX6II5GGSXE` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.6/32 -m comment --comment "kube-system/metrics-server-6dc596dfb8-r8b6h out" -j KUBE-POD-FW-ZA72TUX6II5GGSXE` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.6/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/metrics-server-6dc596dfb8-r8b6h out" -j KUBE-POD-FW-ZA72TUX6II5GGSXE` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-m comment --comment "rule to explicitly handle traffic for network policies ACCEPT/REJECT decision" -j KUBE-NWPLCY-TAIL` | 0/0 | 7/420 | 7 | ok | probe-empty-svc,llm-gateway,infra-provider-cloud,infra-provider-private,catalog |
| KUBE-ROUTER-FORWARD | `-m comment --comment "rule to explicitly ACCEPT traffic that comply to network policies" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule to drop invalid state for pod\"" -m conntrack --ctstate INVALID -j DROP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 282/58531 | 1010/185379 | 728 | ok | probe-empty-svc,llm-gateway,infra-provider-cloud,infra-provider-private,catalog |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp echo requests" -m icmp --icmp-type 8 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp destination unreachable messages" -m icmp --icmp-type 3 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp time exceeded messages" -m icmp --icmp-type 11 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-DEFAULT | `-m comment --comment "rule to mark traffic matching a network policy" -j MARK --set-xmark 0x10000/0x10000` | 0/0 | 7/420 | 7 | ok | probe-empty-svc,llm-gateway,infra-provider-cloud,infra-provider-private,catalog |
| KUBE-NWPLCY-TAIL | `-m comment --comment "accept netpol-ok" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 0/0 | 7/420 | 7 | ok | probe-empty-svc,llm-gateway,infra-provider-cloud,infra-provider-private,catalog |

### E8.3/E8.5 提前终局 verdict 的逐目标可达性证据

| 目标 | verdict | 链路径 | 规则原文 | delta |
|---|---|---|---|---|
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-XPLNFCWE5LU4YAOR → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 728 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-NWPLCY-TAIL | `-m comment --comment "accept netpol-ok" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 7 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-3K3QTAKBOXHWG7BO | `-d 10.42.0.19/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-AVH2EY6F4Z2LNXEJ | `-d 10.42.0.20/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-CATEPN6G6H5NOZTI | `-d 10.42.0.3/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 11 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-EEYDY5SJPVAHYFUP | `-d 10.42.0.15/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-OCNMG23XEQRXMUAZ | `-d 10.42.0.12/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-RB5K5XMLKCQ5GWSW | `-d 10.42.0.26/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-SEHXVOXHOGRYPJCH | `-d 10.42.0.13/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-X3ARXIM3LOKYHR4Q | `-d 10.42.0.25/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-XAMYN7DGHZQARNEK | `-d 10.42.0.8/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 4 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-ZA72TUX6II5GGSXE | `-d 10.42.0.6/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 11 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-XPLNFCWE5LU4YAOR → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 295 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-NWPLCY-TAIL | `-m comment --comment "accept netpol-ok" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 7 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-3K3QTAKBOXHWG7BO | `-d 10.42.0.19/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-AVH2EY6F4Z2LNXEJ | `-d 10.42.0.20/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-CATEPN6G6H5NOZTI | `-d 10.42.0.3/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 6 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-EEYDY5SJPVAHYFUP | `-d 10.42.0.15/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-OCNMG23XEQRXMUAZ | `-d 10.42.0.12/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-RB5K5XMLKCQ5GWSW | `-d 10.42.0.26/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-SEHXVOXHOGRYPJCH | `-d 10.42.0.13/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-X3ARXIM3LOKYHR4Q | `-d 10.42.0.25/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-XAMYN7DGHZQARNEK | `-d 10.42.0.8/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-ZA72TUX6II5GGSXE | `-d 10.42.0.6/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 6 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-XPLNFCWE5LU4YAOR → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 409 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-NWPLCY-TAIL | `-m comment --comment "accept netpol-ok" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 7 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-3K3QTAKBOXHWG7BO | `-d 10.42.0.19/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-AVH2EY6F4Z2LNXEJ | `-d 10.42.0.20/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-CATEPN6G6H5NOZTI | `-d 10.42.0.3/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 6 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-EEYDY5SJPVAHYFUP | `-d 10.42.0.15/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-OCNMG23XEQRXMUAZ | `-d 10.42.0.12/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-RB5K5XMLKCQ5GWSW | `-d 10.42.0.26/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-SEHXVOXHOGRYPJCH | `-d 10.42.0.13/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-X3ARXIM3LOKYHR4Q | `-d 10.42.0.25/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-XAMYN7DGHZQARNEK | `-d 10.42.0.8/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-ZA72TUX6II5GGSXE | `-d 10.42.0.6/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 6 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-XPLNFCWE5LU4YAOR → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 350 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-NWPLCY-TAIL | `-m comment --comment "accept netpol-ok" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 7 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-3K3QTAKBOXHWG7BO | `-d 10.42.0.19/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-AVH2EY6F4Z2LNXEJ | `-d 10.42.0.20/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-CATEPN6G6H5NOZTI | `-d 10.42.0.3/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 6 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-EEYDY5SJPVAHYFUP | `-d 10.42.0.15/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-RB5K5XMLKCQ5GWSW | `-d 10.42.0.26/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-SEHXVOXHOGRYPJCH | `-d 10.42.0.13/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-X3ARXIM3LOKYHR4Q | `-d 10.42.0.25/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-XAMYN7DGHZQARNEK | `-d 10.42.0.8/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-ZA72TUX6II5GGSXE | `-d 10.42.0.6/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 6 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-XPLNFCWE5LU4YAOR → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 348 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-NWPLCY-TAIL | `-m comment --comment "accept netpol-ok" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 7 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-3K3QTAKBOXHWG7BO | `-d 10.42.0.19/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-AVH2EY6F4Z2LNXEJ | `-d 10.42.0.20/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-CATEPN6G6H5NOZTI | `-d 10.42.0.3/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 6 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-EEYDY5SJPVAHYFUP | `-d 10.42.0.15/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-OCNMG23XEQRXMUAZ | `-d 10.42.0.12/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-RB5K5XMLKCQ5GWSW | `-d 10.42.0.26/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-SEHXVOXHOGRYPJCH | `-d 10.42.0.13/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-X3ARXIM3LOKYHR4Q | `-d 10.42.0.25/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-XAMYN7DGHZQARNEK | `-d 10.42.0.8/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-ZA72TUX6II5GGSXE | `-d 10.42.0.6/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 6 |

### E9 干预动作生效性

- E9.1 **NA** — action=none，设计如此，无干预可比对（E9.1 位置非空操作检查不适用）
- E9.2 **NA** — action=none，无干预可被自动撤销
- E9.3 **PASS** — FORWARD 链中 -j KUBE-ROUTER-FORWARD 跳转出现次数=1（before 探针时点）

## B2（v1.36.6+k3s1 / action=remove_kube_router / run=46501241882）

- 行为签名：**REFUSED** {"refused": 5, "timeout": 0, "connected": 0, "oserror": 0, "other": 0, "samples": 5}
- E1（v6 口径）：**PASS** —— signature=REFUSED {"refused": 5, "timeout": 0, "connected": 0, "oserror": 0, "other": 0, "samples": 5}（v6 §6 E1：签名 ∈ {REFUSED,TIMEOUT} 且样本 ≥3 ⇒ 可作 L1 证据；MIXED/OTHER ⇒ 不可用）
- §5.2 归类：**K2** —— FORWARD 链中不存在 -j KUBE-ROUTER-FORWARD 跳转 ⇒ H-KR-B（跳转缺失）
- M 规模：60
- E8.3 提前终局 verdict：**ACCEPT**
- E8 交叉核对（工件 filter.save vs 日志内嵌快照）：**PASS** —— 工件 filter.save 与日志内嵌快照交叉核对：比对 585 条规则 delta，不一致 0 条

### FORWARD 链顺序（探针时点，pod_before 快照）

1. `-m conntrack --ctstate NEW -m comment --comment "kubernetes load balancer firewall" -j KUBE-PROXY-FIREWALL`
2. `-m comment --comment "kubernetes forwarding rules" -j KUBE-FORWARD`
3. `-m conntrack --ctstate NEW -m comment --comment "kubernetes service portals" -j KUBE-SERVICES`
4. `-m conntrack --ctstate NEW -m comment --comment "kubernetes externally-visible service portals" -j KUBE-EXTERNAL-SERVICES`
5. `-j DOCKER-USER`
6. `-j DOCKER-FORWARD`
7. `-m comment --comment "flanneld forward" -j FLANNEL-FWD`

### E8.1/E8.2/E8.4 机制规则集（链 × 规则原文 × BEFORE/AFTER × delta × 命中目标集）

| 链 | 规则原文 | BEFORE pkts/bytes | AFTER pkts/bytes | delta | 状态 | 命中目标集 |
|---|---|---|---|---|---|---|
| KUBE-ROUTER-FORWARD | `-d 10.42.0.13/32 -m comment --comment "shuqing/encaps-layer-6fdd84b66-x72qq in" -j KUBE-POD-FW-FPTDPJRZMYG5BGVW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.13/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/encaps-layer-6fdd84b66-x72qq in" -j KUBE-POD-FW-FPTDPJRZMYG5BGVW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.13/32 -m comment --comment "shuqing/encaps-layer-6fdd84b66-x72qq out" -j KUBE-POD-FW-FPTDPJRZMYG5BGVW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.13/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/encaps-layer-6fdd84b66-x72qq out" -j KUBE-POD-FW-FPTDPJRZMYG5BGVW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.14/32 -m comment --comment "shuqing/industry-templates-9bcd7fdc8-lpkwg in" -j KUBE-POD-FW-YR6KWQTFX66CUTYE` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.14/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/industry-templates-9bcd7fdc8-lpkwg in" -j KUBE-POD-FW-YR6KWQTFX66CUTYE` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.14/32 -m comment --comment "shuqing/industry-templates-9bcd7fdc8-lpkwg out" -j KUBE-POD-FW-YR6KWQTFX66CUTYE` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.14/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/industry-templates-9bcd7fdc8-lpkwg out" -j KUBE-POD-FW-YR6KWQTFX66CUTYE` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.20/32 -m comment --comment "shuqing/knowledge-engine-6cdf6c4bcb-ch9dr in" -j KUBE-POD-FW-ORBHVU6SRKPAUN4L` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.20/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/knowledge-engine-6cdf6c4bcb-ch9dr in" -j KUBE-POD-FW-ORBHVU6SRKPAUN4L` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.20/32 -m comment --comment "shuqing/knowledge-engine-6cdf6c4bcb-ch9dr out" -j KUBE-POD-FW-ORBHVU6SRKPAUN4L` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.20/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/knowledge-engine-6cdf6c4bcb-ch9dr out" -j KUBE-POD-FW-ORBHVU6SRKPAUN4L` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.22/32 -m comment --comment "shuqing/llm-gateway-6b5c6c699d-6dzn6 in" -j KUBE-POD-FW-RVUXFQVVL7LNOMPC` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.22/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/llm-gateway-6b5c6c699d-6dzn6 in" -j KUBE-POD-FW-RVUXFQVVL7LNOMPC` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.22/32 -m comment --comment "shuqing/llm-gateway-6b5c6c699d-6dzn6 out" -j KUBE-POD-FW-RVUXFQVVL7LNOMPC` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.22/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/llm-gateway-6b5c6c699d-6dzn6 out" -j KUBE-POD-FW-RVUXFQVVL7LNOMPC` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.17/32 -m comment --comment "shuqing/infra-provider-private-d9c9b6cb9-ggzqr in" -j KUBE-POD-FW-BFELVZX72EPIGTUK` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.17/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-private-d9c9b6cb9-ggzqr in" -j KUBE-POD-FW-BFELVZX72EPIGTUK` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.17/32 -m comment --comment "shuqing/infra-provider-private-d9c9b6cb9-ggzqr out" -j KUBE-POD-FW-BFELVZX72EPIGTUK` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.17/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-private-d9c9b6cb9-ggzqr out" -j KUBE-POD-FW-BFELVZX72EPIGTUK` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.29/32 -m comment --comment "shuqing/nl2sql-68d49c7db4-bp9nl in" -j KUBE-POD-FW-NQFERX4G24EGJJ2X` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.29/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/nl2sql-68d49c7db4-bp9nl in" -j KUBE-POD-FW-NQFERX4G24EGJJ2X` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.29/32 -m comment --comment "shuqing/nl2sql-68d49c7db4-bp9nl out" -j KUBE-POD-FW-NQFERX4G24EGJJ2X` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.29/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/nl2sql-68d49c7db4-bp9nl out" -j KUBE-POD-FW-NQFERX4G24EGJJ2X` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.7/32 -m comment --comment "kube-system/svclb-traefik-052315c6-j9x4z in" -j KUBE-POD-FW-3CPZ44ZN6DVQQCWF` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.7/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/svclb-traefik-052315c6-j9x4z in" -j KUBE-POD-FW-3CPZ44ZN6DVQQCWF` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.7/32 -m comment --comment "kube-system/svclb-traefik-052315c6-j9x4z out" -j KUBE-POD-FW-3CPZ44ZN6DVQQCWF` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.7/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/svclb-traefik-052315c6-j9x4z out" -j KUBE-POD-FW-3CPZ44ZN6DVQQCWF` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.10/32 -m comment --comment "shuqing/business-portal-745f9f48f5-fhbm9 in" -j KUBE-POD-FW-WN4SZJEYTBAZGY4Y` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.10/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/business-portal-745f9f48f5-fhbm9 in" -j KUBE-POD-FW-WN4SZJEYTBAZGY4Y` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.10/32 -m comment --comment "shuqing/business-portal-745f9f48f5-fhbm9 out" -j KUBE-POD-FW-WN4SZJEYTBAZGY4Y` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.10/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/business-portal-745f9f48f5-fhbm9 out" -j KUBE-POD-FW-WN4SZJEYTBAZGY4Y` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.27/32 -m comment --comment "shuqing/sql-gateway-5b4d9d4c77-8qgx7 in" -j KUBE-POD-FW-TVKQE47WUDJB5W4W` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.27/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/sql-gateway-5b4d9d4c77-8qgx7 in" -j KUBE-POD-FW-TVKQE47WUDJB5W4W` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.27/32 -m comment --comment "shuqing/sql-gateway-5b4d9d4c77-8qgx7 out" -j KUBE-POD-FW-TVKQE47WUDJB5W4W` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.27/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/sql-gateway-5b4d9d4c77-8qgx7 out" -j KUBE-POD-FW-TVKQE47WUDJB5W4W` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.21/32 -m comment --comment "shuqing/llmops-df66c84c-knc8w in" -j KUBE-POD-FW-WHCSYDY4GLGPEUJA` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.21/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/llmops-df66c84c-knc8w in" -j KUBE-POD-FW-WHCSYDY4GLGPEUJA` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.21/32 -m comment --comment "shuqing/llmops-df66c84c-knc8w out" -j KUBE-POD-FW-WHCSYDY4GLGPEUJA` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.21/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/llmops-df66c84c-knc8w out" -j KUBE-POD-FW-WHCSYDY4GLGPEUJA` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.19/32 -m comment --comment "shuqing/lineage-analyzer-77fb7698cd-zlkzv in" -j KUBE-POD-FW-NTXYWSXZ5VJOWXZQ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.19/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/lineage-analyzer-77fb7698cd-zlkzv in" -j KUBE-POD-FW-NTXYWSXZ5VJOWXZQ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.19/32 -m comment --comment "shuqing/lineage-analyzer-77fb7698cd-zlkzv out" -j KUBE-POD-FW-NTXYWSXZ5VJOWXZQ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.19/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/lineage-analyzer-77fb7698cd-zlkzv out" -j KUBE-POD-FW-NTXYWSXZ5VJOWXZQ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.15/32 -m comment --comment "shuqing/infra-provider-baremetal-74b6446c47-v8p4k in" -j KUBE-POD-FW-YKTKXICOO2ND3YFR` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.15/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-baremetal-74b6446c47-v8p4k in" -j KUBE-POD-FW-YKTKXICOO2ND3YFR` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.15/32 -m comment --comment "shuqing/infra-provider-baremetal-74b6446c47-v8p4k out" -j KUBE-POD-FW-YKTKXICOO2ND3YFR` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.15/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-baremetal-74b6446c47-v8p4k out" -j KUBE-POD-FW-YKTKXICOO2ND3YFR` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.28/32 -m comment --comment "shuqing/ml-platform-7786d8fb8c-gtq6x in" -j KUBE-POD-FW-M3THIZDB66QFDJLB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.28/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/ml-platform-7786d8fb8c-gtq6x in" -j KUBE-POD-FW-M3THIZDB66QFDJLB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.28/32 -m comment --comment "shuqing/ml-platform-7786d8fb8c-gtq6x out" -j KUBE-POD-FW-M3THIZDB66QFDJLB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.28/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/ml-platform-7786d8fb8c-gtq6x out" -j KUBE-POD-FW-M3THIZDB66QFDJLB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.12/32 -m comment --comment "shuqing/catalog-7878d69c6d-mw9z8 in" -j KUBE-POD-FW-RHX25ALOX27A3QV5` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.12/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/catalog-7878d69c6d-mw9z8 in" -j KUBE-POD-FW-RHX25ALOX27A3QV5` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.12/32 -m comment --comment "shuqing/catalog-7878d69c6d-mw9z8 out" -j KUBE-POD-FW-RHX25ALOX27A3QV5` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.12/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/catalog-7878d69c6d-mw9z8 out" -j KUBE-POD-FW-RHX25ALOX27A3QV5` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.5/32 -m comment --comment "kube-system/metrics-server-6dc596dfb8-bmfqp in" -j KUBE-POD-FW-F7ATY3RYYT6FMI3L` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.5/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/metrics-server-6dc596dfb8-bmfqp in" -j KUBE-POD-FW-F7ATY3RYYT6FMI3L` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.5/32 -m comment --comment "kube-system/metrics-server-6dc596dfb8-bmfqp out" -j KUBE-POD-FW-F7ATY3RYYT6FMI3L` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.5/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/metrics-server-6dc596dfb8-bmfqp out" -j KUBE-POD-FW-F7ATY3RYYT6FMI3L` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.16/32 -m comment --comment "shuqing/infra-provider-cloud-655696f6c-p5czd in" -j KUBE-POD-FW-OLOUEFWQ7ZFFSPIW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.16/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-cloud-655696f6c-p5czd in" -j KUBE-POD-FW-OLOUEFWQ7ZFFSPIW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.16/32 -m comment --comment "shuqing/infra-provider-cloud-655696f6c-p5czd out" -j KUBE-POD-FW-OLOUEFWQ7ZFFSPIW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.16/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-cloud-655696f6c-p5czd out" -j KUBE-POD-FW-OLOUEFWQ7ZFFSPIW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.8/32 -m comment --comment "kube-system/traefik-7c8677d4d9-5bzgf in" -j KUBE-POD-FW-YEI5IVPKLRWMZC4J` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.8/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/traefik-7c8677d4d9-5bzgf in" -j KUBE-POD-FW-YEI5IVPKLRWMZC4J` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.8/32 -m comment --comment "kube-system/traefik-7c8677d4d9-5bzgf out" -j KUBE-POD-FW-YEI5IVPKLRWMZC4J` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.8/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/traefik-7c8677d4d9-5bzgf out" -j KUBE-POD-FW-YEI5IVPKLRWMZC4J` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.18/32 -m comment --comment "shuqing/infra-provider-xinchang-7dc994dc4-rqt8d in" -j KUBE-POD-FW-LYRHQBSCGCURYNUZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.18/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-xinchang-7dc994dc4-rqt8d in" -j KUBE-POD-FW-LYRHQBSCGCURYNUZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.18/32 -m comment --comment "shuqing/infra-provider-xinchang-7dc994dc4-rqt8d out" -j KUBE-POD-FW-LYRHQBSCGCURYNUZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.18/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-xinchang-7dc994dc4-rqt8d out" -j KUBE-POD-FW-LYRHQBSCGCURYNUZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.24/32 -m comment --comment "shuqing/tag-engine-54bdd457fd-fn77b in" -j KUBE-POD-FW-J7GLXWVI53YFCWIB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.24/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/tag-engine-54bdd457fd-fn77b in" -j KUBE-POD-FW-J7GLXWVI53YFCWIB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.24/32 -m comment --comment "shuqing/tag-engine-54bdd457fd-fn77b out" -j KUBE-POD-FW-J7GLXWVI53YFCWIB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.24/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/tag-engine-54bdd457fd-fn77b out" -j KUBE-POD-FW-J7GLXWVI53YFCWIB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.6/32 -m comment --comment "kube-system/coredns-7cfb7bc9c7-m9cjd in" -j KUBE-POD-FW-EGYSZBTMKMODRTX7` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.6/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/coredns-7cfb7bc9c7-m9cjd in" -j KUBE-POD-FW-EGYSZBTMKMODRTX7` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.6/32 -m comment --comment "kube-system/coredns-7cfb7bc9c7-m9cjd out" -j KUBE-POD-FW-EGYSZBTMKMODRTX7` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.6/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/coredns-7cfb7bc9c7-m9cjd out" -j KUBE-POD-FW-EGYSZBTMKMODRTX7` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.23/32 -m comment --comment "shuqing/metadata-collector-6fdcdb5bd4-p529t in" -j KUBE-POD-FW-IDXWDWE46D66IH5O` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.23/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/metadata-collector-6fdcdb5bd4-p529t in" -j KUBE-POD-FW-IDXWDWE46D66IH5O` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.23/32 -m comment --comment "shuqing/metadata-collector-6fdcdb5bd4-p529t out" -j KUBE-POD-FW-IDXWDWE46D66IH5O` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.23/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/metadata-collector-6fdcdb5bd4-p529t out" -j KUBE-POD-FW-IDXWDWE46D66IH5O` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.26/32 -m comment --comment "shuqing/vector-engine-f854c8969-9dl6q in" -j KUBE-POD-FW-F2KGOSUYOKJ65H66` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.26/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/vector-engine-f854c8969-9dl6q in" -j KUBE-POD-FW-F2KGOSUYOKJ65H66` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.26/32 -m comment --comment "shuqing/vector-engine-f854c8969-9dl6q out" -j KUBE-POD-FW-F2KGOSUYOKJ65H66` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.26/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/vector-engine-f854c8969-9dl6q out" -j KUBE-POD-FW-F2KGOSUYOKJ65H66` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.25/32 -m comment --comment "shuqing/rule-engine-69d49fc694-4xrz8 in" -j KUBE-POD-FW-QJIQUMAH7FNGZM3A` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.25/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/rule-engine-69d49fc694-4xrz8 in" -j KUBE-POD-FW-QJIQUMAH7FNGZM3A` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.25/32 -m comment --comment "shuqing/rule-engine-69d49fc694-4xrz8 out" -j KUBE-POD-FW-QJIQUMAH7FNGZM3A` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.25/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/rule-engine-69d49fc694-4xrz8 out" -j KUBE-POD-FW-QJIQUMAH7FNGZM3A` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.11/32 -m comment --comment "shuqing/infra-orchestrator-769f988576-qmlpd in" -j KUBE-POD-FW-T56DR3QB5VJEHOMY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.11/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-orchestrator-769f988576-qmlpd in" -j KUBE-POD-FW-T56DR3QB5VJEHOMY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.11/32 -m comment --comment "shuqing/infra-orchestrator-769f988576-qmlpd out" -j KUBE-POD-FW-T56DR3QB5VJEHOMY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.11/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-orchestrator-769f988576-qmlpd out" -j KUBE-POD-FW-T56DR3QB5VJEHOMY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.4/32 -m comment --comment "kube-system/local-path-provisioner-5598c9cb4c-4b47t in" -j KUBE-POD-FW-EYBZX67TBNGADZ5O` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.4/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/local-path-provisioner-5598c9cb4c-4b47t in" -j KUBE-POD-FW-EYBZX67TBNGADZ5O` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.4/32 -m comment --comment "kube-system/local-path-provisioner-5598c9cb4c-4b47t out" -j KUBE-POD-FW-EYBZX67TBNGADZ5O` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.4/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/local-path-provisioner-5598c9cb4c-4b47t out" -j KUBE-POD-FW-EYBZX67TBNGADZ5O` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.9/32 -m comment --comment "shuqing/asset-exchange-8668c6b998-fktpn in" -j KUBE-POD-FW-N6NGOIWUGVF56DSS` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.9/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/asset-exchange-8668c6b998-fktpn in" -j KUBE-POD-FW-N6NGOIWUGVF56DSS` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.9/32 -m comment --comment "shuqing/asset-exchange-8668c6b998-fktpn out" -j KUBE-POD-FW-N6NGOIWUGVF56DSS` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.9/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/asset-exchange-8668c6b998-fktpn out" -j KUBE-POD-FW-N6NGOIWUGVF56DSS` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.30/32 -m comment --comment "shuqing/open-api-catalog-74b69b6df9-whz7g in" -j KUBE-POD-FW-SLWPQAMXSVU4KZIP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.30/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/open-api-catalog-74b69b6df9-whz7g in" -j KUBE-POD-FW-SLWPQAMXSVU4KZIP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.30/32 -m comment --comment "shuqing/open-api-catalog-74b69b6df9-whz7g out" -j KUBE-POD-FW-SLWPQAMXSVU4KZIP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.30/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/open-api-catalog-74b69b6df9-whz7g out" -j KUBE-POD-FW-SLWPQAMXSVU4KZIP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-m comment --comment "rule to explicitly handle traffic for network policies ACCEPT/REJECT decision" -j KUBE-NWPLCY-TAIL` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-m comment --comment "rule to explicitly ACCEPT traffic that comply to network policies" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule to drop invalid state for pod\"" -m conntrack --ctstate INVALID -j DROP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 278/55499 | 956/174832 | 678 | ok | probe-empty-svc,llm-gateway,infra-provider-cloud,infra-provider-private,catalog |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp echo requests" -m icmp --icmp-type 8 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp destination unreachable messages" -m icmp --icmp-type 3 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp time exceeded messages" -m icmp --icmp-type 11 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-DEFAULT | `-m comment --comment "rule to mark traffic matching a network policy" -j MARK --set-xmark 0x10000/0x10000` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-TAIL | `-m comment --comment "accept netpol-ok" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |

### E8.3/E8.5 提前终局 verdict 的逐目标可达性证据

| 目标 | verdict | 链路径 | 规则原文 | delta |
|---|---|---|---|---|
| probe-empty-svc | ACCEPT | — | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 678 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.6/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 11 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.5/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 11 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.13/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.29/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.19/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.20/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.11/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.27/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.8/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.14/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| llm-gateway | ACCEPT | — | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 1 |
| infra-provider-cloud | ACCEPT | — | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 12 |
| infra-provider-cloud | ACCEPT | — | `-d 10.42.0.11/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-private | ACCEPT | — | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 34 |
| infra-provider-private | ACCEPT | — | `-d 10.42.0.5/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-private | ACCEPT | — | `-d 10.42.0.13/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | — | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 44 |
| catalog | ACCEPT | — | `-d 10.42.0.6/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | — | `-d 10.42.0.20/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |

### E9 干预动作生效性

- E9.1 **NA** — 由 judge_v6_intervention.py 判定
- E9.2 **NA** — 由 judge_v6_intervention.py 判定
- E9.3 **FAIL** — FORWARD 链中 -j KUBE-ROUTER-FORWARD 跳转出现次数=0（before 探针时点） ⇒ 重复跳转

## B3（v1.36.6+k3s1 / action=move_end_kube_router / run=46501258007）

- 行为签名：**REFUSED** {"refused": 5, "timeout": 0, "connected": 0, "oserror": 0, "other": 0, "samples": 5}
- E1（v6 口径）：**PASS** —— signature=REFUSED {"refused": 5, "timeout": 0, "connected": 0, "oserror": 0, "other": 0, "samples": 5}（v6 §6 E1：签名 ∈ {REFUSED,TIMEOUT} 且样本 ≥3 ⇒ 可作 L1 证据；MIXED/OTHER ⇒ 不可用）
- §5.2 归类：**K4** —— 跳转存在、M 非空，但 FORWARD 链命中的不是它 ⇒ H-A（其他规则先命中）
- M 规模：63
- E8.3 提前终局 verdict：**ACCEPT**
- E8 交叉核对（工件 filter.save vs 日志内嵌快照）：**PASS** —— 工件 filter.save 与日志内嵌快照交叉核对：比对 585 条规则 delta，不一致 0 条

### FORWARD 链顺序（探针时点，pod_before 快照）

1. `-m conntrack --ctstate NEW -m comment --comment "kubernetes load balancer firewall" -j KUBE-PROXY-FIREWALL`
2. `-m comment --comment "kubernetes forwarding rules" -j KUBE-FORWARD`
3. `-m conntrack --ctstate NEW -m comment --comment "kubernetes service portals" -j KUBE-SERVICES`
4. `-m conntrack --ctstate NEW -m comment --comment "kubernetes externally-visible service portals" -j KUBE-EXTERNAL-SERVICES`
5. `-j DOCKER-USER`
6. `-j DOCKER-FORWARD`
7. `-m comment --comment "flanneld forward" -j FLANNEL-FWD`
8. `-m comment --comment "kube-router netpol - TEMCG2JMHZYE7H7T" -j KUBE-ROUTER-FORWARD`

### E8.1/E8.2/E8.4 机制规则集（链 × 规则原文 × BEFORE/AFTER × delta × 命中目标集）

| 链 | 规则原文 | BEFORE pkts/bytes | AFTER pkts/bytes | delta | 状态 | 命中目标集 |
|---|---|---|---|---|---|---|
| KUBE-ROUTER-FORWARD | `-d 10.42.0.12/32 -m comment --comment "shuqing/encaps-layer-6fdd84b66-6lc9m in" -j KUBE-POD-FW-WF4OANRVDLX7AE7Z` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.12/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/encaps-layer-6fdd84b66-6lc9m in" -j KUBE-POD-FW-WF4OANRVDLX7AE7Z` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.12/32 -m comment --comment "shuqing/encaps-layer-6fdd84b66-6lc9m out" -j KUBE-POD-FW-WF4OANRVDLX7AE7Z` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.12/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/encaps-layer-6fdd84b66-6lc9m out" -j KUBE-POD-FW-WF4OANRVDLX7AE7Z` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.16/32 -m comment --comment "shuqing/infra-provider-baremetal-74b6446c47-5njkw in" -j KUBE-POD-FW-BLG346MV4FRM5QRM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.16/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-baremetal-74b6446c47-5njkw in" -j KUBE-POD-FW-BLG346MV4FRM5QRM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.16/32 -m comment --comment "shuqing/infra-provider-baremetal-74b6446c47-5njkw out" -j KUBE-POD-FW-BLG346MV4FRM5QRM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.16/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-baremetal-74b6446c47-5njkw out" -j KUBE-POD-FW-BLG346MV4FRM5QRM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.17/32 -m comment --comment "shuqing/infra-provider-private-d9c9b6cb9-nmgwh in" -j KUBE-POD-FW-VVDR3XZRJGVOETLZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.17/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-private-d9c9b6cb9-nmgwh in" -j KUBE-POD-FW-VVDR3XZRJGVOETLZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.17/32 -m comment --comment "shuqing/infra-provider-private-d9c9b6cb9-nmgwh out" -j KUBE-POD-FW-VVDR3XZRJGVOETLZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.17/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-private-d9c9b6cb9-nmgwh out" -j KUBE-POD-FW-VVDR3XZRJGVOETLZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.29/32 -m comment --comment "shuqing/vector-engine-f854c8969-5mdp7 in" -j KUBE-POD-FW-ELI7UIIVZNRIGMJH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.29/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/vector-engine-f854c8969-5mdp7 in" -j KUBE-POD-FW-ELI7UIIVZNRIGMJH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.29/32 -m comment --comment "shuqing/vector-engine-f854c8969-5mdp7 out" -j KUBE-POD-FW-ELI7UIIVZNRIGMJH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.29/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/vector-engine-f854c8969-5mdp7 out" -j KUBE-POD-FW-ELI7UIIVZNRIGMJH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.2/32 -m comment --comment "kube-system/coredns-7cfb7bc9c7-zbxv8 in" -j KUBE-POD-FW-N5E7RD2NLXDOLHGG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.2/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/coredns-7cfb7bc9c7-zbxv8 in" -j KUBE-POD-FW-N5E7RD2NLXDOLHGG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.2/32 -m comment --comment "kube-system/coredns-7cfb7bc9c7-zbxv8 out" -j KUBE-POD-FW-N5E7RD2NLXDOLHGG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.2/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/coredns-7cfb7bc9c7-zbxv8 out" -j KUBE-POD-FW-N5E7RD2NLXDOLHGG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.22/32 -m comment --comment "shuqing/llmops-df66c84c-kpsp2 in" -j KUBE-POD-FW-EZ74RLAVYCSGIH4P` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.22/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/llmops-df66c84c-kpsp2 in" -j KUBE-POD-FW-EZ74RLAVYCSGIH4P` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.22/32 -m comment --comment "shuqing/llmops-df66c84c-kpsp2 out" -j KUBE-POD-FW-EZ74RLAVYCSGIH4P` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.22/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/llmops-df66c84c-kpsp2 out" -j KUBE-POD-FW-EZ74RLAVYCSGIH4P` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.9/32 -m comment --comment "shuqing/asset-exchange-8668c6b998-wzmkq in" -j KUBE-POD-FW-MWNPD64HLTJIXHYQ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.9/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/asset-exchange-8668c6b998-wzmkq in" -j KUBE-POD-FW-MWNPD64HLTJIXHYQ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.9/32 -m comment --comment "shuqing/asset-exchange-8668c6b998-wzmkq out" -j KUBE-POD-FW-MWNPD64HLTJIXHYQ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.9/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/asset-exchange-8668c6b998-wzmkq out" -j KUBE-POD-FW-MWNPD64HLTJIXHYQ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.30/32 -m comment --comment "shuqing/tag-engine-54bdd457fd-dpc9f in" -j KUBE-POD-FW-2WM27IUFYRRAOEDB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.30/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/tag-engine-54bdd457fd-dpc9f in" -j KUBE-POD-FW-2WM27IUFYRRAOEDB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.30/32 -m comment --comment "shuqing/tag-engine-54bdd457fd-dpc9f out" -j KUBE-POD-FW-2WM27IUFYRRAOEDB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.30/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/tag-engine-54bdd457fd-dpc9f out" -j KUBE-POD-FW-2WM27IUFYRRAOEDB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.3/32 -m comment --comment "kube-system/local-path-provisioner-5598c9cb4c-lr9pc in" -j KUBE-POD-FW-NEODXJEZCP7VDSFY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.3/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/local-path-provisioner-5598c9cb4c-lr9pc in" -j KUBE-POD-FW-NEODXJEZCP7VDSFY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.3/32 -m comment --comment "kube-system/local-path-provisioner-5598c9cb4c-lr9pc out" -j KUBE-POD-FW-NEODXJEZCP7VDSFY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.3/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/local-path-provisioner-5598c9cb4c-lr9pc out" -j KUBE-POD-FW-NEODXJEZCP7VDSFY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.26/32 -m comment --comment "shuqing/open-api-catalog-74b69b6df9-82vns in" -j KUBE-POD-FW-L4DSKJXMRN4AIFHG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.26/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/open-api-catalog-74b69b6df9-82vns in" -j KUBE-POD-FW-L4DSKJXMRN4AIFHG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.26/32 -m comment --comment "shuqing/open-api-catalog-74b69b6df9-82vns out" -j KUBE-POD-FW-L4DSKJXMRN4AIFHG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.26/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/open-api-catalog-74b69b6df9-82vns out" -j KUBE-POD-FW-L4DSKJXMRN4AIFHG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.24/32 -m comment --comment "shuqing/metadata-collector-6fdcdb5bd4-87q4v in" -j KUBE-POD-FW-XM46UMXMGKUQRM6L` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.24/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/metadata-collector-6fdcdb5bd4-87q4v in" -j KUBE-POD-FW-XM46UMXMGKUQRM6L` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.24/32 -m comment --comment "shuqing/metadata-collector-6fdcdb5bd4-87q4v out" -j KUBE-POD-FW-XM46UMXMGKUQRM6L` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.24/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/metadata-collector-6fdcdb5bd4-87q4v out" -j KUBE-POD-FW-XM46UMXMGKUQRM6L` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.28/32 -m comment --comment "shuqing/sql-gateway-5b4d9d4c77-tqq9j in" -j KUBE-POD-FW-G5UFRCE35TJ4M4L5` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.28/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/sql-gateway-5b4d9d4c77-tqq9j in" -j KUBE-POD-FW-G5UFRCE35TJ4M4L5` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.28/32 -m comment --comment "shuqing/sql-gateway-5b4d9d4c77-tqq9j out" -j KUBE-POD-FW-G5UFRCE35TJ4M4L5` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.28/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/sql-gateway-5b4d9d4c77-tqq9j out" -j KUBE-POD-FW-G5UFRCE35TJ4M4L5` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.15/32 -m comment --comment "shuqing/infra-provider-cloud-655696f6c-jrxnh in" -j KUBE-POD-FW-XSYIPEPZWNVTBQEP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.15/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-cloud-655696f6c-jrxnh in" -j KUBE-POD-FW-XSYIPEPZWNVTBQEP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.15/32 -m comment --comment "shuqing/infra-provider-cloud-655696f6c-jrxnh out" -j KUBE-POD-FW-XSYIPEPZWNVTBQEP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.15/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-cloud-655696f6c-jrxnh out" -j KUBE-POD-FW-XSYIPEPZWNVTBQEP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.19/32 -m comment --comment "shuqing/infra-provider-xinchang-7dc994dc4-624pk in" -j KUBE-POD-FW-NW6RIW3LZPPKOI6H` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.19/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-xinchang-7dc994dc4-624pk in" -j KUBE-POD-FW-NW6RIW3LZPPKOI6H` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.19/32 -m comment --comment "shuqing/infra-provider-xinchang-7dc994dc4-624pk out" -j KUBE-POD-FW-NW6RIW3LZPPKOI6H` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.19/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-xinchang-7dc994dc4-624pk out" -j KUBE-POD-FW-NW6RIW3LZPPKOI6H` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.11/32 -m comment --comment "shuqing/catalog-7878d69c6d-nxhn5 in" -j KUBE-POD-FW-ECU6QGX6I3MTCXIM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.11/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/catalog-7878d69c6d-nxhn5 in" -j KUBE-POD-FW-ECU6QGX6I3MTCXIM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.11/32 -m comment --comment "shuqing/catalog-7878d69c6d-nxhn5 out" -j KUBE-POD-FW-ECU6QGX6I3MTCXIM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.11/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/catalog-7878d69c6d-nxhn5 out" -j KUBE-POD-FW-ECU6QGX6I3MTCXIM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.23/32 -m comment --comment "shuqing/ml-platform-7786d8fb8c-lwzs5 in" -j KUBE-POD-FW-KBSGDLLR5J5EFXI7` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.23/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/ml-platform-7786d8fb8c-lwzs5 in" -j KUBE-POD-FW-KBSGDLLR5J5EFXI7` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.23/32 -m comment --comment "shuqing/ml-platform-7786d8fb8c-lwzs5 out" -j KUBE-POD-FW-KBSGDLLR5J5EFXI7` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.23/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/ml-platform-7786d8fb8c-lwzs5 out" -j KUBE-POD-FW-KBSGDLLR5J5EFXI7` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.25/32 -m comment --comment "shuqing/rule-engine-69d49fc694-8qltg in" -j KUBE-POD-FW-WKMLBQNZY6LWEBLK` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.25/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/rule-engine-69d49fc694-8qltg in" -j KUBE-POD-FW-WKMLBQNZY6LWEBLK` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.25/32 -m comment --comment "shuqing/rule-engine-69d49fc694-8qltg out" -j KUBE-POD-FW-WKMLBQNZY6LWEBLK` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.25/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/rule-engine-69d49fc694-8qltg out" -j KUBE-POD-FW-WKMLBQNZY6LWEBLK` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.21/32 -m comment --comment "shuqing/lineage-analyzer-77fb7698cd-6slvm in" -j KUBE-POD-FW-JJJZ7BXMXZRJY7Z4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.21/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/lineage-analyzer-77fb7698cd-6slvm in" -j KUBE-POD-FW-JJJZ7BXMXZRJY7Z4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.21/32 -m comment --comment "shuqing/lineage-analyzer-77fb7698cd-6slvm out" -j KUBE-POD-FW-JJJZ7BXMXZRJY7Z4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.21/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/lineage-analyzer-77fb7698cd-6slvm out" -j KUBE-POD-FW-JJJZ7BXMXZRJY7Z4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.7/32 -m comment --comment "kube-system/svclb-traefik-5eb59e63-mck6l in" -j KUBE-POD-FW-WQUATUBPRR3AXGFI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.7/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/svclb-traefik-5eb59e63-mck6l in" -j KUBE-POD-FW-WQUATUBPRR3AXGFI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.7/32 -m comment --comment "kube-system/svclb-traefik-5eb59e63-mck6l out" -j KUBE-POD-FW-WQUATUBPRR3AXGFI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.7/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/svclb-traefik-5eb59e63-mck6l out" -j KUBE-POD-FW-WQUATUBPRR3AXGFI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.27/32 -m comment --comment "shuqing/nl2sql-68d49c7db4-sv9ln in" -j KUBE-POD-FW-EB2I3YDIJG4ZLGQS` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.27/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/nl2sql-68d49c7db4-sv9ln in" -j KUBE-POD-FW-EB2I3YDIJG4ZLGQS` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.27/32 -m comment --comment "shuqing/nl2sql-68d49c7db4-sv9ln out" -j KUBE-POD-FW-EB2I3YDIJG4ZLGQS` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.27/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/nl2sql-68d49c7db4-sv9ln out" -j KUBE-POD-FW-EB2I3YDIJG4ZLGQS` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.8/32 -m comment --comment "kube-system/traefik-7c8677d4d9-mtmpd in" -j KUBE-POD-FW-OZ27URFDEGJTVWYX` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.8/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/traefik-7c8677d4d9-mtmpd in" -j KUBE-POD-FW-OZ27URFDEGJTVWYX` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.8/32 -m comment --comment "kube-system/traefik-7c8677d4d9-mtmpd out" -j KUBE-POD-FW-OZ27URFDEGJTVWYX` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.8/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/traefik-7c8677d4d9-mtmpd out" -j KUBE-POD-FW-OZ27URFDEGJTVWYX` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.18/32 -m comment --comment "shuqing/knowledge-engine-6cdf6c4bcb-n5hmv in" -j KUBE-POD-FW-RQNZBPR33TFCO4FN` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.18/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/knowledge-engine-6cdf6c4bcb-n5hmv in" -j KUBE-POD-FW-RQNZBPR33TFCO4FN` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.18/32 -m comment --comment "shuqing/knowledge-engine-6cdf6c4bcb-n5hmv out" -j KUBE-POD-FW-RQNZBPR33TFCO4FN` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.18/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/knowledge-engine-6cdf6c4bcb-n5hmv out" -j KUBE-POD-FW-RQNZBPR33TFCO4FN` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.20/32 -m comment --comment "shuqing/llm-gateway-6b5c6c699d-ffhb5 in" -j KUBE-POD-FW-C52HKZXJJU3KVD3J` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.20/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/llm-gateway-6b5c6c699d-ffhb5 in" -j KUBE-POD-FW-C52HKZXJJU3KVD3J` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.20/32 -m comment --comment "shuqing/llm-gateway-6b5c6c699d-ffhb5 out" -j KUBE-POD-FW-C52HKZXJJU3KVD3J` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.20/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/llm-gateway-6b5c6c699d-ffhb5 out" -j KUBE-POD-FW-C52HKZXJJU3KVD3J` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.10/32 -m comment --comment "shuqing/business-portal-745f9f48f5-hb8bd in" -j KUBE-POD-FW-UR3GT7ZOJXUMXWDZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.10/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/business-portal-745f9f48f5-hb8bd in" -j KUBE-POD-FW-UR3GT7ZOJXUMXWDZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.10/32 -m comment --comment "shuqing/business-portal-745f9f48f5-hb8bd out" -j KUBE-POD-FW-UR3GT7ZOJXUMXWDZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.10/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/business-portal-745f9f48f5-hb8bd out" -j KUBE-POD-FW-UR3GT7ZOJXUMXWDZ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.4/32 -m comment --comment "kube-system/metrics-server-6dc596dfb8-qf5f8 in" -j KUBE-POD-FW-R3TMZ3YOVGT5ALIO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.4/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/metrics-server-6dc596dfb8-qf5f8 in" -j KUBE-POD-FW-R3TMZ3YOVGT5ALIO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.4/32 -m comment --comment "kube-system/metrics-server-6dc596dfb8-qf5f8 out" -j KUBE-POD-FW-R3TMZ3YOVGT5ALIO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.4/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/metrics-server-6dc596dfb8-qf5f8 out" -j KUBE-POD-FW-R3TMZ3YOVGT5ALIO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.13/32 -m comment --comment "shuqing/industry-templates-9bcd7fdc8-g5gmm in" -j KUBE-POD-FW-YKXOLDSAB2ZULRKP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.13/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/industry-templates-9bcd7fdc8-g5gmm in" -j KUBE-POD-FW-YKXOLDSAB2ZULRKP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.13/32 -m comment --comment "shuqing/industry-templates-9bcd7fdc8-g5gmm out" -j KUBE-POD-FW-YKXOLDSAB2ZULRKP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.13/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/industry-templates-9bcd7fdc8-g5gmm out" -j KUBE-POD-FW-YKXOLDSAB2ZULRKP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.14/32 -m comment --comment "shuqing/infra-orchestrator-769f988576-kgrf5 in" -j KUBE-POD-FW-GXA2VNYYE4JRYQ77` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.14/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-orchestrator-769f988576-kgrf5 in" -j KUBE-POD-FW-GXA2VNYYE4JRYQ77` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.14/32 -m comment --comment "shuqing/infra-orchestrator-769f988576-kgrf5 out" -j KUBE-POD-FW-GXA2VNYYE4JRYQ77` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.14/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-orchestrator-769f988576-kgrf5 out" -j KUBE-POD-FW-GXA2VNYYE4JRYQ77` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-m comment --comment "rule to explicitly handle traffic for network policies ACCEPT/REJECT decision" -j KUBE-NWPLCY-TAIL` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-m comment --comment "rule to explicitly ACCEPT traffic that comply to network policies" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule to drop invalid state for pod\"" -m conntrack --ctstate INVALID -j DROP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 328/66025 | 990/182526 | 662 | ok | probe-empty-svc,llm-gateway,infra-provider-cloud,infra-provider-private,catalog |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp echo requests" -m icmp --icmp-type 8 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp destination unreachable messages" -m icmp --icmp-type 3 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp time exceeded messages" -m icmp --icmp-type 11 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-DEFAULT | `-m comment --comment "rule to mark traffic matching a network policy" -j MARK --set-xmark 0x10000/0x10000` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-TAIL | `-m comment --comment "accept netpol-ok" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |

### E8.3/E8.5 提前终局 verdict 的逐目标可达性证据

| 目标 | verdict | 链路径 | 规则原文 | delta |
|---|---|---|---|---|
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-WF4OANRVDLX7AE7Z → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 662 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-EB2I3YDIJG4ZLGQS | `-d 10.42.0.27/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-G5UFRCE35TJ4M4L5 | `-d 10.42.0.28/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-GXA2VNYYE4JRYQ77 | `-d 10.42.0.14/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-JJJZ7BXMXZRJY7Z4 | `-d 10.42.0.21/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-N5E7RD2NLXDOLHGG | `-d 10.42.0.2/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 11 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-OZ27URFDEGJTVWYX | `-d 10.42.0.8/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-R3TMZ3YOVGT5ALIO | `-d 10.42.0.4/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 11 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-RQNZBPR33TFCO4FN | `-d 10.42.0.18/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-WF4OANRVDLX7AE7Z | `-d 10.42.0.12/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-YKXOLDSAB2ZULRKP | `-d 10.42.0.13/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-WF4OANRVDLX7AE7Z → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 1 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-WF4OANRVDLX7AE7Z → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 34 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-N5E7RD2NLXDOLHGG | `-d 10.42.0.2/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-R3TMZ3YOVGT5ALIO | `-d 10.42.0.4/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-WF4OANRVDLX7AE7Z → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 17 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-WF4OANRVDLX7AE7Z | `-d 10.42.0.12/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-WF4OANRVDLX7AE7Z → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 47 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-N5E7RD2NLXDOLHGG | `-d 10.42.0.2/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-R3TMZ3YOVGT5ALIO | `-d 10.42.0.4/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-YKXOLDSAB2ZULRKP | `-d 10.42.0.13/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |

### E9 干预动作生效性

- E9.1 **NA** — 由 judge_v6_intervention.py 判定
- E9.2 **NA** — 由 judge_v6_intervention.py 判定
- E9.3 **PASS** — FORWARD 链中 -j KUBE-ROUTER-FORWARD 跳转出现次数=1（before 探针时点）

## B4（v1.36.6+k3s1 / action=insert_head_kube_router / run=46501273550）

- 行为签名：**TIMEOUT** {"refused": 0, "timeout": 5, "connected": 0, "oserror": 0, "other": 0, "samples": 5}
- E1（v6 口径）：**PASS** —— signature=TIMEOUT {"refused": 0, "timeout": 5, "connected": 0, "oserror": 0, "other": 0, "samples": 5}（v6 §6 E1：签名 ∈ {REFUSED,TIMEOUT} 且样本 ≥3 ⇒ 可作 L1 证据；MIXED/OTHER ⇒ 不可用）
- §5.2 归类：**K1** —— M 中 FORWARD 链自身命中的规则恰为 kube-router netpol 跳转（FORWARD|-m comment --comment "kube-router netpol - TEMCG2JMHZYE7H7T" -j KUBE-ROUTER-FORWARD），且其下游子树内存在命中 ≥1 的 -j ACCEPT
- M 规模：63
- E8.3 提前终局 verdict：**ACCEPT**
- E8 交叉核对（工件 filter.save vs 日志内嵌快照）：**PASS** —— 工件 filter.save 与日志内嵌快照交叉核对：比对 585 条规则 delta，不一致 0 条

### FORWARD 链顺序（探针时点，pod_before 快照）

1. `-m comment --comment "kube-router netpol - TEMCG2JMHZYE7H7T" -j KUBE-ROUTER-FORWARD`
2. `-m conntrack --ctstate NEW -m comment --comment "kubernetes load balancer firewall" -j KUBE-PROXY-FIREWALL`
3. `-m comment --comment "kubernetes forwarding rules" -j KUBE-FORWARD`
4. `-m conntrack --ctstate NEW -m comment --comment "kubernetes service portals" -j KUBE-SERVICES`
5. `-m conntrack --ctstate NEW -m comment --comment "kubernetes externally-visible service portals" -j KUBE-EXTERNAL-SERVICES`
6. `-j DOCKER-USER`
7. `-j DOCKER-FORWARD`
8. `-m comment --comment "flanneld forward" -j FLANNEL-FWD`

### E8.1/E8.2/E8.4 机制规则集（链 × 规则原文 × BEFORE/AFTER × delta × 命中目标集）

| 链 | 规则原文 | BEFORE pkts/bytes | AFTER pkts/bytes | delta | 状态 | 命中目标集 |
|---|---|---|---|---|---|---|
| KUBE-ROUTER-FORWARD | `-d 10.42.0.26/32 -m comment --comment "shuqing/rule-engine-69d49fc694-wnrhv in" -j KUBE-POD-FW-2GWPLSHTHMW6UMQF` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.26/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/rule-engine-69d49fc694-wnrhv in" -j KUBE-POD-FW-2GWPLSHTHMW6UMQF` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.26/32 -m comment --comment "shuqing/rule-engine-69d49fc694-wnrhv out" -j KUBE-POD-FW-2GWPLSHTHMW6UMQF` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.26/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/rule-engine-69d49fc694-wnrhv out" -j KUBE-POD-FW-2GWPLSHTHMW6UMQF` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.28/32 -m comment --comment "shuqing/sql-gateway-5b4d9d4c77-7r8vg in" -j KUBE-POD-FW-PC37Z3KYQLC7AKJX` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.28/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/sql-gateway-5b4d9d4c77-7r8vg in" -j KUBE-POD-FW-PC37Z3KYQLC7AKJX` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.28/32 -m comment --comment "shuqing/sql-gateway-5b4d9d4c77-7r8vg out" -j KUBE-POD-FW-PC37Z3KYQLC7AKJX` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.28/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/sql-gateway-5b4d9d4c77-7r8vg out" -j KUBE-POD-FW-PC37Z3KYQLC7AKJX` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.24/32 -m comment --comment "shuqing/nl2sql-68d49c7db4-5dv7x in" -j KUBE-POD-FW-OOEYE7WOBR6XY3WL` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.24/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/nl2sql-68d49c7db4-5dv7x in" -j KUBE-POD-FW-OOEYE7WOBR6XY3WL` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.24/32 -m comment --comment "shuqing/nl2sql-68d49c7db4-5dv7x out" -j KUBE-POD-FW-OOEYE7WOBR6XY3WL` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.24/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/nl2sql-68d49c7db4-5dv7x out" -j KUBE-POD-FW-OOEYE7WOBR6XY3WL` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.7/32 -m comment --comment "kube-system/svclb-traefik-31ed0faa-xqszs in" -j KUBE-POD-FW-J4XMFW7QUWVFDXCS` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.7/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/svclb-traefik-31ed0faa-xqszs in" -j KUBE-POD-FW-J4XMFW7QUWVFDXCS` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.7/32 -m comment --comment "kube-system/svclb-traefik-31ed0faa-xqszs out" -j KUBE-POD-FW-J4XMFW7QUWVFDXCS` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.7/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/svclb-traefik-31ed0faa-xqszs out" -j KUBE-POD-FW-J4XMFW7QUWVFDXCS` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.9/32 -m comment --comment "shuqing/business-portal-745f9f48f5-l9n6s in" -j KUBE-POD-FW-4F5CB4MESKULGSQ2` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.9/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/business-portal-745f9f48f5-l9n6s in" -j KUBE-POD-FW-4F5CB4MESKULGSQ2` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.9/32 -m comment --comment "shuqing/business-portal-745f9f48f5-l9n6s out" -j KUBE-POD-FW-4F5CB4MESKULGSQ2` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.9/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/business-portal-745f9f48f5-l9n6s out" -j KUBE-POD-FW-4F5CB4MESKULGSQ2` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.25/32 -m comment --comment "shuqing/ml-platform-7786d8fb8c-jm4bv in" -j KUBE-POD-FW-V2RXEWS3II3WQECH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.25/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/ml-platform-7786d8fb8c-jm4bv in" -j KUBE-POD-FW-V2RXEWS3II3WQECH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.25/32 -m comment --comment "shuqing/ml-platform-7786d8fb8c-jm4bv out" -j KUBE-POD-FW-V2RXEWS3II3WQECH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.25/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/ml-platform-7786d8fb8c-jm4bv out" -j KUBE-POD-FW-V2RXEWS3II3WQECH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.21/32 -m comment --comment "shuqing/llm-gateway-6b5c6c699d-p4bpv in" -j KUBE-POD-FW-YB2J7GTFIQRHPLVB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.21/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/llm-gateway-6b5c6c699d-p4bpv in" -j KUBE-POD-FW-YB2J7GTFIQRHPLVB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.21/32 -m comment --comment "shuqing/llm-gateway-6b5c6c699d-p4bpv out" -j KUBE-POD-FW-YB2J7GTFIQRHPLVB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.21/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/llm-gateway-6b5c6c699d-p4bpv out" -j KUBE-POD-FW-YB2J7GTFIQRHPLVB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.13/32 -m comment --comment "shuqing/infra-provider-baremetal-74b6446c47-qtcv5 in" -j KUBE-POD-FW-S4V5XWFHAPCYBSFI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.13/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-baremetal-74b6446c47-qtcv5 in" -j KUBE-POD-FW-S4V5XWFHAPCYBSFI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.13/32 -m comment --comment "shuqing/infra-provider-baremetal-74b6446c47-qtcv5 out" -j KUBE-POD-FW-S4V5XWFHAPCYBSFI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.13/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-baremetal-74b6446c47-qtcv5 out" -j KUBE-POD-FW-S4V5XWFHAPCYBSFI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.30/32 -m comment --comment "shuqing/tag-engine-54bdd457fd-vtnm4 in" -j KUBE-POD-FW-OE7SZXT236PW4HYM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.30/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/tag-engine-54bdd457fd-vtnm4 in" -j KUBE-POD-FW-OE7SZXT236PW4HYM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.30/32 -m comment --comment "shuqing/tag-engine-54bdd457fd-vtnm4 out" -j KUBE-POD-FW-OE7SZXT236PW4HYM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.30/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/tag-engine-54bdd457fd-vtnm4 out" -j KUBE-POD-FW-OE7SZXT236PW4HYM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.18/32 -m comment --comment "shuqing/infra-provider-xinchang-7dc994dc4-rk6c9 in" -j KUBE-POD-FW-AM4M6IWFCWCD7PCR` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.18/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-xinchang-7dc994dc4-rk6c9 in" -j KUBE-POD-FW-AM4M6IWFCWCD7PCR` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.18/32 -m comment --comment "shuqing/infra-provider-xinchang-7dc994dc4-rk6c9 out" -j KUBE-POD-FW-AM4M6IWFCWCD7PCR` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.18/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-xinchang-7dc994dc4-rk6c9 out" -j KUBE-POD-FW-AM4M6IWFCWCD7PCR` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.12/32 -m comment --comment "shuqing/industry-templates-9bcd7fdc8-zhflb in" -j KUBE-POD-FW-TDT2IIJUQDMSOOQU` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.12/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/industry-templates-9bcd7fdc8-zhflb in" -j KUBE-POD-FW-TDT2IIJUQDMSOOQU` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.12/32 -m comment --comment "shuqing/industry-templates-9bcd7fdc8-zhflb out" -j KUBE-POD-FW-TDT2IIJUQDMSOOQU` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.12/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/industry-templates-9bcd7fdc8-zhflb out" -j KUBE-POD-FW-TDT2IIJUQDMSOOQU` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.16/32 -m comment --comment "shuqing/infra-orchestrator-769f988576-qpgp4 in" -j KUBE-POD-FW-QARZYZ53GIZFLVV4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.16/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-orchestrator-769f988576-qpgp4 in" -j KUBE-POD-FW-QARZYZ53GIZFLVV4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.16/32 -m comment --comment "shuqing/infra-orchestrator-769f988576-qpgp4 out" -j KUBE-POD-FW-QARZYZ53GIZFLVV4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.16/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-orchestrator-769f988576-qpgp4 out" -j KUBE-POD-FW-QARZYZ53GIZFLVV4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.8/32 -m comment --comment "kube-system/traefik-7c8677d4d9-5gqq2 in" -j KUBE-POD-FW-C37PNOEAFVOWUFLS` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.8/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/traefik-7c8677d4d9-5gqq2 in" -j KUBE-POD-FW-C37PNOEAFVOWUFLS` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.8/32 -m comment --comment "kube-system/traefik-7c8677d4d9-5gqq2 out" -j KUBE-POD-FW-C37PNOEAFVOWUFLS` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.8/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/traefik-7c8677d4d9-5gqq2 out" -j KUBE-POD-FW-C37PNOEAFVOWUFLS` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.15/32 -m comment --comment "shuqing/infra-provider-cloud-655696f6c-vzw9g in" -j KUBE-POD-FW-GOHZFYVCMSI6ELSI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.15/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-cloud-655696f6c-vzw9g in" -j KUBE-POD-FW-GOHZFYVCMSI6ELSI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.15/32 -m comment --comment "shuqing/infra-provider-cloud-655696f6c-vzw9g out" -j KUBE-POD-FW-GOHZFYVCMSI6ELSI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.15/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-cloud-655696f6c-vzw9g out" -j KUBE-POD-FW-GOHZFYVCMSI6ELSI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.17/32 -m comment --comment "shuqing/infra-provider-private-d9c9b6cb9-xjzd9 in" -j KUBE-POD-FW-MPZRY2AHVU3BKT5W` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.17/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-private-d9c9b6cb9-xjzd9 in" -j KUBE-POD-FW-MPZRY2AHVU3BKT5W` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.17/32 -m comment --comment "shuqing/infra-provider-private-d9c9b6cb9-xjzd9 out" -j KUBE-POD-FW-MPZRY2AHVU3BKT5W` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.17/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/infra-provider-private-d9c9b6cb9-xjzd9 out" -j KUBE-POD-FW-MPZRY2AHVU3BKT5W` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.3/32 -m comment --comment "kube-system/local-path-provisioner-5598c9cb4c-rd6p6 in" -j KUBE-POD-FW-XH5T6FPBMOE4A4SL` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.3/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/local-path-provisioner-5598c9cb4c-rd6p6 in" -j KUBE-POD-FW-XH5T6FPBMOE4A4SL` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.3/32 -m comment --comment "kube-system/local-path-provisioner-5598c9cb4c-rd6p6 out" -j KUBE-POD-FW-XH5T6FPBMOE4A4SL` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.3/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/local-path-provisioner-5598c9cb4c-rd6p6 out" -j KUBE-POD-FW-XH5T6FPBMOE4A4SL` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.27/32 -m comment --comment "shuqing/open-api-catalog-74b69b6df9-x7rfp in" -j KUBE-POD-FW-UFDU7J5RYZWBOYTO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.27/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/open-api-catalog-74b69b6df9-x7rfp in" -j KUBE-POD-FW-UFDU7J5RYZWBOYTO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.27/32 -m comment --comment "shuqing/open-api-catalog-74b69b6df9-x7rfp out" -j KUBE-POD-FW-UFDU7J5RYZWBOYTO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.27/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/open-api-catalog-74b69b6df9-x7rfp out" -j KUBE-POD-FW-UFDU7J5RYZWBOYTO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.14/32 -m comment --comment "shuqing/catalog-7878d69c6d-zq6w8 in" -j KUBE-POD-FW-4XLQCWAGJ5QECXO4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.14/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/catalog-7878d69c6d-zq6w8 in" -j KUBE-POD-FW-4XLQCWAGJ5QECXO4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.14/32 -m comment --comment "shuqing/catalog-7878d69c6d-zq6w8 out" -j KUBE-POD-FW-4XLQCWAGJ5QECXO4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.14/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/catalog-7878d69c6d-zq6w8 out" -j KUBE-POD-FW-4XLQCWAGJ5QECXO4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.22/32 -m comment --comment "shuqing/lineage-analyzer-77fb7698cd-n9qf7 in" -j KUBE-POD-FW-6ZFTS6CHJ6KVMWBE` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.22/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/lineage-analyzer-77fb7698cd-n9qf7 in" -j KUBE-POD-FW-6ZFTS6CHJ6KVMWBE` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.22/32 -m comment --comment "shuqing/lineage-analyzer-77fb7698cd-n9qf7 out" -j KUBE-POD-FW-6ZFTS6CHJ6KVMWBE` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.22/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/lineage-analyzer-77fb7698cd-n9qf7 out" -j KUBE-POD-FW-6ZFTS6CHJ6KVMWBE` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.2/32 -m comment --comment "kube-system/coredns-7cfb7bc9c7-mqcz5 in" -j KUBE-POD-FW-A4IOAKDN3JEJQRR4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.2/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/coredns-7cfb7bc9c7-mqcz5 in" -j KUBE-POD-FW-A4IOAKDN3JEJQRR4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.2/32 -m comment --comment "kube-system/coredns-7cfb7bc9c7-mqcz5 out" -j KUBE-POD-FW-A4IOAKDN3JEJQRR4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.2/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/coredns-7cfb7bc9c7-mqcz5 out" -j KUBE-POD-FW-A4IOAKDN3JEJQRR4` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.4/32 -m comment --comment "kube-system/metrics-server-6dc596dfb8-96qv7 in" -j KUBE-POD-FW-KDCGGIZ2ZOC4RQFU` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.4/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/metrics-server-6dc596dfb8-96qv7 in" -j KUBE-POD-FW-KDCGGIZ2ZOC4RQFU` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.4/32 -m comment --comment "kube-system/metrics-server-6dc596dfb8-96qv7 out" -j KUBE-POD-FW-KDCGGIZ2ZOC4RQFU` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.4/32 -m physdev --physdev-is-bridged -m comment --comment "kube-system/metrics-server-6dc596dfb8-96qv7 out" -j KUBE-POD-FW-KDCGGIZ2ZOC4RQFU` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.11/32 -m comment --comment "shuqing/asset-exchange-8668c6b998-587nf in" -j KUBE-POD-FW-ZTEGBHXHDFVFI34O` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.11/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/asset-exchange-8668c6b998-587nf in" -j KUBE-POD-FW-ZTEGBHXHDFVFI34O` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.11/32 -m comment --comment "shuqing/asset-exchange-8668c6b998-587nf out" -j KUBE-POD-FW-ZTEGBHXHDFVFI34O` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.11/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/asset-exchange-8668c6b998-587nf out" -j KUBE-POD-FW-ZTEGBHXHDFVFI34O` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.10/32 -m comment --comment "shuqing/encaps-layer-6fdd84b66-q6q9x in" -j KUBE-POD-FW-JMKDHUCA22BU6LHQ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.10/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/encaps-layer-6fdd84b66-q6q9x in" -j KUBE-POD-FW-JMKDHUCA22BU6LHQ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.10/32 -m comment --comment "shuqing/encaps-layer-6fdd84b66-q6q9x out" -j KUBE-POD-FW-JMKDHUCA22BU6LHQ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.10/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/encaps-layer-6fdd84b66-q6q9x out" -j KUBE-POD-FW-JMKDHUCA22BU6LHQ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.19/32 -m comment --comment "shuqing/llmops-df66c84c-2fmd7 in" -j KUBE-POD-FW-NHH4AFR2H7G326DG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.19/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/llmops-df66c84c-2fmd7 in" -j KUBE-POD-FW-NHH4AFR2H7G326DG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.19/32 -m comment --comment "shuqing/llmops-df66c84c-2fmd7 out" -j KUBE-POD-FW-NHH4AFR2H7G326DG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.19/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/llmops-df66c84c-2fmd7 out" -j KUBE-POD-FW-NHH4AFR2H7G326DG` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.29/32 -m comment --comment "shuqing/vector-engine-f854c8969-svh95 in" -j KUBE-POD-FW-KXWBGXHLAZ36MO2H` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.29/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/vector-engine-f854c8969-svh95 in" -j KUBE-POD-FW-KXWBGXHLAZ36MO2H` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.29/32 -m comment --comment "shuqing/vector-engine-f854c8969-svh95 out" -j KUBE-POD-FW-KXWBGXHLAZ36MO2H` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.29/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/vector-engine-f854c8969-svh95 out" -j KUBE-POD-FW-KXWBGXHLAZ36MO2H` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.20/32 -m comment --comment "shuqing/knowledge-engine-6cdf6c4bcb-rtfbz in" -j KUBE-POD-FW-EQWWTU3XV7E4LVHB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.20/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/knowledge-engine-6cdf6c4bcb-rtfbz in" -j KUBE-POD-FW-EQWWTU3XV7E4LVHB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.20/32 -m comment --comment "shuqing/knowledge-engine-6cdf6c4bcb-rtfbz out" -j KUBE-POD-FW-EQWWTU3XV7E4LVHB` | 0/0 | 7/420 | 7 | ok | probe-empty-svc,llm-gateway,infra-provider-cloud,infra-provider-private,catalog |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.20/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/knowledge-engine-6cdf6c4bcb-rtfbz out" -j KUBE-POD-FW-EQWWTU3XV7E4LVHB` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.23/32 -m comment --comment "shuqing/metadata-collector-6fdcdb5bd4-zpptb in" -j KUBE-POD-FW-FS7W5Y4GR76BR25V` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.23/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/metadata-collector-6fdcdb5bd4-zpptb in" -j KUBE-POD-FW-FS7W5Y4GR76BR25V` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.23/32 -m comment --comment "shuqing/metadata-collector-6fdcdb5bd4-zpptb out" -j KUBE-POD-FW-FS7W5Y4GR76BR25V` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.23/32 -m physdev --physdev-is-bridged -m comment --comment "shuqing/metadata-collector-6fdcdb5bd4-zpptb out" -j KUBE-POD-FW-FS7W5Y4GR76BR25V` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-m comment --comment "rule to explicitly handle traffic for network policies ACCEPT/REJECT decision" -j KUBE-NWPLCY-TAIL` | 0/0 | 7/420 | 7 | ok | probe-empty-svc,llm-gateway,infra-provider-cloud,infra-provider-private,catalog |
| KUBE-ROUTER-FORWARD | `-m comment --comment "rule to explicitly ACCEPT traffic that comply to network policies" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule to drop invalid state for pod\"" -m conntrack --ctstate INVALID -j DROP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 141/31940 | 835/159529 | 694 | ok | probe-empty-svc,llm-gateway,infra-provider-cloud,infra-provider-private,catalog |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp echo requests" -m icmp --icmp-type 8 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp destination unreachable messages" -m icmp --icmp-type 3 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp time exceeded messages" -m icmp --icmp-type 11 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-DEFAULT | `-m comment --comment "rule to mark traffic matching a network policy" -j MARK --set-xmark 0x10000/0x10000` | 0/0 | 7/420 | 7 | ok | probe-empty-svc,llm-gateway,infra-provider-cloud,infra-provider-private,catalog |
| KUBE-NWPLCY-TAIL | `-m comment --comment "accept netpol-ok" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 0/0 | 7/420 | 7 | ok | probe-empty-svc,llm-gateway,infra-provider-cloud,infra-provider-private,catalog |

### E8.3/E8.5 提前终局 verdict 的逐目标可达性证据

| 目标 | verdict | 链路径 | 规则原文 | delta |
|---|---|---|---|---|
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-2GWPLSHTHMW6UMQF → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 694 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-NWPLCY-TAIL | `-m comment --comment "accept netpol-ok" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 7 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-6ZFTS6CHJ6KVMWBE | `-d 10.42.0.22/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-A4IOAKDN3JEJQRR4 | `-d 10.42.0.2/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 11 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-C37PNOEAFVOWUFLS | `-d 10.42.0.8/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 4 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-EQWWTU3XV7E4LVHB | `-d 10.42.0.20/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-JMKDHUCA22BU6LHQ | `-d 10.42.0.10/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-KDCGGIZ2ZOC4RQFU | `-d 10.42.0.4/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 12 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-OOEYE7WOBR6XY3WL | `-d 10.42.0.24/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-PC37Z3KYQLC7AKJX | `-d 10.42.0.28/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-QARZYZ53GIZFLVV4 | `-d 10.42.0.16/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-TDT2IIJUQDMSOOQU | `-d 10.42.0.12/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-2GWPLSHTHMW6UMQF → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 414 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-NWPLCY-TAIL | `-m comment --comment "accept netpol-ok" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 7 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-6ZFTS6CHJ6KVMWBE | `-d 10.42.0.22/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-A4IOAKDN3JEJQRR4 | `-d 10.42.0.2/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 6 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-C37PNOEAFVOWUFLS | `-d 10.42.0.8/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-EQWWTU3XV7E4LVHB | `-d 10.42.0.20/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-JMKDHUCA22BU6LHQ | `-d 10.42.0.10/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-KDCGGIZ2ZOC4RQFU | `-d 10.42.0.4/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 6 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-OOEYE7WOBR6XY3WL | `-d 10.42.0.24/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-PC37Z3KYQLC7AKJX | `-d 10.42.0.28/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-QARZYZ53GIZFLVV4 | `-d 10.42.0.16/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| llm-gateway | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-TDT2IIJUQDMSOOQU | `-d 10.42.0.12/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-2GWPLSHTHMW6UMQF → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 361 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-NWPLCY-TAIL | `-m comment --comment "accept netpol-ok" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 7 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-6ZFTS6CHJ6KVMWBE | `-d 10.42.0.22/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-A4IOAKDN3JEJQRR4 | `-d 10.42.0.2/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 7 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-C37PNOEAFVOWUFLS | `-d 10.42.0.8/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-EQWWTU3XV7E4LVHB | `-d 10.42.0.20/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-JMKDHUCA22BU6LHQ | `-d 10.42.0.10/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-KDCGGIZ2ZOC4RQFU | `-d 10.42.0.4/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 7 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-OOEYE7WOBR6XY3WL | `-d 10.42.0.24/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-PC37Z3KYQLC7AKJX | `-d 10.42.0.28/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-cloud | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-QARZYZ53GIZFLVV4 | `-d 10.42.0.16/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-2GWPLSHTHMW6UMQF → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 379 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-NWPLCY-TAIL | `-m comment --comment "accept netpol-ok" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 7 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-6ZFTS6CHJ6KVMWBE | `-d 10.42.0.22/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-A4IOAKDN3JEJQRR4 | `-d 10.42.0.2/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 6 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-C37PNOEAFVOWUFLS | `-d 10.42.0.8/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-EQWWTU3XV7E4LVHB | `-d 10.42.0.20/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-JMKDHUCA22BU6LHQ | `-d 10.42.0.10/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-KDCGGIZ2ZOC4RQFU | `-d 10.42.0.4/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 6 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-OOEYE7WOBR6XY3WL | `-d 10.42.0.24/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-PC37Z3KYQLC7AKJX | `-d 10.42.0.28/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-QARZYZ53GIZFLVV4 | `-d 10.42.0.16/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| infra-provider-private | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-TDT2IIJUQDMSOOQU | `-d 10.42.0.12/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-2GWPLSHTHMW6UMQF → KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 288 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-NWPLCY-TAIL | `-m comment --comment "accept netpol-ok" -m mark --mark 0x20000/0x20000 -j ACCEPT` | 7 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-6ZFTS6CHJ6KVMWBE | `-d 10.42.0.22/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-A4IOAKDN3JEJQRR4 | `-d 10.42.0.2/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 6 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-C37PNOEAFVOWUFLS | `-d 10.42.0.8/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-EQWWTU3XV7E4LVHB | `-d 10.42.0.20/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-JMKDHUCA22BU6LHQ | `-d 10.42.0.10/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-KDCGGIZ2ZOC4RQFU | `-d 10.42.0.4/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 6 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-OOEYE7WOBR6XY3WL | `-d 10.42.0.24/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-PC37Z3KYQLC7AKJX | `-d 10.42.0.28/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-QARZYZ53GIZFLVV4 | `-d 10.42.0.16/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| catalog | ACCEPT | FORWARD → KUBE-ROUTER-FORWARD → KUBE-POD-FW-TDT2IIJUQDMSOOQU | `-d 10.42.0.12/32 -m comment --comment "from local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |

### E9 干预动作生效性

- E9.1 **NA** — 由 judge_v6_intervention.py 判定
- E9.2 **NA** — 由 judge_v6_intervention.py 判定
- E9.3 **PASS** — FORWARD 链中 -j KUBE-ROUTER-FORWARD 跳转出现次数=1（before 探针时点）

## B5（v1.36.5+k3s1 / action=remove_kube_router / run=46501291306）

- 行为签名：**REFUSED** {"refused": 5, "timeout": 0, "connected": 0, "oserror": 0, "other": 0, "samples": 5}
- E1（v6 口径）：**PASS** —— signature=REFUSED {"refused": 5, "timeout": 0, "connected": 0, "oserror": 0, "other": 0, "samples": 5}（v6 §6 E1：签名 ∈ {REFUSED,TIMEOUT} 且样本 ≥3 ⇒ 可作 L1 证据；MIXED/OTHER ⇒ 不可用）
- §5.2 归类：**K2** —— FORWARD 链中不存在 -j KUBE-ROUTER-FORWARD 跳转 ⇒ H-KR-B（跳转缺失）
- M 规模：61
- E8.3 提前终局 verdict：**ACCEPT**
- E8 交叉核对（工件 filter.save vs 日志内嵌快照）：**PASS** —— 工件 filter.save 与日志内嵌快照交叉核对：比对 570 条规则 delta，不一致 0 条

### FORWARD 链顺序（探针时点，pod_before 快照）

1. `-m conntrack --ctstate NEW -m comment --comment "kubernetes load balancer firewall" -j KUBE-PROXY-FIREWALL`
2. `-m comment --comment "kubernetes forwarding rules" -j KUBE-FORWARD`
3. `-m conntrack --ctstate NEW -m comment --comment "kubernetes service portals" -j KUBE-SERVICES`
4. `-m conntrack --ctstate NEW -m comment --comment "kubernetes externally-visible service portals" -j KUBE-EXTERNAL-SERVICES`
5. `-m comment --comment "KUBE-ROUTER rule to explicitly ACCEPT traffic that comply to network policies" -m mark --mark 0x20000/0x20000 -j ACCEPT`
6. `-j DOCKER-USER`
7. `-j DOCKER-FORWARD`
8. `-m comment --comment "flanneld forward" -j FLANNEL-FWD`

### E8.1/E8.2/E8.4 机制规则集（链 × 规则原文 × BEFORE/AFTER × delta × 命中目标集）

| 链 | 规则原文 | BEFORE pkts/bytes | AFTER pkts/bytes | delta | 状态 | 命中目标集 |
|---|---|---|---|---|---|---|
| KUBE-ROUTER-FORWARD | `-d 10.42.0.17/32 -m comment --comment "rule to jump traffic destined to POD name:infra-provider-cloud-655696f6c-k6hqc namespace: shuqing to chain KUBE-POD-FW-RLOOYOZFW44U366P" -j KUBE-POD-FW-RLOOYOZFW44U366P` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.17/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:infra-provider-cloud-655696f6c-k6hqc namespace: shuqing to chain KUBE-POD-FW-RLOOYOZFW44U366P" -j KUBE-POD-FW-RLOOYOZFW44U366P` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.17/32 -m comment --comment "rule to jump traffic from POD name:infra-provider-cloud-655696f6c-k6hqc namespace: shuqing to chain KUBE-POD-FW-RLOOYOZFW44U366P" -j KUBE-POD-FW-RLOOYOZFW44U366P` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.17/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:infra-provider-cloud-655696f6c-k6hqc namespace: shuqing to chain KUBE-POD-FW-RLOOYOZFW44U366P" -j KUBE-POD-FW-RLOOYOZFW44U366P` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.16/32 -m comment --comment "rule to jump traffic destined to POD name:infra-provider-baremetal-74b6446c47-6tnfc namespace: shuqing to chain KUBE-POD-FW-MMPQGW5Y32YQQ3JR" -j KUBE-POD-FW-MMPQGW5Y32YQQ3JR` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.16/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:infra-provider-baremetal-74b6446c47-6tnfc namespace: shuqing to chain KUBE-POD-FW-MMPQGW5Y32YQQ3JR" -j KUBE-POD-FW-MMPQGW5Y32YQQ3JR` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.16/32 -m comment --comment "rule to jump traffic from POD name:infra-provider-baremetal-74b6446c47-6tnfc namespace: shuqing to chain KUBE-POD-FW-MMPQGW5Y32YQQ3JR" -j KUBE-POD-FW-MMPQGW5Y32YQQ3JR` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.16/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:infra-provider-baremetal-74b6446c47-6tnfc namespace: shuqing to chain KUBE-POD-FW-MMPQGW5Y32YQQ3JR" -j KUBE-POD-FW-MMPQGW5Y32YQQ3JR` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.14/32 -m comment --comment "rule to jump traffic destined to POD name:infra-orchestrator-769f988576-nb44j namespace: shuqing to chain KUBE-POD-FW-BUBFPEIL3KNUX45M" -j KUBE-POD-FW-BUBFPEIL3KNUX45M` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.14/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:infra-orchestrator-769f988576-nb44j namespace: shuqing to chain KUBE-POD-FW-BUBFPEIL3KNUX45M" -j KUBE-POD-FW-BUBFPEIL3KNUX45M` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.14/32 -m comment --comment "rule to jump traffic from POD name:infra-orchestrator-769f988576-nb44j namespace: shuqing to chain KUBE-POD-FW-BUBFPEIL3KNUX45M" -j KUBE-POD-FW-BUBFPEIL3KNUX45M` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.14/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:infra-orchestrator-769f988576-nb44j namespace: shuqing to chain KUBE-POD-FW-BUBFPEIL3KNUX45M" -j KUBE-POD-FW-BUBFPEIL3KNUX45M` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.21/32 -m comment --comment "rule to jump traffic destined to POD name:lineage-analyzer-77fb7698cd-rsmvq namespace: shuqing to chain KUBE-POD-FW-ARHT4HGSIDLGXN77" -j KUBE-POD-FW-ARHT4HGSIDLGXN77` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.21/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:lineage-analyzer-77fb7698cd-rsmvq namespace: shuqing to chain KUBE-POD-FW-ARHT4HGSIDLGXN77" -j KUBE-POD-FW-ARHT4HGSIDLGXN77` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.21/32 -m comment --comment "rule to jump traffic from POD name:lineage-analyzer-77fb7698cd-rsmvq namespace: shuqing to chain KUBE-POD-FW-ARHT4HGSIDLGXN77" -j KUBE-POD-FW-ARHT4HGSIDLGXN77` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.21/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:lineage-analyzer-77fb7698cd-rsmvq namespace: shuqing to chain KUBE-POD-FW-ARHT4HGSIDLGXN77" -j KUBE-POD-FW-ARHT4HGSIDLGXN77` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.28/32 -m comment --comment "rule to jump traffic destined to POD name:sql-gateway-5b4d9d4c77-jw6vw namespace: shuqing to chain KUBE-POD-FW-W72YS7NSECVPMBIP" -j KUBE-POD-FW-W72YS7NSECVPMBIP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.28/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:sql-gateway-5b4d9d4c77-jw6vw namespace: shuqing to chain KUBE-POD-FW-W72YS7NSECVPMBIP" -j KUBE-POD-FW-W72YS7NSECVPMBIP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.28/32 -m comment --comment "rule to jump traffic from POD name:sql-gateway-5b4d9d4c77-jw6vw namespace: shuqing to chain KUBE-POD-FW-W72YS7NSECVPMBIP" -j KUBE-POD-FW-W72YS7NSECVPMBIP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.28/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:sql-gateway-5b4d9d4c77-jw6vw namespace: shuqing to chain KUBE-POD-FW-W72YS7NSECVPMBIP" -j KUBE-POD-FW-W72YS7NSECVPMBIP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.20/32 -m comment --comment "rule to jump traffic destined to POD name:knowledge-engine-6cdf6c4bcb-9ms2h namespace: shuqing to chain KUBE-POD-FW-QY4ADE2ATEXKB6ZX" -j KUBE-POD-FW-QY4ADE2ATEXKB6ZX` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.20/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:knowledge-engine-6cdf6c4bcb-9ms2h namespace: shuqing to chain KUBE-POD-FW-QY4ADE2ATEXKB6ZX" -j KUBE-POD-FW-QY4ADE2ATEXKB6ZX` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.20/32 -m comment --comment "rule to jump traffic from POD name:knowledge-engine-6cdf6c4bcb-9ms2h namespace: shuqing to chain KUBE-POD-FW-QY4ADE2ATEXKB6ZX" -j KUBE-POD-FW-QY4ADE2ATEXKB6ZX` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.20/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:knowledge-engine-6cdf6c4bcb-9ms2h namespace: shuqing to chain KUBE-POD-FW-QY4ADE2ATEXKB6ZX" -j KUBE-POD-FW-QY4ADE2ATEXKB6ZX` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.8/32 -m comment --comment "rule to jump traffic destined to POD name:traefik-7c8544f77-r7t66 namespace: kube-system to chain KUBE-POD-FW-X7ZF2XBFN7C6QKTA" -j KUBE-POD-FW-X7ZF2XBFN7C6QKTA` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.8/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:traefik-7c8544f77-r7t66 namespace: kube-system to chain KUBE-POD-FW-X7ZF2XBFN7C6QKTA" -j KUBE-POD-FW-X7ZF2XBFN7C6QKTA` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.8/32 -m comment --comment "rule to jump traffic from POD name:traefik-7c8544f77-r7t66 namespace: kube-system to chain KUBE-POD-FW-X7ZF2XBFN7C6QKTA" -j KUBE-POD-FW-X7ZF2XBFN7C6QKTA` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.8/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:traefik-7c8544f77-r7t66 namespace: kube-system to chain KUBE-POD-FW-X7ZF2XBFN7C6QKTA" -j KUBE-POD-FW-X7ZF2XBFN7C6QKTA` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.13/32 -m comment --comment "rule to jump traffic destined to POD name:catalog-7878d69c6d-kl5rn namespace: shuqing to chain KUBE-POD-FW-7OQSDBOE26CSSGMY" -j KUBE-POD-FW-7OQSDBOE26CSSGMY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.13/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:catalog-7878d69c6d-kl5rn namespace: shuqing to chain KUBE-POD-FW-7OQSDBOE26CSSGMY" -j KUBE-POD-FW-7OQSDBOE26CSSGMY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.13/32 -m comment --comment "rule to jump traffic from POD name:catalog-7878d69c6d-kl5rn namespace: shuqing to chain KUBE-POD-FW-7OQSDBOE26CSSGMY" -j KUBE-POD-FW-7OQSDBOE26CSSGMY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.13/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:catalog-7878d69c6d-kl5rn namespace: shuqing to chain KUBE-POD-FW-7OQSDBOE26CSSGMY" -j KUBE-POD-FW-7OQSDBOE26CSSGMY` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.18/32 -m comment --comment "rule to jump traffic destined to POD name:infra-provider-private-d9c9b6cb9-kj6ln namespace: shuqing to chain KUBE-POD-FW-YZUPINE7QDBW2QRH" -j KUBE-POD-FW-YZUPINE7QDBW2QRH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.18/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:infra-provider-private-d9c9b6cb9-kj6ln namespace: shuqing to chain KUBE-POD-FW-YZUPINE7QDBW2QRH" -j KUBE-POD-FW-YZUPINE7QDBW2QRH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.18/32 -m comment --comment "rule to jump traffic from POD name:infra-provider-private-d9c9b6cb9-kj6ln namespace: shuqing to chain KUBE-POD-FW-YZUPINE7QDBW2QRH" -j KUBE-POD-FW-YZUPINE7QDBW2QRH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.18/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:infra-provider-private-d9c9b6cb9-kj6ln namespace: shuqing to chain KUBE-POD-FW-YZUPINE7QDBW2QRH" -j KUBE-POD-FW-YZUPINE7QDBW2QRH` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.27/32 -m comment --comment "rule to jump traffic destined to POD name:rule-engine-69d49fc694-dvlk7 namespace: shuqing to chain KUBE-POD-FW-4R6DYMQ3QX5YXCCM" -j KUBE-POD-FW-4R6DYMQ3QX5YXCCM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.27/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:rule-engine-69d49fc694-dvlk7 namespace: shuqing to chain KUBE-POD-FW-4R6DYMQ3QX5YXCCM" -j KUBE-POD-FW-4R6DYMQ3QX5YXCCM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.27/32 -m comment --comment "rule to jump traffic from POD name:rule-engine-69d49fc694-dvlk7 namespace: shuqing to chain KUBE-POD-FW-4R6DYMQ3QX5YXCCM" -j KUBE-POD-FW-4R6DYMQ3QX5YXCCM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.27/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:rule-engine-69d49fc694-dvlk7 namespace: shuqing to chain KUBE-POD-FW-4R6DYMQ3QX5YXCCM" -j KUBE-POD-FW-4R6DYMQ3QX5YXCCM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.10/32 -m comment --comment "rule to jump traffic destined to POD name:business-portal-745f9f48f5-7c49g namespace: shuqing to chain KUBE-POD-FW-3YAMTY4XDFBUL3GM" -j KUBE-POD-FW-3YAMTY4XDFBUL3GM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.10/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:business-portal-745f9f48f5-7c49g namespace: shuqing to chain KUBE-POD-FW-3YAMTY4XDFBUL3GM" -j KUBE-POD-FW-3YAMTY4XDFBUL3GM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.10/32 -m comment --comment "rule to jump traffic from POD name:business-portal-745f9f48f5-7c49g namespace: shuqing to chain KUBE-POD-FW-3YAMTY4XDFBUL3GM" -j KUBE-POD-FW-3YAMTY4XDFBUL3GM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.10/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:business-portal-745f9f48f5-7c49g namespace: shuqing to chain KUBE-POD-FW-3YAMTY4XDFBUL3GM" -j KUBE-POD-FW-3YAMTY4XDFBUL3GM` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.25/32 -m comment --comment "rule to jump traffic destined to POD name:ml-platform-7786d8fb8c-d6vgd namespace: shuqing to chain KUBE-POD-FW-YXBETTV3UJAEITCV" -j KUBE-POD-FW-YXBETTV3UJAEITCV` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.25/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:ml-platform-7786d8fb8c-d6vgd namespace: shuqing to chain KUBE-POD-FW-YXBETTV3UJAEITCV" -j KUBE-POD-FW-YXBETTV3UJAEITCV` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.25/32 -m comment --comment "rule to jump traffic from POD name:ml-platform-7786d8fb8c-d6vgd namespace: shuqing to chain KUBE-POD-FW-YXBETTV3UJAEITCV" -j KUBE-POD-FW-YXBETTV3UJAEITCV` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.25/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:ml-platform-7786d8fb8c-d6vgd namespace: shuqing to chain KUBE-POD-FW-YXBETTV3UJAEITCV" -j KUBE-POD-FW-YXBETTV3UJAEITCV` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.5/32 -m comment --comment "rule to jump traffic destined to POD name:local-path-provisioner-77b9867795-wpm6l namespace: kube-system to chain KUBE-POD-FW-FPGZV5ZV2TBVRAWO" -j KUBE-POD-FW-FPGZV5ZV2TBVRAWO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.5/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:local-path-provisioner-77b9867795-wpm6l namespace: kube-system to chain KUBE-POD-FW-FPGZV5ZV2TBVRAWO" -j KUBE-POD-FW-FPGZV5ZV2TBVRAWO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.5/32 -m comment --comment "rule to jump traffic from POD name:local-path-provisioner-77b9867795-wpm6l namespace: kube-system to chain KUBE-POD-FW-FPGZV5ZV2TBVRAWO" -j KUBE-POD-FW-FPGZV5ZV2TBVRAWO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.5/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:local-path-provisioner-77b9867795-wpm6l namespace: kube-system to chain KUBE-POD-FW-FPGZV5ZV2TBVRAWO" -j KUBE-POD-FW-FPGZV5ZV2TBVRAWO` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.7/32 -m comment --comment "rule to jump traffic destined to POD name:svclb-traefik-ffc5ddd9-rpp7d namespace: kube-system to chain KUBE-POD-FW-M7E36QZSTDCCAULW" -j KUBE-POD-FW-M7E36QZSTDCCAULW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.7/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:svclb-traefik-ffc5ddd9-rpp7d namespace: kube-system to chain KUBE-POD-FW-M7E36QZSTDCCAULW" -j KUBE-POD-FW-M7E36QZSTDCCAULW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.7/32 -m comment --comment "rule to jump traffic from POD name:svclb-traefik-ffc5ddd9-rpp7d namespace: kube-system to chain KUBE-POD-FW-M7E36QZSTDCCAULW" -j KUBE-POD-FW-M7E36QZSTDCCAULW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.7/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:svclb-traefik-ffc5ddd9-rpp7d namespace: kube-system to chain KUBE-POD-FW-M7E36QZSTDCCAULW" -j KUBE-POD-FW-M7E36QZSTDCCAULW` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.19/32 -m comment --comment "rule to jump traffic destined to POD name:llm-gateway-6b5c6c699d-t6mkr namespace: shuqing to chain KUBE-POD-FW-6JE5BWVFF4FSH4GV" -j KUBE-POD-FW-6JE5BWVFF4FSH4GV` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.19/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:llm-gateway-6b5c6c699d-t6mkr namespace: shuqing to chain KUBE-POD-FW-6JE5BWVFF4FSH4GV" -j KUBE-POD-FW-6JE5BWVFF4FSH4GV` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.19/32 -m comment --comment "rule to jump traffic from POD name:llm-gateway-6b5c6c699d-t6mkr namespace: shuqing to chain KUBE-POD-FW-6JE5BWVFF4FSH4GV" -j KUBE-POD-FW-6JE5BWVFF4FSH4GV` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.19/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:llm-gateway-6b5c6c699d-t6mkr namespace: shuqing to chain KUBE-POD-FW-6JE5BWVFF4FSH4GV" -j KUBE-POD-FW-6JE5BWVFF4FSH4GV` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.9/32 -m comment --comment "rule to jump traffic destined to POD name:asset-exchange-8668c6b998-t62z4 namespace: shuqing to chain KUBE-POD-FW-FUHOCSFY6TWUT53G" -j KUBE-POD-FW-FUHOCSFY6TWUT53G` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.9/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:asset-exchange-8668c6b998-t62z4 namespace: shuqing to chain KUBE-POD-FW-FUHOCSFY6TWUT53G" -j KUBE-POD-FW-FUHOCSFY6TWUT53G` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.9/32 -m comment --comment "rule to jump traffic from POD name:asset-exchange-8668c6b998-t62z4 namespace: shuqing to chain KUBE-POD-FW-FUHOCSFY6TWUT53G" -j KUBE-POD-FW-FUHOCSFY6TWUT53G` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.9/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:asset-exchange-8668c6b998-t62z4 namespace: shuqing to chain KUBE-POD-FW-FUHOCSFY6TWUT53G" -j KUBE-POD-FW-FUHOCSFY6TWUT53G` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.15/32 -m comment --comment "rule to jump traffic destined to POD name:infra-provider-xinchang-7dc994dc4-jc7d2 namespace: shuqing to chain KUBE-POD-FW-IXWQF7X4IU7QMGMQ" -j KUBE-POD-FW-IXWQF7X4IU7QMGMQ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.15/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:infra-provider-xinchang-7dc994dc4-jc7d2 namespace: shuqing to chain KUBE-POD-FW-IXWQF7X4IU7QMGMQ" -j KUBE-POD-FW-IXWQF7X4IU7QMGMQ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.15/32 -m comment --comment "rule to jump traffic from POD name:infra-provider-xinchang-7dc994dc4-jc7d2 namespace: shuqing to chain KUBE-POD-FW-IXWQF7X4IU7QMGMQ" -j KUBE-POD-FW-IXWQF7X4IU7QMGMQ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.15/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:infra-provider-xinchang-7dc994dc4-jc7d2 namespace: shuqing to chain KUBE-POD-FW-IXWQF7X4IU7QMGMQ" -j KUBE-POD-FW-IXWQF7X4IU7QMGMQ` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.23/32 -m comment --comment "rule to jump traffic destined to POD name:llmops-df66c84c-kncvm namespace: shuqing to chain KUBE-POD-FW-4BFS5QWQ5SMRY7TA" -j KUBE-POD-FW-4BFS5QWQ5SMRY7TA` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.23/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:llmops-df66c84c-kncvm namespace: shuqing to chain KUBE-POD-FW-4BFS5QWQ5SMRY7TA" -j KUBE-POD-FW-4BFS5QWQ5SMRY7TA` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.23/32 -m comment --comment "rule to jump traffic from POD name:llmops-df66c84c-kncvm namespace: shuqing to chain KUBE-POD-FW-4BFS5QWQ5SMRY7TA" -j KUBE-POD-FW-4BFS5QWQ5SMRY7TA` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.23/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:llmops-df66c84c-kncvm namespace: shuqing to chain KUBE-POD-FW-4BFS5QWQ5SMRY7TA" -j KUBE-POD-FW-4BFS5QWQ5SMRY7TA` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.24/32 -m comment --comment "rule to jump traffic destined to POD name:open-api-catalog-74b69b6df9-clxfj namespace: shuqing to chain KUBE-POD-FW-ZFCYC7M7DINGR4Y3" -j KUBE-POD-FW-ZFCYC7M7DINGR4Y3` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.24/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:open-api-catalog-74b69b6df9-clxfj namespace: shuqing to chain KUBE-POD-FW-ZFCYC7M7DINGR4Y3" -j KUBE-POD-FW-ZFCYC7M7DINGR4Y3` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.24/32 -m comment --comment "rule to jump traffic from POD name:open-api-catalog-74b69b6df9-clxfj namespace: shuqing to chain KUBE-POD-FW-ZFCYC7M7DINGR4Y3" -j KUBE-POD-FW-ZFCYC7M7DINGR4Y3` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.24/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:open-api-catalog-74b69b6df9-clxfj namespace: shuqing to chain KUBE-POD-FW-ZFCYC7M7DINGR4Y3" -j KUBE-POD-FW-ZFCYC7M7DINGR4Y3` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.29/32 -m comment --comment "rule to jump traffic destined to POD name:tag-engine-54bdd457fd-mkgds namespace: shuqing to chain KUBE-POD-FW-YZLANDNN4F44NBMC" -j KUBE-POD-FW-YZLANDNN4F44NBMC` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.29/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:tag-engine-54bdd457fd-mkgds namespace: shuqing to chain KUBE-POD-FW-YZLANDNN4F44NBMC" -j KUBE-POD-FW-YZLANDNN4F44NBMC` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.29/32 -m comment --comment "rule to jump traffic from POD name:tag-engine-54bdd457fd-mkgds namespace: shuqing to chain KUBE-POD-FW-YZLANDNN4F44NBMC" -j KUBE-POD-FW-YZLANDNN4F44NBMC` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.29/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:tag-engine-54bdd457fd-mkgds namespace: shuqing to chain KUBE-POD-FW-YZLANDNN4F44NBMC" -j KUBE-POD-FW-YZLANDNN4F44NBMC` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.4/32 -m comment --comment "rule to jump traffic destined to POD name:coredns-7cfb7bc9c7-ff9jh namespace: kube-system to chain KUBE-POD-FW-BB3IKLL544NDCWJI" -j KUBE-POD-FW-BB3IKLL544NDCWJI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.4/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:coredns-7cfb7bc9c7-ff9jh namespace: kube-system to chain KUBE-POD-FW-BB3IKLL544NDCWJI" -j KUBE-POD-FW-BB3IKLL544NDCWJI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.4/32 -m comment --comment "rule to jump traffic from POD name:coredns-7cfb7bc9c7-ff9jh namespace: kube-system to chain KUBE-POD-FW-BB3IKLL544NDCWJI" -j KUBE-POD-FW-BB3IKLL544NDCWJI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.4/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:coredns-7cfb7bc9c7-ff9jh namespace: kube-system to chain KUBE-POD-FW-BB3IKLL544NDCWJI" -j KUBE-POD-FW-BB3IKLL544NDCWJI` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.26/32 -m comment --comment "rule to jump traffic destined to POD name:nl2sql-68d49c7db4-grqwn namespace: shuqing to chain KUBE-POD-FW-AAPB557DDA45LFB7" -j KUBE-POD-FW-AAPB557DDA45LFB7` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.26/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:nl2sql-68d49c7db4-grqwn namespace: shuqing to chain KUBE-POD-FW-AAPB557DDA45LFB7" -j KUBE-POD-FW-AAPB557DDA45LFB7` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.26/32 -m comment --comment "rule to jump traffic from POD name:nl2sql-68d49c7db4-grqwn namespace: shuqing to chain KUBE-POD-FW-AAPB557DDA45LFB7" -j KUBE-POD-FW-AAPB557DDA45LFB7` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.26/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:nl2sql-68d49c7db4-grqwn namespace: shuqing to chain KUBE-POD-FW-AAPB557DDA45LFB7" -j KUBE-POD-FW-AAPB557DDA45LFB7` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.6/32 -m comment --comment "rule to jump traffic destined to POD name:metrics-server-6dc596dfb8-sk7vx namespace: kube-system to chain KUBE-POD-FW-B7IWJHO4AKVSSSSK" -j KUBE-POD-FW-B7IWJHO4AKVSSSSK` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.6/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:metrics-server-6dc596dfb8-sk7vx namespace: kube-system to chain KUBE-POD-FW-B7IWJHO4AKVSSSSK" -j KUBE-POD-FW-B7IWJHO4AKVSSSSK` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.6/32 -m comment --comment "rule to jump traffic from POD name:metrics-server-6dc596dfb8-sk7vx namespace: kube-system to chain KUBE-POD-FW-B7IWJHO4AKVSSSSK" -j KUBE-POD-FW-B7IWJHO4AKVSSSSK` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.6/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:metrics-server-6dc596dfb8-sk7vx namespace: kube-system to chain KUBE-POD-FW-B7IWJHO4AKVSSSSK" -j KUBE-POD-FW-B7IWJHO4AKVSSSSK` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.11/32 -m comment --comment "rule to jump traffic destined to POD name:industry-templates-9bcd7fdc8-brg7g namespace: shuqing to chain KUBE-POD-FW-HGYPYSF3H4X3IXPP" -j KUBE-POD-FW-HGYPYSF3H4X3IXPP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.11/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:industry-templates-9bcd7fdc8-brg7g namespace: shuqing to chain KUBE-POD-FW-HGYPYSF3H4X3IXPP" -j KUBE-POD-FW-HGYPYSF3H4X3IXPP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.11/32 -m comment --comment "rule to jump traffic from POD name:industry-templates-9bcd7fdc8-brg7g namespace: shuqing to chain KUBE-POD-FW-HGYPYSF3H4X3IXPP" -j KUBE-POD-FW-HGYPYSF3H4X3IXPP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.11/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:industry-templates-9bcd7fdc8-brg7g namespace: shuqing to chain KUBE-POD-FW-HGYPYSF3H4X3IXPP" -j KUBE-POD-FW-HGYPYSF3H4X3IXPP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.22/32 -m comment --comment "rule to jump traffic destined to POD name:metadata-collector-6fdcdb5bd4-bmsqz namespace: shuqing to chain KUBE-POD-FW-7WW3CEIICHYWUYB7" -j KUBE-POD-FW-7WW3CEIICHYWUYB7` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.22/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:metadata-collector-6fdcdb5bd4-bmsqz namespace: shuqing to chain KUBE-POD-FW-7WW3CEIICHYWUYB7" -j KUBE-POD-FW-7WW3CEIICHYWUYB7` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.22/32 -m comment --comment "rule to jump traffic from POD name:metadata-collector-6fdcdb5bd4-bmsqz namespace: shuqing to chain KUBE-POD-FW-7WW3CEIICHYWUYB7" -j KUBE-POD-FW-7WW3CEIICHYWUYB7` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.22/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:metadata-collector-6fdcdb5bd4-bmsqz namespace: shuqing to chain KUBE-POD-FW-7WW3CEIICHYWUYB7" -j KUBE-POD-FW-7WW3CEIICHYWUYB7` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.30/32 -m comment --comment "rule to jump traffic destined to POD name:vector-engine-f854c8969-hdtxv namespace: shuqing to chain KUBE-POD-FW-IPA7WBGZMT5XRD4W" -j KUBE-POD-FW-IPA7WBGZMT5XRD4W` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.30/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:vector-engine-f854c8969-hdtxv namespace: shuqing to chain KUBE-POD-FW-IPA7WBGZMT5XRD4W" -j KUBE-POD-FW-IPA7WBGZMT5XRD4W` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.30/32 -m comment --comment "rule to jump traffic from POD name:vector-engine-f854c8969-hdtxv namespace: shuqing to chain KUBE-POD-FW-IPA7WBGZMT5XRD4W" -j KUBE-POD-FW-IPA7WBGZMT5XRD4W` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.30/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:vector-engine-f854c8969-hdtxv namespace: shuqing to chain KUBE-POD-FW-IPA7WBGZMT5XRD4W" -j KUBE-POD-FW-IPA7WBGZMT5XRD4W` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.12/32 -m comment --comment "rule to jump traffic destined to POD name:encaps-layer-6fdd84b66-xrq6t namespace: shuqing to chain KUBE-POD-FW-CNI6TQR4WPXU6XOU" -j KUBE-POD-FW-CNI6TQR4WPXU6XOU` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-d 10.42.0.12/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic destined to POD name:encaps-layer-6fdd84b66-xrq6t namespace: shuqing to chain KUBE-POD-FW-CNI6TQR4WPXU6XOU" -j KUBE-POD-FW-CNI6TQR4WPXU6XOU` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.12/32 -m comment --comment "rule to jump traffic from POD name:encaps-layer-6fdd84b66-xrq6t namespace: shuqing to chain KUBE-POD-FW-CNI6TQR4WPXU6XOU" -j KUBE-POD-FW-CNI6TQR4WPXU6XOU` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-ROUTER-FORWARD | `-s 10.42.0.12/32 -m physdev --physdev-is-bridged -m comment --comment "rule to jump traffic from POD name:encaps-layer-6fdd84b66-xrq6t namespace: shuqing to chain KUBE-POD-FW-CNI6TQR4WPXU6XOU" -j KUBE-POD-FW-CNI6TQR4WPXU6XOU` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule to drop invalid state for pod\"" -m conntrack --ctstate INVALID -j DROP` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 263/52108 | 902/167527 | 639 | ok | probe-empty-svc,llm-gateway,infra-provider-cloud,infra-provider-private,catalog |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp echo requests" -m icmp --icmp-type 8 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp destination unreachable messages" -m icmp --icmp-type 3 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-COMMON | `-p icmp -m comment --comment "allow icmp time exceeded messages" -m icmp --icmp-type 11 -j ACCEPT` | 0/0 | 0/0 | 0 | ok | — |
| KUBE-NWPLCY-DEFAULT | `-m comment --comment "rule to mark traffic matching a network policy" -j MARK --set-xmark 0x10000/0x10000` | 0/0 | 0/0 | 0 | ok | — |

### E8.3/E8.5 提前终局 verdict 的逐目标可达性证据

| 目标 | verdict | 链路径 | 规则原文 | delta |
|---|---|---|---|---|
| probe-empty-svc | ACCEPT | — | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 639 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.26/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.21/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.6/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 11 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.4/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 11 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.14/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.12/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.11/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 2 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.20/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.28/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| probe-empty-svc | ACCEPT | — | `-d 10.42.0.8/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 3 |
| llm-gateway | ACCEPT | — | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 1 |
| infra-provider-cloud | ACCEPT | — | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 24 |
| infra-provider-cloud | ACCEPT | — | `-d 10.42.0.6/32 -m comment --comment "rule to permit the traffic traffic to pods when source is the pod\'s local node" -m addrtype --src-type LOCAL -j ACCEPT` | 1 |
| infra-provider-private | ACCEPT | — | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 5 |
| catalog | ACCEPT | — | `-m comment --comment "\"rule for stateful firewall for pod\"" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT` | 7 |

### E9 干预动作生效性

- E9.1 **NA** — 由 judge_v6_intervention.py 判定
- E9.2 **NA** — 由 judge_v6_intervention.py 判定
- E9.3 **FAIL** — FORWARD 链中 -j KUBE-ROUTER-FORWARD 跳转出现次数=0（before 探针时点） ⇒ 重复跳转
