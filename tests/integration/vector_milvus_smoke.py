#!/usr/bin/env python3
"""vector-engine × 真 Milvus 的夜间冒烟（nightly-e2e 的 vector-milvus-e2e job）。

前提：tests/integration/docker-compose.vector-milvus.yml 已起（etcd + moto S3(宿主9000) + Milvus 2.4 + vector-engine）。
步骤：health 200 → 未认证 401 → 建集合 201 → 插 3 条 → 轮询 search 到 200（Milvus load 窗口）→ stats=3。
退出码：0 全过；1 失败。仅用标准库（urllib/hmac）。
"""
import base64
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("VECTOR_SMOKE_URL", "http://127.0.0.1:18091")
KEY = os.environ.get("VECTOR_JWT_KEY", "it-test-jwt-secret-at-least-32-bytes-long")
ISS = os.environ.get("VECTOR_JWT_ISSUER", "shuqing-bigdata")
TENANT = "it_test_tenant"  # Milvus 集合名 <tenantId>__<name> 只允许 [A-Za-z0-9_]


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def make_token() -> str:
    now = int(time.time())
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = _b64(json.dumps({"iss": ISS, "sub": "it-smoke", "tenantId": TENANT,
                               "iat": now, "exp": now + 3600}).encode())
    sig = _b64(hmac.new(KEY.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


def call(method: str, path: str, body=None, token=None, timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if token:
        req.add_header("Authorization", "Bearer " + token)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode(errors="replace")


def main() -> int:
    token = make_token()

    st, body = call("GET", "/api/v1/health")
    assert st == 200, f"health {st}: {body[:200]}"
    print("health:", body)

    st, _ = call("GET", f"/api/v1/collections/smoke_{int(time.time())}/stats")
    assert st == 401, f"未认证应 401，实得 {st}"

    coll = f"smoke_{int(time.time())}"
    st, body = call("POST", "/api/v1/collections",
                    {"name": coll, "dimension": 4, "metricType": "COSINE", "indexType": "FLAT"}, token)
    assert st in (200, 201), f"建集合 {st}: {body[:300]}"
    print("create:", st, body[:200])

    st, body = call("POST", f"/api/v1/collections/{coll}/vectors",
                    {"vectors": [
                        {"id": "a", "vector": [1, 0, 0, 0], "metadata": {"label": "alpha"}},
                        {"id": "b", "vector": [0, 1, 0, 0], "metadata": {"label": "beta"}},
                        {"id": "c", "vector": [0, 0, 1, 0], "metadata": {"label": "gamma"}},
                    ]}, token)
    assert st in (200, 201), f"插入 {st}: {body[:300]}"
    print("insert:", st, body[:200])

    # 插入后到 Milvus 完成 load 有一个窗口（实测：立刻 search 会 500）→ 轮询到 200，最多 ~180s
    results = None
    for i in range(60):
        st, body = call("POST", f"/api/v1/collections/{coll}/search",
                        {"vector": [1, 0, 0, 0], "topK": 3}, token)
        if st == 200:
            results = json.loads(body)
            break
        if i == 0:
            print(f"search 首次 {st}（Milvus load 中），开始轮询…")
        time.sleep(3)
    assert results is not None, f"search 反复失败，最后 {st}: {body[:300]}"
    got = results.get("results") or []
    assert len(got) == 3, f"search 返回 {len(got)} 条：{results}"
    assert got[0]["id"] == "a" and abs(float(got[0]["score"]) - 1.0) < 1e-4, f"top1 不对：{got[0]}"
    print("search:", json.dumps(results)[:300])

    stats = None
    for _ in range(30):
        st, body = call("GET", f"/api/v1/collections/{coll}/stats", token=token)
        if st == 200:
            stats = json.loads(body)
            if int(stats.get("vectorCount", 0)) >= 3:
                break
        time.sleep(2)
    assert stats and int(stats.get("vectorCount", 0)) == 3, f"stats 不对：{stats}"
    print("stats:", json.dumps(stats)[:200])

    print("SMOKE PASS: vector-engine × 真 Milvus（建集合 → 插入 → 检索 → stats=3）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
