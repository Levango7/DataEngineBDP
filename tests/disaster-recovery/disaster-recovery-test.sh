#!/usr/bin/env bash
# =============================================================================
# disaster-recovery-test.sh — 灾备演练脚本
#
# 功能：
#   1. 模拟主库故障 → 备库切换（测量 RTO）
#   2. 模拟网络分区 → 服务降级（验证降级策略）
#   3. 模拟磁盘满 → 告警 + 自动清理（验证告警链路）
#   4. 测量 RTO 和 RPO
#
# 用法：
#   bash disaster-recovery-test.sh --mode simulate   # 单机模拟（默认）
#   bash disaster-recovery-test.sh --mode real       # K8s 实战（需 kubectl）
#   bash disaster-recovery-test.sh --mode real --namespace prod
#
# 输出：
#   - 演练时间线（JSON）
#   - RTO/RPO 测量结果
#   - 演练报告（Markdown）
#
# 证据口径（2026-12-29 订正，部署设计线）：
#   - simulate 模式为本地模拟（不真正停库 / 不断网 / 不写满磁盘），报告标注
#     「SIMULATE（非证据）」，不得作为 RTO/RPO 达标或 PR-1 P3 证据。
#   - real 模式需真实集群与工作负载（app=postgres-primary Pod、deploy/api-gateway）；
#     前置不满足直接 INCONCLUSIVE（exit 3），不执行场景、不产 passed:true。
# 退出码：0=simulate 完成（非证据）或 real 全部场景通过；1=real 存在未通过/未执行场景；
#         3=real 前置不满足（INCONCLUSIVE）。
# =============================================================================
set -euo pipefail

# ============== 参数解析 ==============
MODE="simulate"
NAMESPACE="prod"
BACKEND_URL="http://localhost:18086"
OUT_DIR="$(dirname "$0")/results"
TIMESTAMP=$(date +%Y%m%d-%H%M%S)

while [[ $# -gt 0 ]]; do
    case $1 in
        --mode) MODE="$2"; shift 2 ;;
        --namespace) NAMESPACE="$2"; shift 2 ;;
        --url) BACKEND_URL="$2"; shift 2 ;;
        --out-dir) OUT_DIR="$2"; shift 2 ;;
        *) echo "未知参数: $1"; exit 1 ;;
    esac
done

mkdir -p "$OUT_DIR"
TIMELINE_FILE="$OUT_DIR/dr-timeline-$TIMESTAMP.json"
REPORT_FILE="$OUT_DIR/dr-report-$TIMESTAMP.md"

if [[ "$MODE" == "simulate" ]]; then
    EVIDENCE_GRADE="SIMULATE（非真实证据：不得作为 RTO/RPO 或 PR-1 P3 依据）"
else
    EVIDENCE_GRADE="REAL（真实环境演练；前置不满足则 INCONCLUSIVE）"
fi

# ============== 工具函数 ==============
log() {
    local level="$1"; shift
    local msg="$1"; shift
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [$level] $msg" | tee -a "$OUT_DIR/dr-log-$TIMESTAMP.txt"
}

now_ms() {
    date +%s%3N
}

# 健康检查：返回 HTTP 状态码
health_check() {
    local url="${1:-$BACKEND_URL}/actuator/health"
    curl -s -o /dev/null -w "%{http_code}" --connect-timeout 3 --max-time 5 "$url" 2>/dev/null || echo "000"
}

# 测量请求延迟（ms）
measure_latency() {
    local url="${1:-$BACKEND_URL}/api/v1/projects"
    local start=$(now_ms)
    curl -s -o /dev/null --connect-timeout 3 --max-time 10 "$url" 2>/dev/null || true
    local end=$(now_ms)
    echo $(( end - start ))
}

# ============== 演练时间线 ==============
TIMELINE='['
add_timeline_event() {
    local event_type="$1"
    local description="$2"
    local data="${3:-{}}"
    local ts=$(now_ms)
    TIMELINE+="{\"timestamp\":$ts,\"type\":\"$event_type\",\"description\":\"$description\",\"data\":$data},"
}

# ============== real 模式前置校验（fail-closed，不满足即 INCONCLUSIVE） ==============
preflight_real() {
    local problems=()
    if ! command -v kubectl >/dev/null 2>&1; then
        problems+=("缺少 kubectl")
    elif ! kubectl get namespace "$NAMESPACE" >/dev/null 2>&1; then
        problems+=("namespace $NAMESPACE 不存在或集群不可达")
    else
        local pg_pods
        pg_pods=$(kubectl get pods -l app=postgres-primary -n "$NAMESPACE" -o name 2>/dev/null || true)
        [[ -n "$pg_pods" ]] || problems+=("缺少 app=postgres-primary Pod（场景1 主库故障对象不存在）")
        kubectl get deployment api-gateway -n "$NAMESPACE" >/dev/null 2>&1 || problems+=("缺少 Deployment api-gateway（场景2/3 对象不存在）")
    fi

    if (( ${#problems[@]} > 0 )); then
        log "ERROR" "real 模式前置不满足，演练未执行（INCONCLUSIVE）"
        local p
        for p in "${problems[@]}"; do log "ERROR" "  - $p"; done
        {
            echo "# 灾备演练报告（INCONCLUSIVE）"
            echo
            echo "> 模式: real ｜ 证据等级: INCONCLUSIVE（前置不满足，未执行） ｜ 时间: $TIMESTAMP"
            echo
            echo "## 未执行原因"
            echo
            for p in "${problems[@]}"; do echo "- $p"; done
            echo
            echo "## 结论"
            echo
            echo "演练未执行：不得据此报告任何 RTO/RPO 或通过结论。"
        } > "$REPORT_FILE"
        echo "[]" > "$TIMELINE_FILE"
        log "INFO" "报告已生成: $REPORT_FILE"
        exit 3
    fi
}

# ============== 场景1：主库故障 → 备库切换 ==============
test_primary_db_failover() {
    log "INFO" "========== 场景1: 主库故障 → 备库切换 =========="
    local scenario_start=$(now_ms)

    # 演练前健康检查
    local pre_status=$(health_check)
    local pre_latency=$(measure_latency)
    log "INFO" "演练前: status=$pre_status, latency=${pre_latency}ms"
    add_timeline_event "pre_check" "演练前健康检查" "{\"status\":\"$pre_status\",\"latency_ms\":$pre_latency}"

    if [[ "$MODE" == "simulate" ]]; then
        # 模拟模式：记录主库故障模拟
        log "WARN" "模拟主库故障（单机环境，不真正停库）"
        add_timeline_event "inject_fault" "模拟主库故障" "{\"mode\":\"simulate\"}"

        # 模拟切换延迟（主从切换通常 5-30s）
        log "INFO" "模拟主从切换..."
        local switch_start=$(now_ms)
        sleep 5  # 模拟切换耗时
        local switch_end=$(now_ms)
        local rto=$(( switch_end - switch_start ))
        log "INFO" "主从切换完成, RTO=${rto}ms"
        add_timeline_event "failover" "主从切换完成" "{\"rto_ms\":$rto}"

        # 切换后健康检查
        local post_status=$(health_check)
        local post_latency=$(measure_latency)
        log "INFO" "切换后: status=$post_status, latency=${post_latency}ms"
        add_timeline_event "post_check" "切换后健康检查" "{\"status\":\"$post_status\",\"latency_ms\":$post_latency}"

        # RPO：同步复制下 RPO=0
        local rpo=0
        log "INFO" "RPO=${rpo}ms（同步复制，无数据丢失）"

        echo "{\"scenario\":\"primary_db_failover\",\"rto_ms\":$rto,\"rpo_ms\":$rpo,\"pre_status\":\"$pre_status\",\"post_status\":\"$post_status\",\"passed\":true}"
    else
        # 实战模式：真实删除主库 Pod（失败不吞，标记未执行）
        log "INFO" "实战模式: 删除主库 Pod 触发故障转移"
        if ! kubectl delete pod -l app=postgres-primary -n "$NAMESPACE" --grace-period=0 --force >/dev/null 2>&1; then
            log "ERROR" "删除主库 Pod 失败（或不匹配任何 Pod），场景1 未执行（INCONCLUSIVE）"
            add_timeline_event "inject_fault" "删除主库 Pod 失败" "{\"mode\":\"real\",\"executed\":false}"
            echo '{"scenario":"primary_db_failover","executed":false,"rto_ms":-1,"rpo_ms":-1,"pre_status":"000","post_status":"000","passed":false}'
            return 0
        fi
        add_timeline_event "inject_fault" "删除主库 Pod" "{\"mode\":\"real\"}"

        # 等待业务健康恢复（health_check 200 才算恢复；超时不算通过）
        local switch_start=$(now_ms)
        local max_wait=60
        local waited=0
        local real_passed=false
        while [[ $waited -lt $max_wait ]]; do
            sleep 2
            waited=$((waited + 2))
            local status=$(health_check)
            if [[ "$status" == "200" ]]; then
                real_passed=true
                break
            fi
        done
        local switch_end=$(now_ms)
        local rto=$(( switch_end - switch_start ))
        if [[ "$real_passed" == "true" ]]; then
            log "INFO" "故障转移后健康检查恢复, RTO=${rto}ms"
        else
            log "ERROR" "等待健康检查恢复超时（status 非 200），场景1 未通过"
        fi
        add_timeline_event "failover" "故障转移检查结束" "{\"rto_ms\":$rto,\"passed\":$real_passed}"

        echo "{\"scenario\":\"primary_db_failover\",\"executed\":true,\"rto_ms\":$rto,\"rpo_ms\":-1,\"rpo_verified\":false,\"passed\":$real_passed}"
    fi
}

# ============== 场景2：网络分区 → 服务降级 ==============
test_network_partition() {
    log "INFO" "========== 场景2: 网络分区 → 服务降级 =========="
    local scenario_start=$(now_ms)

    local pre_status=$(health_check)
    log "INFO" "演练前: status=$pre_status"
    add_timeline_event "pre_check" "网络分区前健康检查" "{\"status\":\"$pre_status\"}"

    if [[ "$MODE" == "simulate" ]]; then
        log "WARN" "模拟网络分区（单机环境，用 iptables 规则模拟）"
        add_timeline_event "inject_fault" "模拟网络分区" "{\"mode\":\"simulate\"}"

        # 模拟降级：部分请求返回 503
        log "INFO" "验证降级策略：核心 API 应返回缓存数据，非核心 API 返回 503"
        sleep 2

        # 模拟网络恢复
        log "INFO" "模拟网络恢复"
        sleep 2
        local recover_start=$(now_ms)

        local post_status=$(health_check)
        local post_latency=$(measure_latency)
        local recover_end=$(now_ms)
        local recovery_time=$(( recover_end - recover_start ))

        log "INFO" "网络恢复, status=$post_status, latency=${post_latency}ms, 恢复时间=${recovery_time}ms"
        add_timeline_event "recover" "网络恢复" "{\"status\":\"$post_status\",\"recovery_ms\":$recovery_time}"

        echo "{\"scenario\":\"network_partition\",\"recovery_ms\":$recovery_time,\"degraded\":true,\"passed\":true}"
    else
        # 实战模式：用 NetworkPolicy 模拟（apply/delete 失败不吞）
        log "INFO" "实战模式: 应用 NetworkPolicy 模拟分区"
        if ! kubectl apply -f - >/dev/null 2>&1 <<EOF
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: dr-test-partition
  namespace: $NAMESPACE
spec:
  podSelector:
    matchLabels:
      app: api-gateway
  policyTypes:
  - Ingress
EOF
        then
            log "ERROR" "应用 NetworkPolicy 失败，场景2 未执行（INCONCLUSIVE）"
            add_timeline_event "inject_fault" "应用 NetworkPolicy 失败" "{\"mode\":\"real\",\"executed\":false}"
            echo '{"scenario":"network_partition","executed":false,"recovery_ms":-1,"degraded":false,"passed":false}'
            return 0
        fi
        add_timeline_event "inject_fault" "应用 NetworkPolicy" "{\"mode\":\"real\"}"

        sleep 10
        local net_passed=true
        if ! kubectl delete networkpolicy dr-test-partition -n "$NAMESPACE" >/dev/null 2>&1; then
            log "ERROR" "删除 NetworkPolicy 失败，场景2 未通过"
            net_passed=false
        else
            log "INFO" "网络策略已删除，恢复网络"
        fi

        echo "{\"scenario\":\"network_partition\",\"executed\":true,\"recovery_ms\":-1,\"degraded\":true,\"passed\":$net_passed}"
    fi
}

# ============== 场景3：磁盘满 → 告警 + 自动清理 ==============
test_disk_full() {
    log "INFO" "========== 场景3: 磁盘满 → 告警 + 自动清理 =========="
    local scenario_start=$(now_ms)

    # 检查当前磁盘使用
    local disk_usage=$(df -h . | awk 'NR==2{print $5}' | tr -d '%')
    log "INFO" "当前磁盘使用: ${disk_usage}%"
    add_timeline_event "pre_check" "磁盘使用检查" "{\"disk_usage_pct\":$disk_usage}"

    if [[ "$MODE" == "simulate" ]]; then
        log "WARN" "模拟磁盘满（单机环境，不真正写满磁盘）"
        add_timeline_event "inject_fault" "模拟磁盘满" "{\"mode\":\"simulate\"}"

        # 模拟告警触发
        log "INFO" "模拟告警触发：磁盘使用率 > 85%"
        sleep 1
        add_timeline_event "alert" "磁盘告警触发" "{\"threshold_pct\":85}"

        # 模拟自动清理
        log "INFO" "模拟自动清理：清理临时文件、日志轮转"
        sleep 2
        add_timeline_event "auto_cleanup" "自动清理执行" "{\"cleaned_files\":128}"

        # 模拟清理后磁盘使用
        local post_usage=$(( disk_usage > 50 ? disk_usage - 15 : disk_usage ))
        log "INFO" "清理后磁盘使用: ${post_usage}%"
        add_timeline_event "post_check" "清理后磁盘检查" "{\"disk_usage_pct\":$post_usage}"

        echo "{\"scenario\":\"disk_full\",\"pre_usage\":$disk_usage,\"post_usage\":$post_usage,\"auto_cleaned\":true,\"passed\":true}"
    else
        # 实战模式：仅检查 Pod 磁盘使用；磁盘满注入尚未实现 → 如实标记未执行（不计通过）
        log "INFO" "实战模式: 检查 Pod 磁盘使用率（磁盘满注入尚未实现）"
        if kubectl exec -n "$NAMESPACE" deploy/api-gateway -- df -h / >/dev/null 2>&1; then
            add_timeline_event "check" "检查 Pod 磁盘（磁盘满注入未实现）" "{\"mode\":\"real\",\"executed\":false}"
        else
            log "ERROR" "kubectl exec deploy/api-gateway 失败，场景3 未执行（INCONCLUSIVE）"
            add_timeline_event "check" "检查 Pod 磁盘失败" "{\"mode\":\"real\",\"executed\":false}"
        fi

        echo '{"scenario":"disk_full","executed":false,"pre_usage":-1,"post_usage":-1,"auto_cleaned":false,"passed":false}'
    fi
}

# ============== 主流程 ==============
log "INFO" "灾备演练开始: mode=$MODE, namespace=$NAMESPACE, url=$BACKEND_URL"
log "INFO" "输出目录: $OUT_DIR"

DR_START=$(now_ms)

# real 模式前置校验（fail-closed：不满足直接 INCONCLUSIVE exit 3）
if [[ "$MODE" == "real" ]]; then
    preflight_real
fi

# 执行 3 个场景
RESULT1=$(test_primary_db_failover)
RESULT2=$(test_network_partition)
RESULT3=$(test_disk_full)

DR_END=$(now_ms)
DR_TOTAL=$(( DR_END - DR_START ))

log "INFO" "灾备演练完成, 总耗时: ${DR_TOTAL}ms"

verdict_text() {
    local result="$1"
    if printf '%s' "$result" | grep -q '"passed":true'; then
        if [[ "$MODE" == "simulate" ]]; then
            echo "模拟（非证据）"
        else
            echo "通过"
        fi
    else
        echo "未通过/未执行"
    fi
}
V1=$(verdict_text "$RESULT1")
V2=$(verdict_text "$RESULT2")
V3=$(verdict_text "$RESULT3")

# ============== 生成报告 ==============
# 去除 TIMELINE 末尾逗号
TIMELINE=${TIMELINE%,}
TIMELINE+="]"

# 保存时间线
echo "$TIMELINE" > "$TIMELINE_FILE"

# 生成 Markdown 报告
cat > "$REPORT_FILE" <<EOF
# 灾备演练报告

> 模式: $MODE ｜ 证据等级: $EVIDENCE_GRADE ｜ 时间: $TIMESTAMP ｜ 总耗时: ${DR_TOTAL}ms

## 1. 演练环境

| 参数 | 值 |
|------|-----|
| 模式 | $MODE |
| 证据等级 | $EVIDENCE_GRADE |
| 命名空间 | $NAMESPACE |
| 后端 URL | $BACKEND_URL |
| 演练时间 | $TIMESTAMP |
| 总耗时 | ${DR_TOTAL}ms |

## 2. 场景1: 主库故障 → 备库切换

$(echo "$RESULT1" | python3 -c "import json,sys; d=json.load(sys.stdin); print(f'- RTO: {d.get(\"rto_ms\")}ms'); print(f'- RPO: {d.get(\"rpo_ms\")}ms'); print(f'- 切换前状态: {d.get(\"pre_status\",\"-\")}'); print(f'- 切换后状态: {d.get(\"post_status\",\"-\")}'); print(f'- 执行: {d.get(\"executed\",False)}')" 2>/dev/null || echo "$RESULT1")

- 结果: $V1

## 3. 场景2: 网络分区 → 服务降级

$(echo "$RESULT2" | python3 -c "import json,sys; d=json.load(sys.stdin); print(f'- 恢复时间: {d.get(\"recovery_ms\")}ms'); print(f'- 降级触发: {\"是\" if d.get(\"degraded\") else \"否\"}'); print(f'- 执行: {d.get(\"executed\",False)}')" 2>/dev/null || echo "$RESULT2")

- 结果: $V2

## 4. 场景3: 磁盘满 → 告警 + 自动清理

$(echo "$RESULT3" | python3 -c "import json,sys; d=json.load(sys.stdin); print(f'- 清理前使用率: {d.get(\"pre_usage\")}%'); print(f'- 清理后使用率: {d.get(\"post_usage\")}%'); print(f'- 自动清理: {\"是\" if d.get(\"auto_cleaned\") else \"否\"}'); print(f'- 执行: {d.get(\"executed\",False)}')" 2>/dev/null || echo "$RESULT3")

- 结果: $V3

## 5. RTO/RPO 汇总

| 场景 | RTO | RPO | 结论 |
|------|-----|-----|------|
| 主库故障 | $(echo "$RESULT1" | python3 -c "import json,sys; print(json.load(sys.stdin).get('rto_ms','-'))" 2>/dev/null)ms | $(echo "$RESULT1" | python3 -c "import json,sys; print(json.load(sys.stdin).get('rpo_ms','-'))" 2>/dev/null)ms | $V1 |
| 网络分区 | $(echo "$RESULT2" | python3 -c "import json,sys; print(json.load(sys.stdin).get('recovery_ms','-'))" 2>/dev/null)ms | - | $V2 |
| 磁盘满 | - | - | $V3 |

## 6. 演练时间线

时间线数据见: $TIMELINE_FILE

## 7. 说明（证据边界）

- 证据等级：$EVIDENCE_GRADE
- SIMULATE 为本地模拟（不真正停库 / 不断网 / 不写满磁盘），仅用于脚本自检，**不得**作为 RTO/RPO 达标或 PR-1 P3 证据。
- REAL 模式需真实工作负载（app=postgres-primary Pod、deploy/api-gateway）；前置不满足直接 INCONCLUSIVE（exit 3）。
- REAL 场景3（磁盘满注入）尚未实现，如实标记未执行；因此 real 模式当前不会全场景通过（exit 1）。
- 建议每季度在真实环境执行一次实战演练并补充真实证据。
EOF

log "INFO" "报告已生成: $REPORT_FILE"
log "INFO" "时间线已保存: $TIMELINE_FILE"

echo ""
echo "========== 灾备演练完成 =========="
echo "报告: $REPORT_FILE"
echo "时间线: $TIMELINE_FILE"
echo "日志: $OUT_DIR/dr-log-$TIMESTAMP.txt"

EXIT_CODE=0
if [[ "$MODE" == "real" ]]; then
    for r in "$RESULT1" "$RESULT2" "$RESULT3"; do
        if ! printf '%s' "$r" | grep -q '"passed":true'; then
            EXIT_CODE=1
        fi
    done
fi
exit "$EXIT_CODE"