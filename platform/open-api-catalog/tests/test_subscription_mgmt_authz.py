"""open-api-catalog 订阅管理面的对象级授权（2026-12-21 Mimosa business-logic 二轮复核）.

修复前：POST /subscriptions/{id}/approve（以及 suspend/resume/revoke）不接收
AuthContext、不校验调用方角色；任何持合法 JWT 的租户都能审批他人 API 的订阅
（响应还会返回该订阅的 accessKey/secretKey），或暂停/吊销/恢复他人的订阅。

修复后：approve/suspend/resume/revoke 要求调用方是订阅所属 API 的提供方租户
（providerTenantId == ctx.tenantId）或 admin；跨租户 403、提供方 200、admin 200、
无 token 401。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from fastapi.testclient import TestClient

SECRET = "oac-sub-mgmt-authz-secret-32b!"

PROVIDER = "tenant-provider"
SUBSCRIBER = "tenant-consumer"
OUTSIDER = "tenant-outsider"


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


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def admin_headers() -> dict[str, str]:
    return auth_headers(make_token(sub="root", tenant="platform-admin", role="admin"))


def provider_headers() -> dict[str, str]:
    return auth_headers(make_token(sub="provider-user", tenant=PROVIDER))


def outsider_headers() -> dict[str, str]:
    return auth_headers(make_token(sub="outsider-user", tenant=OUTSIDER))


def jwt_client(monkeypatch, app) -> TestClient:
    monkeypatch.setenv("AUTH_MODE", "jwt")
    monkeypatch.setenv("JWT_SECRET", SECRET)
    return TestClient(app)


def seed_pending_subscription(c: TestClient, name: str) -> str:
    """管理员以 PROVIDER 名义注册 API；为 SUBSCRIBER 提交一条 PENDING 订阅."""
    resp = c.post(
        "/api/v1/apis",
        json={
            "name": name,
            "version": "1.0.0",
            "method": "GET",
            "path": f"/{name}",
            "upstream": {"type": "trino", "url": "http://trino:8080", "method": "GET"},
            "providerTenantId": PROVIDER,
        },
        headers=admin_headers(),
    )
    assert resp.status_code == 201, resp.text
    api_id = resp.json()["id"]
    resp = c.post(
        f"/api/v1/apis/{api_id}/subscribe",
        json={
            "subscriberId": f"sub-{SUBSCRIBER}",
            "subscriberTenantId": SUBSCRIBER,
            "purpose": "授权回归测试",
            "quotaExpect": 10,
        },
        headers=admin_headers(),
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "pending", body
    return body["id"]


def subscription_status(c: TestClient, sid: str) -> str:
    resp = c.get(f"/api/v1/subscriptions/{sid}", headers=admin_headers())
    assert resp.status_code == 200, resp.text
    return resp.json()["status"]


def test_approve_without_token_401(app, monkeypatch) -> None:
    c = jwt_client(monkeypatch, app)
    sid = seed_pending_subscription(c, "submgmt-approve-401")
    resp = c.post(f"/api/v1/subscriptions/{sid}/approve", json={"approve": True, "approver": "x"})
    assert resp.status_code == 401, resp.text


def test_approve_cross_tenant_403_and_state_unchanged(app, monkeypatch) -> None:
    c = jwt_client(monkeypatch, app)
    sid = seed_pending_subscription(c, "submgmt-approve-403")
    resp = c.post(
        f"/api/v1/subscriptions/{sid}/approve",
        json={"approve": True, "approver": "outsider", "grantedQuota": 10},
        headers=outsider_headers(),
    )
    assert resp.status_code == 403, resp.text
    assert subscription_status(c, sid) == "pending"


def test_approve_by_provider_tenant_200(app, monkeypatch) -> None:
    c = jwt_client(monkeypatch, app)
    sid = seed_pending_subscription(c, "submgmt-approve-provider")
    resp = c.post(
        f"/api/v1/subscriptions/{sid}/approve",
        json={"approve": True, "approver": "provider", "grantedQuota": 10},
        headers=provider_headers(),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "active"


def test_approve_by_admin_200(app, monkeypatch) -> None:
    c = jwt_client(monkeypatch, app)
    sid = seed_pending_subscription(c, "submgmt-approve-admin")
    resp = c.post(
        f"/api/v1/subscriptions/{sid}/approve",
        json={"approve": True, "approver": "admin", "grantedQuota": 10},
        headers=admin_headers(),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "active"


def test_suspend_resume_revoke_cross_tenant_403(app, monkeypatch) -> None:
    c = jwt_client(monkeypatch, app)
    sid = seed_pending_subscription(c, "submgmt-lifecycle")
    resp = c.post(
        f"/api/v1/subscriptions/{sid}/approve",
        json={"approve": True, "approver": "admin", "grantedQuota": 10},
        headers=admin_headers(),
    )
    assert resp.status_code == 200, resp.text

    assert c.post(f"/api/v1/subscriptions/{sid}/suspend", headers=outsider_headers()).status_code == 403
    assert subscription_status(c, sid) == "active"
    assert c.post(f"/api/v1/subscriptions/{sid}/suspend", headers=provider_headers()).status_code == 200
    assert subscription_status(c, sid) == "suspended"

    assert c.post(f"/api/v1/subscriptions/{sid}/resume", headers=outsider_headers()).status_code == 403
    assert subscription_status(c, sid) == "suspended"
    assert c.post(f"/api/v1/subscriptions/{sid}/resume", headers=provider_headers()).status_code == 200
    assert subscription_status(c, sid) == "active"

    assert c.post(f"/api/v1/subscriptions/{sid}/revoke", headers=outsider_headers()).status_code == 403
    assert subscription_status(c, sid) == "active"
    assert c.post(f"/api/v1/subscriptions/{sid}/revoke", headers=provider_headers()).status_code == 200
    assert subscription_status(c, sid) == "revoked"
