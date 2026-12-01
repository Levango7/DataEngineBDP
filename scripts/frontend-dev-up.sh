#!/usr/bin/env bash
# =============================================================================
# 前端启动（对接 tests/integration/docker-compose.yml 全栈）
#
# 背景：vite.config.ts 里 26 条代理的默认 target 指向各服务的【原生端口】
#       (8080/8081/8082/.../8094)，而 tests/integration/docker-compose.yml
#       把这些服务映射到【18080-18109】。两者不重叠 => 前端全量 404。
#       本脚本把 26 个 VITE_*_TARGET 全部桥接到 compose 的宿主机端口。
#
# 前置：
#   1. docker compose -f tests/integration/docker-compose.yml up -d --wait
#      # 需要更多服务时加 --profile nightly-extra（8 个）/ --profile karmada-extra（4 个）
#   2. cd frontend && npm install
#
# 用法：bash scripts/frontend-dev-up.sh
# =============================================================================
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT/frontend" || exit 1

# ---- 默认 profile 服务（15 个应用服务）----
export VITE_API_TARGET="http://127.0.0.1:18080"                 # encaps-layer      :8080
export VITE_ENCAPS_TENANT_TARGET="http://127.0.0.1:18090"      # encaps-tenant     :8081
export VITE_SQL_GATEWAY_TARGET="http://127.0.0.1:18081"         # sql-gateway       :8081
export VITE_RULE_ENGINE_TARGET="http://127.0.0.1:18083"         # rule-engine       :8083
export VITE_CATALOG_TARGET="http://127.0.0.1:18082"             # catalog           :8082
export VITE_METADATA_TARGET="http://127.0.0.1:18084"            # cost-model        :8084
export VITE_BI_TARGET="http://127.0.0.1:18087"                 # finops-dashboard  :8085
export VITE_OPS_TARGET="http://127.0.0.1:18097"                 # query-api         :8090
export VITE_API_CATALOG_TARGET="http://127.0.0.1:18095"         # open-api-catalog  :8090
export VITE_TEMPLATES_TARGET="http://127.0.0.1:18096"           # industry-templates:8091
export VITE_BUSINESS_PORTAL_TARGET="http://127.0.0.1:18093"     # business-portal   :8088
export VITE_ASSET_EXCHANGE_TARGET="http://127.0.0.1:18094"      # asset-exchange    :8087
export VITE_LLMOPS_TARGET="http://127.0.0.1:18106"              # llmops            :8080
export VITE_STREAM_BATCH_TARGET="http://127.0.0.1:18103"        # stream-batch-sched:18086
export VITE_REGISTRY_TARGET="http://127.0.0.1:18089"            # model-registry    :18089
export VITE_AI_TARGET="http://127.0.0.1:18092"                  # ai-assistant      :18110
export VITE_VECTOR_TARGET="http://127.0.0.1:18091"               # vector-engine     :8086
export VITE_LINEAGE_TARGET="http://127.0.0.1:18099"             # lineage-analyzer  :8086
export VITE_ENCAPS_DATA_TARGET="http://127.0.0.1:18104"         # encaps-data       :8083
export VITE_ENCAPS_GATEWAY_TARGET="http://127.0.0.1:18105"      # encaps-gateway    :8082
export VITE_INFRA_ORCHESTRATOR_TARGET="http://127.0.0.1:18098"  # infra-orchestrator:8085
export VITE_FAILOVER_API_TARGET="http://127.0.0.1:18107"        # failover-api      :8094

# ---- 栈外服务（不在 compose 内，需另行启动；保持默认即指向原生端口）----
#   tag-engine(8080) / ml-platform(8080) / batch-pipeline(8080)
#   metadata-collector(8084) / llm-gateway(8084)
#   flink-cdc 是库形态无独立进程 -> VITE_FLINK_CDC_TARGET 保持 8098（该组功能必然 404）

echo "[frontend-dev] 26 条代理已桥接到 compose 端口 (18080-18109)"
echo "[frontend-dev] 启动 vite dev server -> http://localhost:5173"
echo "[frontend-dev] 登录账号: admin / admin   (encaps-layer 本地认证，compose 已开 APP_SECURITY_LOCAL_AUTH_ENABLED)"
echo "[frontend-dev] 灌演示数据: bash scripts/seed-business-demo.sh"

exec npm run dev
