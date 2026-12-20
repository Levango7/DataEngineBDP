"""资产订阅审批的对象级授权（2026-12-21 Mimosa business-logic 二轮复核）.

修复前：POST /api/v1/asset-subscriptions/{id}/approve 只要求合法 JWT（router 级
getAuthContext），既不要求 admin，也不校验调用方与订阅所属资产的关系 ⇒ 任意租户
可审批/驳回他人资产的订阅（可把待审订阅直接放行为 ACTIVE，或驳回造成 DoS）。

修复后：审批/驳回调 require_asset_owner（资产所属租户提供方或 admin）；
跨租户 403、提供方租户 200、admin 200、无 token 401，且 403 时订阅状态不变。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from fastapi.testclient import TestClient

SECRET = "ae-sub-approve-gate-secret-32b!"

PROVIDER = "tenant-a"  # 资产所属租户（订阅提供方）
SUBSCRIBER = "tenant-b"  # 订阅方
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


def seed_pending_subscription(c: TestClient, name: str) -> str:
    """管理员以 PROVIDER 名义上架资产；以 SUBSCRIBER 名义提交订阅（PENDING）."""
    resp = c.post(
        "/api/v1/assets",
        json={"name": name, "type": "table", "owner": PROVIDER, "qualityScore": 85.0},
        headers=admin_headers(),
    )
    assert resp.status_code == 201, resp.text
    aid = resp.json()["id"]
    resp = c.post(
        f"/api/v1/assets/{aid}/subscribe",
        json={"subscriberId": SUBSCRIBER, "durationDays": 30},
        headers=admin_headers(),
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "pending", body
    return body["id"]


def subscription_status(c: TestClient, sid: str) -> str:
    resp = c.get("/api/v1/asset-subscriptions", headers=admin_headers())
    assert resp.status_code == 200, resp.text
    for item in resp.json():
        if item["id"] == sid:
            return item["status"]
    raise AssertionError(f"subscription {sid} not found")


def test_approve_without_token_401(app, monkeypatch) -> None:
    c = jwt_client(monkeypatch, app)
    sid = seed_pending_subscription(c, "sub-approve-401")
    resp = c.post(f"/api/v1/asset-subscriptions/{sid}/approve", json={"action": "approve"})
    assert resp.status_code == 401, resp.text


def test_approve_cross_tenant_403_and_state_unchanged(app, monkeypatch) -> None:
    c = jwt_client(monkeypatch, app)
    sid = seed_pending_subscription(c, "sub-approve-403")
    resp = c.post(
        f"/api/v1/asset-subscriptions/{sid}/approve",
        json={"action": "approve"},
        headers=user_headers(OUTSIDER),
    )
    assert resp.status_code == 403, resp.text
    assert subscription_status(c, sid) == "pending"


def test_reject_cross_tenant_403(app, monkeypatch) -> None:
    c = jwt_client(monkeypatch, app)
    sid = seed_pending_subscription(c, "sub-reject-403")
    resp = c.post(
        f"/api/v1/asset-subscriptions/{sid}/approve",
        json={"action": "reject", "reason": "越权驳回"},
        headers=user_headers(OUTSIDER),
    )
    assert resp.status_code == 403, resp.text
    assert subscription_status(c, sid) == "pending"


def test_approve_by_asset_owner_tenant_200(app, monkeypatch) -> None:
    c = jwt_client(monkeypatch, app)
    sid = seed_pending_subscription(c, "sub-approve-owner")
    resp = c.post(
        f"/api/v1/asset-subscriptions/{sid}/approve",
        json={"action": "approve"},
        headers=user_headers(PROVIDER),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "active"


def test_approve_by_admin_200(app, monkeypatch) -> None:
    c = jwt_client(monkeypatch, app)
    sid = seed_pending_subscription(c, "sub-approve-admin")
    resp = c.post(
        f"/api/v1/asset-subscriptions/{sid}/approve",
        json={"action": "approve"},
        headers=admin_headers(),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "active"
