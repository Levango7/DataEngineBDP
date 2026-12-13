#!/usr/bin/env bash
# 孤儿工作树分诊（B1 补充）—— 只读，不动任何文件。
#
# 背景：2026-12-14 `git worktree prune` 清掉 47 条失效**元数据**，但磁盘上仍留着
# 47 份**完整 checkout**（每个目录里有 .git 文件，指向已被删除的
# `.git/worktrees/<name>/gitdir`）。这些目录现在既不能被 git 正常识别，
# 也无法判断里面是否有未提交改动 —— 所以**不能盲删**，先分诊。
#
# 用法：
#   bash scripts/hygiene/triage-orphan-worktrees.sh            # 列表 + git 可用性
#   bash scripts/hygiene/triage-orphan-worktrees.sh --sizes    # 额外统计磁盘占用（慢）
#   bash scripts/hygiene/triage-orphan-worktrees.sh --repair   # 尝试用 git worktree repair 重连（写 .git，可逆）
set -uo pipefail

ROOT="${1:-/mnt/f/Nexus}"
[[ "${1:-}" == "--sizes" || "${1:-}" == "--repair" ]] && ROOT="/mnt/f/Nexus"
MODE="${1:-}"
[[ "$MODE" == "--sizes" || "$MODE" == "--repair" ]] || MODE=""

cd "$ROOT" || exit 2
echo "扫描目录：$ROOT　模式：${MODE:-list}"
echo

orphan=0; repairable=0; dirty=0
for d in bdp-*-wt DataEngineBDP-*-wt; do
  [[ -d "$d" ]] || continue
  [[ -e "$d/.git" ]] || { printf "%-34s %s\n" "$d" "无 .git（非工作树，普通目录）"; continue; }
  orphan=$((orphan+1))

  target=""
  if [[ -f "$d/.git" ]]; then
    target=$(sed -n 's/^gitdir: //p' "$d/.git" | head -1)
  fi
  if [[ -n "$target" && -e "$target" ]]; then
    state="指针有效"
    repairable=$((repairable+1))
  else
    state="指针失效（孤儿）"
  fi

  # 能否读到工作区状态（能读 = 未孤儿或已重连）
  if status_out=$(git -C "$d" status --porcelain --untracked-files=no 2>/dev/null); then
    n=$(printf '%s\n' "$status_out" | grep -c . || true)
    state="$state；git 可用，改动 ${n:-0} 项"
    [[ "${n:-0}" -gt 0 ]] && dirty=$((dirty+1))
  else
    state="$state；git 不可用（无法判断是否有未提交改动）"
  fi

  size=""
  if [[ "$MODE" == "--sizes" ]]; then
    size=" $(du -sh "$d" 2>/dev/null | cut -f1)"
  fi
  printf "%-34s %s%s\n" "$d" "$state" "$size"

  if [[ "$MODE" == "--repair" ]]; then
    ( cd /mnt/f/Nexus/DataEngineBDP && git worktree repair "$ROOT/$d" >/dev/null 2>&1 ) \
      && echo "    → repair 已尝试" || echo "    → repair 失败（目标元数据已不存在）"
  fi
done

echo
echo "孤儿候选：$orphan 个；指针仍有效：$repairable 个；测得有未提交改动：$dirty 个"
echo
echo "处置建议（按风险从低到高）："
echo "  1. 先跑 --sizes 看占用；每个 checkout 是整仓副本，47 份可能是数十 GB。"
echo "  2. 逐个人工确认是否有未提交成果：断开指针的目录里 git 不可用，"
echo "     可用 --repair 尝试重连；重连成功后再 git status 判断。"
echo "  3. 确认无价值后再删；删除前先备份其中 config/ 与 logs/ 等非代码产物。"
echo "  4. 不要用 rm -rf 批量删 —— 这些目录里有 .git 文件，误伤会同时毁掉指向的仓库元数据。"