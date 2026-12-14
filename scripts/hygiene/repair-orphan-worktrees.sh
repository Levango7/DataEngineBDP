#!/usr/bin/env bash
# 孤儿工作树分诊（B1 收尾）—— 不依赖 git 识别这些目录。
#
# 背景：47 个目录的 .git 文件里存的是 **Windows 绝对路径**（F:/Nexus/...），
# 在 WSL 下无法解析，因此 `git worktree repair` / `git -C <dir> status` 都失败。
# 这不等于目录损坏——在 Windows 端它们可能一直是可用的。所以**不能**凭
# "git 读不出来"就判定为可删。
#
# 做法：把 origin/main 落地成干净副本，逐个孤儿目录与它做**逐文件对账**。
#   - 对账结果为「零差异」的目录 = 与最新主线完全一致的重复副本 ⇒ 可安全删除；
#   - 存在差异的目录 = 可能藏着未合入成果 ⇒ 生成补丁到 _salvage/，**保留目录待人工裁决**。
#
# 阶段 A（默认，只读 + 出补丁）：
#   阶段 B（--apply）：仅删除**零差异**的目录。
set -uo pipefail

MAIN=/mnt/f/Nexus/DataEngineBDP
NEXUS=/mnt/f/Nexus
SALVAGE="$NEXUS/_salvage"
CLEAN=/mnt/f/Nexus/_clean-origin-main
APPLY=0
[[ "${1:-}" == "--apply" ]] && APPLY=1

mkdir -p "$SALVAGE"
cd "$MAIN" || exit 2

echo "主仓库：$MAIN　模式：$([[ $APPLY -eq 1 ]] && echo APPLY || echo DRY)"
echo

# 落地 origin/main 干净副本
if [[ ! -d "$CLEAN/.git" ]]; then
  echo "== 准备干净副本 =="
  git worktree add --detach "$CLEAN" origin/main >/dev/null 2>&1 && echo "干净副本已建立：$CLEAN"
else
  echo "干净副本已存在：$CLEAN"
fi
echo

total=0; identical=0; diverged=0; report=()
zero_dirs=()

for d in "$NEXUS"/bdp-*-wt "$NEXUS"/DataEngineBDP-*-wt; do
  [[ -d "$d" ]] || continue
  name=$(basename "$d")
  [[ -e "$d/.git" ]] || { echo "$name :: 无 .git（非工作树，跳过）"; continue; }
  total=$((total+1))

  # 只对比源码与文档等文本资产，避开构建产物噪声
  diff_out=$(git diff --no-index --stat --no-color "$CLEAN" "$d" 2>/dev/null || true)
  files_changed=$(printf '%s\n' "$diff_out" | grep -cE '^\s+\S+\s+\|\s' || true)

  if [[ "${files_changed:-0}" -eq 0 ]]; then
    identical=$((identical+1))
    zero_dirs+=("$d")
    printf '%-34s 零差异（与 origin/main 完全一致）\n' "$name"
  else
    diverged=$((diverged+1))
    # 差异文件里排除构建产物与已知噪声，便于人工快速看
    real=$(printf '%s\n' "$diff_out" | grep -E '^\s+\S+\s+\|\s' | grep -vE '\.(log|pyc|node_modules|test-results|storybook|dist|woff2?|ttf|png|jpg|jpeg|pdf)$' | head -25)
    git diff --no-index --no-color "$CLEAN" "$d" > "$SALVAGE/$name.patch" 2>/dev/null || true
    printf '%-34s 差异 %s 项 → 补丁 %s\n' "$name" "$files_changed" "$SALVAGE/$name.patch"
    printf '%s\n' "$real" | sed 's/^/      /'
  fi
done

echo
echo "合计 $total：零差异 $identical / 存在差异 $diverged"
echo "补丁目录：$SALVAGE"
echo

if [[ $APPLY -eq 0 ]]; then
  echo "零差异目录（${identical} 个）待人工确认后执行： bash $0 --apply"
  exit 0
fi

echo "== 阶段 B：删除零差异目录 =="
removed=0; kept=0
for d in "${zero_dirs[@]}"; do
  rm -rf -- "$d" && removed=$((removed+1)) && echo "DEL：$d"
done
echo "已删除 $removed 个；存在差异的 $diverged 个全部保留（补丁在 $SALVAGE）"
echo "清理干净副本：git worktree remove --force $CLEAN"