#!/usr/bin/env bash
# k3s-forward-chain-intervention.sh —— 盲区 (c) 组件级对照臂的 FORWARD 链规则层干预
#
# 为什么用「规则层干预」而不是「换组件镜像 tag」：
#   flannel / kube-proxy / kube-router 都不是独立镜像（k3s-images.txt 只有 8 行、无三者），
#   flannel 是以 Go 库编进 k3s agent 进程的（k3s pkg/agent/flannel/flannel.go:27-30），
#   k3s 也没有 --flannel-arg 透传 ⇒ 无法在真集群里单独换某个组件的版本。
#   ⇒ 组件级对照只能落到「该组件写在 filter/FORWARD 上的规则」这一层。
#
# 动作（只改 filter 表 FORWARD 链的规则位置/存在性，不动 nat 表、不动业务对象）:
#   none                  不干预（对照臂），只取证
#   insert_head           把 flannel 的 FORWARD 跳转移到链首
#   move_end              把 flannel 的 FORWARD 跳转移到链尾
#   prepend_kube_services 把 kube-proxy 的 KUBE-SERVICES 跳转补到链首
#
# 预期效果（PREREG §4.3）：
#   flannel 规则被 kube-proxy 的 Prepend 语义压在链尾是常态；把 flannel 提到链首，
#   等于人为复现「Pod 源流量先撞 flannel 的 ACCEPT」这一类机制，用来判「规则位置
#   是否是 Pod 视角行为的充分因子」（PREREG E5b）。
#
# 稳定性依据（本轮实测源码事实，2026-11-29）：
#   · kube-proxy 的跳转规则**仅在 doFullSync 时**安装（k8s v1.36.6
#     pkg/proxy/iptables/proxier.go:687-713），而 doFullSync 触发条件为
#     needFullSync || (距上次 full sync > FullSyncPeriod)，FullSyncPeriod = 1h
#     （pkg/proxy/util/utils.go:42）⇒ 探针窗口（分钟级）内不会重装跳转。
#   · v1.36 的 EnsureRule **只补不挪**（pkg/util/iptables/iptables.go:319-337：
#     规则已存在就直接返回）⇒ kube-proxy 不会把我们的跳转规则挪走。
#   · flannel 的 ensureIPTables 只在**自身规则缺失**时重建 ⇒ 干预后不会被搬回。
#   ⇒ 干预在探针窗口内可保持；实际是否保持由 E5a（探针时点的 FORWARD_ORDER）复核。
#
# 环境变量:
#   K3S_IPT_SUDO   1=用 sudo 调 iptables（默认 1）；0=不用（离线自测桩）
set -uo pipefail

ACTION="${1:-none}"
IPT_SUDO="${K3S_IPT_SUDO:-1}"

# 两条被干预的规则原文（与上游源码逐字对应，不做模糊匹配）：
#   flannel : flannel v0.28.x pkg/trafficmngr/iptables/iptables.go:226
#             {Table: "filter", Action: "-A", Chain: "FORWARD",
#              Rulespec: ["-m","comment","--comment","flanneld forward","-j","FLANNEL-FWD"]}
#   kube-proxy : kubernetes pkg/proxy/iptables/proxier.go:381 + :704-708
#             args = extraArgs + ["-m","comment","--comment",comment] + ["-j",dstChain]
#             ⇒ FORWARD 侧实际为
#                -m conntrack --ctstate NEW -m comment --comment "kubernetes service portals"
#                -j KUBE-SERVICES
#             （注意 conntrack 在前、comment 在后；顺序不一致会让 kube-proxy 的
#               EnsureRule 判定「规则不存在」而再插一条 ⇒ 出现重复跳转）
FLANNEL_TARGET="FLANNEL-FWD"
KUBE_SERVICES_TARGET="KUBE-SERVICES"
FLANNEL_COMMENT="flanneld forward"
KUBE_SERVICES_COMMENT="kubernetes service portals"

# 后端选择：与 scripts/k3s-forward-chain-diag.sh 同口径
#   源优先级 iptables-save > iptables-legacy-save > iptables-nft-save
#   取**第一个含规则行**的源（而不是第一个能返回 *filter 表头的源）：
#   空表也带 *filter 表头，若据此选中一个空后端，会在 live 规则位于另一后端时
#   误报「FORWARD 链无规则」⇒ 取不到证据。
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

# filter 表里是否含规则行（兼容 `iptables-save -c` 的 [pkts:bytes] 前缀；
#   只匹配 `^-A ` 会永远匹配不到 ⇒ 选源逻辑会把「有规则的后端」误判成空后端）
#
# 2026-11-29 修（Wave2 取证阶段实测，取证实现缺陷、**非判据缺陷**）：
#   修前是 `printf '%s\n' "$1" | grep -qE '…'`。`grep -q` 命中即退出，
#   上游 printf 收 **SIGPIPE(141)**；本脚本开了 `set -o pipefail`
#   ⇒ 管道状态变成 141 ⇒ **「有规则的大表」被判成「空表」**。
#   实证：Wave2 的 A2r 臂 job 日志 752 行 "Broken pipe"（376 次事件；
#   本文件 :79 占 24 行/12 次、:115 占 12 行/6 次），
#   导致干预臂取到空的 legacy 后端 ⇒ E5a 判 failed ⇒ 干预臂判 INVALID。
#   现改为 bash 内建正则匹配整段文本：**无子进程、无管道、无 SIGPIPE 面**；
#   语义与修前 grep 完全等价（仍是「行首锚定」）。
#   配套回归用例见 scripts/selftest_k3s_forward_chain.sh 用例组 4（大载荷）。
NL=$'\n'
_FILTER_RULE_RE='(^|'"$NL"')(\[[0-9]+:[0-9]+\][[:space:]]+-A[[:space:]]|-A[[:space:]])'
_FILTER_HEADER_RE='(^|'"$NL"')\*filter'

_filter_has_rules() {
  [[ $1 =~ $_FILTER_RULE_RE ]]
}

# filter 表头是否存在（存在以 `*filter` 开头的行）
_filter_has_header() {
  [[ $1 =~ $_FILTER_HEADER_RE ]]
}

# 选中后端：优先「有规则」的源；都没有规则时退到第一个有 *filter 表头的源；
# 都没有 ⇒ 返回 1（取证通道不可用）。
# 2026-11-29 修（Wave1 取证阶段实测）：逐源重试 + 整体两轮扫描 + stderr 不再吞。
#   与 scripts/k3s-forward-chain-diag.sh 同口径（同一套后端选择语义）。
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
      command -v "$sbin" >/dev/null 2>&1 || continue
      attempt=0
      while [ "$attempt" -lt "$BACKEND_RETRIES" ]; do
        attempt=$((attempt + 1))
        errf="$(mktemp 2>/dev/null || echo "/tmp/k3s_backend_err.$$")"
        raw="$(run_priv "$sbin" -c -t filter 2>"$errf" || true)"
        if [ -s "$errf" ]; then
          printf 'INTERVENTION_BACKEND_ERR source=%s attempt=%s detail=%s\n' \
            "$sbin" "$attempt" "$(tr '\n' ' ' <"$errf" | cut -c1-240)" >&2
        fi
        rm -f "$errf" 2>/dev/null || true
        if _filter_has_rules "$raw"; then
          IPT_TOOL="$lbin"
          SAVE_TOOL="$sbin"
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
    IPT_TOOL="$fallback_tool"
    SAVE_TOOL="$fallback_save"
    return 0
  fi
  return 1
}

# FORWARD 链的规则行（只取 -A FORWARD，按链内先后顺序）
chain_rules() {
  run_priv "$IPT_TOOL" -t filter -S FORWARD 2>/dev/null | grep '^-A FORWARD ' || true
}

# 链内规则总数
chain_rule_count() {
  chain_rules | grep -c '^-A FORWARD ' || true
}

# 某 target 的跳转规则在链内的序号（1-based，只数 -A FORWARD 行）；无则输出空
jump_ordinal() {
  local target="$1" n=0
  chain_rules | while IFS= read -r line; do
    n=$((n + 1))
    case "$line" in
      *"-j ${target}") echo "${n}"; break ;;
    esac
  done
}

# 某 target 的跳转规则原文（整行）
# 行尾锚定：-j TARGET 必须是该规则的最后一个 token，否则 "-j KUBE-SERVICES" 会误命中
# 同前缀的其它链名（k8s 的 service 链形如 KUBE-SVC-<hash>，此处只按精确 target 计）
jump_line_text() {
  local target="$1"
  # 2026-11-29 修（同类 SIGPIPE 面）：`head -1` 会让上游 grep 收 SIGPIPE(141)，
  # 在 pipefail 下把整条管道状态变成 141（虽有 `|| true` 兜底，但会掩盖真实状态）。
  # 改用 `sed -n '1p'`：输出仍是第一行，但 sed 会读完整个输入 ⇒ 上游不会 SIGPIPE。
  chain_rules | grep -E -- "-j ${target}$" | sed -n '1p' || true
}

# 某 target 的跳转规则出现次数
jump_count() {
  local target="$1"
  chain_rules | grep -cE -- "-j ${target}$" || true
}

emit_chain() {
  local tag="$1"
  echo "INTERVENTION_CHAIN_${tag}"
  chain_rules
  echo "INTERVENTION_CHAIN_${tag}_END"
}

fail() {
  echo "INTERVENTION_RESULT action=${ACTION} status=failed detail=$1"
  exit 1
}

# 删除链内第 n 条规则（按 -A FORWARD 的序号）
delete_ordinal() {
  run_priv "$IPT_TOOL" -t filter -D FORWARD "$1" >/dev/null 2>&1 || return 1
  return 0
}

add_flannel_head() {
  run_priv "$IPT_TOOL" -t filter -I FORWARD 1 \
    -m comment --comment "$FLANNEL_COMMENT" -j "$FLANNEL_TARGET" >/dev/null 2>&1
}

add_flannel_tail() {
  run_priv "$IPT_TOOL" -t filter -A FORWARD \
    -m comment --comment "$FLANNEL_COMMENT" -j "$FLANNEL_TARGET" >/dev/null 2>&1
}

add_kube_services_head() {
  run_priv "$IPT_TOOL" -t filter -I FORWARD 1 \
    -m conntrack --ctstate NEW \
    -m comment --comment "$KUBE_SERVICES_COMMENT" -j "$KUBE_SERVICES_TARGET" >/dev/null 2>&1
}

# 规则集合（多重集）指纹：排序后拼接，用于「除位置外无增删」的自检
rules_fingerprint() {
  chain_rules | sed -e 's/[[:space:]]\+/ /g' | sort
}

main() {
  echo "INTERVENTION_BEGIN action=${ACTION}"
  if ! select_backend; then
    fail "no_iptables_backend"
  fi
  echo "INTERVENTION_BACKEND source=${SAVE_TOOL} tool=${IPT_TOOL}"

  emit_chain BEFORE
  local before_fp before_count
  before_fp="$(rules_fingerprint)"
  before_count="$(chain_rule_count)"

  case "$ACTION" in
    none)
      echo "INTERVENTION_RESULT action=${ACTION} status=ok detail=no_intervention_by_design rules=${before_count}"
      emit_chain AFTER
      echo "INTERVENTION_END action=${ACTION}"
      return 0
      ;;
    move_end|insert_head|prepend_kube_services)
      ;;
    *)
      fail "unknown_action"
      ;;
  esac

  if [ "$ACTION" = "prepend_kube_services" ]; then
    # 目标规则不存在 ⇒ 补一条到链首；已存在 ⇒ 先删后插，保证在链首
    local cnt ord
    cnt="$(jump_count "$KUBE_SERVICES_TARGET")"
    if [ "${cnt:-0}" -gt 0 ]; then
      ord="$(jump_ordinal "$KUBE_SERVICES_TARGET")"
      [ -n "$ord" ] || fail "kube_services_jump_ordinal_unresolved"
      delete_ordinal "$ord" || fail "delete_kube_services_failed"
    fi
    add_kube_services_head || fail "prepend_kube_services_failed"
    local new_ord new_cnt
    new_ord="$(jump_ordinal "$KUBE_SERVICES_TARGET")"
    new_cnt="$(jump_count "$KUBE_SERVICES_TARGET")"
    [ "${new_cnt:-0}" -eq 1 ] || fail "kube_services_jump_duplicated_after_intervention count=${new_cnt}"
    [ "$new_ord" = "1" ] || fail "kube_services_jump_not_at_head ordinal=${new_ord}"
    echo "INTERVENTION_RESULT action=${ACTION} status=ok detail=prepended_kube_services_jump ordinal=${new_ord} rules_before=${before_count} rules_after=$(chain_rule_count)"
    emit_chain AFTER
    echo "INTERVENTION_END action=${ACTION}"
    return 0
  fi

  # move_end / insert_head：把 flannel 的跳转规则搬到目标位置
  local cnt ord text
  cnt="$(jump_count "$FLANNEL_TARGET")"
  [ "${cnt:-0}" -ge 1 ] || fail "flannel_jump_not_found"
  ord="$(jump_ordinal "$FLANNEL_TARGET")"
  [ -n "$ord" ] || fail "flannel_jump_ordinal_unresolved"
  text="$(jump_line_text "$FLANNEL_TARGET")"
  case "$text" in
    "-A FORWARD -m comment --comment \"${FLANNEL_COMMENT}\" -j ${FLANNEL_TARGET}") ;;
    *) fail "unexpected_flannel_rule_text raw=${text}" ;;
  esac

  delete_ordinal "$ord" || fail "delete_flannel_jump_failed"

  if [ "$ACTION" = "insert_head" ]; then
    add_flannel_head || fail "insert_flannel_head_failed"
  else
    add_flannel_tail || fail "append_flannel_tail_failed"
  fi

  # 竞态兜底：若 flannel 的 resync 恰好落在「已删未建」空隙，可能留下重复规则
  local new_cnt new_ord keep_ordinal
  new_cnt="$(jump_count "$FLANNEL_TARGET")"
  if [ "${new_cnt:-0}" -gt 1 ]; then
    if [ "$ACTION" = "insert_head" ]; then
      keep_ordinal="1"
    else
      keep_ordinal="$(chain_rule_count)"
    fi
    # 从后往前删掉不在目标位置上的重复项
    local i o
    for ((i = $(chain_rule_count); i >= 1; i--)); do
      o="$(jump_ordinal_nth "$FLANNEL_TARGET" "$i")"
      [ -n "$o" ] || continue
      [ "$o" = "$keep_ordinal" ] || delete_ordinal "$o" || true
    done
    new_cnt="$(jump_count "$FLANNEL_TARGET")"
  fi
  [ "${new_cnt:-0}" -eq 1 ] || fail "flannel_jump_count_after_intervention count=${new_cnt}"

  new_ord="$(jump_ordinal "$FLANNEL_TARGET")"
  if [ "$ACTION" = "insert_head" ]; then
    [ "$new_ord" = "1" ] || fail "flannel_jump_not_at_head ordinal=${new_ord}"
  else
    [ "$new_ord" = "$(chain_rule_count)" ] || fail "flannel_jump_not_at_tail ordinal=${new_ord} total=$(chain_rule_count)"
  fi

  # 自检：除位置外，规则多重集必须不变
  local after_fp
  after_fp="$(rules_fingerprint)"
  if [ "$before_fp" != "$after_fp" ]; then
    fail "rule_set_changed_beyond_position"
  fi

  echo "INTERVENTION_RESULT action=${ACTION} status=ok detail=flannel_jump_ordinal=${new_ord} rules=${before_count} fingerprint_stable=yes"
  emit_chain AFTER
  echo "INTERVENTION_END action=${ACTION}"
  return 0
}

# 第 i 条（按出现顺序）跳转到 target 的规则在链内的序号
jump_ordinal_nth() {
  local target="$1" want="$2" n=0 c=0
  chain_rules | while IFS= read -r line; do
    n=$((n + 1))
    case "$line" in
      *"-j ${target}")
        c=$((c + 1))
        if [ "$c" -eq "$want" ]; then
          echo "${n}"
          break
        fi
        ;;
    esac
  done
}

main "$@"
