#!/usr/bin/env bash
# =============================================================================
# 运维类页面演示种子（infra / 调度 / 质量 / 编排 四组）
#
# 目标：把"能访问但列表为空"的运维类页面填上内容 —— 集群/作业/质量规则/编排 DAG。
#
# 覆盖的页面（前端路由）:
#   /infra-machine /infra-k8s /infra-net /infra-store /infra-sched   ← 集群供给编排
#   /dev-sched（作业与流批调度）                                    ← stream-batch-scheduler
#   /quality（质量规则）                                            ← rule-engine
#   /orchestrator/dag（编排 DAG 可视化）                            ← rule-engine
#
# 幂等：每个资源创建前先按 name/dagId 查列表，已存在则跳过；重复执行无副作用。
#
# 前置:
#   1. 后端栈已起（bash scripts/dev-stack-up.sh）
#   2. encaps-layer 走本地认证（compose 已开 APP_SECURITY_LOCAL_AUTH_ENABLED）
#      登录: admin / admin
#
# 用法:
#   bash scripts/seed-ops-demo.sh
#   BASE_URL=http://127.0.0.1:5173 bash scripts/seed-ops-demo.sh   # 走前端代理（默认）
# =============================================================================
set -uo pipefail

BASE_URL="${BASE_URL:-http://127.0.0.1:5173}"
USERNAME="${DEMO_USER:-admin}"
PASSWORD="${DEMO_PASS:-admin}"
TENANT_ID="${DEMO_TENANT:-platform-admin}"

log()  { printf '[seed-ops] %s\n' "$*"; }
fail() { printf '[seed-ops] FAIL: %s\n' "$*" >&2; exit 1; }

need() { command -v "$1" >/dev/null 2>&1 || fail "缺少依赖: $1"; }
need curl
need python

# ---------- 登录取 token ----------
TOKEN=$(curl -s -m 20 -X POST "$BASE_URL/api/v1/auth/login" \
  -H 'Content-Type: application/json' \
  -d "{\"username\":\"$USERNAME\",\"password\":\"$PASSWORD\"}" \
  | python -c "import sys,json; print(json.load(sys.stdin).get('data',{}).get('token',''))" 2>/dev/null || true)
[ -n "$TOKEN" ] || fail "登录失败（$BASE_URL）"
log "登录成功 ($USERNAME)"

# ---------- 工具函数 ----------
# api <METHOD> <PATH> <JSON_BODY>  -> 输出 {code, body}
api() {
  local method="$1" path="$2" body="${3:-}"
  local args=(-s -m 25 -w '\n__C%{http_code}' -X "$method" "$BASE_URL$path"
              -H "Authorization: Bearer $TOKEN")
  [ -n "$body" ] && args+=(-H 'Content-Type: application/json' -d "$body")
  curl "${args[@]}" 2>/dev/null | python -c "
import sys,json
raw=sys.stdin.read()
if '__C' not in raw: print(json.dumps({'code':0,'body':raw[:200]})); raise SystemExit
b,c=raw.rsplit('__C',1)
print(json.dumps({'code':int(c.strip() or 0),'body':b.strip()}))
" 2>/dev/null
}

# names <LIST_PATH> <FIELD>  -> 输出该列表里已有的 name/dagId（每行一个）
# 注意：不同服务的列表封络不一致 —— 有的返回 {code,data:{list:[...]}}，
# 有的返回裸数组（如 rule-engine 的 /api/v1/orchestrator/dags），两种都要认。
names() {
  local path="$1" field="$2"
  api GET "$path" | python -c "
import sys,json
try: j=json.load(sys.stdin)
except Exception: raise SystemExit
b=j.get('body','')
try: d=json.loads(b)
except Exception: raise SystemExit
items = d.get('data', d) if isinstance(d, dict) else d
if isinstance(items, dict):
    for k in ('list','records','content','items','rows','dags','rules','jobs'):
        if isinstance(items.get(k), list): items=items[k]; break
if not isinstance(items, list): raise SystemExit
for it in items:
    if isinstance(it, dict):
        v = it.get('$field')
        if v: print(v)
" 2>/dev/null
}

# create <PATH> <JSON> <LABEL> <ID_FIELD> <ID_VALUE> <EXISTING_NAMES_VAR>
create() {
  local path="$1" body="$2" label="$3" idf="$4" idv="$5"
  if echo "$EXISTING" | grep -Fxq "$idv"; then
    log "已存在，跳过: $label ($idv)"
    return 0
  fi
  local r code
  r=$(api POST "$path" "$body")
  code=$(echo "$r" | python -c "import sys,json;print(json.load(sys.stdin)['code'])" 2>/dev/null || echo 0)
  if [ "$code" -ge 200 ] && [ "$code" -lt 300 ]; then
    log "创建成功: $label ($idv)"
    CREATED=$((CREATED+1))
  else
    log "创建失败: $label ($idv) HTTP $code  $(echo "$r" | python -c "import sys,json;print(json.load(sys.stdin)['body'][:160])" 2>/dev/null)"
    FAILED=$((FAILED+1))
  fi
}

CREATED=0
FAILED=0

# =============================================================================
# 1. 流批作业（stream-batch-scheduler）→ /api/v1/jobs
#    契约: name*, workspaceId*, type*, config, schedule, owner
# =============================================================================
log "--- 流批作业 ---"
EXISTING=$(names /api/v1/jobs name)
create /api/v1/jobs \
  '{"name":"demo-orders-stream","workspaceId":"demo-sandbox","type":"STREAM","config":"{\"source\":\"kafka.orders\",\"sink\":\"doris.demo_sales\",\"parallelism\":2}","schedule":"0 * * * * *","owner":"demo"}' \
  "流批作业" name "demo-orders-stream"
create /api/v1/jobs \
  '{"name":"demo-orders-batch","workspaceId":"demo-sandbox","type":"BATCH","config":"{\"source\":\"doris.demo_sales.orders\",\"sink\":\"doris.demo_sales.agg\",\"sql\":\"select city,sum(amount) from orders group by city\"}","schedule":"0 0 2 * * *","owner":"demo"}' \
  "流批作业" name "demo-orders-batch"
create /api/v1/jobs \
  '{"name":"demo-ads-sync","workspaceId":"demo-sandbox","type":"BATCH","config":"{\"source\":\"doris.demo_sales.orders\",\"sink\":\"doris.demo_ads.user_profile\"}","schedule":"0 30 3 * * *","owner":"demo"}' \
  "流批作业" name "demo-ads-sync"

# =============================================================================
# 2. 质量规则（rule-engine）→ /api/v1/quality/rules
#    契约: name*, targetTable*, targetField, checkType*, threshold*, actionOnFail
# =============================================================================
log "--- 质量规则 ---"
EXISTING=$(names /api/v1/quality/rules name)
create /api/v1/quality/rules \
  '{"name":"demo-orders-amount-not-null","targetTable":"demo_sales.orders","targetField":"amount","checkType":"NOT_NULL","threshold":"0","actionOnFail":"ALERT"}' \
  "质量规则" name "demo-orders-amount-not-null"
create /api/v1/quality/rules \
  '{"name":"demo-orders-amount-range","targetTable":"demo_sales.orders","targetField":"amount","checkType":"RANGE","threshold":"0..1000000","actionOnFail":"BLOCK"}' \
  "质量规则" name "demo-orders-amount-range"
create /api/v1/quality/rules \
  '{"name":"demo-orders-unique-id","targetTable":"demo_sales.orders","targetField":"id","checkType":"UNIQUE","threshold":"1","actionOnFail":"ALERT"}' \
  "质量规则" name "demo-orders-unique-id"

# =============================================================================
# 3. 编排 DAG（rule-engine）→ /api/v1/orchestrator/dags
#    契约: name, nodes 是 Map<String,DagNode>（不是数组！传数组反序列化直接 400）,
#          edges[{source,target}]; 不带 nodes 时后端 recomputeInDegrees 会 NPE（500）
# =============================================================================
log "--- 编排 DAG ---"
EXISTING=$(names /api/v1/orchestrator/dags name)
create /api/v1/orchestrator/dags \
  '{"name":"demo-etl-dag","description":"抽取→校验→聚合→入仓","nodes":{"n1":{"id":"n1","name":"抽取订单","taskType":"EXTRACT","command":"select * from orders","timeoutSeconds":300,"maxRetries":3},"n2":{"id":"n2","name":"质量校验","taskType":"CHECK","command":"run quality rules","timeoutSeconds":120,"maxRetries":1},"n3":{"id":"n3","name":"聚合入仓","taskType":"LOAD","command":"insert into agg select city,sum(amount) from orders group by city","timeoutSeconds":300,"maxRetries":2}},"edges":[{"source":"n1","target":"n2"},{"source":"n2","target":"n3"}]}' \
  "编排 DAG" name "demo-etl-dag"
create /api/v1/orchestrator/dags \
  '{"name":"demo-advertising-dag","description":"广告日报生成","nodes":{"a1":{"id":"a1","name":"拉取广告数据","taskType":"EXTRACT","command":"select * from ad_events","timeoutSeconds":300,"maxRetries":3},"a2":{"id":"a2","name":"汇总入仓","taskType":"LOAD","command":"insert into ad_daily select d,cnt from ad_events group by d,cnt","timeoutSeconds":300,"maxRetries":2}},"edges":[{"source":"a1","target":"a2"}]}' \
  "编排 DAG" name "demo-advertising-dag"

# =============================================================================
# 4. 流批 DAG（stream-batch-scheduler）→ /api/v1/stream-batch/dags
#    契约: dagId*, name*, description, nodes[{nodeId*,name*,taskType*,icebergTable*}],
#          edges[{source*,target*}], dagConfig{}
#    注意 nodeId 不是 id；icebergTable 是必填（@NotBlank，Iceberg 表全名 database.table）；
#          taskType 取值 SPARK_BATCH / FLINK_STREAM / UNIFIED_STREAM_BATCH / BATCH_PIPELINE
#
#    ⚠ 与上面三组不同：POST /stream-batch/dags 会【真实触发 DAG 执行】
#      （submitDag -> orchestrator.orchestrate -> dagRunService.recordRun），
#      需要本机有 Spark/Flink 引擎与 Iceberg 表；缺失时返回 500。
#      本地无计算引擎，这两组默认跳过（SKIP_STREAM_BATCH_DAG=1 可强制尝试）。
# =============================================================================
log "--- 流批 DAG ---"
if [ "${SKIP_STREAM_BATCH_DAG:-1}" = "1" ]; then
  log "跳过（提交会真实触发 DAG 执行，需本机有 Spark/Flink 引擎）；设 SKIP_STREAM_BATCH_DAG=0 可强制尝试"
else
EXISTING=$(names /api/v1/stream-batch/dags dagId)
create /api/v1/stream-batch/dags \
  '{"dagId":"demo-sales-dag","name":"demo-sales-dag","description":"销售域流批 DAG","nodes":[{"nodeId":"s1","name":"读取CDC","taskType":"FLINK_STREAM","icebergTable":"demo_sales.orders","command":"kafka-consume orders","timeoutSeconds":300,"maxRetries":3},{"nodeId":"s2","name":"写入Doris","taskType":"FLINK_STREAM","icebergTable":"demo_sales.orders_agg","command":"stream-load orders","timeoutSeconds":300,"maxRetries":3}],"edges":[{"source":"s1","target":"s2"}],"dagConfig":{"checkpointIntervalMs":60000,"parallelism":2}}' \
  "流批 DAG" dagId "demo-sales-dag"
create /api/v1/stream-batch/dags \
  '{"dagId":"demo-ads-dag","name":"demo-ads-dag","description":"广告域批流 DAG","nodes":[{"nodeId":"b1","name":"批量抽取","taskType":"SPARK_BATCH","icebergTable":"demo_ads.ad_events","command":"snapshot-read ad_events","timeoutSeconds":600,"maxRetries":2},{"nodeId":"b2","name":"写入汇总","taskType":"SPARK_BATCH","icebergTable":"demo_ads.ad_daily","command":"batch-load ad_daily","timeoutSeconds":600,"maxRetries":2}],"edges":[{"source":"b1","target":"b2"}],"dagConfig":{"checkpointIntervalMs":120000,"parallelism":4}}' \
  "流批 DAG" dagId "demo-ads-dag"
fi

# =============================================================================
log "-------------------------------------------"
log "完成：新建 $CREATED 条，跳过已存在，失败 $FAILED 条"
if [ "$FAILED" -gt 0 ]; then
  log "提示：集群供给编排（/infra-*）不在本脚本范围内 ——"
  log "      该链路依赖 infra-provider-* 云厂商/信创 driver 服务（本仓栈外组件），"
  log "      provider 未注册时创建集群会返回 provider-lookup-failed，属预期。"
fi
exit 0
