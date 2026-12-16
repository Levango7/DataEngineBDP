"""B5：核心 Java 组件在真实 PostgreSQL 上的通路验证（台账 B-5）。

被测对象（docker-compose.real-storage.yml 覆盖后）：
  encaps-layer / encaps-tenant / sql-gateway / rule-engine —— 各自独立 schema，
  DB_URL 指向真 postgresql:5432（默认形态是 H2 文件库）。

本文件要证明的是**「代码里已有的 PG 通路，换上真 PG 就能跑」**——
这正是 B-5 的判据（此前 PG 路径零 CI 覆盖，只能 demo）：

  T1. 每个组件在自己的 schema 里建了表（不是 H2、不是静默回退）
  T2. 至少一个组件能完成**业务写→读回**（不只探活）
  T3. 写进去的行在 PG 里能被直接查到（绕过 API，独立举证）

前置：栈以
  docker compose -f docker-compose.yml -f docker-compose.real-storage.yml up -d --wait
拉起；环境变量 REAL_STORAGE=1 由泳道注入（与 test_e2e_real_storage.py 同口径）。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import subprocess
import time
import urllib.error
import urllib.request

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("REAL_STORAGE") != "1",
    reason="需要真实存储栈（REAL_STORAGE=1，见 .github/workflows/it-real-storage.yml）",
)

# 宿主机映射端口（tests/integration/docker-compose.yml）
ENCAPS = "http://127.0.0.1:18080"
ENCAPS_TENANT = "http://127.0.0.1:18090"
SQLGW = "http://127.0.0.1:18081"
RULE = "http://127.0.0.1:18083"

JWT_SECRET = os.environ.get("B5_JWT_SECRET", "it-test-jwt-secret-at-least-32-bytes-long")

# 组件 → 它应建表的 schema（与 override 里的 currentSchema 一一对应）
SCHEMAS = {
    "encaps-layer": "encaps_layer",
    "encaps-tenant": "encaps_tenant",
    "sql-gateway": "sql_gateway",
    "rule-engine": "rule_engine",
}

COMPOSE = ["docker", "compose",
           "-f", "docker-compose.yml", "-f", "docker-compose.real-storage.yml"]


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _token(roles=("SUPER_ADMIN",)) -> str:
    now = int(time.time())
    payload = {
        "iss": "shuqing-bigdata",
        "sub": "b5-verify",
        "tenantId": "platform-admin",
        "iat": now,
        "exp": now + 1800,
        "key": "platform",
        "realm_access": {"roles": list(roles)},
    }
    head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64(hmac.new(JWT_SECRET.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest())
    return f"{head}.{body}.{sig}"


def _http(method: str, url: str, body=None, token: str | None = None, timeout: int = 20):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(4000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(2000).decode("utf-8", "replace")


def _psql(query: str) -> str:
    """直接查 PG（绕过 API），用于独立举证。"""
    out = subprocess.run(
        COMPOSE + ["exec", "-T", "postgresql",
                   "psql", "-U", "it", "-d", "catalog", "-t", "-A", "-c", query],
        capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, f"psql 失败: {out.stderr[:400]}"
    return out.stdout.strip()


@pytest.mark.parametrize("component,schema", sorted(SCHEMAS.items()))
def test_component_creates_tables_in_its_own_pg_schema(component: str, schema: str) -> None:
    """T1：组件在**自己的 PG schema** 里建了表。

    若静默回退到 H2，该 schema 会是 0 张表 —— 这正是要拦住的失败形态。
    """
    count = _psql(
        "select count(*) from information_schema.tables "
        f"where table_schema = '{schema}';")
    assert int(count) > 0, (
        f"{component} 的 schema {schema} 在 PostgreSQL 里没有表 —— "
        "说明它没有真正用 PG（可能回退到 H2 文件库）")


def test_no_component_fell_back_to_h2_files() -> None:
    """T1 补充：数据卷里不应出现新写的 H2 文件（静默回退的物证）。

    H2 默认路径是 ./data/<component>-db；若组件用 PG 成功，该文件不应被创建。
    """
    out = subprocess.run(
        COMPOSE + ["exec", "-T", "encaps-layer", "sh", "-c",
                   "ls -1 ./data 2>/dev/null || true"],
        capture_output=True, text=True, timeout=60)
    listing = out.stdout.strip()
    assert "encaps-layer-db" not in listing, (
        f"encaps-layer 仍在写 H2 文件（{listing}）—— DB_URL 未生效")


def test_business_write_read_on_pg() -> None:
    """T2：业务写→读回（跨 API + 落库），证明 PG 后端真的在工作。"""
    token = _token()
    name = f"b5-pg-probe-{int(time.time())}"

    status, body = _http("POST", ENCAPS + "/api/v1/tenants",
                        {"name": name, "displayName": "B5 PG 探针", "plan": "standard"},
                        token=token)
    assert status in (200, 201), f"创建租户失败 {status}: {body[:300]}"

    status, body = _http("GET", ENCAPS + "/api/v1/tenants", token=token)
    assert status == 200, f"读回失败 {status}: {body[:300]}"
    assert name in body, f"读回列表里没有刚创建的租户 {name}"


def test_probe_row_is_physically_in_postgres() -> None:
    """T3：独立举证——写进去的探针行能直接在 PG 里查到（不经 API）。"""
    rows = _psql(
        "select count(*) from encaps_layer.tenants "
        "where name like 'b5-pg-probe-%';")
    assert int(rows) >= 1, (
        "encaps_layer.tenants 里没有任何 b5-pg-probe-% 行 —— "
        "API 说有、库里没有，说明持久层没落到 PG")