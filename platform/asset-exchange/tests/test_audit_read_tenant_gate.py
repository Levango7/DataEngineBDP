"""审计日志读端点的租户隔离（Mimosa 2026-12-15 深扫分诊，台账 #83 第四轮同族）.

修复前两处：
- `GET /audit-logs`：非 admin 未显式传 `tenantId` 时过滤条件为 None ⇒ 列表返回**全租户**
  审计日志（与接口注释「仅限本人租户」自相矛盾）；
- `GET /audit-logs/{id}`：handler 完全不查归属 ⇒ 任何持合法 JWT 的租户只要知道 log_id
  就能读别家租户的审计日志（IDOR）。

本文件钉住三态：本租户可见 / 旁观 403 / admin 全可见；并保留「显式跨租户查询 403」。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from fastapi.testclient import TestClient

SECRET = "ae-audit-read-gate-secret-32b!"

PROVIDER = "tenant-a"  # 审计日志的所属租户
OUTSIDER = "tenant-c"  # 跨租户旁观者


def _enc(obj) -> str:
    return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()


def make_token(sub: str, tenant: str, role: str = "user") -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    claims = {
        "iss": "shuqing-bigdata",
        "sub": sub,
        "tenantId": tenant,
        "role": role,
        "iat": int(time.time()),
        "exp": int(time.time()) + 600,
    }
    si = f"{_enc(header)}.{_enc(claims)}"
    sig = (
        base64.urlsafe_b64encode(hmac.new(SECRET.encode(), si.encode(), hashlib.sha256).digest()).rstrip(b"=").decode()
    )
    return f"{si}.{sig}"


def admin_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token('root', 'platform-admin', 'admin')}"}


def user_headers(tenant: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(f'user-{tenant}', tenant)}"}


def jwt_client(monkeypatch, app) -> TestClient:
    monkeypatch.setenv("AUTH_MODE", "jwt")
    monkeypatch.setenv("JWT_SECRET", SECRET)
    return TestClient(app)


def register_draft(c: TestClient, name: str, tenant: str) -> str:
    """以 admin 造一个 DRAFT 资产（注册动作会写一条带 tenantId 的审计日志）."""
    resp = c.post(
        "/api/v1/assets/register",
        json={
            "name": name,
            "type": "table",
            "tenantId": tenant,
            "securityLevel": "internal",
            "qualityScore": 90.0,
        },
        headers=admin_headers(),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def admin_audit_logs(c: TestClient) -> list[dict]:
    resp = c.get("/api/v1/audit-logs", params={"limit": 1000}, headers=admin_headers())
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_audit_list_defaults_to_token_tenant(monkeypatch, app):
    c = jwt_client(monkeypatch, app)
    register_draft(c, "audit-scope-a", PROVIDER)
    register_draft(c, "audit-scope-c", OUTSIDER)

    all_logs = admin_audit_logs(c)
    provider_ids = [x["id"] for x in all_logs if x.get("tenantId") == PROVIDER]
    outsider_ids = [x["id"] for x in all_logs if x.get("tenantId") == OUTSIDER]
    assert provider_ids, "provider 注册后应有审计日志"
    assert outsider_ids, "outsider 注册后应有审计日志"

    # 旁观者列表：不带 tenantId 时只能看到自己租户
    resp = c.get("/api/v1/audit-logs", params={"limit": 1000}, headers=user_headers(OUTSIDER))
    assert resp.status_code == 200, resp.text
    seen = {x["id"] for x in resp.json()}
    assert not (seen & set(provider_ids)), "旁观者不应看到别家租户审计日志"
    assert seen & set(outsider_ids), "旁观者应能看到本租户审计日志"

    # 旁观者读明细：403
    resp = c.get(f"/api/v1/audit-logs/{provider_ids[0]}", headers=user_headers(OUTSIDER))
    assert resp.status_code == 403, resp.text

    # 本租户读明细：200
    resp = c.get(f"/api/v1/audit-logs/{provider_ids[0]}", headers=user_headers(PROVIDER))
    assert resp.status_code == 200, resp.text
    assert resp.json()["id"] == provider_ids[0]

    # admin 读明细：200（保持旧行为）
    resp = c.get(f"/api/v1/audit-logs/{provider_ids[0]}", headers=admin_headers())
    assert resp.status_code == 200, resp.text


def test_audit_list_rejects_explicit_cross_tenant_query(monkeypatch, app):
    c = jwt_client(monkeypatch, app)
    register_draft(c, "audit-scope-a2", PROVIDER)

    resp = c.get("/api/v1/audit-logs", params={"tenantId": PROVIDER}, headers=user_headers(OUTSIDER))
    assert resp.status_code == 403, resp.text

    # admin 仍可显式指定任意租户
    resp = c.get("/api/v1/audit-logs", params={"tenantId": PROVIDER}, headers=admin_headers())
    assert resp.status_code == 200, resp.text
    assert resp.json(), "admin 指定租户应能列出日志"
