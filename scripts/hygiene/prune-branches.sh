#!/usr/bin/env bash
# 分支与 worktree 收敛（B1）—— 默认 dry-run。
#
# 现状（2026-12-14 实测）：本地分支 239、远程分支 438（其中 300 已合并进 origin/main）、
# 48 个 worktree 全部 prunable（目录已不存在，只剩元数据）。
#
# 本脚本分三段，每段独立可执行，且**只在显式 --apply 时动手**：
#   1. worktree prune —— 只删元数据，不删任何目录（安全）
#   2. 本地已合并分支删除 —— 仅删 `git branch --merged origin/main` 且无 upstream 独有提交者
#   3. 远程已合并分支删除清单 —— 只生成清单文件，**不执行 push**（需有效凭据，由人确认）
#
# 用法：
#   bash scripts/hygiene/prune-branches.sh                # 全部 dry-run
#   bash scripts/hygiene/prune-branches.sh --apply        # 执行 1+2，3 仍只出清单
set -uo pipefail

BASE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$BASE" || exit 2
APPLY=0
[[ "${1:-}" == "--apply" ]] && APPLY=1

echo "仓库：$BASE　模式：$([[ $APPLY -eq 1 ]] && echo APPLY || echo DRY-RUN)"
echo

echo "== 1. worktree =="
git worktree list --porcelain | grep -c '^worktree ' | xargs -I{} echo "当前 worktree 条目：{}"
prunable=$(git worktree list --porcelain | grep -c 'prunable' || true)
echo "其中 prunable（目录已不存在）：${prunable:-0}"
if [[ $APPLY -eq 1 ]]; then
  git worktree prune -v && echo "已 prune 元数据"
else
  echo "WOULD-RUN：git worktree prune -v"
fi
echo

echo "== 2. 本地已合并分支 =="
current=$(git rev-parse --abbrev-ref HEAD)
merged=$(git branch --merged origin/main --format='%(refname:short)' \
  | grep -vE '^(main|master)$' | grep -v '^\*' | grep -vxF "$current" || true)
count=$(printf '%s\n' "$merged" | grep -c . || true)
echo "当前分支：$current（已从候选中排除）"
echo "可删候选：${count:-0} 个"
printf '%s\n' "$merged" | head -10
[[ "${count:-0}" -gt 10 ]] && echo "  ...（其余 $((count-10)) 个）"
if [[ $APPLY -eq 1 && ${count:-0} -gt 0 ]]; then
  printf '%s\n' "$merged" | xargs -r git branch -d 2>&1 | tail -5
  echo "已删除（-d 只删已合并，未合并会自动拒绝）"
else
  echo "WOULD-RUN：git branch -d <上列分支>"
fi
echo

echo "== 3. 远程已合并分支（只出清单，不 push）=="
out="docs/ledger/branches-merged-$(date +%F).txt"
mkdir -p docs/ledger
git branch -r --merged origin/main --format='%(refname:short)' \
  | grep -vE '^origin/(main|master|HEAD)$' | sed 's|^origin/||' | sort > "$out"
echo "清单已写：$out（$(wc -l < "$out") 行）"
echo "删除需有效凭据，人工执行："
echo "  xargs -a $out -n1 git push origin --delete"
echo
echo "注意：远程分支删除不可逆，建议先 `git branch -r --merged origin/main | wc -l` 复核数量。"
