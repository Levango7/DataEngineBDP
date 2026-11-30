#!/usr/bin/env bash
# 本地夹具自测：取证脚本里 SIGPIPE 竞态的胜负条件与回归门禁
#
# 背景（2026-11-30）：
#   仓内已修的 4 处 SIGPIPE 面（scripts/k3s-forward-chain-diag.sh）用的是同一类机理：
#   读端提前退出（grep -q 命中即退 / head -N 取够即退）⇒ 写端在后续 write() 上收
#   SIGPIPE(141) ⇒ 脚本开了 set -o pipefail ⇒ 管道整体状态变成 141 ⇒ 依赖该状态
#   做判定的 if / || 走「失败」分支。台账记「竞态的胜负条件至今未定位」。
#
# 判定式（本脚本用实测把它钉死）：
#   在 set -o pipefail 下，管道整体状态 = 最右侧的非零状态。设写端要写的总字节为 N、
#   管道容量为 C（Linux 默认 65536，实测 F_GETPIPE_SZ=65536）、读端在写端写完前
#   读到了命中位置并退出，则：
#     · 写端在读端退出前已完成最后一次 write ⇒ 无 SIGPIPE ⇒ 管道状态 0 ⇒ 判定=成功；
#     · 写端在读端退出时仍有待写数据 ⇒ write() 返回 EPIPE、进程收 SIGPIPE(141)
#       （忽略 SIGPIPE 时命令通常返回 1）⇒ 管道状态非零 ⇒ 判定=失败（误报）。
#   ⇒ **胜负取决于「读端退出时刻」与「写端最后一次 write 完成时刻」的先后**：
#     写端先完成 ⇒ WIN；读端先退且写端仍要写 ⇒ LOSE。
#   ⇒ 负载越大、写端被阻塞的窗口越长 ⇒ LOSE 概率单调上升：
#     实测（内建 printf 写端，每档 20 次）：≤90KB ⇒ 20/20 为 0；
#     100KB ⇒ 13/20 为 0；110KB ⇒ 8/20；120KB ⇒ 4/20；≥128KB ⇒ 20/20 为 141。
#
# 用法:
#   bash scripts/selftest_probe_sigpipe_race.sh
#
# 断言（全部通过才 exit 0）:
#   P1 旧写法 + 小负载 ⇒ 管道状态 0（WIN 分支），可稳定复现
#   P2 旧写法 + 大负载 ⇒ 管道状态 141（LOSE 分支），可稳定复现
#   P3 旧写法 + 慢读端（读完才退）⇒ 状态 0（读端不提前关管道 ⇒ 写端正常完成）
#   P4 旧写法 + 提前退出（写端 sleep 后继续写）⇒ 状态 141
#   P5 新写法（被测脚本的 _netns_dump_source）在各负载档位都稳定判命中
#      （旧写法在大负载下会翻成 141 ⇒ 误报「无规则」）
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_UNDER_TEST="${SCRIPT_DIR}/probe-endpointless-service.sh"

PASS=0
FAIL=0

TMPROOT="$(mktemp -d "${TMPDIR:-/tmp}/probe-sigpipe-selftest-XXXXXX")"
cleanup() {
  rm -rf "$TMPROOT"
}
trap cleanup EXIT
mkdir -p "$TMPROOT/bin" "$TMPROOT/work"
export TMPROOT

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

# 旧写法（复刻 scripts/probe-endpointless-service.sh v3 的命中判定）：
#   printf '%s\n' "$out" | grep -qF "$needle"
#   在 set -o pipefail 下打印管道整体状态。
old_form_status() {
  local out="$1" needle="$2" rc
  set -o pipefail
  printf '%s\n' "$out" | grep -qF "$needle"
  rc=$?
  set +o pipefail
  printf '%s' "$rc"
}

# ── 假命令（给被测脚本的 _netns_dump_source 用） ──────────────────────────
cat > "$TMPROOT/bin/sudo" <<'EOF'
#!/usr/bin/env bash
exec "$@"
EOF
cat > "$TMPROOT/bin/nsenter" <<'EOF'
#!/usr/bin/env bash
while [ $# -gt 0 ]; do
  case "$1" in
    --) shift; break ;;
    *) shift ;;
  esac
done
exec "$@"
EOF
for fake_name in iptables-save iptables-legacy-save iptables-nft-save nft; do
  cat > "$TMPROOT/bin/$fake_name" <<'EOF'
#!/usr/bin/env bash
printf '10.43.161.18/32\n'
head -c "${FAKE_DUMP_PAD:-1024}" /dev/zero | tr '\0' 'X'
printf '\n'
exit 0
EOF
done
chmod +x "$TMPROOT/bin/"*
export PATH="$TMPROOT/bin:$PATH"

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

echo "=== 0. 环境事实 ==="
CAPACITY="$(python3 - <<'PY'
import os, fcntl
r, w = os.pipe()
print(fcntl.fcntl(r, 1032))
PY
)"
echo "      管道容量(F_GETPIPE_SZ)=$CAPACITY  bash=$BASH_VERSION"

SMALL="10.43.161.18/32
$(head -c 1000 /dev/zero | tr '\0' 'X')"
BIG="10.43.161.18/32
$(head -c 262144 /dev/zero | tr '\0' 'X')"

echo "=== P1 旧写法 + 小负载 ⇒ WIN（管道状态 0），20/20 稳定 ==="
w0=0; w141=0
for i in $(seq 1 20); do
  rc="$(old_form_status "$SMALL" "10.43.161.18")"
  case "$rc" in 0) w0=$((w0 + 1));; 141) w141=$((w141 + 1));; esac
done
echo "      small_20x: status0=$w0 status141=$w141"
assert_eq "P1 小负载 20 次全部落在 WIN 分支" "20/0" "$w0/$w141"

echo "=== P2 旧写法 + 大负载 ⇒ LOSE（管道状态 141），20/20 稳定 ==="
l0=0; l141=0
for i in $(seq 1 20); do
  rc="$(old_form_status "$BIG" "10.43.161.18")"
  case "$rc" in 0) l0=$((l0 + 1));; 141) l141=$((l141 + 1));; esac
done
echo "      big_20x: status0=$l0 status141=$l141"
assert_eq "P2 大负载 20 次全部落在 LOSE 分支" "0/20" "$l0/$l141"

echo "=== P3 旧写法 + 慢读端（读完才退）⇒ 状态 0 ==="
rc="$( { set -o pipefail; printf '%s\n' "$BIG" | grep -cF "10.43.161.18" >/dev/null; } ; echo $? )"
echo "      slow_reader_status=$rc"
assert_eq "P3 读端不提前关管道 ⇒ 写端正常完成" "0" "$rc"

echo "=== P4 旧写法 + 提前退出（写端 sleep 后继续写）⇒ 状态 141 ==="
rc="$(bash -c '
  set -uo pipefail
  ( printf "10.43.161.18/32\n"; sleep 0.3; head -c 262144 /dev/zero | tr "\0" "X" ) | grep -qF "10.43.161.18"
  echo $?
')"
echo "      early_exit_status=$rc"
assert_eq "P4 读端提前退且写端仍要写 ⇒ SIGPIPE(141)" "141" "$rc"

echo "=== P5 新写法（_netns_dump_source）在各负载档位都稳定判命中 ==="
for pad in 1024 65536 131072 262144; do
  hits=0
  for i in $(seq 1 20); do
    out="$(FAKE_DUMP_PAD="$pad" bash -c '
      . "$1/functions_new.sh"
      NSENTER_ARGS=(--net=/fake/netns); NSENTER_MODE="netns_path"
      _netns_dump_source app1 probe-pod-1 netns_path iptables-save 10.43.161.18 "$1/work/err.txt"
    ' _ "$TMPROOT" 2>&1)"
    case "$out" in
      *"POD_NETNS_RULE_HIT"*) hits=$((hits + 1)) ;;
    esac
  done
  echo "      pad=$pad hits=$hits/20"
  assert_eq "P5 pad=$pad 时 20/20 稳定判命中" "20" "$hits"
done

echo "============================================================"
echo "SELFTEST_SUMMARY pass=$PASS fail=$FAIL"
if [ "$FAIL" -eq 0 ]; then
  echo "SELFTEST STATUS: PASS"
  exit 0
fi
echo "SELFTEST STATUS: FAIL"
exit 1
