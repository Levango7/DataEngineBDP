#!/usr/bin/env bash
# =============================================================================
# 本地全栈一键启动：Doris Lite + 后端服务 + 前端 + 演示数据
#
# 目标：让前端 60 个菜单里能出真实数据的那批页面立刻可用，
#       不用每次手工拼 docker compose 命令 + 改代理端口 + 灌种子。
#
# 用法:
#   bash scripts/dev-stack-up.sh              # 默认全铺；内存不足自动降级到核心档
#   bash scripts/dev-stack-up.sh --no-ui      # 只起后端与 Doris，不起前端
#   FULL_STACK=1 bash scripts/dev-stack-up.sh # 强制全铺（忽略内存检查）
#   CORE_ONLY=1 bash scripts/dev-stack-up.sh  # 强制只起核心档
#
# 服务分两档：
#   核心档（9 个，约 1.4 GB 常驻）：
#     catalog encaps-layer encaps-tenant encaps-data sql-gateway
#     asset-exchange business-portal industry-templates open-api-catalog
#     → 覆盖约 30 个菜单：数据标准/治理资产/租户/Doris 引擎/SQL 工作台/检索 等
#   全铺档（额外 9 个，共 18 个，约 2.9 GB 常驻）：
#     prometheus rule-engine query-api vector-engine ai-assistant
#     infra-orchestrator stream-batch-scheduler lineage-analyzer encaps-gateway
#     → 再覆盖运维类页面：作业调度/质量规则/编排 DAG/血缘/向量/AI 助手
#
# 为什么需要降级：2026-12-01 实测本机（31.2 GB，同时跑着其它项目的容器）
# 可用内存一度只剩 0.3 GB，构建期峰值把宿主压过线，OOM killer 一次性 SIGKILL
# 掉全部 18 个容器（Exited 255）。故按可用内存选档，别硬铺。
#
# 组成（每一步都可单独跑）：
#   1. scripts/doris-lite-up.sh                       Doris Lite 集群 + 审计链路自检
#   2. docker network connect                        把 Doris 接入 compose 网络
#   3. docker compose up (带 local-doris override)   后端服务（按内存选档）
#   4. scripts/seed-business-demo.sh                 业务演示种子数据
#   5. scripts/seed-ops-demo.sh                      运维类种子数据（全铺档才跑）
#   6. scripts/frontend-dev-up.sh                    前端（26 条代理已桥接）
#
# 登录：admin / admin （encaps-layer 本地认证，无需 Keycloak）
# =============================================================================
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE="$ROOT/tests/integration/docker-compose.yml"
OVERRIDE="$ROOT/tests/integration/docker-compose.local-doris.yml"

# 核心档：业务型页面主要依赖的这批
CORE_SERVICES=(catalog encaps-layer encaps-tenant encaps-data sql-gateway
               asset-exchange business-portal industry-templates open-api-catalog)

# 全铺档 = 核心 + 运维类这批（nightly-extra profile 里的服务 + 其依赖）
EXTRA_SERVICES=(prometheus rule-engine query-api vector-engine ai-assistant
                 infra-orchestrator stream-batch-scheduler lineage-analyzer encaps-gateway)
FULL_SERVICES=("${CORE_SERVICES[@]}" "${EXTRA_SERVICES[@]}")

# 选档阈值（GB）：实测 18 个服务常驻约 2.9 GB、9 个约 1.4 GB
FULL_MIN_GB="${FULL_MIN_GB:-3.0}"
CORE_MIN_GB="${CORE_MIN_GB:-2.0}"

log() { echo "[dev-stack] $*"; }
fail() { echo "[dev-stack] FAIL: $*" >&2; exit 1; }

command -v docker >/dev/null 2>&1 || fail "未找到 docker"
docker info >/dev/null 2>&1 || fail "Docker daemon 未运行（请先启动 Docker Desktop）"

# ---------------------------------------------------------- 0. 内存选档
FREE_GB=$(powershell -NoProfile -Command '(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB' 2>/dev/null | tr -d '\r' | awk '{printf "%.1f", $1}')

if [ "${FULL_STACK:-0}" = "1" ]; then
  MODE="full"
  log "     可用内存 ${FREE_GB} GB —— FULL_STACK=1，强制全铺（忽略内存检查）"
elif [ "${CORE_ONLY:-0}" = "1" ]; then
  MODE="core"
  log "     可用内存 ${FREE_GB} GB —— CORE_ONLY=1，强制核心档"
elif [ -z "$FREE_GB" ]; then
  MODE="full"
  log "     读不到宿主可用内存，默认全铺"
elif awk -v v="$FREE_GB" -v t="$FULL_MIN_GB" 'BEGIN{exit (v >= t) ? 0 : 1}'; then
  MODE="full"
  log "     可用内存 ${FREE_GB} GB ≥ ${FULL_MIN_GB} GB —— 全铺 ${#FULL_SERVICES[@]} 个服务"
else
  MODE="core"
  log "⚠️  可用内存仅 ${FREE_GB} GB < ${FULL_MIN_GB} GB —— 自动降级到核心档 ${#CORE_SERVICES[@]} 个服务"
  log "    运维类页面（作业调度/质量规则/编排 DAG/血缘/向量/AI 助手）将无数据"
  log "    注：已在运行的额外服务不会被停止（compose up 只增不删），要完全回到核心档请手动 stop"
  if awk -v v="$FREE_GB" -v t="$CORE_MIN_GB" 'BEGIN{exit (v >= t) ? 0 : 1}'; then
    log "    建议先清理：docker builder prune -f && docker volume prune -f"
    log "    （本机 Build Cache 与 Volumes 各有约 10 GB 可回收）"
  else
    log "    ⚠️ 内存仍低于 ${CORE_MIN_GB} GB，核心档也有被 OOM SIGKILL 的风险"
  fi
  log "    要强行全铺：FULL_STACK=1 bash scripts/dev-stack-up.sh"
fi

if [ "$MODE" = "full" ]; then
  SERVICES=("${FULL_SERVICES[@]}")
else
  SERVICES=("${CORE_SERVICES[@]}")
fi

# ---------------------------------------------------------- 1. Doris Lite
log "1/6 启动 Doris Lite 集群..."
bash "$ROOT/scripts/doris-lite-up.sh" >/dev/null 2>&1 || fail "Doris Lite 启动失败（详见 scripts/doris-lite-up.sh 输出）"
log "     Doris 就绪 (FE MySQL 18030 / HTTP 18031)"

# ------------------------------------------------- 2. 接入 compose 网络
log "2/6 把 Doris / Elasticsearch 接入 compose 网络 integration_it-net..."
# 注：ES 用容器名互访（它的 IP 会随容器重启变化，写死 IP 必失效）；
#     容器不存在时跳过 —— ES 是可选依赖，缺它时检索页自动降级为 LIKE 检索。
for c in sq-doris-lite-fe sq-doris-lite-be elasticsearch-mcp; do
  if ! docker inspect "$c" >/dev/null 2>&1; then
    log "     跳过 $c（容器不存在）"
    continue
  fi
  docker inspect -f '{{range $k,$v := .NetworkSettings.Networks}}{{$k}} {{end}}' "$c" 2>/dev/null \
    | grep -q integration_it-net || docker network connect integration_it-net "$c" >/dev/null 2>&1
done
log "     网络就绪"

# ---------------------------------------------------------- 3. 后端服务
log "3/6 启动后端服务（${#SERVICES[@]} 个，档位=${MODE}）..."
# nightly-extra profile 必须带上，否则 query-api / vector-engine 等不会被创建
COMPOSE_PARALLEL_LIMIT=1 docker compose -f "$COMPOSE" -f "$OVERRIDE" \
  --profile nightly-extra up -d --wait --wait-timeout 600 "${SERVICES[@]}" \
  || fail "后端启动失败，用 docker compose -f $COMPOSE -f $OVERRIDE ps 查看"
log "     后端就绪"

# ---------------------------------------------------------- 4. 业务种子
log "4/6 灌入业务演示种子数据..."
bash "$ROOT/scripts/seed-business-demo.sh" 2>&1 | grep -E "创建成功|创建失败|跳过|完成" | head -12
log "     业务种子完成"

# ---------------------------------------------------------- 5. 运维种子
if [ "$MODE" = "full" ]; then
  log "5/6 灌入运维类种子数据（作业/质量规则/编排 DAG）..."
  bash "$ROOT/scripts/seed-ops-demo.sh" 2>&1 | grep -E "创建成功|创建失败|跳过|完成|流批 DAG" | head -12
  log "     运维种子完成"
else
  log "5/6 跳过运维种子（核心档无运维类服务）"
fi

# ------------------------------------------------------------ 6. 前端
if [ "${1:-}" = "--no-ui" ]; then
  log "6/6 跳过前端（--no-ui）"
  echo
  echo "=== 后端栈就绪（档位=${MODE}，${#SERVICES[@]} 个服务）==="
  echo "  前端代理基址: http://localhost:5173 (需自行 bash scripts/frontend-dev-up.sh)"
  exit 0
fi

log "6/6 启动前端..."
echo
echo "=== 打开 http://localhost:5173  登录 admin / admin ==="
echo "=== Ctrl+C 退出前端 ==="
exec bash "$ROOT/scripts/frontend-dev-up.sh"
