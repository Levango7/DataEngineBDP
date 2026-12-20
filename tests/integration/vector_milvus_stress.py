#!/usr/bin/env python3
"""vector-engine × 真 Milvus 的并发/规模/重启持久化验证（手动跑，不进 CI）。

用法：先起真 Milvus 栈（docker-compose.vector-milvus.yml + moto_server），再：
    python3 tests/integration/vector_milvus_stress.py            # 默认 200 条、8 并发
    python3 tests/integration/vector_milvus_stress.py --count 500 --concurrency 16
重启后校验：
    docker compose -f ... restart milvus vector-engine   # 再跑 --verify-only <collection>
"""
import argparse
import base64
import hashlib
import hmac
import json
import os
import random
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = os.environ.get("VECTOR_SMOKE_URL", "http://127.0.0.1:18091")
KEY = os.environ.get("VECTOR_JWT_KEY", "it-test-jwt-secret-at-least-32-bytes-long")
ISS = os.environ.get("VECTOR_JWT_ISSUER", "shuqing-bigdata")
TENANT = "it_test_tenant"
DIM = 16


def _b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def make_token():
    now = int(time.time())
    h = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    p = _b64(json.dumps({"iss": ISS, "sub": "it-stress", "tenantId": TENANT, "iat": now, "exp": now + 7200}).encode())
    s = _b64(hmac.new(KEY.encode(), f"{h}.{p}".encode(), hashlib.sha256).digest())
    return f"{h}.{p}.{s}"


TOKEN = make_token()


def call(method, path, body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if TOKEN:
        req.add_header("Authorization", "Bearer " + TOKEN)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode(errors="replace")


def wait_search(coll, query, topk, want_top=None, tries=80):
    st = body = None
    for _ in range(tries):
        st, body = call("POST", f"/api/v1/collections/{coll}/search", {"vector": query, "topK": topk})
        if st == 200:
            res = json.loads(body)
            if want_top is None or (res.get("results") and res["results"][0]["id"] == want_top):
                return res
        time.sleep(3)
    raise AssertionError(f"search 未就绪 last={st}: {str(body)[:200]}")


def wait_stats(coll, want, tries=60):
    st = body = None
    for _ in range(tries):
        st, body = call("GET", f"/api/v1/collections/{coll}/stats")
        if st == 200 and int(json.loads(body).get("vectorCount", 0)) == want:
            return json.loads(body)
        time.sleep(2)
    raise AssertionError(f"stats 未达到 {want}: last={st} {str(body)[:200]}")


def make_vectors(n):
    rnd = random.Random(42)
    out = []
    for i in range(n):
        out.append({"id": f"v{i}", "vector": [round(rnd.random(), 4) for _ in range(DIM)], "metadata": {"i": i}})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=200)
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--verify-only", default="")
    args = ap.parse_args()

    vectors = make_vectors(args.count)
    query = vectors[0]["vector"]

    if args.verify_only:
        coll = args.verify_only
        stats = wait_stats(coll, args.count)
        res = wait_search(coll, query, 3, want_top="v0")
        print("PERSIST OK:", json.dumps(stats), "top1:", res["results"][0]["id"], res["results"][0]["score"])
        return 0

    coll = f"stress_{int(time.time())}"
    st, body = call("POST", "/api/v1/collections",
                    {"name": coll, "dimension": DIM, "metricType": "COSINE", "indexType": "FLAT"})
    assert st in (200, 201), f"create {st}: {body[:200]}"
    print("collection:", coll)

    chunks = [vectors[i:i + 25] for i in range(0, len(vectors), 25)]
    t0 = time.time()
    def ins(chunk):
        st, body = call("POST", f"/api/v1/collections/{coll}/vectors", {"vectors": chunk})
        return st, body[:120]
    with ThreadPoolExecutor(max_workers=args.concurrency) as ex:
        outs = list(ex.map(ins, chunks))
    bad = [o for o in outs if o[0] not in (200, 201)]
    assert not bad, f"并发插入有失败: {bad[:3]}"
    print(f"insert: {len(vectors)} 条 / {args.concurrency} 并发 / {time.time()-t0:.1f}s")

    res = wait_search(coll, query, 3, want_top="v0")
    print("search:", json.dumps(res)[:200])
    stats = wait_stats(coll, args.count)
    print("stats:", json.dumps(stats))

    # 并发检索：16 线程 × 40 次
    t0 = time.time()
    def q(_):
        return call("POST", f"/api/v1/collections/{coll}/search", {"vector": query, "topK": 3})[0]
    with ThreadPoolExecutor(max_workers=16) as ex:
        codes = list(ex.map(q, range(40)))
    assert all(c == 200 for c in codes), f"并发检索有失败: {set(codes)}"
    print(f"concurrent search: 40/40 200 ({time.time()-t0:.1f}s)")
    print(f"STRESS PASS: {coll} ({args.count} vectors)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
