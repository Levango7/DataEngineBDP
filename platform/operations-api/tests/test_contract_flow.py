"""operations-api 合同 CRUD 流程测试（覆盖率补齐，2026-12-18）.

背景：Python 覆盖率门禁（65%）下 operations-api 实测 62%（382 语句漏 144），
原测试只打了 /healthz、/readyz 与两条列出路由。本文件用 TestClient
（AUTH_MODE=none → 匿名 admin，tenantId 走 query param）覆盖：
create → list → get → update → sign → terminate 主流程与错误分支。
"""

from __future__ import annotations

import os

os.environ.setdefault("AUTH_MODE", "none")

from datetime import date, timedelta  # noqa: E402
import uuid  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

from operations_api.app import app  # noqa: E402

client = TestClient(app)


def _payload(**over):
    suffix = uuid.uuid4().hex[:8]
    data = {
        "tenantId": "t-cov",
        "contractNo": f"HT-COV-{suffix}",
        "partyA": "数擎平台",
        "partyB": "测试客户",
        "startDate": date.today().isoformat(),
        "endDate": (date.today() + timedelta(days=365)).isoformat(),
        "amount": 100.0,
    }
    data.update(over)
    return data


def _create(**over):
    r = client.post("/api/v1/contracts", json=_payload(**over))
    assert r.status_code == 201, r.text
    return r.json()["data"]


def test_contract_crud_flow():
    c = _create()
    cid = c["id"]
    assert c["status"] == "draft"

    r = client.get("/api/v1/contracts", params={"tenantId": "t-cov"})
    assert r.status_code == 200
    assert any(row["id"] == cid for row in r.json())

    r = client.get(f"/api/v1/contracts/{cid}")
    assert r.status_code == 200
    assert r.json()["data"]["id"] == cid

    r = client.put(f"/api/v1/contracts/{cid}", json={"amount": 250.0, "partyB": "新乙方"})
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["amount"] == 250.0
    assert data["partyB"] == "新乙方"


def test_contract_sign_and_terminate_flow():
    cid = _create()["id"]
    r = client.post(f"/api/v1/contracts/{cid}/sign", params={"approvedBy": "boss"})
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["status"] == "active"
    assert d["approvedBy"] == "boss"

    r = client.post(f"/api/v1/contracts/{cid}/terminate")
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "terminated"


def test_contract_create_rejects_inverted_dates():
    r = client.post(
        "/api/v1/contracts",
        json=_payload(startDate="2027-01-01", endDate="2026-01-01"),
    )
    assert r.status_code == 400


def test_contract_duplicate_contract_no_rejected():
    p = _payload()
    assert client.post("/api/v1/contracts", json=p).status_code == 201
    assert client.post("/api/v1/contracts", json=p).status_code == 400


def test_contract_not_found_paths():
    assert client.get("/api/v1/contracts/nope").status_code == 404
    assert client.put("/api/v1/contracts/nope", json={"amount": 1}).status_code == 404
    assert client.post("/api/v1/contracts/nope/sign").status_code == 404
    assert client.post("/api/v1/contracts/nope/terminate").status_code == 404
    assert client.delete("/api/v1/contracts/nope").status_code == 404


def test_contract_state_and_validation_errors():
    cid = _create()["id"]
    r = client.put(
        f"/api/v1/contracts/{cid}",
        json={"startDate": "2030-01-01", "endDate": "2029-01-01"},
    )
    assert r.status_code == 400

    # 草稿不可终止
    assert client.post(f"/api/v1/contracts/{cid}/terminate").status_code == 400

    # 签署后不可重复签署
    assert client.post(f"/api/v1/contracts/{cid}/sign").status_code == 200
    assert client.post(f"/api/v1/contracts/{cid}/sign").status_code == 400

    # 空更新：仅返回当前值
    r = client.put(f"/api/v1/contracts/{cid}", json={})
    assert r.status_code == 200
    assert r.json()["data"]["id"] == cid


def test_contract_list_filters_and_pagination():
    cid = _create()["id"]
    r = client.get(
        "/api/v1/contracts",
        params={"tenantId": "t-cov", "contractStatus": "draft", "offset": 0, "limit": 5},
    )
    assert r.status_code == 200
    assert isinstance(r.json(), list)
    assert any(row["id"] == cid for row in r.json())


def test_contract_delete_route_terminates():
    cid = _create()["id"]
    assert client.post(f"/api/v1/contracts/{cid}/sign").status_code == 200
    r = client.delete(f"/api/v1/contracts/{cid}")
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "terminated"
