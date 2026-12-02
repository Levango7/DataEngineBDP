#!/usr/bin/env bash
# 本地夹具自测 + 变异对照：验证 A 通道（Pod netns 取规则）的结果标注与失败归因
#
# 背景（2026-11-30，CI job 141420632570）：
#   POD_NETNS_POD pod=knowledge-engine ... pid=none mode=netns_path
#   POD_NETNS_DUMP_FAILED pod=knowledge-engine source=iptables-save reason=empty_or_error stderr=none
#   （8 个 Pod × 4 个取表源全部如此）
#   真 k3s v1.36.6+k3s1 上复刻实测：Pod netns 内四源 stdout=0B / stderr=0B / exit=0
#   ⇒ 旧实现把「真空 netns」误标成「取表失败」，且用 `|| true` 丢掉退出码，
#     导致「预期为空」与「真取不到」不可区分。
#
# 用法:
#   bash scripts/selftest_probe_netns_channel.sh
#
# 断言（全部通过才 exit 0）:
#   N1  取 pid 入口①：jsonpath 给出 pid ⇒ mode=pid_jsonpath
#   N2  取 pid 入口②：jsonpath 字段不存在（kubectl 退出 0、stderr 空）⇒ 走
#       sandbox pid ⇒ mode=sandbox_pid；证据行显式写 status=field_absent
#   N3  取 pid 入口③：前两个都没有 ⇒ 扫 netns 路径 ⇒ mode=netns_path
#   N4  四种入口都失败 ⇒ mode=none（调用方据此打 POD_NETNS_UNRESOLVED）
#   N5  真空 netns（exit=0、stdout 空）⇒ POD_NETNS_EMPTY，**不是** DUMP_FAILED
#   N6  工具真失败（stderr + 非零退出码）⇒ stderr / exit code 都被保留
#       （「stderr 被丢弃」回归用例）
#   N7  退出码 127 ⇒ reason=command_not_found
#   N8  退出码 126 / Permission denied ⇒ reason=permission_denied
#   N9  xtables 锁竞争 ⇒ reason=lock_contention
#   N10 netns 路径不存在 ⇒ reason=netns_missing
#   N11 取表工具不存在 ⇒ POD_NETNS_TOOL_UNAVAILABLE reason=command_not_found
#   N12 大载荷（≥128KiB）命中判定 ⇒ 仍报 RULE_HIT（SIGPIPE 回归）
#   N13 IP 边界：找 10.42.0.19 不得命中 10.42.0.190
#   N14 变异对照：把「空 ⇒ EMPTY」改回旧实现的「空 ⇒ DUMP_FAILED」后必须转红
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_UNDER_TEST="${SCRIPT_DIR}/probe-endpointless-service.sh"

PASS=0
FAIL=0

TMPROOT="$(mktemp -d "${TMPDIR:-/tmp}/probe-netns-selftest-XXXXXX")"
cleanup() {
  rm -rf "$TMPROOT"
}
trap cleanup EXIT

mkdir -p "$TMPROOT/bin" "$TMPROOT/netns" "$TMPROOT/proc/1234/ns" "$TMPROOT/work"
export TMPROOT

# ── 断言工具 ──────────────────────────────────────────────────────────────
assert_contains() {
  local desc="$1" haystack="$2" needle="$3"
  case "$haystack" in
    *"$needle"*)
      PASS=$((PASS + 1))
      echo "PASS  $desc"
      ;;
    *)
      FAIL=$((FAIL + 1))
      echo "FAIL  $desc"
      echo "      期望包含: $needle"
      printf '%s\n' "$haystack" | sed 's/^/      实际: /'
      ;;
  esac
}

assert_not_contains() {
  local desc="$1" haystack="$2" needle="$3"
  case "$haystack" in
    *"$needle"*)
      FAIL=$((FAIL + 1))
      echo "FAIL  $desc"
      echo "      不应包含: $needle"
      printf '%s\n' "$haystack" | sed 's/^/      实际: /'
      ;;
    *)
      PASS=$((PASS + 1))
      echo "PASS  $desc"
      ;;
  esac
}

assert_eq() {
  local desc="$1" expected="$2" actual="$3"
  if [ "$expected" = "$actual" ]; then
    PASS=$((PASS + 1))
    echo "PASS  $desc (= $actual)"
  else
    FAIL=$((FAIL + 1))
    echo "FAIL  $desc 期望=$expected 实际=$actual"
  fi
}

# ── 假命令 ────────────────────────────────────────────────────────────────
cat > "$TMPROOT/bin/sudo" <<'EOF'
#!/usr/bin/env bash
exec "$@"
EOF

# nsenter 桩：跳过 nsenter 自身参数，执行 "--" 之后的命令。
#   ip -4 addr show ⇒ 打印 FAKE_ADDR_OUTPUT（模拟某个 netns 的地址表）
#   true             ⇒ exit 0（模拟「能进入该 netns」）
cat > "$TMPROOT/bin/nsenter" <<'EOF'
#!/usr/bin/env bash
while [ $# -gt 0 ]; do
  case "$1" in
    --) shift; break ;;
    *) shift ;;
  esac
done
case "${1:-}" in
  true) exit 0 ;;
  ip)
    if [ "${2:-}" = "-4" ]; then
      printf '%s\n' "${FAKE_ADDR_OUTPUT:-}"
      exit "${FAKE_ADDR_EXIT:-0}"
    fi
    ;;
esac
exec "$@"
EOF

# kubectl 桩：按 jsonpath 模板分别应答
cat > "$TMPROOT/bin/kubectl" <<'EOF'
#!/usr/bin/env bash
tpl=""
for a in "$@"; do
  case "$a" in
    jsonpath=*) tpl="${a#jsonpath=}" ;;
  esac
done
case "$tpl" in
  *containerStatuses*)
    # 真实 CRI 的 ContainerStatus 没有 pid 字段 ⇒ 默认输出空、退出码 0、stderr 空
    printf '%s' "${FAKE_JSONPATH_PID:-}"
    [ -n "${FAKE_JSONPATH_PID:-}" ] || printf ' '
    exit "${FAKE_JSONPATH_EXIT:-0}"
    ;;
  *.status.podIP)
    printf '%s' "${FAKE_POD_IP:-10.42.0.19}"
    exit 0
    ;;
  *metadata.name*)
    printf '%s' "${FAKE_POD_NAME:-probe-pod-1}"
    exit 0
    ;;
esac
exit 0
EOF

# crictl 桩
cat > "$TMPROOT/bin/crictl" <<'EOF'
#!/usr/bin/env bash
cmd="${1:-}"
case "$cmd" in
  pods)
    if [ "${FAKE_CRI_PODS:-yes}" = "yes" ]; then
      printf 'POD ID              CREATED       STATE       NAME          NAMESPACE\n'
      printf '%-20s %-14s %-12s %-14s %s\n' "${FAKE_SANDBOX_ID:-sandbox123}" "1 second ago" "Ready" "${FAKE_POD_NAME:-probe-pod-1}" "default"
    fi
    exit 0
    ;;
  inspectp)
    printf '{\n  "status": { "id": "%s" },\n  "info": {\n    "pid": %s,\n    "processStatus": "running"\n  }\n}\n' \
      "${FAKE_SANDBOX_ID:-sandbox123}" "${FAKE_SANDBOX_PID:-4242}"
    exit 0
    ;;
esac
exit 0
EOF

# iptables-save / nft 桩：行为由 FAKE_DUMP_* 控制
for fake_name in iptables-save iptables-legacy-save iptables-nft-save nft; do
  cat > "$TMPROOT/bin/$fake_name" <<'EOF'
#!/usr/bin/env bash
if [ "${FAKE_DUMP_MODE:-empty}" = "empty" ]; then
  exit 0
fi
if [ "${FAKE_DUMP_MODE:-empty}" = "error" ]; then
  printf '%s\n' "${FAKE_DUMP_STDERR:-iptables: fatal error}" >&2
  exit "${FAKE_DUMP_EXIT:-1}"
fi
if [ "${FAKE_DUMP_MODE:-empty}" = "rules" ]; then
  printf '%s\n' "${FAKE_DUMP_RULES:-}"
  exit 0
fi
if [ "${FAKE_DUMP_MODE:-empty}" = "large" ]; then
  # needle 在首行，填充到 ≥128KiB ⇒ 旧实现 `printf | grep -q` 会翻成 SIGPIPE(141)
  printf '10.43.161.18/32\n'
  head -c "${FAKE_DUMP_PAD:-131072}" /dev/zero | tr '\0' 'X'
  printf '\n'
  exit 0
fi
exit 0
EOF
done

chmod +x "$TMPROOT/bin/"*

export PATH="$TMPROOT/bin:$PATH"
export NETNS_DIR="$TMPROOT/netns"
export PROC_DIR="$TMPROOT/proc"
export FAKE_POD_IP="10.42.0.19"
export FAKE_POD_NAME="probe-pod-1"

# ── 抽取被测函数 ──────────────────────────────────────────────────────────
if [ ! -f "$SCRIPT_UNDER_TEST" ]; then
  echo "FATAL 找不到被测脚本: $SCRIPT_UNDER_TEST"
  exit 2
fi
sed -n '/^# BEGIN_NETNS_CHANNEL_FUNCTIONS$/,/^# END_NETNS_CHANNEL_FUNCTIONS$/p' "$SCRIPT_UNDER_TEST" \
  | sed '1d;$d' > "$TMPROOT/functions_new.sh"
if [ ! -s "$TMPROOT/functions_new.sh" ]; then
  echo "FATAL 未能从被测脚本抽取 BEGIN/END_NETNS_CHANNEL_FUNCTIONS 段（抽取契约被破坏？）"
  exit 2
fi
# shellcheck disable=SC1090
. "$TMPROOT/functions_new.sh"

# netns 路径夹具：/var/run/netns 桩目录下的假 netns 文件
: > "$TMPROOT/netns/cni-fake-1"

echo "=== N1 取 pid 入口①：jsonpath 给出 pid ⇒ mode=pid_jsonpath ==="
FAKE_JSONPATH_PID="31337" FAKE_CRI_PODS="no" FAKE_ADDR_OUTPUT="    inet 10.42.0.19/16 scope global eth0" \
  bash -c '
    . "$1/functions_new.sh"
    export NETNS_DIR="$1/netns" PROC_DIR="$1/proc"
    _resolve_pod_netns default app1 probe-pod-1 10.42.0.19 "$1/work/piderr.txt"
    echo "NSENTER_MODE=$NSENTER_MODE NSENTER_PID=$NSENTER_PID SOURCE=$NSENTER_PID_SOURCE"
  ' _ "$TMPROOT" > "$TMPROOT/work/n1.txt" 2>&1
sed 's/^/      /' "$TMPROOT/work/n1.txt"
assert_contains "N1 mode=pid_jsonpath" "$(cat "$TMPROOT/work/n1.txt")" "NSENTER_MODE=pid_jsonpath"
assert_contains "N1 证据行 status=ok" "$(cat "$TMPROOT/work/n1.txt")" "source=jsonpath state.running.pid status=ok pid=31337"

echo "=== N2 取 pid 入口②：jsonpath 字段不存在 ⇒ sandbox pid ==="
FAKE_JSONPATH_PID="" FAKE_CRI_PODS="yes" FAKE_SANDBOX_PID="4242" \
  bash -c '
    . "$1/functions_new.sh"
    export NETNS_DIR="$1/netns" PROC_DIR="$1/proc"
    _resolve_pod_netns default app1 probe-pod-1 10.42.0.19 "$1/work/piderr.txt"
    echo "NSENTER_MODE=$NSENTER_MODE NSENTER_PID=$NSENTER_PID SOURCE=$NSENTER_PID_SOURCE"
  ' _ "$TMPROOT" > "$TMPROOT/work/n2.txt" 2>&1
sed 's/^/      /' "$TMPROOT/work/n2.txt"
assert_contains "N2 jsonpath 证据行写明 field_absent" "$(cat "$TMPROOT/work/n2.txt")" "status=field_absent"
assert_contains "N2 mode=sandbox_pid" "$(cat "$TMPROOT/work/n2.txt")" "NSENTER_MODE=sandbox_pid"
assert_contains "N2 sandbox pid 正确" "$(cat "$TMPROOT/work/n2.txt")" "NSENTER_PID=4242"

echo "=== N3 取 pid 入口③：前两个都没有 ⇒ netns 路径 ==="
FAKE_JSONPATH_PID="" FAKE_CRI_PODS="no" FAKE_ADDR_OUTPUT="    inet 10.42.0.19/16 scope global eth0" \
  bash -c '
    . "$1/functions_new.sh"
    export NETNS_DIR="$1/netns" PROC_DIR="$1/proc"
    _resolve_pod_netns default app1 probe-pod-1 10.42.0.19 "$1/work/piderr.txt"
    echo "NSENTER_MODE=$NSENTER_MODE SOURCE=$NSENTER_PID_SOURCE"
  ' _ "$TMPROOT" > "$TMPROOT/work/n3.txt" 2>&1
sed 's/^/      /' "$TMPROOT/work/n3.txt"
assert_contains "N3 mode=netns_path" "$(cat "$TMPROOT/work/n3.txt")" "NSENTER_MODE=netns_path"
assert_contains "N3 记录命中的 netns 路径" "$(cat "$TMPROOT/work/n3.txt")" "source=netns_path status=ok netns=$TMPROOT/netns/cni-fake-1"

echo "=== N4 四种入口都失败 ⇒ mode=none ==="
FAKE_JSONPATH_PID="" FAKE_CRI_PODS="no" FAKE_ADDR_OUTPUT="    inet 10.42.99.99/16 scope global eth0" \
  bash -c '
    . "$1/functions_new.sh"
    export NETNS_DIR="$1/netns" PROC_DIR="$1/proc"
    _resolve_pod_netns default app1 probe-pod-1 10.42.0.19 "$1/work/piderr.txt"
    echo "NSENTER_MODE=$NSENTER_MODE NSENTER_ARGS_STR=[$NSENTER_ARGS_STR]"
  ' _ "$TMPROOT" > "$TMPROOT/work/n4.txt" 2>&1
sed 's/^/      /' "$TMPROOT/work/n4.txt"
assert_contains "N4 mode=none" "$(cat "$TMPROOT/work/n4.txt")" "NSENTER_MODE=none"
assert_contains "N4 无可用入口" "$(cat "$TMPROOT/work/n4.txt")" "NSENTER_ARGS_STR=[]"

echo "=== N5 真空 netns（exit=0、stdout 空）⇒ POD_NETNS_EMPTY ==="
NSENTER_ARGS=("--net=/fake/netns"); NSENTER_MODE="netns_path"
FAKE_DUMP_MODE="empty" \
  bash -c '
    . "$1/functions_new.sh"
    NSENTER_ARGS=(--net=/fake/netns); NSENTER_MODE="netns_path"
    _netns_dump_source app1 probe-pod-1 netns_path iptables-save 10.43.161.18 "$1/work/err.txt"
  ' _ "$TMPROOT" > "$TMPROOT/work/n5.txt" 2>&1
sed 's/^/      /' "$TMPROOT/work/n5.txt"
assert_contains "N5 标成 POD_NETNS_EMPTY" "$(cat "$TMPROOT/work/n5.txt")" "POD_NETNS_EMPTY pod=app1 source=iptables-save mode=netns_path exit=0"
assert_not_contains "N5 不得再出现 empty_or_error" "$(cat "$TMPROOT/work/n5.txt")" "empty_or_error"
assert_not_contains "N5 不得误报 DUMP_FAILED" "$(cat "$TMPROOT/work/n5.txt")" "POD_NETNS_DUMP_FAILED"

echo "=== N6 工具真失败：stderr + 退出码都必须保留（stderr 被丢弃回归） ==="
FAKE_DUMP_MODE="error" FAKE_DUMP_STDERR="iptables: Permission denied (you must be root)" FAKE_DUMP_EXIT="3" \
  bash -c '
    . "$1/functions_new.sh"
    NSENTER_ARGS=(--net=/fake/netns); NSENTER_MODE="netns_path"
    _netns_dump_source app1 probe-pod-1 netns_path iptables-save 10.43.161.18 "$1/work/err.txt"
  ' _ "$TMPROOT" > "$TMPROOT/work/n6.txt" 2>&1
sed 's/^/      /' "$TMPROOT/work/n6.txt"
assert_contains "N6 保留 stderr 原文" "$(cat "$TMPROOT/work/n6.txt")" "stderr=iptables: Permission denied (you must be root)"
assert_contains "N6 保留退出码" "$(cat "$TMPROOT/work/n6.txt")" "exit=3"
assert_contains "N6 归因到 permission_denied" "$(cat "$TMPROOT/work/n6.txt")" "reason=permission_denied"

echo "=== N7 退出码 127 ⇒ command_not_found ==="
FAKE_DUMP_MODE="error" FAKE_DUMP_STDERR="sudo: nsenter: command not found" FAKE_DUMP_EXIT="127" \
  bash -c '
    . "$1/functions_new.sh"
    NSENTER_ARGS=(--net=/fake/netns); NSENTER_MODE="netns_path"
    _netns_dump_source app1 probe-pod-1 netns_path iptables-save 10.43.161.18 "$1/work/err.txt"
  ' _ "$TMPROOT" > "$TMPROOT/work/n7.txt" 2>&1
assert_contains "N7 reason=command_not_found" "$(cat "$TMPROOT/work/n7.txt")" "reason=command_not_found"

echo "=== N8 退出码 126 ⇒ permission_denied ==="
FAKE_DUMP_MODE="error" FAKE_DUMP_STDERR="nsenter: cannot open /var/run/netns/x: Permission denied" FAKE_DUMP_EXIT="126" \
  bash -c '
    . "$1/functions_new.sh"
    NSENTER_ARGS=(--net=/fake/netns); NSENTER_MODE="netns_path"
    _netns_dump_source app1 probe-pod-1 netns_path iptables-save 10.43.161.18 "$1/work/err.txt"
  ' _ "$TMPROOT" > "$TMPROOT/work/n8.txt" 2>&1
assert_contains "N8 reason=permission_denied" "$(cat "$TMPROOT/work/n8.txt")" "reason=permission_denied"

echo "=== N9 xtables 锁竞争 ⇒ lock_contention ==="
FAKE_DUMP_MODE="error" FAKE_DUMP_STDERR="Another app is currently holding the xtables lock" FAKE_DUMP_EXIT="4" \
  bash -c '
    . "$1/functions_new.sh"
    NSENTER_ARGS=(--net=/fake/netns); NSENTER_MODE="netns_path"
    _netns_dump_source app1 probe-pod-1 netns_path iptables-save 10.43.161.18 "$1/work/err.txt"
  ' _ "$TMPROOT" > "$TMPROOT/work/n9.txt" 2>&1
assert_contains "N9 reason=lock_contention" "$(cat "$TMPROOT/work/n9.txt")" "reason=lock_contention"

echo "=== N10 netns 路径不存在 ⇒ netns_missing ==="
FAKE_DUMP_MODE="error" FAKE_DUMP_STDERR="nsenter: cannot open '/var/run/netns/gone': No such file or directory" FAKE_DUMP_EXIT="1" \
  bash -c '
    . "$1/functions_new.sh"
    NSENTER_ARGS=(--net=/fake/netns); NSENTER_MODE="netns_path"
    _netns_dump_source app1 probe-pod-1 netns_path iptables-save 10.43.161.18 "$1/work/err.txt"
  ' _ "$TMPROOT" > "$TMPROOT/work/n10.txt" 2>&1
assert_contains "N10 reason=netns_missing" "$(cat "$TMPROOT/work/n10.txt")" "reason=netns_missing"

echo "=== N11 取表工具不存在 ⇒ POD_NETNS_TOOL_UNAVAILABLE ==="
bash -c '
  . "$1/functions_new.sh"
  NSENTER_ARGS=(--net=/fake/netns); NSENTER_MODE="netns_path"
  _netns_dump_source app1 probe-pod-1 netns_path definitely-not-installed-tool 10.43.161.18 "$1/work/err.txt"
' _ "$TMPROOT" > "$TMPROOT/work/n11.txt" 2>&1
assert_contains "N11 工具缺失有独立标记" "$(cat "$TMPROOT/work/n11.txt")" "POD_NETNS_TOOL_UNAVAILABLE pod=app1 source=definitely-not-installed-tool mode=netns_path reason=command_not_found"

echo "=== N12 大载荷（≥128KiB）命中判定 ⇒ 仍报 RULE_HIT（SIGPIPE 回归） ==="
FAKE_DUMP_MODE="large" FAKE_DUMP_PAD=131072 \
  bash -c '
    . "$1/functions_new.sh"
    NSENTER_ARGS=(--net=/fake/netns); NSENTER_MODE="netns_path"
    _netns_dump_source app1 probe-pod-1 netns_path iptables-save 10.43.161.18 "$1/work/err.txt"
  ' _ "$TMPROOT" > "$TMPROOT/work/n12.txt" 2>&1
assert_contains "N12 大载荷仍判命中" "$(cat "$TMPROOT/work/n12.txt")" "POD_NETNS_RULE_HIT pod=app1 ip=10.43.161.18 source=iptables-save mode=netns_path"

echo "=== N13 IP 边界：找 10.42.0.19 不得命中 10.42.0.190 ==="
FAKE_JSONPATH_PID="" FAKE_CRI_PODS="no" FAKE_ADDR_OUTPUT="    inet 10.42.0.190/16 scope global eth0" \
  bash -c '
    . "$1/functions_new.sh"
    export NETNS_DIR="$1/netns" PROC_DIR="$1/proc"
    _resolve_pod_netns default app1 probe-pod-1 10.42.0.19 "$1/work/piderr.txt"
    echo "NSENTER_MODE=$NSENTER_MODE"
  ' _ "$TMPROOT" > "$TMPROOT/work/n13.txt" 2>&1
assert_contains "N13 近似 IP 不得被误命中" "$(cat "$TMPROOT/work/n13.txt")" "NSENTER_MODE=none"

echo "=== N14 变异对照：把「空 ⇒ EMPTY」改回旧实现 ⇒ 必须转红 ==="
# 旧实现：stdout 为空 ⇒ POD_NETNS_DUMP_FAILED reason=empty_or_error
sed 's|POD_NETNS_EMPTY pod=|POD_NETNS_DUMP_FAILED pod=|; s|note=netns 内无 netfilter 规则；kube-proxy 规则位于 host netns，空结果属预期|reason=empty_or_error|' \
  "$TMPROOT/functions_new.sh" > "$TMPROOT/functions_mutant.sh"
if ! grep -q 'POD_NETNS_DUMP_FAILED' "$TMPROOT/functions_mutant.sh"; then
  echo "FATAL 变异未生效：无法构造旧行为的 mutant"
  exit 2
fi
FAKE_DUMP_MODE="empty" \
  bash -c '
    . "$1/functions_mutant.sh"
    NSENTER_ARGS=(--net=/fake/netns); NSENTER_MODE="netns_path"
    _netns_dump_source app1 probe-pod-1 netns_path iptables-save 10.43.161.18 "$1/work/err.txt"
  ' _ "$TMPROOT" > "$TMPROOT/work/n14.txt" 2>&1
sed 's/^/      /' "$TMPROOT/work/n14.txt"
assert_not_contains "N14 变异体不得再产出 POD_NETNS_EMPTY" "$(cat "$TMPROOT/work/n14.txt")" "POD_NETNS_EMPTY"
assert_contains "N14 变异体产出旧的 empty_or_error（证明断言有鉴别力）" "$(cat "$TMPROOT/work/n14.txt")" "reason=empty_or_error"

echo "============================================================"
echo "SELFTEST_SUMMARY pass=$PASS fail=$FAIL"
if [ "$FAIL" -eq 0 ]; then
  echo "SELFTEST STATUS: PASS"
  exit 0
fi
echo "SELFTEST STATUS: FAIL"
exit 1
