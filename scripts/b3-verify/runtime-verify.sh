#!/usr/bin/env bash
# B3 运行时验证环境：用真实 APISIX 3.11.0 加载"生产生成物"，上游指向本地 stub。
# 不修改仓库；产物落在 /tmp，容器用后即删。
#
# 用法：bash scripts/b3-verify/runtime-verify.sh [enforce_jwt]
#   enforce_jwt=1 时把 STATUS.yaml 的开关临时视为打开（仅用于验证"打开后是否真能认证"）
set -uo pipefail
REPO=/mnt/f/Nexus/DataEngineBDP
WORK=/tmp/b3-verify
NET=b3net
ENFORCE="${1:-0}"

rm -rf "$WORK"; mkdir -p "$WORK"

python3 - "$REPO" "$WORK" "$ENFORCE" <<'PY'
import sys, yaml, json
repo, work, enforce = sys.argv[1], sys.argv[2], sys.argv[3] == "1"
body = open(f"{repo}/design/deploy/charts/apisix/files/apisix.yaml", encoding="utf-8").read()
# 注入确定性的测试密钥（生产由 chart 渲染期 required 注入，此处只做运行时验证）
body = body.replace("__B3_JWT_SECRET__", "b3-verify-secret")
cfg = yaml.safe_load(body.replace("#END", "").strip())

if enforce:
    # 模拟"开关已打开"：给每条非受限路由加 jwt-auth（不改仓库文件）
    for r in cfg["routes"]:
        p = r.setdefault("plugins", {})
        if "ip-restriction" not in p:
            p["jwt-auth"] = {}

# 机制验证：客户机吞吐上限约 100/s，与生产 rate=100 打平、越不过 burst=50，
# 因此仅在被测副本里把 rate 压到 2/秒，用来证明"限流确实生效"（不改变生产值）。
for r in cfg["routes"]:
    lr = (r.get("plugins") or {}).get("limit-req")
    if lr:
        lr["rate"], lr["burst"] = 2, 1

# 每条路由上游统一指向 stub，便于区分"认证通过/被拒"
for r in cfg["routes"]:
    r["upstream"]["nodes"] = {"b3-stub:8080": 1}

open(f"{work}/apisix.yaml", "w", encoding="utf-8").write(
    yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True) + "\n#END\n")
print("ROUTES:", len(cfg["routes"]))
PY

cat > "$WORK/stub.py" <<'PY'
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        b = ('{"stub": true, "path": "%s"}' % self.path).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def log_message(self, *a): pass
HTTPServer(("0.0.0.0", 8080), H).serve_forever()
PY

docker network create "$NET" >/dev/null 2>&1 || true
docker rm -f b3-stub b3-apisix >/dev/null 2>&1 || true

docker run -d --name b3-stub --network "$NET" \
  -v "$WORK/stub.py:/stub.py:ro" python:3.12-alpine python /stub.py >/dev/null

docker run -d --name b3-apisix --network "$NET" \
  -e APISIX_STAND_ALONE=true \
  -v "$WORK/apisix.yaml:/usr/local/apisix/conf/apisix.yaml:ro" \
  -p 19080:9080 apache/apisix:3.11.0-debian >/dev/null

for _ in $(seq 1 30); do
  curl -s -o /dev/null -m 1 http://127.0.0.1:19080/ 2>/dev/null && break
  sleep 1
done
docker ps --filter name=b3- --format '{{.Names}} {{.Status}}'