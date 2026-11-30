#!/usr/bin/env bash
# selftest_k3s_forward_chain.sh —— 盲区 (c) 取证/干预脚本的离线桩自测
#
# 为什么需要它：
#   干预脚本若在真集群上跑错（插错链、造出重复规则、动到另一个 iptables 后端、
#   规则原文校验失效），会把「干预没生效」伪装成「机制被证伪」——
#   这正是上一轮「job 红 ≠ 同签名红」的同型坑。故先用离线桩把脚本自身的行为契约
#   钉死，再让真集群臂去测机制。
#
# 覆盖的契约：
#   取证脚本：inventory 标记齐备 / 选源优先级（跳过"有表头但无规则"的后端）/
#             无源时如实报空 / nft ruleset 只在 pod_* 窗口产出
#   干预脚本：none 不动链 / insert_head 把 flannel 跳转到链首 / move_end 移到链尾 /
#             prepend_kube_services 把 kube-proxy 跳转到链首且不产生重复 /
#             规则原文不符 ⇒ failed / flannel 跳转不存在 ⇒ failed / 未知动作 ⇒ failed
#   变异对照：把桩改坏（-I 不生效 / -D 不生效 / 规则原文被改 /
#             竞态导致 KUBE-SERVICES 跳转被重复写入两次），
#             断言必须**转红**——否则说明断言本身没在测东西。
#   大载荷回归（用例组 4）：把 filter 表灌到 ~1 MiB 并把 legacy/nft 后端设为
#             「save 空 + list 空」，断言取证/干预脚本仍选中正确的后端——
#             覆盖「`printf | grep -q` 在大表上因 SIGPIPE 把有规则判成空表」的缺陷。
#
# 用法:
#   bash scripts/selftest_k3s_forward_chain.sh            # 正常自测
#   SELFTEST_MUTATE=ignore_insert bash scripts/selftest_k3s_forward_chain.sh
#                                                       # 变异对照（预期整体 FAIL）
#   SELFTEST_MUTATE=dup_kube_services bash scripts/selftest_k3s_forward_chain.sh
#                                                       # 变异对照：跳转被写两次
#
# 退出码: 0=全过；1=有失败；2=环境不具备（无 python），显式声明跳过
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DIAG="${SCRIPT_DIR}/k3s-forward-chain-diag.sh"
INTERV="${SCRIPT_DIR}/k3s-forward-chain-intervention.sh"

PY_BIN=""
for cand in python3 python; do
  if command -v "$cand" >/dev/null 2>&1; then
    PY_BIN="$(command -v "$cand")"
    break
  fi
done

if [ -z "$PY_BIN" ]; then
  echo "SELFTEST_SKIPPED reason=no_python"
  exit 2
fi
if [ ! -f "$DIAG" ] || [ ! -f "$INTERV" ]; then
  echo "SELFTEST_FAILED reason=script_missing diag=${DIAG} interv=${INTERV}"
  exit 1
fi

WORK="$(mktemp -d 2>/dev/null || echo /tmp/selftest-forward-chain-$$)"
mkdir -p "$WORK/bin"
STUB="${WORK}/stub_iptables.py"

# ── 生成 iptables/nft 桩 ────────────────────────────────────────────────────
cat > "$STUB" <<'PYEOF'
import json, os, sys

STATE = os.environ.get("STUB_STATE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "state.json"))
# 调用方二进制名由 wrapper 通过 STUB_CMD 传入：
# sys.argv[0] 恒是 stub 路径，据此判断「是 iptables 还是 iptables-save」会全部走错分支。
CMD = os.environ.get("STUB_CMD", os.path.basename(sys.argv[0]))
MUTATE = os.environ.get("STUB_MUTATE", "")
EMPTY_SOURCES = set(x for x in os.environ.get("STUB_EMPTY_SOURCES", "").split(",") if x)
NO_SOURCES = os.environ.get("STUB_NO_SOURCES", "") == "1"
# 2026-11-29 新增：让某个后端的 **-S 列链** 也返回空。
# 现实里 iptables-legacy 是独立且恒空的后端：save 空、list 也空。
# 桩此前 save/list 不分后端 ⇒ 无法复现「选错后端」的真实后果。
EMPTY_LIST_TOOLS = set(x for x in os.environ.get("STUB_EMPTY_LIST_TOOLS", "").split(",") if x)
# 2026-11-29 新增：把 filter 表灌成大载荷（远超任何管道缓冲），
# 用来覆盖 SIGPIPE 竞态（修前 `printf | grep -q` 在大表上会把「有规则」判成「空表」）。
BIG_RULES = int(os.environ.get("STUB_BIG_RULES", "0") or "0")


def load():
    if not os.path.exists(STATE):
        return {"chains": {}}
    with open(STATE, "r", encoding="utf-8") as f:
        return json.load(f)


def save(st):
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False)
    os.replace(tmp, STATE)


def seed():
    st = {"chains": {}}
    st["chains"]["FORWARD"] = {
        "policy": "ACCEPT",
        "rules": [
            {"args": ["-m", "conntrack", "--ctstate", "NEW", "-m", "comment",
                      "--comment", "kubernetes service portals", "-j", "KUBE-SERVICES"],
             "pkts": 0, "bytes": 0},
            {"args": ["-m", "comment", "--comment", "flanneld forward", "-j", "FLANNEL-FWD"],
             "pkts": 0, "bytes": 0},
            {"args": ["-m", "comment", "--comment", "cali-forward", "-j", "accept"],
             "pkts": 0, "bytes": 0},
        ],
    }
    # 2026-11-30 v6：kube-router netpol 的 FORWARD 跳转。
    # 实测原文（A1r job 141327643532_all.txt 的 FORWARD_ORDER 与 E4.4 的 M 集合）：
    #   -A FORWARD -m comment --comment "kube-router netpol - TEMCG2JMHZYE7H7T" -j KUBE-ROUTER-FORWARD
    # 它在红臂上位于 FORWARD 链**第 1 位**（kube_services_jump_line=4 / flannel_jump_line=8）。
    # 用 STUB_KUBE_ROUTER=1 控制；默认不开，避免影响既有用例的规则数与顺序断言。
    if os.environ.get("STUB_KUBE_ROUTER", "") == "1":
        st["chains"]["FORWARD"]["rules"].insert(0, {
            "args": ["-m", "comment", "--comment",
                     "kube-router netpol - TEMCG2JMHZYE7H7T", "-j", "KUBE-ROUTER-FORWARD"],
            "pkts": 0, "bytes": 0})
    st["chains"]["KUBE-SERVICES"] = {
        "policy": "ACCEPT",
        "rules": [
            {"args": ["-m", "comment", "--comment", "ns/svc:http cluster IP", "-p", "tcp",
                      "-m", "tcp", "--dport", "8080", "-j", "REJECT"],
             "pkts": 0, "bytes": 0},
        ],
    }
    st["chains"]["FLANNEL-FWD"] = {
        "policy": "ACCEPT",
        "rules": [
            {"args": ["-s", "10.42.0.0/16", "-m", "comment", "--comment", "flanneld forward",
                      "-j", "ACCEPT"],
             "pkts": 0, "bytes": 0},
        ],
    }
    if BIG_RULES > 0:
        # 大载荷：单独放在 BIGFILL 链，不污染 FORWARD 链的规则数/顺序断言
        st["chains"]["BIGFILL"] = {
            "policy": "ACCEPT",
            "rules": [
                {"args": ["-m", "comment", "--comment",
                          "filler-%06d-%s" % (i, "x" * 120), "-j", "ACCEPT"],
                 "pkts": 0, "bytes": 0}
                for i in range(BIG_RULES)
            ],
        }
    save(st)
    print("STUB_SEEDED")


def fmt_arg(a):
    return '"%s"' % a if (" " in a or "\t" in a) else a


def render(chain, rule, counter=False):
    args = list(rule["args"])
    if MUTATE == "wrong_flannel_text" and "-j" in args:
        j = args.index("-j")
        if args[j + 1] == "FLANNEL-FWD" and "--comment" in args:
            args[args.index("--comment") + 1] = "flanneld fw"
    line = "-A " + chain + " " + " ".join(fmt_arg(a) for a in args)
    if counter:
        return "[%d:%d] %s" % (rule.get("pkts", 0), rule.get("bytes", 0), line)
    return line


def do_save(table):
    name = CMD
    if NO_SOURCES:
        return ""
    st = load()
    chains = st.get("chains", {})
    out = ["*%s" % table]
    for cname, c in chains.items():
        out.append(":%s %s [0:0]" % (cname, c.get("policy", "ACCEPT")))
    if name in EMPTY_SOURCES:
        out.append("COMMIT")
        return "\n".join(out) + "\n"
    if table == "nat":
        out.append("[0:0] -A KUBE-SVC-XXXX -d 10.43.0.5/32 -p tcp -m tcp --dport 8080 -j DNAT --to-destination 10.42.0.7:8080")
        out.append("COMMIT")
        return "\n".join(out) + "\n"
    for cname, c in chains.items():
        for r in c.get("rules", []):
            out.append(render(cname, r, counter=True))
    out.append("COMMIT")
    return "\n".join(out) + "\n"


def do_list(chain):
    if CMD in EMPTY_LIST_TOOLS:
        return ""
    st = load()
    chains = st.get("chains", {})
    c = chains.get(chain)
    if c is None:
        return ""
    out = ["-P %s %s" % (chain, c.get("policy", "ACCEPT"))]
    for r in c.get("rules", []):
        out.append(render(chain, r, counter=False))
    return "\n".join(out) + "\n"


def main():
    args = sys.argv[1:]
    if args and args[0] == "__seed":
        seed()
        return 0
    name = CMD
    if name.endswith("-save"):
        table = "filter"
        if "-t" in args:
            table = args[args.index("-t") + 1]
        sys.stdout.write(do_save(table))
        return 0
    if name == "nft":
        print("table ip filter {")
        print("\tchain FORWARD {")
        print("\t}")
        print("}")
        return 0
    # iptables / iptables-legacy / iptables-nft
    table = "filter"
    if "-t" in args:
        table = args[args.index("-t") + 1]
    rest = [a for a in args if a not in ("-t", table)]
    op = None
    for cand in ("-S", "-I", "-A", "-D"):
        if cand in rest:
            op = cand
            break
    if op is None:
        return 0
    chain = None
    for a in rest:
        if a.startswith("-"):
            continue
        chain = a
        break
    if chain is None:
        return 0
    st = load()
    c = st.get("chains", {}).get(chain)
    if c is None:
        print("iptables: No chain/target/match by that name.", file=sys.stderr)
        return 1
    rules = c.get("rules", [])
    # 链名本身不是规则参数：真实调用形如 `iptables -t filter -I FORWARD 1 -m ...`
    ci = rest.index(chain)
    after_chain = rest[ci + 1:]
    if op == "-S":
        sys.stdout.write(do_list(chain))
        return 0
    if op == "-A":
        if MUTATE == "kr_wrong_hash" and "-j" in after_chain and "KUBE-ROUTER-FORWARD" in after_chain:
            # 变异同样要覆盖 -A 路径（move_end 用的是 -A，insert_head 用的是 -I）
            ci3 = after_chain.index("--comment")
            after_chain[ci3 + 1] = "kube-router netpol - WRONGHASH000000"
        rules.append({"args": list(after_chain), "pkts": 0, "bytes": 0})
        c["rules"] = rules
        save(st)
        return 0
    if op == "-I":
        if MUTATE == "ignore_insert":
            return 0
        pos = 1
        tail = list(after_chain)
        if tail and tail[0].isdigit():
            pos = int(tail[0])
            tail = tail[1:]
        if pos < 1 or pos > len(rules) + 1:
            print("iptables: index out of range.", file=sys.stderr)
            return 1
        if MUTATE == "kr_wrong_hash" and "-j" in tail and "KUBE-ROUTER-FORWARD" in tail:
            # 变异：重建时把 comment 里的哈希换成别的值
            # （模拟实现里用了固定 fallback 而非**原样沿用**原文哈希）
            ci2 = tail.index("--comment")
            tail[ci2 + 1] = "kube-router netpol - WRONGHASH000000"
        rules.insert(pos - 1, {"args": list(tail), "pkts": 0, "bytes": 0})
        if MUTATE == "dup_kube_services" and "-j" in tail and "KUBE-SERVICES" in tail:
            # 模拟「旧规则已删、新规则未生效」窗口里的竞态：同一条跳转被写入两次
            rules.insert(pos - 1, {"args": list(tail), "pkts": 0, "bytes": 0})
        c["rules"] = rules
        save(st)
        return 0
    if op == "-D":
        if MUTATE == "ignore_delete":
            return 0
        tail = list(after_chain)
        if not tail or not tail[0].isdigit():
            print("iptables: bad rule number.", file=sys.stderr)
            return 1
        idx = int(tail[0])
        if idx < 1 or idx > len(rules):
            print("iptables: index out of range.", file=sys.stderr)
            return 1
        rules.pop(idx - 1)
        if MUTATE == "kr_drop_extra" and len(rules) > 0:
            # 变异：多删一条（模拟 remove 动作误伤别的规则）
            # ⇒ 多重集自检（期望 = before 集合减去被删的那一条）必须转红
            rules.pop(0)
        c["rules"] = rules
        save(st)
        return 0
    return 0


sys.exit(main())
PYEOF

mk_wrapper() {
  local name="$1"
  cat > "${WORK}/bin/${name}" <<EOF
#!/usr/bin/env bash
export STUB_CMD="${name}"
exec "${PY_BIN}" "${STUB}" "\$@"
EOF
  chmod +x "${WORK}/bin/${name}"
}

for b in iptables iptables-save iptables-legacy iptables-legacy-save iptables-nft iptables-nft-save nft; do
  mk_wrapper "$b"
done

cat > "${WORK}/bin/k3s" <<'EOF'
#!/usr/bin/env bash
case "${1:-}" in
  --version) echo "k3s version v1.36.5+k3s1 (abcdef01)" ;;
  crictl) shift; echo "IMAGE ID TAG"; echo "sha256:deadbeef localhost/pause:3.10" ;;
  *) echo "k3s stub" ;;
esac
EOF
cat > "${WORK}/bin/kubectl" <<'EOF'
#!/usr/bin/env bash
# 只桩「列 kube-system Pod」这一件事：无论 -o name 还是 -o wide，都回两个 Pod 名
is_get_pods=0
for a in "$@"; do
  case "$a" in
    pods) is_get_pods=1 ;;
  esac
done
if [ "$is_get_pods" = "1" ]; then
  echo "pod/kube-router-abcde"
  echo "pod/kube-proxy-xyz"
fi
exit 0
EOF
cat > "${WORK}/bin/journalctl" <<'EOF'
#!/usr/bin/env bash
echo "stub-journal: flanneld bootstrap done"
echo "stub-journal: SyncProxyRules fullSync=true"
exit 0
EOF
cat > "${WORK}/bin/ip" <<'EOF'
#!/usr/bin/env bash
echo "0: from all lookup local"
exit 0
EOF
cat > "${WORK}/bin/crictl" <<'EOF'
#!/usr/bin/env bash
echo "IMAGE ID TAG"
exit 0
EOF
chmod +x "${WORK}/bin/"*

export PATH="${WORK}/bin:${PATH}"
export K3S_IPT_SUDO=0
export STUB_STATE="${WORK}/state.json"

# ── 断言工具 ────────────────────────────────────────────────────────────────
PASS=0
FAIL=0
FAILED_IDS=""

ok() { PASS=$((PASS + 1)); echo "SELFTEST_CASE id=$1 status=PASS"; }
ng() {
  FAIL=$((FAIL + 1))
  FAILED_IDS="${FAILED_IDS} $1"
  echo "SELFTEST_CASE id=$1 status=FAIL detail=$2"
}
expect_contains() {
  local id="$1" file="$2" pat="$3"
  if grep -qF -- "$pat" "$file"; then ok "$id"; else ng "$id" "missing_literal:${pat}"; fi
}
expect_not_contains() {
  local id="$1" file="$2" pat="$3"
  if grep -qF -- "$pat" "$file"; then ng "$id" "unexpected_literal:${pat}"; else ok "$id"; fi
}
expect_contains_re() {
  local id="$1" file="$2" pat="$3"
  if grep -qE -- "$pat" "$file"; then ok "$id"; else ng "$id" "missing_regex:${pat}"; fi
}

reset_state() {
  "${PY_BIN}" "$STUB" __seed >/dev/null
}

# v6：带 kube-router netpol 跳转的 FORWARD 链
# （实测该跳转在红臂 v1.36.6 的 FORWARD 链第 1 位）
reset_state_kr() {
  STUB_KUBE_ROUTER=1 "${PY_BIN}" "$STUB" __seed >/dev/null
}

# ── 用例组 1：取证脚本 ─────────────────────────────────────────────────────
reset_state
OUT="${WORK}/inventory.txt"
bash "$DIAG" inventory > "$OUT" 2>&1
expect_contains T01_inventory_begin "$OUT" "DIAG_INVENTORY_BEGIN"
expect_contains T01_inventory_end "$OUT" "DIAG_INVENTORY_END"
expect_contains T01_inventory_version "$OUT" "DIAG_K3S_VERSION raw=k3s version v1.36.5+k3s1"
expect_contains T01_inventory_router "$OUT" "DIAG_KUBE_ROUTER_PRESENT value=yes"
expect_contains T01_inventory_crictl "$OUT" "DIAG_CRICTL_IMAGES_BEGIN"
expect_contains T01_inventory_log_flannel "$OUT" "DIAG_K3S_LOG_FLANNEL"
expect_contains T01_inventory_log_proxy "$OUT" "DIAG_K3S_LOG_PROXY"
expect_contains T01_inventory_iprule "$OUT" "DIAG_IP_RULE"
expect_contains T01_inventory_iproute "$OUT" "DIAG_IP_ROUTE"

reset_state
OUT="${WORK}/snap_pod.txt"
bash "$DIAG" snapshot pod_before_probe-empty-svc 10.43.0.5 > "$OUT" 2>&1
expect_contains T02_snap_begin "$OUT" "DIAG_SNAPSHOT_BEGIN label=pod_before_probe-empty-svc ip=10.43.0.5"
expect_contains T02_snap_end "$OUT" "DIAG_SNAPSHOT_END label=pod_before_probe-empty-svc"
expect_contains T02_backend "$OUT" "DIAG_BACKEND source=iptables-save tool=iptables rules=5"
expect_contains T02_filter_begin "$OUT" "FILTER_SAVE_BEGIN source=iptables-save"
expect_contains T02_filter_rule "$OUT" "-A FORWARD -m comment --comment \"flanneld forward\" -j FLANNEL-FWD"
expect_contains T02_order_begin "$OUT" "FORWARD_ORDER_BEGIN label=pod_before_probe-empty-svc"
expect_contains T02_policy "$OUT" "FORWARD_POLICY label=pod_before_probe-empty-svc policy=ACCEPT"
expect_contains T02_nat_begin "$OUT" "NAT_RULES_IP_BEGIN label=pod_before_probe-empty-svc ip=10.43.0.5"
expect_contains T02_nat_rule "$OUT" "10.43.0.5/32"
expect_contains T02_nft_begin "$OUT" "NFT_RULESET_BEGIN label=pod_before_probe-empty-svc"

reset_state
OUT="${WORK}/snap_host.txt"
bash "$DIAG" snapshot host_before_probe-empty-svc 10.43.0.5 > "$OUT" 2>&1
expect_not_contains T03_host_no_nft "$OUT" "NFT_RULESET_BEGIN"

# 选源：iptables-save 有表头但无规则 ⇒ 必须跳过它选 legacy（有规则的源）
reset_state
OUT="${WORK}/snap_legacy.txt"
STUB_EMPTY_SOURCES=iptables-save bash "$DIAG" snapshot pod_before_x 10.43.0.5 > "$OUT" 2>&1
expect_contains T04_skip_empty_source "$OUT" "DIAG_BACKEND source=iptables-legacy-save tool=iptables-legacy"

# 无任何源 ⇒ 如实报空，不得伪造规则
reset_state
OUT="${WORK}/snap_none.txt"
STUB_NO_SOURCES=1 bash "$DIAG" snapshot pod_before_x 10.43.0.5 > "$OUT" 2>&1
expect_contains T05_none_backend "$OUT" "DIAG_BACKEND source=none tool=none rules=0"
expect_contains T05_none_filter "$OUT" "FILTER_SAVE_EMPTY reason=no_source_returned_filter_table"
expect_contains T05_none_order "$OUT" "FORWARD_ORDER_EMPTY reason=no_filter_source"

# ── 用例组 2：干预脚本 ─────────────────────────────────────────────────────
reset_state
OUT="${WORK}/int_none.txt"
bash "$INTERV" none > "$OUT" 2>&1
expect_contains T06_none_ok "$OUT" "INTERVENTION_RESULT action=none status=ok detail=no_intervention_by_design"
expect_contains T06_none_before "$OUT" "INTERVENTION_CHAIN_BEFORE"
expect_contains T06_none_after "$OUT" "INTERVENTION_CHAIN_AFTER"
expect_contains_re T06_none_rulecount "$OUT" "INTERVENTION_RESULT action=none status=ok .*rules=3"

reset_state
OUT="${WORK}/int_head.txt"
bash "$INTERV" insert_head > "$OUT" 2>&1
expect_contains T07_head_ok "$OUT" "INTERVENTION_RESULT action=insert_head status=ok"
expect_contains_re T07_head_ordinal "$OUT" "detail=flannel_jump_ordinal=1"
expect_contains_re T07_head_fp "$OUT" "fingerprint_stable=yes"
expect_contains T07_head_backend "$OUT" "INTERVENTION_BACKEND source=iptables-save tool=iptables"
# 干预后链首必须是 flannel 跳转
FIRST_AFTER="$(awk '/^INTERVENTION_CHAIN_AFTER$/{f=1;next} /^INTERVENTION_CHAIN_AFTER_END$/{f=0} f&&/^-A FORWARD /{print;exit}' "$OUT")"
if [ "$FIRST_AFTER" = '-A FORWARD -m comment --comment "flanneld forward" -j FLANNEL-FWD' ]; then
  ok T07_head_chain_first
else
  ng T07_head_chain_first "first=${FIRST_AFTER}"
fi

reset_state
OUT="${WORK}/int_end.txt"
bash "$INTERV" move_end > "$OUT" 2>&1
expect_contains T08_end_ok "$OUT" "INTERVENTION_RESULT action=move_end status=ok"
expect_contains_re T08_end_ordinal "$OUT" "detail=flannel_jump_ordinal=3"
LAST_AFTER="$(awk '/^INTERVENTION_CHAIN_AFTER$/{f=1;next} /^INTERVENTION_CHAIN_AFTER_END$/{f=0} f&&/^-A FORWARD /{last=$0} END{print last}' "$OUT")"
if [ "$LAST_AFTER" = '-A FORWARD -m comment --comment "flanneld forward" -j FLANNEL-FWD' ]; then
  ok T08_end_chain_last
else
  ng T08_end_chain_last "last=${LAST_AFTER}"
fi

reset_state
OUT="${WORK}/int_ksvc.txt"
bash "$INTERV" prepend_kube_services > "$OUT" 2>&1
expect_contains T09_ksvc_ok "$OUT" "INTERVENTION_RESULT action=prepend_kube_services status=ok"
expect_contains_re T09_ksvc_ordinal "$OUT" "ordinal=1"
KSVC_COUNT="$(grep -c -- '-j KUBE-SERVICES' "$OUT" || true)"
# 口径：只数 AFTER 区块里**跳转到 KUBE-SERVICES 的 FORWARD 规则**。
# FORWARD 链本身还有 flanneld / cali-forward 等规则，数全部 "-A FORWARD" 行会把
# 别的规则算进来——那是断言口径错，不是干预脚本造出重复。
# 变异对照 dup_kube_services 专门验证这条断言真能转红。
KSVC_BEFORE="$(awk '/^INTERVENTION_CHAIN_BEFORE$/{f=1;next} /^INTERVENTION_CHAIN_BEFORE_END$/{f=0} f&&/^-A FORWARD /&&/-j KUBE-SERVICES$/{c++} END{print c+0}' "$OUT")"
KSVC_AFTER="$(awk '/^INTERVENTION_CHAIN_AFTER$/{f=1;next} /^INTERVENTION_CHAIN_AFTER_END$/{f=0} f&&/^-A FORWARD /&&/-j KUBE-SERVICES$/{c++} END{print c+0}' "$OUT")"
if [ "$KSVC_AFTER" = "1" ] && [ "$KSVC_BEFORE" = "1" ]; then
  ok T09_ksvc_no_dup
else
  ng T09_ksvc_no_dup "before=${KSVC_BEFORE} after=${KSVC_AFTER} grep_count=${KSVC_COUNT}"
fi
KSVC_FIRST="$(awk '/^INTERVENTION_CHAIN_AFTER$/{f=1;next} /^INTERVENTION_CHAIN_AFTER_END$/{f=0} f&&/^-A FORWARD /{print;exit}' "$OUT")"
case "$KSVC_FIRST" in
  *"-j KUBE-SERVICES") ok T09_ksvc_at_head ;;
  *) ng T09_ksvc_at_head "first=${KSVC_FIRST}" ;;
esac

# 规则原文不符 ⇒ 必须 failed（不得"猜着改"）
reset_state
OUT="${WORK}/int_badtext.txt"
STUB_MUTATE=wrong_flannel_text bash "$INTERV" insert_head > "$OUT" 2>&1
expect_contains T10_badtext_failed "$OUT" "INTERVENTION_RESULT action=insert_head status=failed detail=unexpected_flannel_rule_text"

# flannel 跳转不存在 ⇒ failed
reset_state
OUT="${WORK}/int_noflannel.txt"
"${PY_BIN}" - "$STUB_STATE" <<'PYEOF'
import json, sys
p = sys.argv[1]
st = json.load(open(p, encoding="utf-8"))
st["chains"]["FORWARD"]["rules"] = [
    r for r in st["chains"]["FORWARD"]["rules"] if "FLANNEL-FWD" not in " ".join(r["args"])
]
json.dump(st, open(p, "w", encoding="utf-8"), ensure_ascii=False)
PYEOF
bash "$INTERV" insert_head > "$OUT" 2>&1
expect_contains T11_noflannel_failed "$OUT" "INTERVENTION_RESULT action=insert_head status=failed detail=flannel_jump_not_found"

# 未知动作 ⇒ failed
reset_state
OUT="${WORK}/int_unknown.txt"
bash "$INTERV" bogus_action > "$OUT" 2>&1
expect_contains T12_unknown_failed "$OUT" "INTERVENTION_RESULT action=bogus_action status=failed detail=unknown_action"

# ── 用例组 3：变异对照（改坏桩 ⇒ 断言必须转红） ────────────────────────────
# 注意：断言必须匹配**该变异对应的具体失败原因**；
# 若只断言「status=failed」，那么「因别的原因失败」（例如后端没找到）也会误判通过。
MUT="${SELFTEST_MUTATE:-}"
MUT_NEEDS_KR=""
if [ -n "$MUT" ]; then
  case "$MUT" in
    ignore_insert) EXPECT="flannel_jump_count_after_intervention|flannel_jump_not_at_head"; MUT_ACTION="insert_head" ;;
    ignore_delete) EXPECT="flannel_jump_count_after_intervention|rule_set_changed_beyond_position"; MUT_ACTION="insert_head" ;;
    wrong_flannel_text) EXPECT="unexpected_flannel_rule_text"; MUT_ACTION="insert_head" ;;
    dup_kube_services) EXPECT="kube_services_jump_duplicated_after_intervention"; MUT_ACTION="prepend_kube_services" ;;
    # v6：kube-router netpol 跳转的两个新变异
    kr_wrong_hash) EXPECT="rule_set_changed_beyond_position"; MUT_ACTION="move_end_kube_router"; MUT_NEEDS_KR=1 ;;
    kr_drop_extra) EXPECT="rule_set_changed_beyond_removal"; MUT_ACTION="remove_kube_router"; MUT_NEEDS_KR=1 ;;
    *) EXPECT=""; MUT_ACTION="insert_head" ;;
  esac
  if [ -n "$MUT_NEEDS_KR" ]; then
    reset_state_kr
  else
    reset_state
  fi
  OUT="${WORK}/mut.txt"
  STUB_MUTATE="$MUT" bash "$INTERV" "$MUT_ACTION" > "$OUT" 2>&1
  if [ -n "$EXPECT" ]; then
    expect_contains_re MUT_detected "$OUT" "INTERVENTION_RESULT action=${MUT_ACTION} status=failed detail=(${EXPECT})"
  else
    expect_contains MUT_detected "$OUT" "INTERVENTION_RESULT action=${MUT_ACTION} status=failed"
  fi
  expect_not_contains MUT_not_backend_failure "$OUT" "no_iptables_backend"
  echo "SELFTEST_MUTATION id=${MUT} action=${MUT_ACTION} expect_detail=${EXPECT}"
else
  echo "SELFTEST_MUTATION id=none"
fi

# ── 用例组 4：大载荷回归（SIGPIPE 竞态覆盖面） ────────────────────────────
# 为什么需要它：
#   修前 `_filter_has_rules` / `_filter_has_header` 用 `printf '%s\n' "$1" | grep -qE '…'`，
#   而本脚本开了 `set -o pipefail`：`grep -q` 命中即退出 → 上游 printf 收 SIGPIPE(141)
#   → 管道状态变成 141 → 「有规则的大表」被判成「空表」。
#   实证：Wave2 的 A2r 臂 job 日志 752 行 "Broken pipe"（376 次事件），
#   导致取证通道整条失效、干预臂判 INVALID。
#   本组用例把 filter 表灌到 ~1 MiB（远超任何管道缓冲），
#   并把 legacy / nft 后端设成「save 空 + list 空」（与真机 iptables-legacy 恒空一致）：
#   若代码仍走「printf | grep -q」，就会误判空表并回退到空后端 ⇒ 断言转红。
BIG_RULES=6000
export STUB_BIG_RULES="$BIG_RULES"
export STUB_EMPTY_SOURCES="iptables-legacy-save,iptables-nft-save"
export STUB_EMPTY_LIST_TOOLS="iptables-legacy,iptables-nft"
reset_state
OUT="${WORK}/snap_big.txt"
bash "$DIAG" snapshot pod_before_big 10.43.0.5 > "$OUT" 2>&1
expect_contains T13_big_backend "$OUT" "DIAG_BACKEND source=iptables-save tool=iptables rules=$((5 + BIG_RULES))"
expect_contains T13_big_filter_begin "$OUT" "FILTER_SAVE_BEGIN source=iptables-save"
expect_not_contains T13_big_no_brokenpipe "$OUT" "Broken pipe"
expect_not_contains T13_big_not_legacy "$OUT" "source=iptables-legacy-save"
expect_not_contains T13_big_not_nft "$OUT" "source=iptables-nft-save"

reset_state
OUT="${WORK}/int_big.txt"
bash "$INTERV" move_end > "$OUT" 2>&1
expect_contains T14_big_interv_ok "$OUT" "INTERVENTION_RESULT action=move_end status=ok"
expect_contains T14_big_backend "$OUT" "INTERVENTION_BACKEND source=iptables-save tool=iptables"
expect_not_contains T14_big_no_brokenpipe "$OUT" "Broken pipe"
expect_not_contains T14_big_not_legacy "$OUT" "INTERVENTION_BACKEND source=iptables-legacy-save"

unset STUB_BIG_RULES STUB_EMPTY_SOURCES STUB_EMPTY_LIST_TOOLS
reset_state

# ── 用例组 5：v6 kube-router netpol 跳转的干预臂 ────────────────────────────
# 对象来源（**实测点名**，不是推理）：
#   A1r（红臂 v1.36.6+k3s1，job 141327643532_all.txt）的 FORWARD 链第 1 位 =
#     -A FORWARD -m comment --comment "kube-router netpol - TEMCG2JMHZYE7H7T" -j KUBE-ROUTER-FORWARD
#   且 E4.4 的 M 集合共 63 条命中规则，其中 **FORWARD 路径上仅此 1 条**
#   （其余 62 条全在 INPUT 链）⇒ M1（顺序类）归类由这条规则支撑。
# 本组覆盖 PREREG v6 §4.4 的四个动作，并守住三条易错点：
#   ① 移动/重建必须**原样沿用** comment 里的哈希（换哈希 ⇒ kube-router 的 EnsureRule
#      会再插一条 ⇒ 重复跳转）；
#   ② remove 的多重集自检口径是「before 集合减去被删的那一条」，不是「集合不变」；
#   ③ 动作必须把 before_ordinal 一并报出，裁判据此区分「动作生效」与「位置空操作」
#      （v5 的 A3 就是位置空操作，只能作确认性证据）。
KR_RULE='-A FORWARD -m comment --comment "kube-router netpol - TEMCG2JMHZYE7H7T" -j KUBE-ROUTER-FORWARD'

# T20：带 kube-router 跳转的 seed 里，该跳转确实在链首
reset_state_kr
OUT="${WORK}/int_kr_seed.txt"
bash "$INTERV" none > "$OUT" 2>&1
KR_FIRST="$(awk '/^INTERVENTION_CHAIN_BEFORE$/{f=1;next} /^INTERVENTION_CHAIN_BEFORE_END$/{f=0} f&&/^-A FORWARD /{print;exit}' "$OUT")"
if [ "$KR_FIRST" = "$KR_RULE" ]; then
  ok T20_kr_seed_head
else
  ng T20_kr_seed_head "first=${KR_FIRST}"
fi

# T21：move_end_kube_router ⇒ 该跳转到链尾，哈希原样沿用，多重集不变
reset_state_kr
OUT="${WORK}/int_kr_end.txt"
bash "$INTERV" move_end_kube_router > "$OUT" 2>&1
expect_contains T21_kr_end_ok "$OUT" "INTERVENTION_RESULT action=move_end_kube_router status=ok"
expect_contains_re T21_kr_end_ordinal "$OUT" "detail=kube_router_jump_ordinal=4"
expect_contains_re T21_kr_end_before "$OUT" "before_ordinal=1"
expect_contains_re T21_kr_end_fp "$OUT" "fingerprint_stable=yes"
expect_contains T21_kr_end_hash "$OUT" "hash=TEMCG2JMHZYE7H7T"
KR_LAST="$(awk '/^INTERVENTION_CHAIN_AFTER$/{f=1;next} /^INTERVENTION_CHAIN_AFTER_END$/{f=0} f&&/^-A FORWARD /{last=$0} END{print last}' "$OUT")"
if [ "$KR_LAST" = "$KR_RULE" ]; then
  ok T21_kr_end_chain_last
else
  ng T21_kr_end_chain_last "last=${KR_LAST}"
fi

# T22：insert_head_kube_router ⇒ 该跳转在链首且**只有一条**（不重复）
reset_state_kr
OUT="${WORK}/int_kr_head.txt"
bash "$INTERV" insert_head_kube_router > "$OUT" 2>&1
expect_contains T22_kr_head_ok "$OUT" "INTERVENTION_RESULT action=insert_head_kube_router status=ok"
expect_contains_re T22_kr_head_ordinal "$OUT" "detail=kube_router_jump_ordinal=1"
expect_contains_re T22_kr_head_fp "$OUT" "fingerprint_stable=yes"
KR_AFTER_N="$(awk '/^INTERVENTION_CHAIN_AFTER$/{f=1;next} /^INTERVENTION_CHAIN_AFTER_END$/{f=0} f&&/^-A FORWARD /&&/-j KUBE-ROUTER-FORWARD$/{c++} END{print c+0}' "$OUT")"
if [ "$KR_AFTER_N" = "1" ]; then
  ok T22_kr_head_no_dup
else
  ng T22_kr_head_no_dup "after_count=${KR_AFTER_N}"
fi

# T23：remove_kube_router ⇒ 该跳转消失，**别的规则一条不少**（4 条 ⇒ 剩 3 条）
reset_state_kr
OUT="${WORK}/int_kr_rm.txt"
bash "$INTERV" remove_kube_router > "$OUT" 2>&1
expect_contains T23_kr_rm_ok "$OUT" "INTERVENTION_RESULT action=remove_kube_router status=ok"
expect_contains_re T23_kr_rm_fp "$OUT" "fingerprint_stable=yes"
expect_contains_re T23_kr_rm_ordinal "$OUT" "before_ordinal=1"
KR_RM_N="$(awk '/^INTERVENTION_CHAIN_AFTER$/{f=1;next} /^INTERVENTION_CHAIN_AFTER_END$/{f=0} f&&/^-A FORWARD /&&/-j KUBE-ROUTER-FORWARD$/{c++} END{print c+0}' "$OUT")"
KR_RM_TOTAL="$(awk '/^INTERVENTION_CHAIN_AFTER$/{f=1;next} /^INTERVENTION_CHAIN_AFTER_END$/{f=0} f&&/^-A FORWARD /{c++} END{print c+0}' "$OUT")"
if [ "$KR_RM_N" = "0" ]; then
  ok T23_kr_rm_gone
else
  ng T23_kr_rm_gone "after_count=${KR_RM_N}"
fi
if [ "$KR_RM_TOTAL" = "3" ]; then
  ok T23_kr_rm_others_intact
else
  ng T23_kr_rm_others_intact "after_total=${KR_RM_TOTAL} expected=3"
fi

# T24：目标集群上该跳转**不存在**时，prepend_kube_router 新建一条到链首
reset_state
OUT="${WORK}/int_kr_prepend.txt"
bash "$INTERV" prepend_kube_router > "$OUT" 2>&1
expect_contains T24_kr_prepend_ok "$OUT" "INTERVENTION_RESULT action=prepend_kube_router status=ok"
expect_contains_re T24_kr_prepend_ordinal "$OUT" "detail=prepended_kube_router_jump ordinal=1"
expect_contains_re T24_kr_prepend_before "$OUT" "before_ordinal=absent"
expect_contains T24_kr_prepend_hash "$OUT" "hash=TEMCG2JMHZYE7H7T"
KR_PRE_N="$(awk '/^INTERVENTION_CHAIN_AFTER$/{f=1;next} /^INTERVENTION_CHAIN_AFTER_END$/{f=0} f&&/^-A FORWARD /&&/-j KUBE-ROUTER-FORWARD$/{c++} END{print c+0}' "$OUT")"
if [ "$KR_PRE_N" = "1" ]; then
  ok T24_kr_prepend_no_dup
else
  ng T24_kr_prepend_no_dup "after_count=${KR_PRE_N}"
fi

# T25：目标不存在时 move_end_kube_router ⇒ 如实 failed（不得静默新建）
reset_state
OUT="${WORK}/int_kr_notfound.txt"
bash "$INTERV" move_end_kube_router > "$OUT" 2>&1
expect_contains T25_kr_notfound "$OUT" "INTERVENTION_RESULT action=move_end_kube_router status=failed detail=kube_router_jump_not_found"

# T26：移动前后该规则的**整行文本**必须逐字相同（哈希被换掉时这里必须不同）
reset_state_kr
OUT="${WORK}/int_kr_same.txt"
bash "$INTERV" move_end_kube_router > "$OUT" 2>&1
KR_BEFORE_LINE="$(awk '/^INTERVENTION_CHAIN_BEFORE$/{f=1;next} /^INTERVENTION_CHAIN_BEFORE_END$/{f=0} f&&/KUBE-ROUTER-FORWARD$/{print;exit}' "$OUT")"
KR_AFTER_LINE="$(awk '/^INTERVENTION_CHAIN_AFTER$/{f=1;next} /^INTERVENTION_CHAIN_AFTER_END$/{f=0} f&&/KUBE-ROUTER-FORWARD$/{print;exit}' "$OUT")"
if [ -n "$KR_BEFORE_LINE" ] && [ "$KR_BEFORE_LINE" = "$KR_AFTER_LINE" ]; then
  ok T26_kr_line_identical
else
  ng T26_kr_line_identical "before=${KR_BEFORE_LINE} after=${KR_AFTER_LINE}"
fi

# T27：插入位置必须真的变了（before_ordinal=1 ⇒ move_end 后 ordinal=4），
#      否则该动作是**位置空操作**，裁判须据此判该臂 INVALID（v5 的 A3 教训）
reset_state_kr
OUT="${WORK}/int_kr_moved.txt"
bash "$INTERV" move_end_kube_router > "$OUT" 2>&1
if grep -qF -- "detail=kube_router_jump_ordinal=4 before_ordinal=1" "$OUT"; then
  ok T27_kr_position_changed
else
  ng T27_kr_position_changed "detail_line=$(grep -F -- 'INTERVENTION_RESULT action=move_end_kube_router' "$OUT" | head -1)"
fi

echo "SELFTEST_SUMMARY pass=${PASS} fail=${FAIL}"
if [ "$FAIL" -ne 0 ]; then
  echo "SELFTEST_FAILED_IDS${FAILED_IDS}"
  exit 1
fi
echo "SELFTEST_OK"
exit 0
