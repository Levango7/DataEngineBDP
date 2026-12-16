#!/usr/bin/env bash
# B6：实跑单个模块的全量测试 + jacoco，给出可信覆盖率。
#
# 两个必须的细节（否则测不出真值）：
#   1. jacoco-maven-plugin 声明在**各模块自己的 pom.xml**（不在根 pom），
#      故 `mvn -pl <mod> jacoco:report` 会报 NoPluginFoundForPrefix ⇒ 必须进模块目录跑。
#   2. 模块间有 SNAPSHOT 依赖（如 encaps-layer → common-security、encaps-shared-model），
#      进目录跑时解析不到 ⇒ 先 `-pl <mod> -am install -DskipTests` 把依赖装进本地仓库。
#
# 为什么不用 `-am test` 从根跑：那样会在**父 reactor** 里跑，jacoco 的 report goal
# 不会按模块生成到 target/site/jacoco，拿不到我们要的 xml。
#
# 用法：bash scripts/coverage/measure-module.sh platform/common-security [...]
set -uo pipefail
cd "$(dirname "$0")/../.." || exit 2
REPO="$(pwd)"
LOG="/tmp/cov-measure-$$.log"

if [ $# -eq 0 ]; then
  echo "用法: $0 <module-path> ..." >&2
  exit 2
fi

for mod in "$@"; do
  echo "================ 测量 $mod ================"
  pom="$REPO/$mod/pom.xml"
  if [ ! -f "$pom" ]; then
    echo "  [SKIP] 无 pom.xml"
    continue
  fi

  # 步骤 1：装依赖（跳过测试），让同仓 SNAPSHOT 可解析
  if ! timeout 1200 mvn -q -pl "$mod" -am install -DskipTests >"$LOG" 2>&1; then
    echo "  [FAIL] 依赖安装失败（尾部）:"
    tail -10 "$LOG"
    continue
  fi

  # 步骤 2：在模块目录里跑全量测试 + 生成 jacoco
  if ! timeout 1800 mvn -f "$pom" -DskipTests=false test jacoco:report >"$LOG" 2>&1; then
    echo "  [FAIL] 测试或报告生成失败（尾部）:"
    tail -12 "$LOG"
    continue
  fi

  grep -E "Tests run:" "$LOG" | tail -1 | sed 's/^/  /'
  report="$REPO/$mod/target/site/jacoco/jacoco.xml"
  if [ ! -f "$report" ]; then
    echo "  [WARN] 未生成 jacoco.xml"
    continue
  fi
  python3 - "$report" "$(date -r "$report" '+%Y-%m-%d %H:%M')" <<'PY'
import sys, xml.etree.ElementTree as ET
root = ET.parse(sys.argv[1]).getroot()
def pct(t):
    for c in root.findall("counter"):
        if c.get("type") == t:
            cov, mis = int(c.get("covered", 0)), int(c.get("missed", 0))
            tot = cov + mis
            return (cov / tot * 100) if tot else 0.0, cov, tot
    return 0.0, 0, 0
lp, lc, lt = pct("LINE")
bp, bc, bt = pct("BRANCH")
print(f"  行覆盖 {lp:.1f}% ({lc}/{lt})   分支覆盖 {bp:.1f}% ({bc}/{bt})   报告时间 {sys.argv[2]}")
PY
done
rm -f "$LOG"