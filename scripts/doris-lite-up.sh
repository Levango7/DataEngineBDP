#!/usr/bin/env bash
# =============================================================================
# Doris Lite 一键启动 + 审计链路自检（Windows Docker Desktop / WSL2 后端）
#
# 用法:
#   bash scripts/doris-lite-up.sh          # 启动 + 自检
#   bash scripts/doris-lite-up.sh --check  # 只自检，不启动
#
# 本脚本幂等：重复执行安全。所有 Doris 命令走 docker exec，不依赖宿主机 mysql 客户端。
#
# 覆盖了三个必踩的坑（详见 docs/user-guide/doris-lite-local.md）：
#   1. WSL2 内核 vm.max_map_count < 2000000 / swap 未关 => BE 反复重启
#   2. audit_log 表无分区 => 审计 stream load 全部 ABORTED，scan_bytes 永远采集不到
#   3. 动态分区表不能手工 ADD PARTITION => 必须先 SET dynamic_partition.enable=false
# =============================================================================
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="$REPO_ROOT/design/deploy/dev/docker-compose-doris-lite.yml"
FE="sq-doris-lite-fe"
BE="sq-doris-lite-be"
CHECK_ONLY="${1:-}"

log()  { echo "[doris-lite] $*"; }
fail() { echo "[doris-lite] FAIL: $*" >&2; exit 1; }
pass() { echo "[doris-lite] PASS: $*"; }

# 在 FE 容器内执行 SQL，输出制表符分隔的裸值
fe_sql() {
  docker exec "$FE" mysql -uroot -P9030 -h127.0.0.1 -N -e "$1" 2>/dev/null
}

# ---------------------------------------------------------------- 0. Docker
command -v docker >/dev/null 2>&1 || fail "未找到 docker 命令"
docker info >/dev/null 2>&1 || fail "Docker daemon 未运行（请先启动 Docker Desktop）"

if [ "$CHECK_ONLY" != "--check" ]; then
  # ------------------------------------------------- 1. WSL2 内核参数（必做）
  # Doris BE 的 start_be.sh 在 max_map_count < 2000000 或 swap 未关时直接退出。
  # 注意：docker-desktop 发行版每次重启都会重置这两个值，所以每次启动都要重设。
  log "设置 WSL2 内核参数（Doris BE 硬性要求）"
  wsl -d docker-desktop -u root -- sysctl -w vm.max_map_count=2000000 >/dev/null 2>&1 \
    || log "WARN: 无法设置 vm.max_map_count（若 BE 起不来请手工执行该命令）"
  wsl -d docker-desktop -u root -- sysctl -w vm.swappiness=0 >/dev/null 2>&1 \
    || log "WARN: 无法设置 vm.swappiness"

  # ------------------------------------------------------------- 2. 启动集群
  log "启动 Doris Lite（FE + BE）"
  docker compose -f "$COMPOSE_FILE" up -d >/dev/null 2>&1 || fail "docker compose up 失败"
fi

# ------------------------------------------------------- 3. 等待 FE/BE 健康
log "等待容器健康..."
for i in $(seq 1 40); do
  fe=$(docker inspect -f '{{.State.Health.Status}}' "$FE" 2>/dev/null || echo "none")
  be=$(docker inspect -f '{{.State.Health.Status}}' "$BE" 2>/dev/null || echo "none")
  if [ "$fe" = "healthy" ] && [ "$be" = "healthy" ]; then break; fi
  [ $((i % 6)) -eq 0 ] && log "  等待中... fe=$fe be=$be"
  sleep 10
done
[ "$(docker inspect -f '{{.State.Health.Status}}' "$FE" 2>/dev/null)" = "healthy" ] || fail "FE 未在超时内 healthy"
[ "$(docker inspect -f '{{.State.Health.Status}}' "$BE" 2>/dev/null)" = "healthy" ] || fail "BE 未在超时内 healthy"
pass "FE/BE 容器 healthy"

# ------------------------------------------------ 4. 等待 BE 向 FE 注册
# 容器 healthy 不等于 BE 已注册进集群；online_backend_num 需要 >= 1 才能建表/写入。
log "等待 BE 向 FE 注册..."
for i in $(seq 1 30); do
  n=$(curl -s -m 5 http://localhost:18031/api/health 2>/dev/null | grep -o '"online_backend_num":[0-9]*' | cut -d: -f2)
  [ -n "$n" ] && [ "$n" -ge 1 ] && break
  [ $((i % 6)) -eq 0 ] && log "  等待中... online_backend_num=${n:-?}"
  sleep 10
done
[ "${n:-0}" -ge 1 ] || fail "BE 未注册到 FE（online_backend_num=${n:-0}），无法建表"
pass "BE 已注册（online_backend_num=$n）"

# ------------------------------------------------ 5. 开启审计插件 + 修分区
# 坑：audit_log 是动态分区表且 create_history_partition=false，容器新建后
# 一个分区都没有 => 审计 stream load 全部 ABORTED（data cannot be inserted into
# table with empty partition）=> scan_bytes 永远采集不到。
log "开启审计插件并修复 audit_log 分区"
fe_sql "SET GLOBAL enable_audit_plugin=true;" >/dev/null

part_count=$(fe_sql "SHOW PARTITIONS FROM __internal_schema.audit_log;" | grep -c . || true)
if [ "${part_count:-0}" -eq 0 ]; then
  # 动态分区表禁止手工 ADD PARTITION，须先关掉动态分区
  fe_sql "ALTER TABLE __internal_schema.audit_log SET (\"dynamic_partition.enable\" = \"false\");" >/dev/null
  today=$(date -u +%Y-%m-%d)
  next=$(date -u -d "+1 day" +%Y-%m-%d)
  far=$(date -u -d "+30 day" +%Y-%m-%d)
  for v in "$today" "$next" "$far"; do
    n="p$(echo "$v" | tr -d '-')"
    # 与既有分区范围重叠时 Doris 会报 range intersected，忽略即可：
    # 真正的验收标准是第 7 步的 scan_bytes 是否落库。
    fe_sql "ALTER TABLE __internal_schema.audit_log ADD PARTITION IF NOT EXISTS $n VALUES LESS THAN (\"$v\");" >/dev/null || true
  done
  part_count=$(fe_sql "SHOW PARTITIONS FROM __internal_schema.audit_log;" | grep -c . || true)
  [ "${part_count:-0}" -ge 1 ] || fail "audit_log 分区创建失败"
  pass "audit_log 分区已创建（$today / $next / $far）"
else
  log "audit_log 已有 $part_count 个分区，跳过"
fi

# ------------------------------------------------------- 6. 建表 + 写入样例
fe_sql "CREATE DATABASE IF NOT EXISTS sq_test;" >/dev/null
fe_sql "CREATE TABLE IF NOT EXISTS sq_test.scan_bytes_probe (
          id INT, city VARCHAR(64), amount DOUBLE
        ) ENGINE=OLAP DUPLICATE KEY(id)
        DISTRIBUTED BY HASH(id) BUCKETS 1
        PROPERTIES ('replication_num'='1');" >/dev/null
fe_sql "INSERT INTO sq_test.scan_bytes_probe VALUES (1,'北京',100.5),(2,'上海',200.5),(3,'广州',300.5);" >/dev/null
rows=$(fe_sql "SELECT COUNT(*) FROM sq_test.scan_bytes_probe;" | head -1)
[ "${rows:-0}" -ge 1 ] || fail "测试表写入失败"
pass "测试表 sq_test.scan_bytes_probe 就绪（$rows 行）"

# ------------------------------------------- 7. 触发审计并校验 scan_bytes
# 注意：Doris 审计是【异步批写】，查询发生后 2~3 分钟才在 audit_log 里可见。
# 所以这里轮询等待，而不是查一次就判失败。
log "触发查询并等待审计落盘（异步批写，通常 2~3 分钟）..."
probe="doris_lite_probe_$(date +%s)"
fe_sql "SELECT '$probe' AS tag, city, amount FROM sq_test.scan_bytes_probe WHERE amount > 50;" >/dev/null

found=""
for i in $(seq 1 24); do
  hit=$(fe_sql "SELECT scan_bytes FROM __internal_schema.audit_log WHERE stmt LIKE '%$probe%' AND scan_bytes > 0 LIMIT 1;" | head -1)
  if [ -n "$hit" ] && [ "${hit:-0}" -gt 0 ]; then found="$hit"; break; fi
  [ $((i % 4)) -eq 0 ] && log "  等待审计刷入... (${i}0s)"
  sleep 10
done
[ -n "$found" ] || fail "超时：audit_log 中未出现该查询的 scan_bytes 记录（审计插件或分区仍有问题）"
pass "审计链路正常：scan_bytes=$found"

echo
echo "=== Doris Lite 就绪 ==="
echo "  FE MySQL 协议 : localhost:18030  (容器 9030)"
echo "  FE HTTP / UI  : http://localhost:18031"
echo "  测试表        : sq_test.scan_bytes_probe"
echo "  网关侧注入    : DORIS_URL=http://localhost:18030 DORIS_USERNAME=root"
echo "  网关需额外开  : --app.backend.doris.scan-stats-enabled=true"
