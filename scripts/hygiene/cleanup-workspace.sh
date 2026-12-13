#!/usr/bin/env bash
# 工作区卫生清理（B1）—— 默认 dry-run，必须显式 --apply 才动文件。
#
# 清理对象（均为未跟踪产物，删除不影响代码）：
#   *.log（根目录与 frontend/）          —— 运行日志，应落 logs/ 或 docs/e2e/
#   frontend/vitest.config.ts.timestamp-*.mjs —— vitest 热更新残留
#   frontend/test-results/  frontend/storybook-static/  frontend/dist/ —— 构建/测试产物
#   platform/**/__pycache__、*.pyc        —— Python 字节码
#
# 不清理：任何被 git 跟踪的文件（脚本用 git ls-files 反查，命中即跳过）。
set -uo pipefail

# 目标仓库：默认脚本所在仓库；--repo <path> 可指向另一份 checkout（例如主工作树）。
BASE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
APPLY=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) APPLY=1 ;;
    --repo) shift; BASE="${1:?--repo 需要路径}" ;;
    *) echo "未知参数：$1" >&2; exit 2 ;;
  esac
  shift
done
cd "$BASE" || exit 2

echo "仓库：$BASE"
echo "模式：$([[ $APPLY -eq 1 ]] && echo 'APPLY（真删）' || echo 'DRY-RUN（只列不删）')"
echo

targets=()
while IFS= read -r f; do targets+=("$f"); done < <(find . -maxdepth 1 -name '*.log' -type f 2>/dev/null)
while IFS= read -r f; do targets+=("$f"); done < <(find ./frontend -maxdepth 1 -name '*.log' -type f 2>/dev/null)
while IFS= read -r f; do targets+=("$f"); done < <(find ./frontend -maxdepth 1 -name 'vitest.config.ts.timestamp-*.mjs' -type f 2>/dev/null)
for d in ./frontend/test-results ./frontend/storybook-static ./frontend/dist; do
  [[ -d "$d" ]] && targets+=("$d")
done
while IFS= read -r d; do targets+=("$d"); done < <(find ./platform -name '__pycache__' -type d -prune 2>/dev/null | head -50)

if [[ ${#targets[@]} -eq 0 ]]; then
  echo "OK: 无待清理产物"
  exit 0
fi

tracked=$(git ls-files)
kept=0; removed=0; bytes=0
for t in "${targets[@]}"; do
  rel="${t#./}"
  if grep -Fqx "$rel" <<<"$tracked"; then
    echo "SKIP（已跟踪）：$rel"; kept=$((kept+1)); continue
  fi
  size=$(du -sk "$t" 2>/dev/null | cut -f1)
  bytes=$((bytes + ${size:-0}))
  if [[ $APPLY -eq 1 ]]; then
    rm -rf -- "$t" && echo "DEL：$rel" && removed=$((removed+1))
  else
    echo "WOULD-DEL：$rel  (${size:-0} KB)"
  fi
done

echo
echo "合计 ${#targets[@]} 项，约 $((bytes/1024)) MB；跟踪命中跳过 $kept 项；已删 $removed 项"
[[ $APPLY -eq 0 ]] && echo "确认无误后执行：bash scripts/hygiene/cleanup-workspace.sh --apply"
