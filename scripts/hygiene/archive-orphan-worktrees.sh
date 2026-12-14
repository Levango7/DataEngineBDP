#!/usr/bin/env bash
# 孤儿工作树归档（B1 收尾）—— 可回收，不做内容比对。
#
# 为什么放弃"逐文件对账"：
#   孤儿目录的 `.git` 指向的元数据目录（.git/worktrees/<name>）已被删除，
#   因此它们的真实 HEAD / index **已经丢失**，无法确定"它当时在哪个提交上"。
#   拿 origin/main 当基线去 diff，得到的是"落后 210 个提交的漂移"（实测单个补丁
#   89k~103k 行），把正常历史差异误判成未提交改动 ⇒ 所有目录都"有差异" ⇒ 一个都不敢删。
#   结论：内容比对这条路不成立。
#
# 改用可回收归档：
#   把目录整体 `mv` 到 _trash/worktrees-<日期>/ 下（同盘 rename，秒级、不丢数据、可还原），
#   然后 prune 掉残留元数据。需要时 `mv` 回来即可。
#
# 用法：
#   bash scripts/hygiene/archive-orphan-worktrees.sh            # 列表，不动手
#   bash scripts/hygiene/archive-orphan-worktrees.sh --apply    # 移到 _trash（可还原）
#   bash scripts/hygiene/archive-orphan-worktrees.sh --restore  # 从 _trash 移回
set -uo pipefail

MAIN=/mnt/f/Nexus/DataEngineBDP
NEXUS=/mnt/f/Nexus
STAMP="${STAMP:-$(date +%Y%m%d)}"
TRASH="$NEXUS/_trash/worktrees-$STAMP"
MODE="${1:-}"

cd "$MAIN" || exit 2

case "$MODE" in
  --apply)
    mkdir -p "$TRASH"
    echo "归档目标：$TRASH"
    echo
    moved=0; skipped=0
    for d in "$NEXUS"/bdp-*-wt "$NEXUS"/DataEngineBDP-*-wt; do
      [[ -d "$d" ]] || continue
      name=$(basename "$d")
      # 正在使用的工作树不动：已登记项、以及本批工作树
      if git worktree list --porcelain | grep -qx "worktree $d"; then
        echo "SKIP（仍是已登记工作树）：$name"; skipped=$((skipped+1)); continue
      fi
      if [[ "$d" == "$NEXUS/bdp-b0b1-wt" ]]; then
        echo "SKIP（本批工作树，保留）：$name"; skipped=$((skipped+1)); continue
      fi
      mv -- "$d" "$TRASH/$name" && echo "MOVED：$name" && moved=$((moved+1))
    done
    git worktree prune -v 2>&1 | tail -3
    echo
    echo "已归档 $moved 个，跳过 $skipped 个"
    echo "还原：bash $0 --restore"
    echo "确认无用后彻底删除：rm -rf $TRASH"
    ;;
  --restore)
    if [[ ! -d "$TRASH" ]]; then echo "ERROR: 归档目录不存在：$TRASH" >&2; exit 2; fi
    restored=0
    for d in "$TRASH"/*; do
      [[ -d "$d" ]] || continue
      name=$(basename "$d")
      if [[ -e "$NEXUS/$name" ]]; then echo "SKIP（原位已存在）：$name"; continue; fi
      mv -- "$d" "$NEXUS/$name" && echo "RESTORED：$name" && restored=$((restored+1))
    done
    echo "已还原 $restored 个"
    ;;
  *)
    echo "扫描：$NEXUS"
    total=0
    for d in "$NEXUS"/bdp-*-wt "$NEXUS"/DataEngineBDP-*-wt; do
      [[ -d "$d" ]] || continue
      total=$((total+1))
      registered=""
      git worktree list --porcelain | grep -qx "worktree $d" && registered=" [已登记]"
      printf '%-38s%s\n' "$(basename "$d")" "$registered"
    done
    echo
    echo "合计 $total 个目录"
    echo "提示：真实 HEAD 已丢失，无法判定是否有未提交改动；本脚本改用可回收归档。"
    echo "执行归档：bash $0 --apply"
    ;;
esac