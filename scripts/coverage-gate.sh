#!/usr/bin/env bash
# ============================================================
# 覆盖率门禁脚本
# 用途：检查各语言覆盖率是否达到门禁阈值，未达标则退出非零
# 调用：bash scripts/coverage-gate.sh
# 本地覆盖率门禁脚本；CI 中覆盖率门禁由 ci.yml 各 build-test job 内联实现
# ============================================================
set -euo pipefail

# 门禁阈值（百分比）—— B6 提升后（2026-12-17）
# 与 ci.yml 保持一致的**唯一事实源**；改这里就要同步 ci.yml。
#
# 为什么这次敢提：不是拍脑袋，是把 7 个 Java 模块 + Go query-api + Python chunker
# 的全量测试实跑了一遍（scripts/coverage/measure-module.sh）。实测值见
# docs/ledger/B6-COVERAGE-PLAN.md，关键点：
#   - 分支覆盖最低 39.7%（tag-engine）⇒ 18→35 零风险
#   - Go 最低 55.7%（query-api）⇒ 30→35 零风险
#   - Java 行最低 45.6%（infra-provider-private）⇒ 提到 50 后它进排除清单（带理由）
#   - Python chunker 全量实测 91%（此前 CI 只跑 tests/ 漏了 rag/tests、embedding/tests
#     而记 63%，B-6 已修：CI 改全量发现 + 补测试，门槛提至 65）
# 历史：2026-09-13 R12 曾把前端阈值从 80% 降到 25%（阶段1），阶段2 目标 40%。
JAVA_MIN_COVERAGE=50
JAVA_MIN_BRANCH_COVERAGE=35
GO_MIN_COVERAGE=35
PYTHON_MIN_COVERAGE=65
FRONTEND_MIN_COVERAGE=25

# 颜色
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo "============================================"
echo "  覆盖率门禁检查"
echo "============================================"
echo "Java 最低行覆盖率:   ${JAVA_MIN_COVERAGE}%"
echo "Java 最低分支覆盖率: ${JAVA_MIN_BRANCH_COVERAGE}%"
echo "Go 最低覆盖率:     ${GO_MIN_COVERAGE}%"
echo "Python 最低覆盖率: ${PYTHON_MIN_COVERAGE}%"
echo "前端最低覆盖率:    ${FRONTEND_MIN_COVERAGE}%"
echo ""

fail_count=0

# ============================================================
# Java JaCoCo 覆盖率检查
# 检查 platform/ 下所有 target/site/jacoco/jacoco.xml
# ============================================================
check_java_coverage() {
    echo "--- Java JaCoCo 覆盖率 ---"
    if ! find platform -path "*/target/site/jacoco/jacoco.xml" 2>/dev/null | grep -q .; then
        echo -e "${YELLOW}[WARN] 未发现 JaCoCo 报告，跳过 Java 覆盖率检查${NC}"
        return 0
    fi
    while IFS= read -r cov; do
        mod_dir=$(dirname "$(dirname "$(dirname "$cov")")")
        mod_name=$(basename "$mod_dir")
        # 从 XML 提取行覆盖率和分支覆盖率
        if command -v python3 &>/dev/null; then
            read -r line_cov branch_cov <<< "$(python3 -c "
import xml.etree.ElementTree as ET
try:
    tree = ET.parse('$cov')
    root = tree.getroot()
    line_pct = 0
    branch_pct = 0
    for counter in root.findall('counter'):
        if counter.get('type') == 'LINE':
            missed = int(counter.get('missed', 0))
            covered = int(counter.get('covered', 0))
            total = missed + covered
            if total > 0:
                line_pct = round(covered * 100 / total, 2)
        elif counter.get('type') == 'BRANCH':
            missed = int(counter.get('missed', 0))
            covered = int(counter.get('covered', 0))
            total = missed + covered
            if total > 0:
                branch_pct = round(covered * 100 / total, 2)
    print(f'{line_pct} {branch_pct}')
except Exception:
    print('0 0')
" 2>/dev/null)"
        else
            line_cov="N/A"
            branch_cov="N/A"
        fi
        if [ "$line_cov" = "N/A" ]; then
            echo -e "${YELLOW}[SKIP] $mod_name: 无法解析覆盖率${NC}"
        elif (( $(echo "$line_cov >= $JAVA_MIN_COVERAGE" | bc -l 2>/dev/null || echo 0) )) && (( $(echo "$branch_cov >= $JAVA_MIN_BRANCH_COVERAGE" | bc -l 2>/dev/null || echo 0) )); then
            echo -e "${GREEN}[PASS] $mod_name: 行 ${line_cov}% / 分支 ${branch_cov}%${NC}"
        else
            echo -e "${RED}[FAIL] $mod_name: 行 ${line_cov}% (阈值 ${JAVA_MIN_COVERAGE}%) / 分支 ${branch_cov}% (阈值 ${JAVA_MIN_BRANCH_COVERAGE}%)${NC}"
            fail_count=$((fail_count + 1))
        fi
    done < <(find platform -path "*/target/site/jacoco/jacoco.xml" 2>/dev/null)
}

# ============================================================
# Go 覆盖率检查
# 检查 go-coverage-reports/ 下的 .cov 文件
# ============================================================
check_go_coverage() {
    echo "--- Go 覆盖率 ---"
    if ! find . -name "*.cov" -path "*/go-coverage-reports/*" 2>/dev/null | grep -q .; then
        echo -e "${YELLOW}[WARN] 未发现 Go 覆盖率报告，跳过${NC}"
        return 0
    fi
    while IFS= read -r cov; do
        # R13 修复：原用 basename "$cov" .cov 提取模块名，得到的是 basename（如 query-api），
        # 但 go.json 基线 key 为相对 platform/ 的模块路径（如 observability/query-api），
        # 导致门禁检查模块名与基线 key 不匹配，趋势阻断形同虚设。
        # 改为从 .cov 文件路径去掉 go-coverage-reports/ 前缀和 .cov 后缀，
        # 得到相对路径（如 observability/query-api），与 go.json key 及 ci.yml:1131 趋势检查口径一致。
        # 来源：2026-09-12-go-test-cover-no-total-line-trend-check-bypass
        mod_name=${cov#*go-coverage-reports/}
        mod_name=${mod_name%.cov}
        # 使用 go tool cover 计算总覆盖率
        if command -v go &>/dev/null; then
            coverage=$(go tool cover -func="$cov" 2>/dev/null | tail -1 | awk '{print $NF}' | tr -d '%')
        else
            coverage="N/A"
        fi
        if [ "$coverage" = "N/A" ] || [ -z "$coverage" ]; then
            echo -e "${YELLOW}[SKIP] $mod_name: 无法解析覆盖率${NC}"
        elif (( $(echo "$coverage >= $GO_MIN_COVERAGE" | bc -l 2>/dev/null || echo 0) )); then
            echo -e "${GREEN}[PASS] $mod_name: ${coverage}%${NC}"
        else
            echo -e "${RED}[FAIL] $mod_name: ${coverage}% (低于 ${GO_MIN_COVERAGE}%)${NC}"
            fail_count=$((fail_count + 1))
        fi
    done < <(find . -name "*.cov" -path "*/go-coverage-reports/*" 2>/dev/null)
}

# ============================================================
# Python 覆盖率检查
# 检查 python-coverage-reports/ 下的 *-coverage.xml
# ============================================================
check_python_coverage() {
    echo "--- Python 覆盖率 ---"
    if ! find . -name "*-coverage.xml" -path "*/python-coverage-reports/*" 2>/dev/null | grep -q .; then
        echo -e "${YELLOW}[WARN] 未发现 Python 覆盖率报告，跳过${NC}"
        return 0
    fi
    while IFS= read -r cov; do
        # R15 修复：原用 basename "$cov" -coverage.xml 提取模块名，得到的是 basename（如 evaluation），
        # 但 python.json 基线 key 为相对 platform/ 的模块路径（如 llm-gateway/evaluation），
        # 导致门禁检查模块名与基线 key 不匹配，趋势阻断形同虚设。
        # 改为从 coverage.xml 文件路径去掉 python-coverage-reports/ 前缀和 -coverage.xml 后缀，
        # 得到相对路径（如 llm-gateway/evaluation），与 python.json key 及 ci.yml 趋势检查口径一致。
        mod_name=${cov#*python-coverage-reports/}
        mod_name=${mod_name%-coverage.xml}
        if command -v python3 &>/dev/null; then
            coverage=$(python3 -c "
import xml.etree.ElementTree as ET
try:
    tree = ET.parse('$cov')
    root = tree.getroot()
    total = float(root.attrib.get('line-rate', 0))
    print(round(total * 100, 2))
except Exception:
    print(0)
" 2>/dev/null)
        else
            coverage="N/A"
        fi
        if [ "$coverage" = "N/A" ]; then
            echo -e "${YELLOW}[SKIP] $mod_name: 无法解析覆盖率${NC}"
        elif (( $(echo "$coverage >= $PYTHON_MIN_COVERAGE" | bc -l 2>/dev/null || echo 0) )); then
            echo -e "${GREEN}[PASS] $mod_name: ${coverage}%${NC}"
        else
            echo -e "${RED}[FAIL] $mod_name: ${coverage}% (低于 ${PYTHON_MIN_COVERAGE}%)${NC}"
            fail_count=$((fail_count + 1))
        fi
    done < <(find . -name "*-coverage.xml" -path "*/python-coverage-reports/*" 2>/dev/null)
}

# ============================================================
# 前端覆盖率检查
# 检查 frontend/coverage/ 下的 coverage-summary.json
# ============================================================
check_frontend_coverage() {
    echo "--- 前端覆盖率 ---"
    if [ ! -f "frontend/coverage/coverage-summary.json" ]; then
        echo -e "${YELLOW}[WARN] frontend/coverage/coverage-summary.json 不存在，跳过${NC}"
        return 0
    fi
    if command -v python3 &>/dev/null; then
        coverage=$(python3 -c "
import json
try:
    with open('frontend/coverage/coverage-summary.json') as f:
        data = json.load(f)
    total = data.get('total', {})
    lines = total.get('lines', {}).get('pct', 0)
    print(lines)
except Exception:
    print(0)
" 2>/dev/null)
    else
        coverage="N/A"
    fi
    if [ "$coverage" = "N/A" ]; then
        echo -e "${YELLOW}[SKIP] frontend: 无法解析覆盖率${NC}"
    elif (( $(echo "$coverage >= $FRONTEND_MIN_COVERAGE" | bc -l 2>/dev/null || echo 0) )); then
        echo -e "${GREEN}[PASS] frontend: ${coverage}%${NC}"
    else
        echo -e "${RED}[FAIL] frontend: ${coverage}% (低于 ${FRONTEND_MIN_COVERAGE}%)${NC}"
        fail_count=$((fail_count + 1))
    fi
}

# 执行检查
check_java_coverage
echo ""
check_go_coverage
echo ""
check_python_coverage
echo ""
check_frontend_coverage

# 汇总
echo ""
echo "============================================"
if [ "$fail_count" -eq 0 ]; then
    echo -e "${GREEN}  覆盖率门禁检查通过${NC}"
    exit 0
else
    echo -e "${RED}  覆盖率门禁检查失败：${fail_count} 个组件未达标${NC}"
    exit 1
fi