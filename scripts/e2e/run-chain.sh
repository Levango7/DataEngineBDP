#!/usr/bin/env bash
# B4 端到端主链路（台账 B-3）
#
# 目的：回答「今天能不能装一次」——把测试栈完整拉起，沿**真实业务链路**逐段打，
# 产出带时间戳的报告。判据（可证伪）：
#   1. 退出码 0
#   2. 产出带时间戳的报告（reports/e2e/chain-<stamp>.md）
#   3. 链路含**写→读回**（证明持久化，而非只探活）与**跨服务调用**
#
# 链路（均为真实 HTTP，非 mock）：
#   A. encaps-layer  发 JWT 鉴权面：无 token 必须 401（证明鉴权不是放行）
#   B. encaps-layer  POST 创建租户 → GET 列表读回同名（写→读回）
#   C. catalog       GET /api/v1/catalog/databases（分页结构，跨服务）
#   D. sql-gateway   GET /api/v1/sql/engines（返回引擎清单）
#   E. sql-gateway   POST /api/v1/sql/parse（真实 SQL AST）
#
# 用法：
#   bash scripts/e2e/run-chain.sh              # 起栈→跑链→down
#   bash scripts/e2e/run-chain.sh --only       # 栈已在运行，只跑链
#   bash scripts/e2e/run-chain.sh --keep       # 跑完不 down
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
IT="$ROOT/tests/integration"
REPORT_DIR="$ROOT/reports/e2e"
STAMP="$(date +%Y%m%d-%H%M%S)"
REPORT="$REPORT_DIR/chain-$STAMP.md"
ONLY=0; KEEP=0
for arg in "$@"; do
  case "$arg" in
    --only) ONLY=1 ;;
    --keep) KEEP=1 ;;
    *) echo "未知参数: $arg" >&2; exit 2 ;;
  esac
done
mkdir -p "$REPORT_DIR"

log()  { printf '%s\n' "$*"; }
fail() { printf 'FAIL: %s\n' "$*" >&2; exit 1; }

# 端口取自 tests/integration/docker-compose.yml 的宿主机映射
ENCAPS="http://127.0.0.1:18080"
CATALOG="http://127.0.0.1:18082"
SQLGW="http://127.0.0.1:18081"

# JWT_SECRET 取自 compose（测试栈一次性密钥，非生产凭据）
JWT_SECRET="${B4_JWT_SECRET:-it-test-jwt-secret-at-least-32-bytes-long}"
if [ -n "${B4_JWT_SECRET:-}" ]; then
  log "⚠️  B4_JWT_SECRET 已被外部环境覆盖（compose 的 JWT_SIGNING_KEY 是固定字面值）：不一致会让所有带 token 的段 401。若出现请对照 docs/e2e/2026-12-18-chain-401-investigation.md"
fi

docker info >/dev/null 2>&1 || fail "Docker 不可用"

STARTED_AT=$(date +%s)
if [ "$ONLY" -eq 0 ]; then
  log "=== 拉起测试栈（首次需构建镜像，可能数分钟）==="
  (cd "$IT" && docker compose up -d --wait) >/tmp/b4-up.log 2>&1 \
    || { tail -30 /tmp/b4-up.log; fail "栈未能就绪（见 /tmp/b4-up.log）"; }
else
  (cd "$IT" && docker compose ps -q) >/dev/null 2>&1 || fail "compose 不可用"
fi
START_SECS=$(( $(date +%s) - STARTED_AT ))
log "栈就绪，耗时 ${START_SECS}s"

# 链路执行 + 报告生成（Python 负责真实断言，bash 只编排与落盘）
python3 - "$REPORT" "$START_SECS" "$STAMP" "$ENCAPS" "$CATALOG" "$SQLGW" "$JWT_SECRET" "$IT" <<'PY'
import base64, hashlib, hmac, json, subprocess, sys, time, urllib.error, urllib.request
from datetime import datetime, timezone

(report, start_secs, stamp, ENCAPS, CATALOG, SQLGW, SECRET, IT) = sys.argv[1:9]
start_secs = int(start_secs)

rows: list[tuple[str, str, str, str, bool]] = []  # 段 | 期望 | 实测 | 耗时 | 是否通过
def record(step, expect, actual, ms, ok):
    rows.append((step, expect, actual, f"{ms:.0f}ms", ok))
    print(("  PASS  " if ok else "  FAIL  ") + f"{step}（{actual}）")

DIAG: list[str] = []

def diag(step, body, err=None):
    """失败诊断：把响应体/异常写进终端与报告（不打印 token）。

    2026-12-18 两次 5/6 只显示「401」看不出是 missing header / invalid token /
    missing tenant identity —— 这一步补齐响应体，下一次就知道该查哪条路。
    """
    snip = (body or "").replace("\n", " ")[:300]
    line = f"{step}: err={err} body={snip}"
    DIAG.append(line)
    print("    ↳ " + line)

def b64(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()

def make_jwt(roles=("SUPER_ADMIN",)) -> str:
    now = int(time.time())
    payload = {"iss": "shuqing-bigdata", "sub": "b4-verify", "tenantId": "platform-admin",
               "iat": now, "exp": now + 1800, "key": "platform",
               "realm_access": {"roles": list(roles)}}
    h = b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    p = b64(json.dumps(payload, separators=(",", ":")).encode())
    s = b64(hmac.new(SECRET.encode(), f"{h}.{p}".encode(), hashlib.sha256).digest())
    return f"{h}.{p}.{s}"

TOKEN = make_jwt()

def http(method, url, body=None, token=None, timeout=15):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data: req.add_header("Content-Type", "application/json")
    if token: req.add_header("Authorization", "Bearer " + token)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(2000).decode("utf-8", "replace"), (time.time()-t0)*1000, None
    except urllib.error.HTTPError as e:
        return e.code, e.read(1000).decode("utf-8", "replace"), (time.time()-t0)*1000, None
    except Exception as e:
        return None, "", (time.time()-t0)*1000, f"{type(e).__name__}: {str(e)[:80]}"

# ---- A. 鉴权面必须存在（无 token 401）----
code, body, ms, err = http("GET", ENCAPS + "/api/v1/tenants")
record("A. encaps-layer 无 token", "401（鉴权生效，非放行）", f"{code}", ms,
       code == 401)
if code != 401:
    diag("A", body, err)

# ---- B. 写 → 读回（持久化证据）----
tenant = f"b4-chain-{int(time.time())}"
code, body, ms, err = http("POST", ENCAPS + "/api/v1/tenants",
                           {"name": tenant, "displayName": "B4 链路验证", "plan": "standard"}, TOKEN)
created_id = None
try:
    created_id = json.loads(body).get("data", {}).get("id")
except Exception:
    pass
record("B1. encaps-layer 创建租户", "201 且返回 id", f"{code} id={created_id}", ms,
       code in (200, 201) and created_id is not None)
if not (code in (200, 201) and created_id is not None):
    diag("B1", body, err)

code, body, ms, err = http("GET", ENCAPS + "/api/v1/tenants", token=TOKEN)
found = tenant in body
record("B2. encaps-layer 读回该租户", "200 且列表含刚创建的名字", f"{code} 命中={found}", ms,
       code == 200 and found)
if not (code == 200 and found):
    diag("B2", body, err)

# ---- C. 跨服务：catalog 元数据 ----
code, body, ms, err = http("GET", CATALOG + "/api/v1/catalog/databases", token=TOKEN)
has_page = '"page"' in body or '"pageSize"' in body
record("C. catalog 列出数据库", "200 且返回分页结构", f"{code} 分页={has_page}", ms,
       code == 200 and has_page)
if not (code == 200 and has_page):
    diag("C", body, err)

# ---- D. 跨服务：sql-gateway 引擎 ----
code, body, ms, err = http("GET", SQLGW + "/api/v1/sql/engines", token=TOKEN)
engines = []
try:
    engines = json.loads(body)
except Exception:
    pass
record("D. sql-gateway 引擎清单", "200 且含 trino", f"{code} {engines}", ms,
       code == 200 and "trino" in engines)
if not (code == 200 and "trino" in engines):
    diag("D", body, err)

# ---- E. 真实 SQL 解析（AST，不是探活）----
code, body, ms, err = http("POST", SQLGW + "/api/v1/sql/parse", {"sql": "SELECT 1"}, TOKEN)
has_ast = '"statementType"' in body and '"SELECT"' in body
record("E. sql-gateway 解析 SQL", "200 且返回 AST", f"{code} AST={has_ast}", ms,
       code == 200 and has_ast)
if not (code == 200 and has_ast):
    diag("E", body, err)

passed = sum(1 for r in rows if r[4])
total = len(rows)

# compose 服务状态快照
try:
    svc = subprocess.run(["docker", "compose", "ps", "--format", "{{.Name}}\t{{.State}}"],
                         cwd=IT, capture_output=True, text=True, timeout=60).stdout
except Exception:
    svc = "(取不到)"

lines = []
lines.append("# 端到端主链路验证报告\n")
lines.append(f"- **验证时间**：{stamp}（{datetime.now(timezone.utc).astimezone().isoformat()}）")
lines.append("- **执行者**：`scripts/e2e/run-chain.sh`（B4 / 台账 B-3）")
lines.append(f"- **栈**：`tests/integration/docker-compose.yml`（起栈耗时 {start_secs}s）")
lines.append("- **方法**：真实 HTTP 打到容器映射端口，**非 mock、非仅探活**\n")
lines.append("## 1. 链路结果\n")
lines.append("| 段 | 期望 | 实测 | 耗时 | 结果 |")
lines.append("|---|---|---|---|---|")
for step, expect, actual, ms, ok in rows:
    lines.append(f"| {step} | {expect} | {actual} | {ms} | {'PASS' if ok else 'FAIL'} |")
lines.append(f"\n**通过：{passed} / {total}**\n")
lines.append("## 2. 服务状态（链路结束时）\n")
lines.append("```")
lines.append(svc.strip())
lines.append("```\n")
lines.append("## 3. 结论\n")
if passed == total:
    lines.append(f"**通过**：{total}/{total} 段全部达成，栈当前可用可装。\n")
    lines.append("- 含**写→读回**（租户创建后能查回），证明持久层工作，不是空壳。")
    lines.append("- 含**跨 3 服务**调用（encaps-layer / catalog / sql-gateway）。")
    lines.append("- 鉴权面为**拒绝优先**：无 token 得 401，非 AUTH_MODE=none 的假放行。")
    lines.append(f"- 判据达成：退出码 0 + 本报告带时间戳 `{stamp}`。")
else:
    lines.append(f"**未通过**：{passed}/{total} 段达成。\n")
    lines.append("- 失败段见 §1 表中 FAIL 行。")
if DIAG:
    lines.append("\n## 4. 失败诊断（响应体片段）\n")
    for _d in DIAG:
        lines.append("- " + _d)
open(report, "w", encoding="utf-8").write("\n".join(lines) + "\n")
print(f"\n结果：{passed}/{total}")
sys.exit(0 if passed == total else 1)
PY
RC=$?

log "报告：$REPORT"
if [ "$RC" -eq 0 ]; then
  log "✅ 链路通过"
  [ "$KEEP" -eq 1 ] || { (cd "$IT" && docker compose down) >/dev/null 2>&1; log "（栈已 down；--keep 可保留）"; }
else
  log "❌ 链路未通过"
fi
exit "$RC"
