#!/usr/bin/env bash
# 本地夹具自测：取证脚本里 SIGPIPE 竞态的胜负条件与回归门禁
#
# 背景（2026-11-30）：
#   仓内已修的 4 处 SIGPIPE 面（scripts/k3s-forward-chain-diag.sh）用的是同一类机理：
#   读端提前退出（grep -q 命中即退 / head -N 取够即退）⇒ 写端在后续 write() 上收
#   SIGPIPE(141) ⇒ 脚本开了 set -o pipefail ⇒ 管道整体状态变成非零 ⇒ 依赖该状态
#   做判定的 if / || 走「失败」分支。台账记「竞态的胜负条件至今未定位」。
#
# 判定式（本脚本用实测把它钉死）：
#   在 set -o pipefail 下，管道整体状态 = 最右侧的非零状态。设写端要写的总字节为 N、
#   管道容量为 C（Linux 默认 65536，实测 F_GETPIPE_SZ=65536）、读端在写端写完前
#   读到了命中位置并退出，则：
#     · 写端在读端退出前已完成最后一次 write ⇒ 无 EPIPE ⇒ 管道状态 0 ⇒ 判定=成功；
#     · 写端在读端退出时仍有待写数据 ⇒ write() 返回 EPIPE ⇒ 写端非零退出
#       （信号终止 ⇒ 141；忽略 SIGPIPE 后报 write error ⇒ 1）⇒ 管道状态非零
#       ⇒ 判定=失败（误报）。
#   ⇒ **胜负取决于「读端退出时刻」与「写端最后一次 write 完成时刻」的先后**：
#     写端先完成 ⇒ WIN；读端先退且写端仍要写 ⇒ LOSE。
#   ⇒ 负载越大、写端被阻塞的窗口越长 ⇒ LOSE 概率单调上升：
#     实测（内建 printf 写端，每档 20 次）：≤90KB ⇒ 20/20 为 0；
#     100KB ⇒ 13/20 为 0；110KB ⇒ 8/20；120KB ⇒ 4/20；≥128KB ⇒ 20/20 非零。
#
# ★★ 断言基准的修订（2026-11-30，PR #905 CI 首轮红后）★★
#   旧版断言硬编码「管道状态 = 141」，在 GitHub Actions runner（bash 5.3.9）上**必红**：
#   bash 内建 printf 遇 EPIPE 会捕获该错误、打印
#     `printf: write error: Broken pipe`
#   并**返回 1**（既不收 SIGPIPE 终止 ⇒ 状态既非 0 也非 141）；WSL（bash 5.2.21）
#   上同一处为 141（写端被 SIGPIPE 终止）。⇒ **具体状态码随 bash 版本与信号处置
#   而异，不能作为断言基准**；只有「reader 命中但写端仍死」这一**语义不变量**
#   与环境无关。
#   本脚本改为断言该三元组不变量：
#     ① reader(grep) 状态 == 0 ⇒ needle **确实命中**（排除「未命中 ⇒ rc=1」混淆：
#        实测 grep 未命中时 rc 同为 1，与 runner 的 1 不可区分，故必须单独断言）；
#     ② writer 状态     != 0 ⇒ 写端确实死于 EPIPE（竞态真的发生了）；
#     ③ pipeline 状态  != 0 ⇒ 旧写法把「命中」误报成「失败」（缺陷真的显现）。
#   具体码值只作**证据行 echo**（observed_*_codes=…），不作硬断言。
#   另新增 P2b：写端显式 `trap '' PIPE`（忽略 SIGPIPE）⇒ **在本机 WSL 上即可
#   确定性复现 runner 的 status=1 路径**（实测 writer=1 / reader=0 / pipeline=1，
#   stderr 文本与 runner 日志逐字一致），使 runner 的环境相关分支在本地可回归。
#
# 用法:
#   bash scripts/selftest_probe_sigpipe_race.sh
#
# 断言（全部通过才 exit 0）:
#   P1  旧写法 + 小负载 ⇒ 三态全 0（WIN 分支），可稳定复现
#   P2  旧写法 + 大负载 ⇒ reader 命中 / writer 非零 / pipeline 非零（LOSE 分支），可稳定复现
#   P2b 旧写法 + 写端忽略 SIGPIPE ⇒ 同上，且 writer ≠ 141（复现 runner 的 status=1 路径）
#   P3  旧写法 + 慢读端（读完才退）⇒ 三态全 0（读端不提前关管道 ⇒ 写端正常完成）
#   P4  旧写法 + 提前退出（写端 sleep 后继续写）⇒ reader 命中 / writer 非零 / pipeline 非零
#   P5  新写法（被测脚本的 _netns_dump_source）在各负载档位都稳定判命中
#       （旧写法在大负载下会翻成非零 ⇒ 误报「无规则」）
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

# 把 PIPESTATUS 还原成 pipefail 语义（最右侧非零），打印 "<pipeline> <writer> <reader>"
_emit_split() {
  local p=0 w="${1:-0}" r="${2:-0}" i
  for ((i = $#; i >= 1; i--)); do
    if [ "${!i}" -ne 0 ]; then
      p="${!i}"
      break
    fi
  done
  printf '%s %s %s' "$p" "$w" "$r"
}

# 旧写法（复刻 scripts/probe-endpointless-service.sh v3 的命中判定）：
#   printf '%s\n' "$out" | grep -qF "$needle"
#   在 set -o pipefail 下打印 **管道整体状态 + 写端状态 + 读端状态**。
#
# ★ PIPESTATUS 捕获纪律：必须在**紧跟流水线的第一条命令**里一次性取走
#   （任何赋值/复合命令都会把 PIPESTATUS 清零 —— 实测：`a=(); a=("${PIPESTATUS[@]}")`
#   取到的是 (0) 而非 (141 0)）。故下面每个函数里 `ps=(...)` 都紧贴流水线，
#   且整段放在子 shell 内，避免污染调用方的 pipefail 开关。
#
# 读端模式：
#   quick = grep -qF（命中即退 ⇒ 提前关管道 ⇒ 触发 EPIPE）
#   full  = grep -cF（读完才退 ⇒ 不提前关管道 ⇒ 写端正常完成）
#   ignore_sigpipe = 写端显式忽略 SIGPIPE（复现 runner bash 5.3.9 的 status=1 路径）
old_form_quick_split() {
  local out="$1" needle="$2"
  (
    set -o pipefail
    printf '%s\n' "$out" | grep -qF "$needle"
    ps=("${PIPESTATUS[@]}")
    _emit_split "${ps[@]}"
  )
}

old_form_full_split() {
  local out="$1" needle="$2"
  (
    set -o pipefail
    printf '%s\n' "$out" | grep -cF "$needle" >/dev/null
    ps=("${PIPESTATUS[@]}")
    _emit_split "${ps[@]}"
  )
}

old_form_ignore_sigpipe_split() {
  local out="$1" needle="$2"
  (
    set -o pipefail
    ( trap '' PIPE; printf '%s\n' "$out" ) | grep -qF "$needle"
    ps=("${PIPESTATUS[@]}")
    _emit_split "${ps[@]}"
  )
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
echo "      注：写端遇 EPIPE 时的具体状态码随 bash 版本/信号处置而异"
echo "          （本机 bash 5.2.21：收 SIGPIPE ⇒ 141；runner bash 5.3.9：内建 printf"
echo "           捕获 EPIPE ⇒ 1）⇒ 断言只认「reader 命中 / writer 非零 / pipeline 非零」三元组。"

SMALL="10.43.161.18/32
$(head -c 1000 /dev/zero | tr '\0' 'X')"
BIG="10.43.161.18/32
$(head -c 262144 /dev/zero | tr '\0' 'X')"

echo "=== P1 旧写法 + 小负载 ⇒ WIN（三态全 0），20/20 稳定 ==="
p0=0; r_hit=0; w_ok=0; p1_codes=""
for i in $(seq 1 20); do
  read -r cp cw cr <<< "$(old_form_quick_split "$SMALL" "10.43.161.18")"
  [ "$cp" = "0" ] && p0=$((p0 + 1))
  [ "$cr" = "0" ] && r_hit=$((r_hit + 1))
  [ "$cw" = "0" ] && w_ok=$((w_ok + 1))
  p1_codes="$p1_codes $cp"
done
echo "      small_20x: pipeline0=$p0 reader_hit=$r_hit writer0=$w_ok codes=$(printf '%s\n' $p1_codes | sort -u | tr '\n' ',')"
assert_eq "P1 小负载 20 次 pipeline 状态全为 0" "20" "$p0"
assert_eq "P1 小负载 20 次 reader 全部命中" "20" "$r_hit"
assert_eq "P1 小负载 20 次 writer 全部正常完成" "20" "$w_ok"

echo "=== P2 旧写法 + 大负载 ⇒ LOSE（reader 命中但 writer 死 ⇒ 误报失败），20/20 稳定 ==="
p_nz=0; r_hit2=0; w_dead=0; p2_codes=""
for i in $(seq 1 20); do
  read -r cp cw cr <<< "$(old_form_quick_split "$BIG" "10.43.161.18")"
  [ "$cp" != "0" ] && p_nz=$((p_nz + 1))
  [ "$cr" = "0" ] && r_hit2=$((r_hit2 + 1))
  [ "$cw" != "0" ] && w_dead=$((w_dead + 1))
  p2_codes="$p2_codes $cw"
done
echo "      big_20x: pipeline_nonzero=$p_nz reader_hit=$r_hit2 writer_nonzero=$w_dead codes=$(printf '%s\n' $p2_codes | sort -u | tr '\n' ',')"
assert_eq "P2 大负载 20/20 reader 命中（排除「未命中⇒rc=1」混淆）" "20" "$r_hit2"
assert_eq "P2 大负载 20/20 writer 死于 EPIPE" "20" "$w_dead"
assert_eq "P2 大负载 20/20 pipeline 状态非 0（命中被误报成失败）" "20" "$p_nz"

echo "=== P2b 旧写法 + 写端忽略 SIGPIPE ⇒ 复现 runner(bash 5.3.9) 的 status=1 路径 ==="
p_nz=0; r_hit3=0; w_dead=0; w_not141=0; p2b_codes=""
for i in $(seq 1 20); do
  read -r cp cw cr <<< "$(old_form_ignore_sigpipe_split "$BIG" "10.43.161.18")"
  [ "$cp" != "0" ] && p_nz=$((p_nz + 1))
  [ "$cr" = "0" ] && r_hit3=$((r_hit3 + 1))
  [ "$cw" != "0" ] && w_dead=$((w_dead + 1))
  [ "$cw" != "141" ] && w_not141=$((w_not141 + 1))
  p2b_codes="$p2b_codes $cw"
done
echo "      big_ignoresigpipe_20x: pipeline_nonzero=$p_nz reader_hit=$r_hit3 writer_nonzero=$w_dead writer_not141=$w_not141 codes=$(printf '%s\n' $p2b_codes | sort -u | tr '\n' ',')"
assert_eq "P2b 20/20 reader 命中" "20" "$r_hit3"
assert_eq "P2b 20/20 writer 非零" "20" "$w_dead"
assert_eq "P2b 20/20 pipeline 状态非 0" "20" "$p_nz"
assert_eq "P2b 20/20 writer ≠ 141（证明走的是「忽略 SIGPIPE ⇒ 返回 1」分支）" "20" "$w_not141"

echo "=== P3 旧写法 + 慢读端（读完才退）⇒ 三态全 0 ==="
read -r cp cw cr <<< "$(old_form_full_split "$BIG" "10.43.161.18")"
echo "      slow_reader: pipeline=$cp writer=$cw reader=$cr"
assert_eq "P3 读端不提前关管道 ⇒ pipeline 状态 0" "0" "$cp"
assert_eq "P3 读端不提前关管道 ⇒ writer 正常完成" "0" "$cw"
assert_eq "P3 读端不提前关管道 ⇒ reader 命中" "0" "$cr"

echo "=== P4 旧写法 + 提前退出（写端 sleep 后继续写）⇒ reader 命中但 writer 死 ==="
rc="$(bash -c '
  set -uo pipefail
  ( printf "10.43.161.18/32\n"; sleep 0.3; head -c 262144 /dev/zero | tr "\0" "X" ) | grep -qF "10.43.161.18"
  ps=("${PIPESTATUS[@]}")
  p=0
  for ((i=${#ps[@]}-1; i>=0; i--)); do
    if [ "${ps[i]}" -ne 0 ]; then p="${ps[i]}"; break; fi
  done
  printf "%s %s %s" "$p" "${ps[0]:-0}" "${ps[1]:-0}"
')"
read -r p4p p4w p4r <<< "$rc"
echo "      early_exit: pipeline=$p4p writer=$p4w reader=$p4r"
assert_eq "P4 reader 命中（排除「未命中⇒rc=1」混淆）" "0" "$p4r"
assert_eq "P4 writer 非零（读端提前退 ⇒ 写端死于 EPIPE）" "nonzero" "$([ "$p4w" != "0" ] && echo nonzero || echo zero)"
assert_eq "P4 pipeline 状态非 0（命中被误报成失败）" "nonzero" "$([ "$p4p" != "0" ] && echo nonzero || echo zero)"

echo "=== P5 新写法（_netns_dump_source）在各负载档位都稳定判命中 ==="
# ★ 测试床镜像被测脚本的真实运行环境：scripts/probe-endpointless-service.sh:33
#   是 `set -uo pipefail` ⇒ 若命中判定回到「管道 + grep -q」旧写法，写端会在
#   pipefail 下把命中翻成非零状态 ⇒ 误报「无规则」。不镜像 pipefail 就测不出这一点。
for pad in 1024 65536 131072 262144; do
  hits=0
  for i in $(seq 1 20); do
    out="$(FAKE_DUMP_PAD="$pad" bash -c '
      set -uo pipefail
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
