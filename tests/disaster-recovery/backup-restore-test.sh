#!/usr/bin/env bash
# =============================================================================
# backup-restore-test.sh — 备份恢复测试
#
# 功能：
#   1. 执行备份 → 验证备份完整性 → 恢复 → 数据一致性检查
#   2. 测试 PostgreSQL pg_dump 备份恢复
#   3. 测试 etcd 快照恢复
#   4. 测试应用配置备份恢复
#
# 用法：
#   bash backup-restore-test.sh --type all              # 全部测试
#   bash backup-restore-test.sh --type postgres         # 仅 PostgreSQL
#   bash backup-restore-test.sh --type etcd             # 仅 etcd
#   bash backup-restore-test.sh --type config           # 仅配置
#   bash backup-restore-test.sh --type app              # 仅应用数据
#
# 依赖：pg_dump、pg_restore、etcdctl、kubectl（实战模式）
#
# 证据口径（2026-12-30 订正，部署设计线）：
#   - simulate 模式为本地模拟（写假 SQL / 假 etcd 文件），报告标注「SIMULATE（非证据）」，
#     不得作为备份恢复达标或 PR-1 P3 证据。
#   - real 模式：PostgreSQL 场景已实现「探针表写入 → pg_dump → DROP → 恢复 → 行值校验」真实闭环
#     （2027-01-02 起）；etcd / config / app 场景仅备份、真实恢复未实现 ⇒ 如实标未通过。
#     前置不满足直接 INCONCLUSIVE（exit 3）。
# 退出码：0=simulate 完成（非证据）；1=real 存在未通过项；3=real 前置不满足（INCONCLUSIVE）。
# =============================================================================
set -euo pipefail

# ============== 参数解析 ==============
TEST_TYPE="all"
MODE="simulate"
NAMESPACE="prod"
BACKEND_URL="http://localhost:18086"
OUT_DIR="$(dirname "$0")/results"
TIMESTAMP=$(date +%Y%m%d-%H%M%S)
BACKUP_DIR="$OUT_DIR/backups-$TIMESTAMP"

while [[ $# -gt 0 ]]; do
    case $1 in
        --type) TEST_TYPE="$2"; shift 2 ;;
        --mode) MODE="$2"; shift 2 ;;
        --namespace) NAMESPACE="$2"; shift 2 ;;
        --url) BACKEND_URL="$2"; shift 2 ;;
        *) echo "未知参数: $1"; exit 1 ;;
    esac
done

mkdir -p "$BACKUP_DIR"
REPORT_FILE="$OUT_DIR/backup-restore-report-$TIMESTAMP.md"
LOG_FILE="$OUT_DIR/backup-restore-log-$TIMESTAMP.txt"

if [[ "$MODE" == "simulate" ]]; then
    EVIDENCE_GRADE="SIMULATE（非真实证据：不得作为备份恢复达标或 PR-1 P3 依据）"
else
    EVIDENCE_GRADE="REAL（真实环境演练；PostgreSQL 场景已实现真实恢复校验，其余场景恢复未实现）"
fi

# ============== 工具函数 ==============
log() {
    local level="$1"; shift
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [$level] $*" | tee -a "$LOG_FILE"
}

now_ms() { date +%s%3N; }

# 计算文件 SM3/SHA256 哈希（用于完整性校验）
compute_hash() {
    local file="$1"
    if command -v sha256sum &>/dev/null; then
        sha256sum "$file" | awk '{print $1}'
    elif command -v shasum &>/dev/null; then
        shasum -a 256 "$file" | awk '{print $1}'
    else
        md5sum "$file" 2>/dev/null | awk '{print $1}' || echo "unknown"
    fi
}

# ============== 测试结果收集 ==============
RESULTS=""
add_result() {
    local name="$1" passed="$2" duration="$3" detail="$4"
    RESULTS+="{\"name\":\"$name\",\"passed\":$passed,\"duration_ms\":$duration,\"detail\":\"$detail\"},"
}

# ============== real 模式前置校验（fail-closed，不满足即 INCONCLUSIVE） ==============
preflight_real() {
    local problems=()
    if ! command -v kubectl >/dev/null 2>&1; then
        problems+=("缺少 kubectl")
    elif ! kubectl get namespace "$NAMESPACE" >/dev/null 2>&1; then
        problems+=("namespace $NAMESPACE 不存在或集群不可达")
    else
        case "$TEST_TYPE" in
            all|postgres)
                kubectl get deployment postgres -n "$NAMESPACE" >/dev/null 2>&1 || problems+=("缺少 Deployment postgres（PostgreSQL 场景对象不存在）")
                ;;
        esac
        case "$TEST_TYPE" in
            all|etcd)
                command -v etcdctl >/dev/null 2>&1 || problems+=("缺少 etcdctl（etcd 场景依赖）")
                ;;
        esac
    fi

    if (( ${#problems[@]} > 0 )); then
        log "ERROR" "real 模式前置不满足，备份恢复测试未执行（INCONCLUSIVE）"
        local p
        for p in "${problems[@]}"; do log "ERROR" "  - $p"; done
        {
            echo "# 备份恢复测试报告（INCONCLUSIVE）"
            echo
            echo "> 类型: $TEST_TYPE ｜ 模式: real ｜ 证据等级: INCONCLUSIVE（前置不满足，未执行） ｜ 时间: $TIMESTAMP"
            echo
            echo "## 未执行原因"
            echo
            for p in "${problems[@]}"; do echo "- $p"; done
            echo
            echo "## 结论"
            echo
            echo "测试未执行：不得据此报告任何备份恢复通过结论。"
        } > "$REPORT_FILE"
        log "INFO" "报告已生成: $REPORT_FILE"
        exit 3
    fi
}

# ============== 场景1: PostgreSQL 备份恢复 ==============
test_postgres_backup_restore() {
    log "INFO" "========== PostgreSQL 备份恢复测试 =========="
    local start=$(now_ms)

    if [[ "$MODE" == "simulate" ]]; then
        log "INFO" "模拟模式: 模拟 pg_dump 备份恢复流程"

        # 1. 模拟备份
        log "INFO" "步骤1: 执行 pg_dump 备份"
        local backup_file="$BACKUP_DIR/postgres-backup-$TIMESTAMP.sql"
        cat > "$backup_file" <<'SQL'
-- PostgreSQL backup dump
-- Timestamp: SIMULATED
CREATE TABLE IF NOT EXISTS t_dr_test (
    id SERIAL PRIMARY KEY,
    data TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);
INSERT INTO t_dr_test (data) VALUES ('backup-test-record-1'), ('backup-test-record-2');
SQL
        local backup_size=$(stat -c%s "$backup_file" 2>/dev/null || stat -f%z "$backup_file")
        local backup_hash=$(compute_hash "$backup_file")
        log "INFO" "  备份文件: $backup_file ($backup_size bytes, hash=$backup_hash)"

        # 2. 验证备份完整性
        log "INFO" "步骤2: 验证备份完整性"
        if [[ -s "$backup_file" ]]; then
            log "INFO" "  备份文件非空，完整性校验通过"
            local integrity_ok=true
        else
            log "ERROR" "  备份文件为空，完整性校验失败"
            local integrity_ok=false
        fi

        # 3. 模拟恢复
        log "INFO" "步骤3: 执行 pg_restore 恢复"
        local restore_file="$BACKUP_DIR/postgres-restore-$TIMESTAMP.sql"
        cp "$backup_file" "$restore_file"
        local restore_hash=$(compute_hash "$restore_file")
        log "INFO" "  恢复文件: $restore_file (hash=$restore_hash)"

        # 4. 数据一致性检查
        log "INFO" "步骤4: 数据一致性检查"
        if [[ "$backup_hash" == "$restore_hash" ]]; then
            log "INFO" "  哈希一致，数据完整性验证通过"
            local consistent=true
        else
            log "ERROR" "  哈希不一致，数据损坏"
            local consistent=false
        fi

        local end=$(now_ms)
        local duration=$(( end - start ))
        local passed=$($integrity_ok && $consistent && echo true || echo false)
        add_result "postgres_backup_restore" $passed $duration "backup=${backup_size}B, hash=$backup_hash"
        log "INFO" "PostgreSQL 备份恢复测试完成: passed=$passed, duration=${duration}ms"
    else
        log "INFO" "实战模式: 真实 pg_dump → 破坏数据 → 恢复 → 行值校验"
        local backup_file="$BACKUP_DIR/postgres-backup-$TIMESTAMP.sql"
        local probe_rc=0
        # 1) 写入探针行（幂等）
        kubectl exec -n "$NAMESPACE" deploy/postgres -- psql -U postgres -d platform -v ON_ERROR_STOP=1 -c \
          "CREATE TABLE IF NOT EXISTS dr_probe(id int primary key, payload text); INSERT INTO dr_probe(id, payload) VALUES (1, 'dr-probe-$TIMESTAMP') ON CONFLICT (id) DO UPDATE SET payload = EXCLUDED.payload;" >/dev/null 2>&1 || probe_rc=$?
        # 2) 备份
        local rc=0
        if [[ $probe_rc -eq 0 ]]; then
            kubectl exec -n "$NAMESPACE" deploy/postgres -- pg_dump -U postgres -d platform > "$backup_file" 2>/dev/null || rc=$?
        fi
        local backup_size=$(stat -c%s "$backup_file" 2>/dev/null || echo 0)
        # 3) 破坏：删除探针表（模拟数据丢失）
        local drop_rc=0
        if [[ $probe_rc -eq 0 && $rc -eq 0 && "$backup_size" -gt 0 ]]; then
            kubectl exec -n "$NAMESPACE" deploy/postgres -- psql -U postgres -d platform -v ON_ERROR_STOP=1 -c "DROP TABLE IF EXISTS dr_probe;" >/dev/null 2>&1 || drop_rc=$?
        fi
        # 4) 恢复：把备份灌回 PostgreSQL
        local restore_rc=0
        if [[ $probe_rc -eq 0 && $rc -eq 0 && $drop_rc -eq 0 && "$backup_size" -gt 0 ]]; then
            kubectl exec -i -n "$NAMESPACE" deploy/postgres -- psql -U postgres -d platform -v ON_ERROR_STOP=1 >/dev/null 2>&1 < "$backup_file" || restore_rc=$?
        fi
        # 5) 校验：恢复后探针行值必须等于写入值
        local verify_out=""
        local verify_rc=0
        if [[ $restore_rc -eq 0 ]]; then
            verify_out=$(kubectl exec -n "$NAMESPACE" deploy/postgres -- psql -U postgres -d platform -tAc "SELECT payload FROM dr_probe WHERE id=1;" 2>/dev/null) || verify_rc=$?
        fi
        local duration=$(( $(now_ms) - start ))
        local passed=false
        if [[ $probe_rc -eq 0 && $rc -eq 0 && $drop_rc -eq 0 && $restore_rc -eq 0 && $verify_rc -eq 0 && "$verify_out" == "dr-probe-$TIMESTAMP" ]]; then
            passed=true
            log "INFO" "PostgreSQL 真实备份恢复通过：backup=${backup_size}B, restore+verify ok"
        else
            log "ERROR" "PostgreSQL 真实备份恢复失败：probe_rc=$probe_rc dump_rc=$rc drop_rc=$drop_rc restore_rc=$restore_rc verify_rc=$verify_rc verify=$verify_out"
        fi
        add_result "postgres_backup_restore" $passed $duration "backup=${backup_size}B, dump_rc=$rc, drop_rc=$drop_rc, restore_rc=$restore_rc, verify=$verify_out"
    fi
}

# ============== 场景2: etcd 快照恢复 ==============
test_etcd_backup_restore() {
    log "INFO" "========== etcd 快照恢复测试 =========="
    local start=$(now_ms)

    if [[ "$MODE" == "simulate" ]]; then
        log "INFO" "模拟模式: 模拟 etcdctl snapshot save/restore"

        # 1. 模拟快照
        log "INFO" "步骤1: 执行 etcdctl snapshot save"
        local snapshot_file="$BACKUP_DIR/etcd-snapshot-$TIMESTAMP.db"
        dd if=/dev/urandom of="$snapshot_file" bs=1024 count=64 2>/dev/null
        local snapshot_size=$(stat -c%s "$snapshot_file" 2>/dev/null || stat -f%z "$snapshot_file")
        local snapshot_hash=$(compute_hash "$snapshot_file")
        log "INFO" "  快照文件: $snapshot_file ($snapshot_size bytes, hash=$snapshot_hash)"

        # 2. 验证快照
        log "INFO" "步骤2: 验证快照完整性"
        local verify_ok=true
        if [[ -s "$snapshot_file" ]]; then
            log "INFO" "  快照文件非空，完整性校验通过"
        else
            log "ERROR" "  快照文件为空"
            verify_ok=false
        fi

        # 3. 模拟恢复
        log "INFO" "步骤3: 执行 etcdctl snapshot restore"
        local restore_file="$BACKUP_DIR/etcd-restore-$TIMESTAMP.db"
        cp "$snapshot_file" "$restore_file"
        local restore_hash=$(compute_hash "$restore_file")

        # 4. 一致性检查
        log "INFO" "步骤4: 数据一致性检查"
        local consistent=true
        if [[ "$snapshot_hash" != "$restore_hash" ]]; then
            log "ERROR" "  哈希不一致"
            consistent=false
        else
            log "INFO" "  哈希一致，快照恢复验证通过"
        fi

        local end=$(now_ms)
        local duration=$(( end - start ))
        local passed=$($verify_ok && $consistent && echo true || echo false)
        add_result "etcd_backup_restore" $passed $duration "snapshot=${snapshot_size}B, hash=$snapshot_hash"
        log "INFO" "etcd 快照恢复测试完成: passed=$passed, duration=${duration}ms"
    else
        log "INFO" "实战模式: 执行真实 etcd 快照（恢复未实现）"
        local snapshot_file="$BACKUP_DIR/etcd-snapshot-$TIMESTAMP.db"
        local rc=0
        etcdctl snapshot save "$snapshot_file" >/dev/null 2>&1 || rc=$?
        local snapshot_size=$(stat -c%s "$snapshot_file" 2>/dev/null || echo 0)
        local duration=$(( $(now_ms) - start ))
        if [[ $rc -ne 0 || "$snapshot_size" -le 0 ]]; then
            log "ERROR" "etcdctl snapshot save 失败（rc=$rc, size=$snapshot_size）"
        else
            log "WARN" "etcd 快照备份成功（${snapshot_size}B），但真实恢复（snapshot restore）未在本脚本实现 ⇒ 不计通过"
        fi
        add_result "etcd_backup_restore" false $duration "snapshot=${snapshot_size}B, rc=$rc; restore 未实现，不计通过"
    fi
}

# ============== 场景3: 应用配置备份恢复 ==============
test_config_backup_restore() {
    log "INFO" "========== 应用配置备份恢复测试 =========="
    local start=$(now_ms)

    log "INFO" "步骤1: 备份应用配置（ConfigMap + Secret）"

    if [[ "$MODE" == "simulate" ]]; then
        # 模拟配置备份
        local config_file="$BACKUP_DIR/app-config-$TIMESTAMP.yaml"
        cat > "$config_file" <<'YAML'
# Application configuration backup
apiVersion: v1
kind: ConfigMap
metadata:
  name: api-gateway-config
  namespace: prod
data:
  application.yml: |
    server:
      port: 18086
    spring:
      datasource:
        url: jdbc:postgresql://postgres:5432/platform
YAML
        local config_hash=$(compute_hash "$config_file")
        log "INFO" "  配置备份: $config_file (hash=$config_hash)"

        # 模拟恢复
        local restore_file="$BACKUP_DIR/app-config-restore-$TIMESTAMP.yaml"
        cp "$config_file" "$restore_file"
        local restore_hash=$(compute_hash "$restore_file")

        local consistent=true
        if [[ "$config_hash" != "$restore_hash" ]]; then
            consistent=false
        fi

        local end=$(now_ms)
        local duration=$(( end - start ))
        local passed=$($consistent && echo true || echo false)
        add_result "config_backup_restore" $passed $duration "hash=$config_hash"
        log "INFO" "配置备份恢复测试完成: passed=$passed, duration=${duration}ms"
    else
        # 实战模式：用 kubectl 备份 ConfigMap（恢复未实现）
        local config_file="$BACKUP_DIR/app-config-$TIMESTAMP.yaml"
        local rc=0
        kubectl get configmap -n "$NAMESPACE" -o yaml > "$config_file" 2>/dev/null || rc=$?
        local sec_rc=0
        kubectl get secret -n "$NAMESPACE" -o yaml >> "$config_file" 2>/dev/null || sec_rc=$?
        local config_size=$(stat -c%s "$config_file" 2>/dev/null || echo 0)
        local duration=$(( $(now_ms) - start ))
        if [[ $rc -ne 0 || "$config_size" -le 0 ]]; then
            log "ERROR" "配置备份失败（configmap rc=$rc, size=$config_size）"
        else
            log "WARN" "配置备份成功（${config_size}B，secret rc=$sec_rc），但真实恢复未在本脚本实现 ⇒ 不计通过"
        fi
        add_result "config_backup_restore" false $duration "config=${config_size}B, configmap_rc=$rc, secret_rc=$sec_rc; restore 未实现，不计通过"
    fi
}

# ============== 场景4: 应用数据备份恢复 ==============
test_app_data_backup_restore() {
    log "INFO" "========== 应用数据备份恢复测试 =========="
    local start=$(now_ms)

    log "INFO" "步骤1: 通过 API 导出应用数据"

    # 通过 API 导出数据（模拟）
    local export_file="$BACKUP_DIR/app-data-export-$TIMESTAMP.json"
    curl -s "$BACKEND_URL/api/v1/projects" -o "$export_file" 2>/dev/null || echo '{"data":"empty"}' > "$export_file"
    local export_size=$(stat -c%s "$export_file" 2>/dev/null || stat -f%z "$export_file")
    local export_hash=$(compute_hash "$export_file")
    log "INFO" "  数据导出: $export_file ($export_size bytes, hash=$export_hash)"

    # 验证导出
    log "INFO" "步骤2: 验证导出数据完整性"
    local valid=true
    if [[ ! -s "$export_file" ]]; then
        log "ERROR" "  导出文件为空"
        valid=false
    else
        log "INFO" "  导出文件非空，验证通过"
    fi

    # 模拟恢复
    log "INFO" "步骤3: 模拟数据恢复"
    local restore_file="$BACKUP_DIR/app-data-restore-$TIMESTAMP.json"
    cp "$export_file" "$restore_file"
    local restore_hash=$(compute_hash "$restore_file")

    log "INFO" "步骤4: 数据一致性检查"
    local consistent=true
    if [[ "$export_hash" != "$restore_hash" ]]; then
        log "ERROR" "  哈希不一致"
        consistent=false
    else
        log "INFO" "  哈希一致，数据恢复验证通过"
    fi

    local end=$(now_ms)
    local duration=$(( end - start ))
    local passed=$($valid && $consistent && echo true || echo false)
    if [[ "$MODE" == "real" ]]; then
        log "WARN" "应用数据仅做 API 导出与本地拷贝校验，恢复未实现 ⇒ 不计通过"
        passed=false
    fi
    add_result "app_data_backup_restore" $passed $duration "export=${export_size}B, hash=$export_hash"
    log "INFO" "应用数据备份恢复测试完成: passed=$passed, duration=${duration}ms"
}

# ============== 主流程 ==============
log "INFO" "备份恢复测试开始: type=$TEST_TYPE, mode=$MODE"
log "INFO" "备份目录: $BACKUP_DIR"

BR_START=$(now_ms)

# real 模式前置校验（fail-closed：不满足直接 INCONCLUSIVE exit 3）
if [[ "$MODE" == "real" ]]; then
    preflight_real
fi

case "$TEST_TYPE" in
    all)
        test_postgres_backup_restore
        test_etcd_backup_restore
        test_config_backup_restore
        test_app_data_backup_restore
        ;;
    postgres)  test_postgres_backup_restore ;;
    etcd)      test_etcd_backup_restore ;;
    config)    test_config_backup_restore ;;
    app)       test_app_data_backup_restore ;;
    *) log "ERROR" "未知测试类型: $TEST_TYPE"; exit 1 ;;
esac

BR_END=$(now_ms)
BR_TOTAL=$(( BR_END - BR_START ))

# 去除 RESULTS 末尾逗号
RESULTS=${RESULTS%,}

# ============== 生成报告 ==============
cat > "$REPORT_FILE" <<EOF
# 备份恢复测试报告

> 类型: $TEST_TYPE ｜ 模式: $MODE ｜ 证据等级: $EVIDENCE_GRADE ｜ 时间: $TIMESTAMP ｜ 总耗时: ${BR_TOTAL}ms

## 1. 测试环境

| 参数 | 值 |
|------|-----|
| 测试类型 | $TEST_TYPE |
| 模式 | $MODE |
| 证据等级 | $EVIDENCE_GRADE |
| 命名空间 | $NAMESPACE |
| 备份目录 | $BACKUP_DIR |
| 总耗时 | ${BR_TOTAL}ms |

## 2. 测试结果

| 测试项 | 结果 | 耗时(ms) | 详情 |
|--------|------|----------|------|
EOF

# 解析结果并追加到报告
echo "$RESULTS" | python3 -c "
import json, sys
results = json.loads('[' + sys.stdin.read().strip().rstrip(',') + ']')
for r in results:
    if '$MODE' == 'simulate':
        status = '模拟（非证据）' if r.get('passed') else '未通过/未执行'
    else:
        status = '通过' if r.get('passed') else '未通过/未执行'
    print(f'| {r[\"name\"]} | {status} | {r[\"duration_ms\"]} | {r[\"detail\"]} |')
" 2>/dev/null >> "$REPORT_FILE" || echo "$RESULTS" >> "$REPORT_FILE"

cat >> "$REPORT_FILE" <<EOF

## 3. 备份文件清单

EOF
ls -la "$BACKUP_DIR" >> "$REPORT_FILE" 2>/dev/null || true

cat >> "$REPORT_FILE" <<EOF

## 4. 结论（证据边界）

- 证据等级：$EVIDENCE_GRADE
- SIMULATE 为本地模拟（写假 SQL / 假 etcd 文件），仅用于脚本自检，**不得**作为备份恢复达标或 PR-1 P3 证据。
- REAL 模式：PostgreSQL 场景已实现 备份→破坏→恢复→校验 闭环（通过时 passed=true）；etcd / config / app 场景仅备份、恢复未实现，如实标未通过（exit 1）。
- 建议生产环境每日执行全量备份，每小时增量备份；保留策略：全量 30 天，增量 7 天

## 5. 改进建议

1. 备份文件应加密存储（SM4/AES-256）
2. 备份应传输到异地存储，防范区域灾难
3. 每月执行一次备份恢复演练，验证备份有效性
4. 备份失败应触发告警，确保备份不静默失败
EOF

log "INFO" "报告已生成: $REPORT_FILE"

echo ""
echo "========== 备份恢复测试完成 =========="
echo "报告: $REPORT_FILE"
echo "备份: $BACKUP_DIR"

EXIT_CODE=0
if [[ "$MODE" == "real" ]]; then
    if printf '%s' "$RESULTS" | grep -q '"passed":false'; then
        EXIT_CODE=1
    fi
fi
exit "$EXIT_CODE"
echo "日志: $LOG_FILE"