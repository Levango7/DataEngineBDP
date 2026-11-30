#!/usr/bin/env bash
# 探测「无 Endpoints 的 Service」在当前 k3s 下的 ClusterIP 访问行为
#
# 为什么需要它（台账 #35 遗留盲区）：
#   台账写的是「v1.36.5+k3s1 下无端点 Service 走 kube-proxy REJECT 快速失败，
#   v1.37.2+k3s1 下同现象变 10s 读超时挂起」——两者都是**推断**，从未在真集群
#   同时对照观测过。本脚本在同一集群里对同一类对象取硬证据：
#   ① 受控无端点 Service（probe-empty-svc，selector 永不匹配 ⇒ Endpoints 必空）
#   ② 仓内真实无端点 Service（未构建组件的 Service：Pod 停在 ImagePullBackOff ⇒ 无 Endpoints）
#   每个目标测两个视角（宿主机 / Pod 内），再导出 kube-proxy 的 iptables 规则，
#   让 REJECT 与 DROP 的差异有规则级证据，而不是只靠耗时反推。
#
# v2（2026-11-28，第二轮补验）新增——第一轮只拿到「宿主机 netns 的规则文本」，
# 三臂规则同文 ⇒ 无法区分两臂，机制层按 C2 判为未闭合。v2 补三条判别通道：
#   A. Pod 网络命名空间内的规则（预期为空：kube-proxy 规则在 host netns；空=确认性证据）
#   B. 宿主机 nat 表规则的**计数器增量**（探针前后快照之差 ⇒ 包是否真的到达该规则）
#   C. 帧级 ICMP 抓包（host 侧 + Pod netns 侧）⇒ 「host 是否发出 ICMP 错误」与
#      「Pod 是否收到 ICMP 错误」分开取证，区分「规则不同」与「ICMP 回送路径不同」
#
# v3（2026-11-28，第三轮补验）新增——v2 的 B 通道只查 `iptables-save -c -t nat`，
# 而 kube-proxy 对「无端点 Service」下的 REJECT 规则挂在 **filter** 表的
# KUBE-SERVICES 链 ⇒ 计数器恒为 status=counter_unavailable（台账 #35 盲区 d）。
# v3 的 B 通道改为「源 × 表」双维遍历（源：iptables-save/legacy-save/nft-save，
# 全空再回退 nft 原生；表：filter/nat），各源独立成行、跨源不相加，
# 命中组合里 KUBE-SERVICES 链定为 primary。另把宿主机视角也纳入计数器差值
# （v2 只在 Pod 视角分支取快照 ⇒ 宿主机视角的包从未被计入）。
# A 通道同步修：容器 PID 改为遍历 containerStatuses 选有 running pid 者，
# 并保留 nsenter 的 stderr 原因（v2 把失败原因吞成 reason=empty_or_error）。
#
# 用法: bash scripts/probe-endpointless-service.sh [namespace]
# 环境变量: PROBE_TIMEOUT_S（单次连接超时秒数，默认 10，对齐测试侧 DEFAULT_TIMEOUT）
#           CAP_TTL_S（抓包窗口秒数，默认 18）
set -uo pipefail

NS="${1:-${K3S_NAMESPACE:-shuqing}}"
TIMEOUT_S="${PROBE_TIMEOUT_S:-10}"
CAP_TTL_S="${CAP_TTL_S:-18}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROBE_PY="${SCRIPT_DIR}/probe_endpointless_service.py"
CAP_DIR="$(mktemp -d /tmp/probe-cap-XXXXXX 2>/dev/null || echo /tmp/probe-cap-fallback)"

echo "=== 无端点 Service 行为探针 ==="
echo "namespace=${NS} timeout_s=${TIMEOUT_S} cap_ttl_s=${CAP_TTL_S}"
# sed -n '1p' 会读完整个输入 ⇒ 上游不会因读端提前退出而收 SIGPIPE(141)
# （head -1 命中即退，在 pipefail 下会把管道状态翻成 141）。
k3s --version 2>/dev/null | sed -n '1p' || true
kubectl version --client 2>/dev/null | sed -n '1p' || true

# ① 受控无端点 Service：selector 指向一个永不匹配的 label
kubectl -n "$NS" apply -f - >/dev/null <<'YAML'
apiVersion: v1
kind: Service
metadata:
  name: probe-empty-svc
  labels:
    app: probe-empty-svc
spec:
  selector:
    app: probe-empty-never-match
  ports:
    - name: http
      port: 8080
      targetPort: 8080
YAML
# 等 kube-proxy 把新 Service 的规则同步进 iptables（否则会测到"规则还没建"的假阴性）
sleep 5

CTRL_IP="$(kubectl -n "$NS" get svc probe-empty-svc -o jsonpath='{.spec.clusterIP}' 2>/dev/null || true)"
echo "CTRL_SERVICE name=probe-empty-svc ip=${CTRL_IP:-none}"

# 帧级取证依赖 tcpdump：runner 镜像通常自带；没有则尽力装一次，装不上就显式声明盲区
if command -v tcpdump >/dev/null 2>&1; then
  echo "TCPDUMP_AVAILABLE yes"
else
  echo "TCPDUMP_INSTALL_ATTEMPT"
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq tcpdump >/dev/null 2>&1 || true
  if command -v tcpdump >/dev/null 2>&1; then
    echo "TCPDUMP_AVAILABLE yes_after_install"
  else
    echo "TCPDUMP_AVAILABLE no"
  fi
fi

# 预注册预期（防误读）：kube-proxy 规则挂在 host netns，Pod netns 无 KUBE-SERVICES 规则属预期。
echo "POD_NETNS_EXPECTATION note=kube-proxy 规则位于 host netns；Pod netns 无 KUBE-SERVICES 规则属预期，空结果仅作确认性证据"

# ────────────────────────────────────────────────────────────────────────────
# 工具函数
# ────────────────────────────────────────────────────────────────────────────

# ────────────────────────────────────────────────────────────────────────────
# A 通道：进入 Pod 网络命名空间并取其规则
#
# v4（2026-11-30）修：X 通道在 CI 上「取不到」的根因是**结果标注层**，不是通道本身。
#   现场（job 141420632570）：8 个 Pod × 4 个取表源全部
#     POD_NETNS_DUMP_FAILED ... reason=empty_or_error stderr=none
#   直证（真 k3s v1.36.6+k3s1 上复刻，详见 xsp_rootcause_report.md）：
#     · Pod netns 内四源实测 stdout=0B / stderr=0B / exit=0
#       ⇒ 「空」是**真空 netns**（kube-proxy 规则在 host netns），不是取表失败；
#     · 同一 netns 里加一条规则后四源立刻返回 256B/99B ⇒ 通道本身能取到；
#     · host netns 同源返回 10357B ⇒ 空结果不可能是「误读了 host netns」。
#   原实现把「stdout 为空」一律标成 reason=empty_or_error，且用 `|| true` 把退出码
#   丢掉 ⇒ 真空 netns（预期）与取表失败（真盲区）不可区分。
#
# v4 的改动：
#   ① 退出码不再被吞；stdout / stderr / exit code 三者都进证据字段；
#   ② exit=0 且 stdout 为空 ⇒ 标成 POD_NETNS_EMPTY（真空 netns，属预期），
#      不再标成 POD_NETNS_DUMP_FAILED；
#   ③ exit≠0 ⇒ 按退出码 + stderr 分类成 command_not_found / permission_denied /
#      netns_missing / lock_contention / nsenter_error / sudo_failed / tool_error；
#   ④ 取 pid 增加兜底入口并逐个记录 mode=：
#      pid_jsonpath → sandbox_pid → netns_path → proc_netns。
#      （实测：CRI 的 ContainerStatus 没有 pid 字段，Pod 状态对象里 state.running
#        只有 startedAt ⇒ jsonpath 入口恒为空，且 kubectl **退出码 0、stderr 空**，
#        属「字段不存在」而非「求值报错被 2>/dev/null 吞掉」。）
#
# 本段用 BEGIN/END 标记圈定，供 scripts/selftest_probe_netns_channel.sh
# 抽取后做本地夹具自测与变异对照。
# ────────────────────────────────────────────────────────────────────────────
# BEGIN_NETNS_CHANNEL_FUNCTIONS

# 取规则工具的四个源（与 B 通道的 COUNTER_SOURCES 同口径；nft 原生 ruleset 兜底）
NETNS_DUMP_SOURCES=("iptables-save" "iptables-legacy-save" "iptables-nft-save" "nft list ruleset")

# netns / proc 的扫描根目录。默认值即真机路径；可覆盖是为了让
# scripts/selftest_probe_netns_channel.sh 能用夹具离线跑同一套逻辑。
NETNS_DIR="${NETNS_DIR:-/var/run/netns}"
PROC_DIR="${PROC_DIR:-/proc}"

# 精确判断 netns 的地址表里是否有目标 IP。
#   · herestring 喂给 while（**无管道上游**）⇒ 不产生 SIGPIPE 面；
#   · 按 " inet <ip>/" 精确匹配 ⇒ 10.42.0.19 不会误命中 10.42.0.190。
_netns_addr_has_ip() {
  local addr="$1" ip="$2" line
  [ -n "$ip" ] || return 1
  while IFS= read -r line; do
    case "$line" in
      *" inet ${ip}/"*) return 0 ;;
      *" inet ${ip} "*) return 0 ;;
    esac
  done <<< "$addr"
  return 1
}

# 把「退出码 + stderr」分类成可判定的原因标签
_netns_classify_failure() {
  local rc="$1" err="$2"
  if [ "$rc" = "127" ]; then echo "command_not_found"; return 0; fi
  if [ "$rc" = "126" ]; then echo "permission_denied"; return 0; fi
  case "$err" in
    *"xtables lock"*|*"Another app is currently holding the xtables lock"*) echo "lock_contention"; return 0 ;;
    *"Permission denied"*|*"permission denied"*) echo "permission_denied"; return 0 ;;
    *"cannot open"*|*"No such file"*|*"not found"*) echo "netns_missing"; return 0 ;;
    *"nsenter:"*) echo "nsenter_error"; return 0 ;;
    *"sudo:"*) echo "sudo_failed"; return 0 ;;
  esac
  echo "tool_error"
}

# 入口①：kubectl jsonpath 取「容器 running pid」。
#   stdout = 原始输出（可能为空或只有一个空格），stderr 落 $3，退出码由调用方取。
#   注意（真集群实测 k3s v1.36.6）：CRI 的 ContainerStatus 没有 pid 字段 ⇒ 真集群上
#   恒为空，且 kubectl **退出码 0、stderr 空** ⇒ 「取不到」是字段不存在，不是求值报错。
_netns_pid_jsonpath() {
  local ns="$1" pod="$2" errf="$3"
  kubectl -n "$ns" get pod "$pod" \
    -o jsonpath='{range .status.containerStatuses[*]}{.state.running.pid}{" "}{end}' 2>"$errf"
}

# 从 jsonpath 的原始输出里取第一个合法 pid。
#   模板是 `{...pid}{" "}{end}` ⇒ 即使 pid 字段不存在，输出也是 " "（一个空格）
#   而不是空串 ⇒ 必须按空白切词并校验纯数字，否则会把 " " 当成 pid 用。
#   （真集群实测：state.running 里只有 startedAt ⇒ 原始输出恒为 " "。）
_netns_first_pid() {
  local raw="$1" p
  for p in $raw; do
    case "$p" in
      ''|*[!0-9]*) continue ;;
    esac
    [ "$p" = "0" ] && continue
    printf '%s' "$p"
    return 0
  done
  return 0
}

# 入口②：crictl 取 sandbox(pause) 进程 PID（sandbox 持有 Pod 的 netns）
#   stdout = pid（可能为空）
#   CRI 客户端优先用 crictl；CI runner 上一般只有 k3s 自带的 `k3s crictl`。
_netns_pid_sandbox() {
  local pod="$1" out sid json pid
  local -a cri
  if command -v crictl >/dev/null 2>&1; then
    cri=(crictl)
  elif command -v k3s >/dev/null 2>&1; then
    cri=(k3s crictl)
  else
    return 0
  fi
  out="$("${cri[@]}" pods --name "$pod" 2>/dev/null || true)"
  # 表头第 1 行是 POD ID；用 herestring + awk（无管道 ⇒ 无 SIGPIPE 面）
  sid="$(awk 'NR>1 && NF>0 {print $1; exit}' <<< "$out")"
  [ -n "$sid" ] || return 0
  json="$("${cri[@]}" inspectp "$sid" 2>/dev/null || true)"
  # info.pid 在 info 段里紧挨 processStatus 之前；namespace_options 里也有 "pid"，
  #   故必须锚定 processStatus，否则会取到 namespace_options.pid(=1)。
  pid="$(awk '
    /"pid"[[:space:]]*:/ {
      n=$0; sub(/.*"pid"[[:space:]]*:[[:space:]]*/, "", n); sub(/[^0-9].*$/, "", n); pid=n
    }
    /"processStatus"/ { if (pid != "") { print pid; exit } }
  ' <<< "$json")"
  printf '%s' "$pid"
}

# 入口③：扫 /var/run/netns/*（CNI 建的 Pod netns 文件），按 Pod IP 精确匹配
_netns_scan_netns_path() {
  local ip="$1" f addr
  [ -n "$ip" ] || return 0
  for f in "$NETNS_DIR"/*; do
    [ -e "$f" ] || continue
    addr="$(sudo nsenter --net="$f" -- ip -4 addr show 2>/dev/null || true)"
    if _netns_addr_has_ip "$addr" "$ip"; then
      printf '%s' "--net=$f"
      return 0
    fi
  done
  return 0
}

# 入口④：扫 /proc/<pid>/ns/net，按 Pod IP 精确匹配（拿不到 netns 路径时的兜底）
_netns_scan_proc_netns() {
  local ip="$1" d addr
  [ -n "$ip" ] || return 0
  for d in "$PROC_DIR"/[0-9]*/ns/net; do
    [ -e "$d" ] || continue
    addr="$(sudo nsenter --net="$d" -- ip -4 addr show 2>/dev/null || true)"
    if _netns_addr_has_ip "$addr" "$ip"; then
      printf '%s' "--net=$d"
      return 0
    fi
  done
  return 0
}

# 解析进入 Pod netns 的方式。
# 结果写入全局：NSENTER_ARGS（数组）/ NSENTER_ARGS_STR（供后续 tcpdump 调用）/
#                NSENTER_MODE / NSENTER_PID / NSENTER_PID_SOURCE
# 每种入口的成败都打 POD_NETNS_PID 证据行 ⇒ 「取不到」时能看出卡在哪一步。
_resolve_pod_netns() {
  local ns="$1" app="$2" pod="$3" ip="$4" errf="$5"
  local pid="" raw="" rc=0 err="" args=""

  NSENTER_ARGS=()
  NSENTER_ARGS_STR=""
  NSENTER_MODE="none"
  NSENTER_PID="none"
  NSENTER_PID_SOURCE="none"

  # ① 容器 pid（kubectl jsonpath）
  raw="$(_netns_pid_jsonpath "$ns" "$pod" "$errf")"; rc=$?
  pid="$(_netns_first_pid "$raw")"
  err="$(head -2 "$errf" 2>/dev/null | tr '\n' ' ' | cut -c1-160)"
  if [ -n "$pid" ]; then
    if sudo nsenter --target "$pid" --net -- true >/dev/null 2>&1; then
      NSENTER_ARGS=(--target "$pid" --net)
      NSENTER_ARGS_STR="--target $pid --net"
      NSENTER_MODE="pid_jsonpath"
      NSENTER_PID="$pid"
      NSENTER_PID_SOURCE="jsonpath"
      echo "POD_NETNS_PID pod=${app} source=jsonpath state.running.pid status=ok pid=${pid}"
      return 0
    fi
    echo "POD_NETNS_PID pod=${app} source=jsonpath state.running.pid status=nsenter_failed pid=${pid}"
  elif [ "$rc" -eq 0 ] && [ -z "$err" ]; then
    echo "POD_NETNS_PID pod=${app} source=jsonpath state.running.pid status=field_absent note=CRI ContainerStatus 无 pid 字段；Pod 状态对象里 state.running 只有 startedAt"
  else
    echo "POD_NETNS_PID pod=${app} source=jsonpath state.running.pid status=kubectl_error exit=${rc} stderr=${err:-none}"
  fi

  # ② sandbox(pause) pid（crictl）—— sandbox 持有 Pod 的 netns
  pid="$(_netns_pid_sandbox "$pod")"
  if [ -n "$pid" ]; then
    if sudo nsenter --target "$pid" --net -- true >/dev/null 2>&1; then
      NSENTER_ARGS=(--target "$pid" --net)
      NSENTER_ARGS_STR="--target $pid --net"
      NSENTER_MODE="sandbox_pid"
      NSENTER_PID="$pid"
      NSENTER_PID_SOURCE="crictl_inspectp"
      echo "POD_NETNS_PID pod=${app} source=crictl_inspectp status=ok pid=${pid}"
      return 0
    fi
    echo "POD_NETNS_PID pod=${app} source=crictl_inspectp status=nsenter_failed pid=${pid}"
  else
    echo "POD_NETNS_PID pod=${app} source=crictl_inspectp status=unavailable note=crictl 不可用或未找到该 Pod 的 sandbox"
  fi

  # ③ netns 路径（CNI 建的文件）
  args="$(_netns_scan_netns_path "$ip")"
  if [ -n "$args" ]; then
    NSENTER_ARGS=("$args")
    NSENTER_ARGS_STR="$args"
    NSENTER_MODE="netns_path"
    NSENTER_PID_SOURCE="netns_path"
    echo "POD_NETNS_PID pod=${app} source=netns_path status=ok netns=${args#--net=}"
    return 0
  fi
  echo "POD_NETNS_PID pod=${app} source=netns_path status=no_match note=/var/run/netns 下没有含该 Pod IP 的 netns"

  # ④ /proc/<pid>/ns/net 兜底
  args="$(_netns_scan_proc_netns "$ip")"
  if [ -n "$args" ]; then
    NSENTER_ARGS=("$args")
    NSENTER_ARGS_STR="$args"
    NSENTER_MODE="proc_netns"
    NSENTER_PID_SOURCE="proc_netns"
    echo "POD_NETNS_PID pod=${app} source=proc_netns status=ok netns=${args#--net=}"
    return 0
  fi
  echo "POD_NETNS_PID pod=${app} source=proc_netns status=no_match"
  NSENTER_MODE="none"
  return 0
}

# 在已解析的 Pod netns 里取一个源的规则。
# 契约：stdout / stderr / exit code 三者都进证据字段；
#   exit=0 且 stdout 为空 ⇒ 真空 netns（netns 内无 netfilter 规则）⇒ **不是失败**；
#   exit≠0 ⇒ 按退出码 + stderr 分类成可判定的原因。
_netns_dump_source() {
  local app="$1" podname="$2" mode="$3" source="$4" ip="$5" errf="$6"
  local bin out err rc reason n line
  local -a src_args
  bin="${source%% *}"
  if ! command -v "$bin" >/dev/null 2>&1; then
    echo "POD_NETNS_TOOL_UNAVAILABLE pod=${app} source=${source} mode=${mode} reason=command_not_found"
    return 0
  fi
  read -r -a src_args <<< "$source"
  out="$(sudo nsenter "${NSENTER_ARGS[@]}" -- "${src_args[@]}" 2>"$errf")"; rc=$?
  err="$(head -2 "$errf" 2>/dev/null | tr '\n' ' ' | cut -c1-200)"
  if [ "$rc" -ne 0 ]; then
    reason="$(_netns_classify_failure "$rc" "$err")"
    echo "POD_NETNS_DUMP_FAILED pod=${app} source=${source} mode=${mode} reason=${reason} exit=${rc} stderr=${err:-none}"
    return 0
  fi
  if [ -z "$out" ]; then
    echo "POD_NETNS_EMPTY pod=${app} source=${source} mode=${mode} exit=${rc} note=netns 内无 netfilter 规则；kube-proxy 规则位于 host netns，空结果属预期"
    return 0
  fi
  # 命中判定用 bash 内建模式匹配（无管道、无子进程 ⇒ 无 SIGPIPE 面）
  if [ -n "$ip" ] && [[ "$out" == *"$ip"* ]]; then
    echo "POD_NETNS_RULE_HIT pod=${app} ip=${ip} source=${source} mode=${mode}"
    n=0
    while IFS= read -r line; do
      case "$line" in
        *"$ip"*)
          n=$((n + 1))
          [ "$n" -gt 5 ] && break
          echo "POD_NETNS_RULE_RAW pod=${app} source=${source} raw=${line}"
          ;;
      esac
    done <<< "$out"
  else
    echo "POD_NETNS_NO_RULE pod=${app} ip=${ip:-none} source=${source} mode=${mode}"
    if [[ "$out" == *"KUBE-SERVICES"* ]]; then
      echo "POD_NETNS_KUBE_CHAIN_PRESENT pod=${app} source=${source} mode=${mode} note=Pod netns 存在 KUBE-SERVICES 链，与预期不符，需单独说明"
    fi
  fi
  return 0
}
# END_NETNS_CHANNEL_FUNCTIONS

# ────────────────────────────────────────────────────────────────────────────
# B 通道：kube-proxy 规则计数器（无端点 Service 的 REJECT 规则）
#
# v2 的缺陷（台账 #35 续九段盲区 d）：只用 `iptables-save -c -t nat` 取计数器，
# 而 kube-proxy 对「无端点 Service」下的 REJECT 规则挂在 **filter** 表的
# KUBE-SERVICES 链 ⇒ nat 表取不到 ⇒ 三臂恒为 status=counter_unavailable。
#
# v3 的取数契约：
#   源优先级: iptables-save > iptables-legacy-save > iptables-nft-save > nft
#   表优先级: filter > nat（kube-proxy 的 Service 规则只落这两张表）
#   每个「源 × 表」单独成快照文件；命中组合里 KUBE-SERVICES 链定为 primary，
#   避免 legacy / nft 两条路径暴露同一 ruleset 时重复计数（各源独立成行，
#   跨源绝不相加）。
#   iptables 系三源全空时，才回退到 nft 原生 ruleset（kube-proxy nftables 模式）。
#
# 本段用 BEGIN/END 标记圈定，供 scripts/selftest_probe_counter_parsing.sh
# 抽取后做本地夹具自测与变异对照。
# ────────────────────────────────────────────────────────────────────────────
# BEGIN_COUNTER_FUNCTIONS
COUNTER_SOURCES="iptables-save iptables-legacy-save iptables-nft-save"
COUNTER_TABLES="filter nat"

# 从 iptables-save -c 输出里挑出「含目标 IP 的规则行」。
# 边界匹配：10.43.0.5 不得误命中 10.43.0.50。
_iptables_rules_for_ip() {
  awk -v ip="$1" '
    BEGIN { ip_re = ip; gsub(/\./, "\\.", ip_re) }
    /^\[[0-9]+:[0-9]+\][[:space:]]+-A[[:space:]]/ {
      if ($0 ~ ("(^|[^0-9.])" ip_re "([^0-9.]|$)")) print
    }
  '
}

# 聚合快照文件里的计数器，按规则链分组输出 "chain pkts bytes lines"
_aggregate_counter_rows() {
  awk '
    /^\[[0-9]+:[0-9]+\][[:space:]]+-A[[:space:]]/ {
      cnt = substr($0, 2, index($0, "]") - 2)
      split(cnt, c, ":")
      cpk[$3] += c[1] + 0
      cby[$3] += c[2] + 0
      cln[$3]++
      if (!($3 in seen)) { seen[$3] = 1; order[++n] = $3 }
    }
    END {
      for (i = 1; i <= n; i++) {
        ch = order[i]
        printf "%s %d %d %d\n", ch, cpk[ch], cby[ch], cln[ch]
      }
    }
  ' "$1"
}

# nft 原生 ruleset → 归一化成 [pkts:bytes] -A CHAIN ... 形式，按表分文件
_nft_rules_for_ip() {
  local ip="$1" prefix="$2"
  local raw
  raw="$(sudo nft list ruleset 2>/dev/null || true)"
  [ -n "$raw" ] || return 1
  printf '%s\n' "$raw" | awk -v ip="$ip" -v prefix="$prefix" '
    function has_ip(s,   p, pre, post) {
      p = index(s, ip)
      while (p > 0) {
        pre = (p > 1) ? substr(s, p - 1, 1) : ""
        post = substr(s, p + length(ip), 1)
        if (pre !~ /^[0-9.]$/ && post !~ /^[0-9.]$/) return 1
        s = substr(s, p + length(ip))
        p = index(s, ip)
      }
      return 0
    }
    /^table[ \t]+/ { tbl = $3; next }
    /^[ \t]*chain[ \t]+/ {
      line = $0
      sub(/^[ \t]*chain[ \t]+/, "", line)
      sub(/[ \t]*\{.*$/, "", line)
      ch = line
      next
    }
    {
      if (tbl == "" || ch == "") next
      if (!has_ip($0)) next
      pk = 0; by = 0
      if (match($0, /counter packets [0-9]+ bytes [0-9]+/)) {
        seg = substr($0, RSTART, RLENGTH)
        split(seg, a, " ")
        pk = a[3] + 0
        by = a[5] + 0
      }
      out = prefix ".nft." tbl
      printf "[%d:%d] -A %s %s\n", pk, by, ch, $0 > out
      files[out] = 1
    }
    END { for (f in files) close(f) }
  '
  : > "${prefix}.nft.index"
  local f tbl
  for f in "${prefix}".nft.*; do
    [ -f "$f" ] || continue
    case "$f" in *.index) continue ;; esac
    tbl="${f##*.nft.}"
    if [ -s "$f" ]; then
      printf 'nft %s hit %s\n' "$tbl" "$f" >> "${prefix}.nft.index"
    else
      printf 'nft %s empty %s\n' "$tbl" "$f" >> "${prefix}.nft.index"
    fi
  done
  [ -s "${prefix}.nft.index" ]
}

# 快照：遍历「源 × 表」，命中则写快照文件并在 index 里登记；返回 0=至少一个组合命中
snapshot_rule_counters() {
  local ip="$1" prefix="$2"
  local s t raw out
  rm -f "${prefix}.index"
  : > "${prefix}.index"
  local hit=0
  for s in $COUNTER_SOURCES; do
    command -v "$s" >/dev/null 2>&1 || continue
    for t in $COUNTER_TABLES; do
      raw="$(sudo "$s" -c -t "$t" 2>/dev/null || true)"
      [ -n "$raw" ] || continue
      out="${prefix}.${s}.${t}"
      printf '%s\n' "$raw" | _iptables_rules_for_ip "$ip" > "$out"
      if [ -s "$out" ]; then
        hit=1
        printf '%s %s hit %s\n' "$s" "$t" "$out" >> "${prefix}.index"
      else
        printf '%s %s empty %s\n' "$s" "$t" "$out" >> "${prefix}.index"
      fi
    done
  done
  # iptables 系三源全空才回退 nft 原生（避免与 iptables 系重复计数同一 ruleset）
  if [ "$hit" -eq 0 ] && command -v nft >/dev/null 2>&1; then
    if _nft_rules_for_ip "$ip" "$prefix"; then
      local nsrc ntbl nstatus nfile
      while read -r nsrc ntbl nstatus nfile; do
        [ -n "$nsrc" ] || continue
        [ "$nstatus" = "hit" ] && hit=1
        printf '%s %s %s %s\n' "$nsrc" "$ntbl" "$nstatus" "$nfile" >> "${prefix}.index"
      done < "${prefix}.nft.index"
    fi
  fi
  [ "$hit" -eq 1 ]
}

# 读取某次快照的归一化行： "source table chain pkts bytes lines"
_collect_counter_rows() {
  local prefix="$1"
  local index_f="${prefix}.index"
  [ -s "$index_f" ] || return 0
  local src tbl status file chain pk by ln
  while read -r src tbl status file; do
    [ "$status" = "hit" ] || continue
    [ -f "$file" ] || continue
    while read -r chain pk by ln; do
      [ -n "$chain" ] || continue
      printf '%s %s %s %s %s %s\n' "$src" "$tbl" "$chain" "$pk" "$by" "$ln"
    done < <(_aggregate_counter_rows "$file")
  done < "$index_f"
}

# 在归一化行里查某个 (source, table, chain) 的 pkts/bytes；查不到返回 1
_lookup_counter_row() {
  local rows="$1" src="$2" tbl="$3" chain="$4"
  local s t c p b _l
  while read -r s t c p b _l; do
    [ -n "$s" ] || continue
    if [ "$s" = "$src" ] && [ "$t" = "$tbl" ] && [ "$c" = "$chain" ]; then
      printf '%s %s' "$p" "$b"
      return 0
    fi
  done <<< "$rows"
  return 1
}

# 输出计数器聚合；label 取 BEFORE / AFTER，view 取 host / pod
emit_rule_counters() {
  local ip="$1" prefix="$2" label="$3" view="$4"
  local rows
  rows="$(_collect_counter_rows "$prefix")"
  if [ -z "$rows" ]; then
    echo "RULE_COUNTER_${label} ip=${ip} view=${view} pkts=- bytes=- lines=0 status=not_found"
    return 0
  fi
  local primary_key="" first_combo="" chain_picked=0
  local src tbl chain pk by ln
  while read -r src tbl chain pk by ln; do
    [ -n "$src" ] || continue
    if [ -z "$primary_key" ]; then
      primary_key="${src}|${tbl}|${chain}"
      first_combo="${src}|${tbl}"
    elif [ "${src}|${tbl}" = "$first_combo" ] && [ "$chain" = "KUBE-SERVICES" ] && [ "$chain_picked" -eq 0 ]; then
      primary_key="${src}|${tbl}|${chain}"
      chain_picked=1
    fi
  done <<< "$rows"
  while read -r src tbl chain pk by ln; do
    [ -n "$src" ] || continue
    local primary=0
    if [ "${src}|${tbl}|${chain}" = "$primary_key" ]; then
      primary=1
    fi
    echo "RULE_COUNTER_${label} ip=${ip} view=${view} source=${src} table=${tbl} chain=${chain} pkts=${pk} bytes=${by} lines=${ln} primary=${primary}"
  done <<< "$rows"
}

# 输出 BEFORE/AFTER 增量（单独成函数，便于本地自测）
emit_rule_counter_delta() {
  local ip="$1" bprefix="$2" aprefix="$3" view="$4"
  local brows arows
  brows="$(_collect_counter_rows "$bprefix")"
  arows="$(_collect_counter_rows "$aprefix")"
  if [ -z "$brows" ] || [ -z "$arows" ]; then
    echo "RULE_COUNTER_DELTA ip=${ip} view=${view} pkts=- bytes=- status=counter_unavailable"
    return 0
  fi
  local primary_key="" first_combo="" chain_picked=0
  local bsrc btbl bchain bpk bby _bln
  while read -r bsrc btbl bchain bpk bby _bln; do
    [ -n "$bsrc" ] || continue
    if [ -z "$primary_key" ]; then
      primary_key="${bsrc}|${btbl}|${bchain}"
      first_combo="${bsrc}|${btbl}"
    elif [ "${bsrc}|${btbl}" = "$first_combo" ] && [ "$bchain" = "KUBE-SERVICES" ] && [ "$chain_picked" -eq 0 ]; then
      primary_key="${bsrc}|${btbl}|${bchain}"
      chain_picked=1
    fi
  done <<< "$brows"
  local any=0 missing=0 apk_aby="" apk aby primary
  while read -r bsrc btbl bchain bpk bby _bln; do
    [ -n "$bsrc" ] || continue
    if ! apk_aby="$(_lookup_counter_row "$arows" "$bsrc" "$btbl" "$bchain")"; then
      echo "RULE_COUNTER_DELTA ip=${ip} view=${view} source=${bsrc} table=${btbl} chain=${bchain} pkts=- bytes=- status=counter_missing_after"
      missing=1
      continue
    fi
    apk="${apk_aby%% *}"
    aby="${apk_aby##* }"
    primary=0
    if [ "${bsrc}|${btbl}|${bchain}" = "$primary_key" ]; then
      primary=1
    fi
    echo "RULE_COUNTER_DELTA ip=${ip} view=${view} source=${bsrc} table=${btbl} chain=${bchain} pkts=$((apk - bpk)) bytes=$((aby - bby)) primary=${primary}"
    any=1
  done <<< "$brows"
  if [ "$any" -eq 0 ]; then
    echo "RULE_COUNTER_DELTA ip=${ip} view=${view} pkts=- bytes=- status=counter_unavailable"
  elif [ "$missing" -eq 1 ]; then
    echo "RULE_COUNTER_DELTA ip=${ip} view=${view} status=partial_mismatch note=部分规则在 after 快照中缺失"
  fi
}
# END_COUNTER_FUNCTIONS

# ────────────────────────────────────────────────────────────────────────────
# 盲区 (c) 组件级对照臂：FORWARD 链全表取证钩子
#
# 为什么需要它：上一轮只取到「含目标 Service IP 的规则」及其计数器增量，取不到
#   ① filter 表的**全量**规则与链内先后顺序；② nat 表整体结构；③ 原生 nft ruleset；
#   ⇒ 「Pod 源 SYN 到底被哪条规则处理」这件事至今没有直证。
#   本钩子在探针窗口前后各取一次**全表快照（带计数器）**，供仓外分析脚本按
#   PREREG §6 E0–E7 逐字判定。
#
# 契约：
#   · 探针只读；钩子失败不阻断探针（显式打 DIAG_HOOK_FAILED / DIAG_HOOK_UNAVAILABLE）。
#   · 标签：host_before_<target> / host_after_<target> / pod_before_<target> /
#     pod_after_<target>（PREREG §7）。
# 环境变量：
#   K3S_DIAG_ENABLED  1=启用全表快照钩子（默认 0；实验臂的 workflow 显式置 1）
#   K3S_DIAG_DIR      可选落盘目录（不设则只进 stdout / job 日志）
# ────────────────────────────────────────────────────────────────────────────
# BEGIN_FORWARD_CHAIN_DIAG_HOOK
K3S_DIAG_ENABLED="${K3S_DIAG_ENABLED:-0}"
K3S_DIAG_DIR="${K3S_DIAG_DIR:-}"

diag_snapshot() {
  local label="$1" ip="$2"
  if [ "$K3S_DIAG_ENABLED" != "1" ]; then
    return 0
  fi
  local script="${SCRIPT_DIR}/k3s-forward-chain-diag.sh"
  if [ ! -f "$script" ]; then
    echo "DIAG_HOOK_UNAVAILABLE reason=script_missing path=${script}"
    return 0
  fi
  if ! K3S_DIAG_DIR="$K3S_DIAG_DIR" bash "$script" snapshot "$label" "$ip"; then
    echo "DIAG_HOOK_FAILED label=${label} reason=nonzero_exit"
  fi
}
# END_FORWARD_CHAIN_DIAG_HOOK

# 启动抓包；输出 PID 到全局 CAP_PID
CAP_PID=""
start_capture() {
  local scope="$1" filt="$2" out="$3"
  if ! command -v tcpdump >/dev/null 2>&1; then
    echo "ICMP_CAPTURE_UNAVAILABLE scope=${scope} reason=tcpdump_missing"
    CAP_PID=""
    return 1
  fi
  sudo timeout "$CAP_TTL_S" tcpdump -i any -n -l -U "$filt" > "$out" 2>&1 &
  CAP_PID=$!
  echo "ICMP_CAPTURE_BEGIN scope=${scope} ttl_s=${CAP_TTL_S} filter=${filt}"
  return 0
}

# 等待抓包结束并输出统计
finish_capture() {
  local scope="$1" pid="$2" f="$3" total icm syn
  if [ -z "$pid" ]; then
    return 0
  fi
  wait "$pid" 2>/dev/null || true
  echo "ICMP_CAPTURE_END scope=${scope}"
  if [ ! -f "$f" ]; then
    echo "ICMP_CAPTURE_SUMMARY scope=${scope} total_lines=- icmp_lines=- syn_lines=- status=file_missing"
    return 0
  fi
  total="$(wc -l < "$f" | tr -d ' ')"
  icm="$(grep -ci 'icmp' "$f" || true)"
  syn="$(grep -c 'Flags \[S\]' "$f" || true)"
  echo "ICMP_CAPTURE_SUMMARY scope=${scope} total_lines=${total} icmp_lines=${icm} syn_lines=${syn}"
  head -40 "$f" | while IFS= read -r line; do
    echo "ICMP_CAPTURE_LINE scope=${scope} raw=${line}"
  done
}

# ────────────────────────────────────────────────────────────────────────────
# A. Pod 网络命名空间内的规则（预期为空；空=确认性证据）
# ────────────────────────────────────────────────────────────────────────────
KE_NSENTER_ARGS=""
KE_POD_IP=""
for app in knowledge-engine infra-orchestrator; do
  pod="$(kubectl -n "$NS" get pod -l "app=$app" -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true)"
  if [ -z "$pod" ]; then
    echo "POD_NETNS_UNRESOLVED pod=${app} reason=pod_not_found"
    continue
  fi
  pip="$(kubectl -n "$NS" get pod "$pod" -o jsonpath='{.status.podIP}' 2>/dev/null || true)"
  # 取 pid + 进 netns 的入口逐个尝试，每种入口单独记录 mode= 与失败原因。
  # 入口顺序：容器 pid(jsonpath) → sandbox pid(crictl) → netns 路径 → /proc 软链。
  _resolve_pod_netns "$NS" "$app" "$pod" "$pip" "${CAP_DIR}/netns_pid_err_${app}.txt"
  if [ -z "$NSENTER_ARGS_STR" ]; then
    echo "POD_NETNS_UNRESOLVED pod=${app} pod_name=${pod} pid=${NSENTER_PID} mode=${NSENTER_MODE} reason=no_netns_entry"
    continue
  fi
  echo "POD_NETNS_POD pod=${app} pod_name=${pod} ip=${pip:-none} pid=${NSENTER_PID} mode=${NSENTER_MODE} pid_source=${NSENTER_PID_SOURCE}"
  if [ "$app" = "knowledge-engine" ]; then
    KE_NSENTER_ARGS="$NSENTER_ARGS_STR"
    KE_POD_IP="$pip"
  fi
  for source in "${NETNS_DUMP_SOURCES[@]}"; do
    errf="${CAP_DIR}/netns_err_${app}_$(printf '%s' "$source" | tr ' ' '_').txt"
    _netns_dump_source "$app" "$pod" "$NSENTER_MODE" "$source" "$CTRL_IP" "$errf"
  done
done

# ────────────────────────────────────────────────────────────────────────────
# 目标清单
# ────────────────────────────────────────────────────────────────────────────
targets=""
add_target() {
  name="$1"
  port="$2"
  ip="$(kubectl -n "$NS" get svc "$name" -o jsonpath='{.spec.clusterIP}' 2>/dev/null || true)"
  if [ -z "$ip" ] || [ "$ip" = "None" ]; then
    echo "SKIP_TARGET name=${name} reason=service_not_found"
    return 0
  fi
  subsets="$(kubectl -n "$NS" get endpoints "$name" -o jsonpath='{.subsets}' 2>/dev/null || true)"
  echo "TARGET name=${name} ip=${ip} port=${port} endpoints_subsets=[${subsets}]"
  targets="${targets} ${name}:${ip}:${port}"
}

add_target probe-empty-svc 8080
add_target llm-gateway 8084
add_target infra-provider-cloud 8084
add_target infra-provider-private 8084
add_target catalog 8082

# Pod 视角用 knowledge-engine（链路2 的调用方之一，镜像自带 python3）
pod_name="$(kubectl -n "$NS" get pod -l app=knowledge-engine -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true)"
echo "POD_VIEW_TARGET pod=${pod_name:-none}"

first_target=1
for t in $targets; do
  name="${t%%:*}"
  rest="${t#*:}"
  ip="${rest%%:*}"
  port="${rest##*:}"
  echo "--- 探针 ${name} (${ip}:${port}) 宿主机视角 ---"
  # B. 宿主机视角计数器：探针前后各取一次快照，取差值
  # （v2 只在 Pod 视角分支里取快照 ⇒ 宿主机视角的包从未被计入；v3 两侧各取一次）
  # 盲区 (c)：全表快照放在计数器快照**外侧**，使取证窗口完整包住探测窗口。
  diag_snapshot "host_before_${name}" "$ip"
  snapshot_rule_counters "$ip" "$CAP_DIR/host_before_${name}" || true
  python3 "$PROBE_PY" "$ip" "$port" "$TIMEOUT_S" || true
  snapshot_rule_counters "$ip" "$CAP_DIR/host_after_${name}" || true
  diag_snapshot "host_after_${name}" "$ip"
  emit_rule_counters "$ip" "$CAP_DIR/host_before_${name}" BEFORE host
  emit_rule_counters "$ip" "$CAP_DIR/host_after_${name}" AFTER host
  emit_rule_counter_delta "$ip" "$CAP_DIR/host_before_${name}" "$CAP_DIR/host_after_${name}" host
  echo "--- 探针 ${name} (${ip}:${port}) Pod 内视角 ---"
  if [ -n "$pod_name" ]; then
    interp=""
    for cand in python3 python; do
      if kubectl -n "$NS" exec "$pod_name" -- sh -c "command -v ${cand}" >/dev/null 2>&1; then
        interp="$cand"
        break
      fi
    done
    if [ -n "$interp" ]; then
      # B. Pod 视角计数器：探针前后各取一次快照，取差值
      # 盲区 (c)：全表快照放在计数器快照外侧，窗口完整包住 Pod 视角探测。
      diag_snapshot "pod_before_${name}" "$ip"
      snapshot_rule_counters "$ip" "$CAP_DIR/pod_before_${name}" || true
      # C. 帧级抓包：仅对首个目标抓，避免重复占用时间
      host_pid=""
      podns_pid=""
      if [ "$first_target" -eq 1 ]; then
        if command -v tcpdump >/dev/null 2>&1; then
          start_capture host "icmp or host ${KE_POD_IP}" "$CAP_DIR/host.cap"
          host_pid="$CAP_PID"
          if [ -n "$KE_NSENTER_ARGS" ]; then
            # timeout 必须放在 nsenter 内侧：timeout 杀的是 nsenter 的话，
            # 内层 tcpdump 会变成孤儿进程继续抓，污染后续日志。
            sudo nsenter $KE_NSENTER_ARGS -- timeout "$CAP_TTL_S" tcpdump -i any -n -l -U "icmp" \
              > "$CAP_DIR/podns.cap" 2>&1 &
            podns_pid=$!
            echo "ICMP_CAPTURE_BEGIN scope=podns ttl_s=${CAP_TTL_S} filter=icmp"
          else
            echo "ICMP_CAPTURE_UNAVAILABLE scope=podns reason=pod_netns_unresolved"
          fi
        else
          echo "ICMP_CAPTURE_UNAVAILABLE scope=host reason=tcpdump_missing"
          echo "ICMP_CAPTURE_UNAVAILABLE scope=podns reason=tcpdump_missing"
        fi
      fi
      kubectl -n "$NS" exec -i "$pod_name" -- "$interp" - "$ip" "$port" "$TIMEOUT_S" \
        < "$PROBE_PY" || echo "POD_PROBE_FAILED pod=${pod_name}"
      if [ "$first_target" -eq 1 ]; then
        finish_capture host "$host_pid" "$CAP_DIR/host.cap"
        finish_capture podns "$podns_pid" "$CAP_DIR/podns.cap"
      fi
      snapshot_rule_counters "$ip" "$CAP_DIR/pod_after_${name}" || true
      diag_snapshot "pod_after_${name}" "$ip"
      emit_rule_counters "$ip" "$CAP_DIR/pod_before_${name}" BEFORE pod
      emit_rule_counters "$ip" "$CAP_DIR/pod_after_${name}" AFTER pod
      emit_rule_counter_delta "$ip" "$CAP_DIR/pod_before_${name}" "$CAP_DIR/pod_after_${name}" pod
    else
      echo "SKIP_POD_VIEW reason=no_python_in_pod"
    fi
  else
    echo "SKIP_POD_VIEW reason=no_knowledge_engine_pod"
  fi
  echo "--- kube-proxy 规则（${ip}）---"
  # 不能只看 iptables-save：k3s 新版 kube-proxy 可能跑 nftables 模式，
  # 此时 iptables-save 为空会造成「无规则 ⇒ DROP」的假阴性。四种来源全取。
  found=0
  for dump in "iptables-save" "iptables-legacy-save" "iptables-nft-save" "nft list ruleset"; do
    if command -v "${dump%% *}" >/dev/null 2>&1; then
      # 先把整段取回文本，再用 herestring 过滤（**无管道上游**）⇒ 无 SIGPIPE 面；
      # grep -F 读完整输入，不会提前退出把管道状态翻成 141。
      raw="$(sudo ${dump} 2>/dev/null || true)"
      out="$(grep -F "$ip" <<< "$raw" || true)"
      if [ -n "$out" ]; then
        found=1
        echo "RULE_HIT source=${dump} ip=${ip}"
        printf '%s\n' "$out" | sed -n '1,20p'
      fi
    fi
  done
  if [ "$found" -eq 0 ]; then
    echo "NO_RULE_FOUND ip=${ip} (iptables-save/legacy/nft/nftables 四源均未命中)"
  fi
  first_target=0
done

echo "=== Endpoints 快照（证明目标确实无端点）==="
kubectl -n "$NS" get endpoints -o wide 2>/dev/null || echo "ENDPOINTS_LIST_FAILED"
kubectl -n "$NS" get endpoints -o jsonpath='{range .items[*]}{.metadata.name}{" subsets="}{.subsets}{"\n"}{end}' 2>/dev/null || true

echo "=== kube-proxy 运行模式取证 ==="
kubectl -n kube-system get pods -l k8s-app=kube-proxy -o wide 2>/dev/null || echo "NO_KUBE_PROXY_POD"
# sed -n '1,20p' 会读完整个输入 ⇒ grep 不会因 head 提前退出而收 SIGPIPE(141)，
# 在 pipefail 下也不会把「取到了日志」误判成 NO_KUBE_PROXY_MODE_LOG。
kubectl -n kube-system logs -l k8s-app=kube-proxy --tail=200 2>/dev/null \
  | grep -iE "proxy mode|iptables|nftables|Using" | sed -n '1,20p' \
  || echo "NO_KUBE_PROXY_MODE_LOG"

echo "=== 探针结束 ==="
exit 0
