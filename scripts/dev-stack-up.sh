#!/usr/bin/env bash
# =============================================================================
# 本地全栈一键启动：Doris Lite + 后端服务 + 前端 + 演示数据
#
# 目标：让前端 60 个菜单里能出真实数据的那批页面立刻可用，
#       不用每次手工拼 docker compose 命令 + 改代理端口 + 灌种子。
#
# 用法:
#   bash scripts/dev-stack-up.sh          # 完整启动（含前端前台运行，Ctrl+C 退出）
#   bash scripts/dev-stack-up.sh --no-ui  # 只起后端与 Doris，不起前端
#
# 组成（每一步都可单独跑）：
#   1. scripts/doris-lite-up.sh                       Doris Lite 集群 + 审计链路自检
#   2. docker network connect                        把 Doris 接入 compose 网络
#   3. docker compose up (带 local-doris override)   后端 9 个服务
#   4. scripts/seed-business-demo.sh                 业务演示种子数据
#   5. scripts/frontend-dev-up.sh                    前端（26 条代理已桥接）
#
# 登录：admin / admin （encaps-layer 本地认证，无需 Keycloak）
# =============================================================================
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE="$ROOT/tests/integration/docker-compose.yml"
OVERRIDE="$ROOT/tests/integration/docker-compose.local-doris.yml"

# 只起这 9 个：覆盖约 30 个菜单，其余服务需时另加（见下方注释）
SERVICES=(catalog encaps-layer encaps-tenant encaps-data sql-gateway
          asset-exchange business-portal industry-templates open-api-catalog)
# 想全量铺开（另需约 10~12 GB 内存）：
#   docker compose -f "$COMPOSE" --profile nightly-extra up -d --wait

log() { echo "[dev-stack] $*"; }
fail() { echo "[dev-stack] FAIL: $*" >&2; exit 1; }

command -v docker >/dev/null 2>&1 || fail "未找到 docker"
docker info >/dev/null 2>&1 || fail "Docker daemon 未运行（请先启动 Docker Desktop）"

# 内存水位预检：2026-12-01 实测过宿主 OOM 把 7 个容器 SIGKILL 掉（Exited 255）。
# 低于阈值时先警告，避免"起一半被杀"、排查半天以为代码有问题。
FREE_GB=$(powershell -NoProfile -Command '(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB' 2>/dev/null | tr -d '\r' | awk '{printf "%.1f", $1}')
if [ -n "$FREE_GB" ] && awk -v v="$FREE_GB" 'BEGIN{exit (v < 3.0) ? 0 : 1}'; then
  log "⚠️  宿主可用内存仅 ${FREE_GB} GB —— 启动 9 个服务有被 OOM SIGKILL 的风险"
  log "    建议先清理：docker builder prune -f && docker volume prune -f"
  log "    （docker system df 显示本机 Build Cache 可回收约 10 GB、Volumes 约 9.7 GB）"
else
  log "     可用内存 ${FREE_GB} GB"
fi

# ---------------------------------------------------------- 1. Doris Lite
log "1/5 启动 Doris Lite 集群..."
bash "$ROOT/scripts/doris-lite-up.sh" >/dev/null 2>&1 || fail "Doris Lite 启动失败（详见 scripts/doris-lite-up.sh 输出）"
log "     Doris 就绪 (FE MySQL 18030 / HTTP 18031)"

# ------------------------------------------------- 2. 接入 compose 网络
log "2/5 把 Doris / Elasticsearch 接入 compose 网络 integration_it-net..."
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
log "3/5 启动后端服务（${#SERVICES[@]} 个）..."
docker compose -f "$COMPOSE" -f "$OVERRIDE" up -d --wait --wait-timeout 600 "${SERVICES[@]}" \
  || fail "后端启动失败，用 docker compose -f $COMPOSE -f $OVERRIDE ps 查看"
log "     后端就绪"

# ---------------------------------------------------------- 4. 种子数据
log "4/5 灌入业务演示种子数据..."
bash "$ROOT/scripts/seed-business-demo.sh" 2>&1 | grep -E "创建成功|创建失败|跳过|完成" | head -12
log "     种子完成"

# ------------------------------------------------------------ 5. 前端
if [ "${1:-}" = "--no-ui" ]; then
  log "5/5 跳过前端（--no-ui）"
  echo
  echo "=== 后端栈就绪 ==="
  echo "  前端代理基址: http://localhost:5173 (需自行 bash scripts/frontend-dev-up.sh)"
  exit 0
fi

log "5/5 启动前端..."
echo
echo "=== 打开 http://localhost:5173  登录 admin / admin ==="
echo "=== Ctrl+C 退出前端 ==="
exec bash "$ROOT/scripts/frontend-dev-up.sh"
