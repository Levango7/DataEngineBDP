#!/usr/bin/env bash
# k3s-forward-chain-diag.sh —— 盲区 (c) 组件级对照臂的 FORWARD 链取证
#
# 为什么需要它（台账 #35 盲区 c）：
#   上一轮只取到「含目标 Service IP 的规则」及其计数器增量，取不到
#   ① filter 表的**全量**规则与链内**先后顺序**；② nat 表整体结构；
#   ③ 原生 nft ruleset；④ 组件在场清单（kube-router/kube-proxy 是否是进程内组件）。
#   ⇒ 「Pod 源流量到底被哪条规则处理」这件事至今没有直证。
#   本脚本把上面四项一次性落成带标记的文本，供仓外分析脚本按 PREREG 逐字判定。
#
# 用法:
#   bash scripts/k3s-forward-chain-diag.sh inventory
#   bash scripts/k3s-forward-chain-diag.sh snapshot <label> [ip]
#
# 环境变量:
#   K3S_DIAG_DIR    快照落盘目录（可选；不设则只回显到 stdout）
#   K3S_IPT_SUDO    1=用 sudo 调 iptables（默认 1，runner 上 iptables 需 root）；0=不用（离线自测桩）
#
# 标记契约见 PREREG §7（DIAG_*/FILTER_SAVE_*/FORWARD_ORDER_*/FORWARD_POLICY/NAT_RULES_IP_*/NFT_RULESET_*）。
set -uo pipefail

IPT_SUDO="${K3S_IPT_SUDO:-1}"
DIAG_DIR="${K3S_DIAG_DIR:-}"

# 「源 × 对应 -S 工具」优先级：iptables-save > iptables-legacy-save > iptables-nft-save
# （与 scripts/probe-endpointless-service.sh 的 COUNTER_SOURCES 同口径；legacy 与 nft 两条路径
#  暴露的是同一 ruleset 时会给出同样的内容，故只取第一个非空源，各源不叠加。）
#
# 选源判据（2026-11-29 加严）：取**第一个含规则行**的源，而不是第一个能返回 *filter 表头的源。
#   理由：空表也带 *filter 表头。若据此选中一个空后端，而 live 规则其实在另一后端，
#   就会误报「filter 表为空 / FORWARD 链无规则」⇒ 把取证通道问题伪装成「规则不存在」。
#   三个源都没有规则时，退到第一个有 *filter 表头的源（此时如实报告空表），
#   再退到「无源」（FORWARD_ORDER_EMPTY / FILTER_SAVE_EMPTY）。
SOURCE_PAIRS=(
  "iptables-save iptables"
  "iptables-legacy-save iptables-legacy"
  "iptables-nft-save iptables-nft"
)

IPT_TOOL=""
SAVE_TOOL=""

run_priv() {
  if [ "$IPT_SUDO" = "1" ]; then
    sudo "$@"
  else
    "$@"
  fi
}

# 把一段文本同时回显到 stdout 并（可选）落盘；落盘文件名由调用方给
emit_file() {
  local path="$1"
  if [ -n "$DIAG_DIR" ]; then
    mkdir -p "$DIAG_DIR" 2>/dev/null || true
    printf '%s\n' "$2" > "$path" 2>/dev/null || true
  fi
}

have() { command -v "$1" >/dev/null 2>&1; }

# filter 表里是否含规则行。
# 注意：`iptables-save -c` 的规则行带计数器前缀 `[pkts:bytes] -A CHAIN ...`，
#   只用 `^-A ` 匹配会**永远匹配不到** ⇒ 选源逻辑会误判「该后端无规则」。
#   故此处兼容两种形态。
#
# 2026-11-29 修（Wave2 取证阶段实测，取证实现缺陷、**非判据缺陷**）：
#   修前是 `printf '%s\n' "$1" | grep -qE '…'`。`grep -q` 命中即退出，
#   上游 printf 收 **SIGPIPE(141)**；本脚本开了 `set -o pipefail`
#   ⇒ 管道状态变成 141 ⇒ **「有规则的大表」被判成「空表」**。
#   实证：Wave2 的 A2r 臂 job 日志 752 行 "Broken pipe"（376 次事件），
#   导致取证通道整条失效、干预臂判 INVALID。
#   现改为 bash 内建正则匹配整段文本：**无子进程、无管道、无 SIGPIPE 面**；
#   语义与修前 grep 完全等价（仍是「行首锚定」）。
#   配套回归用例见 scripts/selftest_k3s_forward_chain.sh 用例组 4（大载荷）。
NL=$'\n'
_FILTER_RULE_RE='(^|'"$NL"')(\[[0-9]+:[0-9]+\][[:space:]]+-A[[:space:]]|-A[[:space:]])'
_FILTER_HEADER_RE='(^|'"$NL"')\*filter'

_filter_has_rules() {
  [[ $1 =~ $_FILTER_RULE_RE ]]
}

# 规则行计数：改用 herestring 喂给 `grep -c`（**没有管道**）。
# `grep -c` 会读完整个输入、不会早退 ⇒ 上游不会收到 SIGPIPE。
_filter_rule_count() {
  grep -cE '^\[[0-9]+:[0-9]+\][[:space:]]+-A[[:space:]]|^-A[[:space:]]' <<< "$1" || true
}

# filter 表头是否存在（存在以 `*filter` 开头的行）
_filter_has_header() {
  [[ $1 =~ $_FILTER_HEADER_RE ]]
}

# 选中后端：优先「有规则」的源；都没有规则时退到第一个有 *filter 表头的源；都没有 ⇒ 失败
# 2026-11-29 修（Wave1 取证阶段实测）：逐源重试 + 整体两轮扫描 + stderr 不再吞。
#   机器上 iptables 是 nf_tables 后端，而 iptables-legacy 是独立且恒空的后端
#   ⇒ 修前 iptables-save 一旦失败就 fallback 到空 legacy 表（Wave1：A1 20/20、A2 19/20 落空）。
#   stderr 写 stderr（不进 stdout ⇒ stdout marker 契约与 PREREG §7 不变）。
BACKEND_RETRIES="${BACKEND_RETRIES:-3}"
BACKEND_RETRY_SLEEP="${BACKEND_RETRY_SLEEP:-1}"

select_backend() {
  local round pair sbin lbin raw fallback_save="" fallback_tool="" attempt errf
  for round in 1 2; do
    fallback_save=""
    fallback_tool=""
    for pair in "${SOURCE_PAIRS[@]}"; do
      # shellcheck disable=SC2086
      set -- $pair
      sbin="$1"
      lbin="$2"
      have "$sbin" || continue
      attempt=0
      while [ "$attempt" -lt "$BACKEND_RETRIES" ]; do
        attempt=$((attempt + 1))
        errf="$(mktemp 2>/dev/null || echo "/tmp/k3s_backend_err.$$")"
        raw="$(run_priv "$sbin" -c -t filter 2>"$errf" || true)"
        if [ -s "$errf" ]; then
          printf 'DIAG_BACKEND_ERR source=%s attempt=%s detail=%s\n' \
            "$sbin" "$attempt" "$(tr '\n' ' ' <"$errf" | cut -c1-240)" >&2
        fi
        rm -f "$errf" 2>/dev/null || true
        if _filter_has_rules "$raw"; then
          SAVE_TOOL="$sbin"
          IPT_TOOL="$lbin"
          return 0
        fi
        if [ -z "$fallback_save" ] && _filter_has_header "$raw"; then
          fallback_save="$sbin"
          fallback_tool="$lbin"
        fi
        [ "$attempt" -lt "$BACKEND_RETRIES" ] && sleep "$BACKEND_RETRY_SLEEP"
      done
    done
    [ "$round" -lt 2 ] && sleep "$BACKEND_RETRY_SLEEP"
  done
  if [ -n "$fallback_save" ]; then
    SAVE_TOOL="$fallback_save"
    IPT_TOOL="$fallback_tool"
    return 0
  fi
  return 1
}

# ────────────────────────────────────────────────────────────────────────────
# inventory：组件在场清单 + 规则后端 + 路由 + k3s 日志时序
# ────────────────────────────────────────────────────────────────────────────
emit_inventory() {
  echo "DIAG_INVENTORY_BEGIN"
  echo "DIAG_K3S_VERSION raw=$(k3s --version 2>/dev/null | sed -n '1p' || true)"
  local v
  for v in iptables iptables-legacy iptables-nft iptables-save nft; do
    if have "$v"; then
      echo "DIAG_IPTABLES_VERSION tool=${v} raw=$("$v" --version 2>/dev/null | sed -n '1p' || true)"
    else
      echo "DIAG_IPTABLES_VERSION tool=${v} raw=absent"
    fi
  done

  echo "DIAG_KUBE_SYSTEM_PODS_BEGIN"
  kubectl -n kube-system get pods -o wide 2>/dev/null || echo "KUBE_SYSTEM_PODS_UNAVAILABLE"
  echo "DIAG_KUBE_SYSTEM_PODS_END"

  local kr="no" kr_pods=""
  # 2026-11-29 修（同类 SIGPIPE 面）：修前是 `kubectl … | grep -qi 'kube-router'`。
  # `grep -q` 命中即退出 → 上游 kubectl 收 SIGPIPE(141)；本脚本开了 `set -o pipefail`
  # ⇒ 「有 kube-router Pod」会被误判成「没有」。
  # 改为：先把 Pod 名单取回文本，再用 bash 内建模式匹配（无管道、无子进程）。
  kr_pods="$(kubectl -n kube-system get pods -o name 2>/dev/null || true)"
  case "$kr_pods" in
    *[Kk][Uu][Bb][Ee]-[Rr][Oo][Uu][Tt][Ee][Rr]*) kr="yes" ;;
  esac
  echo "DIAG_KUBE_ROUTER_PRESENT value=${kr}"

  echo "DIAG_CRICTL_IMAGES_BEGIN"
  k3s crictl images 2>/dev/null || crictl images 2>/dev/null || echo "CRICTL_IMAGES_UNAVAILABLE"
  echo "DIAG_CRICTL_IMAGES_END"

  echo "DIAG_IP_RULE"
  ip rule show 2>/dev/null || echo "IP_RULE_UNAVAILABLE"
  echo "DIAG_IP_ROUTE"
  ip route show 2>/dev/null || echo "IP_ROUTE_UNAVAILABLE"

  # k3s 日志时序：flannel 的 bootstrap 与 kube-proxy 的 sync 谁先谁后
  # 2026-11-29 修（同类 SIGPIPE 面）：`head -40` 命中 40 行即退出会让上游 grep 收
  # SIGPIPE(141)，在 pipefail 下让 `|| echo …_UNAVAILABLE` 分支**误触发**（明明取到了日志）。
  # 改用 `sed -n '1,40p'`：输出仍是前 40 行，但 sed 会读完整个输入 ⇒ 上游不会 SIGPIPE。
  echo "DIAG_K3S_LOG_FLANNEL"
  journalctl -u k3s --no-pager 2>/dev/null \
    | grep -iE 'flannel|FLANNEL-FWD|bootstrap done' | sed -n '1,40p' \
    || echo "K3S_LOG_FLANNEL_UNAVAILABLE"
  echo "DIAG_K3S_LOG_PROXY"
  journalctl -u k3s --no-pager 2>/dev/null \
    | grep -iE 'proxy|SyncProxyRules|iptables proxier' | sed -n '1,40p' \
    || echo "K3S_LOG_PROXY_UNAVAILABLE"

  if [ -n "$DIAG_DIR" ]; then
    mkdir -p "$DIAG_DIR" 2>/dev/null || true
    journalctl -u k3s --no-pager 2>/dev/null > "$DIAG_DIR/k3s-journal.txt" 2>/dev/null || true
    run_priv iptables-save -c -t filter > "$DIAG_DIR/inventory.filter.save" 2>/dev/null || true
    run_priv nft list ruleset > "$DIAG_DIR/inventory.nft.ruleset" 2>/dev/null || true
  fi
  echo "DIAG_INVENTORY_END"
}

# ────────────────────────────────────────────────────────────────────────────
# snapshot：全量 filter 表（带计数器）+ FORWARD 链顺序 + 策略 + 目标 IP 的 nat 规则
# ────────────────────────────────────────────────────────────────────────────
emit_snapshot() {
  local label="$1" ip="${2:-}"
  echo "DIAG_SNAPSHOT_BEGIN label=${label} ip=${ip:-none}"

  local src="" listbin="" raw=""
  if select_backend; then
    src="$SAVE_TOOL"
    listbin="$IPT_TOOL"
    raw="$(run_priv "$src" -c -t filter 2>/dev/null || true)"
    echo "DIAG_BACKEND source=${src} tool=${listbin} rules=$(_filter_rule_count "$raw")"
  else
    echo "DIAG_BACKEND source=none tool=none rules=0"
  fi

  if [ -z "$src" ]; then
    echo "FILTER_SAVE_BEGIN source=none"
    echo "FILTER_SAVE_EMPTY reason=no_source_returned_filter_table"
    echo "FILTER_SAVE_END source=none"
    echo "FORWARD_ORDER_BEGIN label=${label}"
    echo "FORWARD_ORDER_EMPTY reason=no_filter_source"
    echo "FORWARD_ORDER_END label=${label}"
    echo "FORWARD_POLICY label=${label} policy=unknown"
    echo "DIAG_SNAPSHOT_END label=${label}"
    return 0
  fi

  echo "FILTER_SAVE_BEGIN source=${src}"
  printf '%s\n' "$raw"
  echo "FILTER_SAVE_END source=${src}"
  if [ -n "$DIAG_DIR" ]; then
    mkdir -p "$DIAG_DIR" 2>/dev/null || true
    printf '%s\n' "$raw" > "$DIAG_DIR/${label}.filter.save" 2>/dev/null || true
  fi

  # FORWARD 链顺序（-P 行是链策略，-A 行才是规则；两者都原样保留）
  local order policy
  order="$(run_priv "$listbin" -t filter -S FORWARD 2>/dev/null || true)"
  # 2026-11-29 修（同类 SIGPIPE 面）：修前是 `printf '%s\n' "$order" | awk …{exit}`，
  # awk 的 `exit` 会让上游 printf 收 SIGPIPE(141)。改用 herestring 喂给 awk：无管道 ⇒ 无 SIGPIPE。
  policy="$(awk '/^-P FORWARD /{print $3; exit}' <<< "$order")"
  echo "FORWARD_ORDER_BEGIN label=${label}"
  printf '%s\n' "$order"
  echo "FORWARD_ORDER_END label=${label}"
  echo "FORWARD_POLICY label=${label} policy=${policy:-unknown}"
  if [ -n "$DIAG_DIR" ]; then
    mkdir -p "$DIAG_DIR" 2>/dev/null || true
    printf '%s\n' "$order" > "$DIAG_DIR/${label}.forward.order" 2>/dev/null || true
  fi

  # 目标 Service IP 在 nat 表里的规则（DNAT 是否发生）
  if [ -n "$ip" ] && [ "$ip" != "none" ]; then
    echo "NAT_RULES_IP_BEGIN label=${label} ip=${ip}"
    run_priv "$src" -c -t nat 2>/dev/null | grep -F "$ip" || echo "NAT_NO_RULE_FOR_IP ip=${ip}"
    echo "NAT_RULES_IP_END label=${label} ip=${ip}"
  else
    echo "NAT_RULES_IP_BEGIN label=${label} ip=none"
    echo "NAT_RULES_IP_END label=${label} ip=none"
  fi

  # 原生 nft ruleset：Pod 视角窗口要它来判「链外丢弃」（H-C）
  case "$label" in
    pod_*)
      if have nft; then
        echo "NFT_RULESET_BEGIN label=${label}"
        run_priv nft list ruleset 2>/dev/null || echo "NFT_RULESET_UNAVAILABLE"
        echo "NFT_RULESET_END label=${label}"
        if [ -n "$DIAG_DIR" ]; then
          mkdir -p "$DIAG_DIR" 2>/dev/null || true
          run_priv nft list ruleset > "$DIAG_DIR/${label}.nft.ruleset" 2>/dev/null || true
        fi
      fi
      ;;
  esac

  echo "DIAG_SNAPSHOT_END label=${label}"
}

main() {
  local cmd="${1:-}"
  case "$cmd" in
    inventory)
      emit_inventory
      ;;
    snapshot)
      if [ $# -lt 2 ]; then
        echo "用法: $0 snapshot <label> [ip]" >&2
        return 2
      fi
      emit_snapshot "$2" "${3:-}"
      ;;
    *)
      echo "用法: $0 {inventory|snapshot <label> [ip]}" >&2
      return 2
      ;;
  esac
}

main "$@"
