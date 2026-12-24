"""LLMOps（platform/llmops）集成测试 —— 真 MLflow 存储链路（非 mock）。

被测组件：platform/llmops（FastAPI，宿主 18107 → 容器 8080）
依赖：compose 的 mlflow 服务（真实 MLflow Tracking/Registry server，宿主 15000 → 容器 5000）。
compose 里 LLMOPS_STORE_TYPE=mlflow + LLMOPS_MLFLOW_URI=http://mlflow:5000 —— 模型的
注册/查询/版本/删除都走 MLflow SDK 落库（SQLite backend），不是内存 Mock。

健康检查：GET /health → {"status": "ok", "store": "mlflow", "version": "0.1.0"}
（health router 不带 /api/v1 前缀。）
"""
from __future__ import annotations

import time
import uuid

import httpx
import jwt

DEFAULT_TIMEOUT = 30.0

# compose 里 AUTH_MODE=jwt（自带 jwt_auth 的服务必须钉 jwt）。
JWT_SECRET = "it-test-jwt-secret-at-least-32-bytes-long"
MLFLOW_URL = "http://localhost:15000"


def _make_token(role="admin"):
    return jwt.encode(
        {
            "sub": "it-tester",
            "tenantId": "it-test-tenant",
            "role": role,
            "iat": int(time.time()),
            "exp": int(time.time()) + 3600,
        },
        JWT_SECRET,
        algorithm="HS256",
    )


AUTH = {"Authorization": f"Bearer {_make_token()}"}


def _name(prefix="it-llmops"):
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def _mlflow_registered_model(name):
    """直接问 MLflow Tracking/Registry server：该 RegisteredModel 是否真的落库。"""
    with httpx.Client(base_url=MLFLOW_URL, timeout=DEFAULT_TIMEOUT) as client:
        return client.get("/api/2.0/mlflow/registered-models/get", params={"name": name})


def test_health_reports_mlflow_store(llmops_url):
    """健康检查：status=ok 且 store=mlflow（证明这套栈不是 mock 存储）。"""
    with httpx.Client(base_url=llmops_url, timeout=DEFAULT_TIMEOUT) as client:
        resp = client.get("/health")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "ok"
    assert body["store"] == "mlflow"


def test_business_route_requires_token(llmops_url):
    """AUTH_MODE=jwt：不带 token 的业务路由必须 401。"""
    with httpx.Client(base_url=llmops_url, timeout=DEFAULT_TIMEOUT) as client:
        assert client.get("/api/v1/models").status_code == 401
        assert client.get("/api/v1/models", headers=AUTH).status_code == 200


def test_register_model_lands_in_mlflow_registry(llmops_url):
    """POST /api/v1/models → 模型真的出现在 MLflow Registered Models 里。"""
    name = _name()
    with httpx.Client(base_url=llmops_url, timeout=DEFAULT_TIMEOUT) as client:
        resp = client.post(
            "/api/v1/models",
            headers=AUTH,
            json={"name": name, "type": "base", "description": "it-live", "tags": {"suite": "it"}},
        )
        assert resp.status_code == 201, resp.text
        created = resp.json()
        assert created["name"] == name
        assert created["id"]

    got = _mlflow_registered_model(name)
    assert got.status_code == 200, got.text
    rm = got.json()["registered_model"]
    assert rm["name"] == name
    # llmops 把业务 id/type 编码为 MLflow RegisteredModel tags。
    tags = rm.get("tags") or []
    if isinstance(tags, dict):
        tag_map = tags
    else:
        tag_map = {t["key"]: t["value"] for t in tags}
    assert tag_map.get("sq.llmops.id") == created["id"]


def test_list_get_delete_model_roundtrip(llmops_url):
    """注册 → 列表/详情（MLflow 反查）→ 删除 → 详情 404 / MLflow 中消失。"""
    name = _name("it-llmops-crud")
    with httpx.Client(base_url=llmops_url, timeout=DEFAULT_TIMEOUT) as client:
        created = client.post(
            "/api/v1/models", headers=AUTH, json={"name": name, "type": "base"}
        )
        assert created.status_code == 201, created.text
        model_id = created.json()["id"]

        listed = client.get("/api/v1/models", headers=AUTH, params={"name": name})
        assert listed.status_code == 200, listed.text
        assert any(m["id"] == model_id for m in listed.json()), listed.text

        fetched = client.get(f"/api/v1/models/{model_id}", headers=AUTH)
        assert fetched.status_code == 200, fetched.text
        assert fetched.json()["name"] == name

        deleted = client.delete(f"/api/v1/models/{model_id}", headers=AUTH)
        assert deleted.status_code == 204, deleted.text

        missing = client.get(f"/api/v1/models/{model_id}", headers=AUTH)
        assert missing.status_code == 404, missing.text

    assert _mlflow_registered_model(name).status_code == 404


def test_model_versions_read_from_real_mlflow(llmops_url):
    """在 MLflow 里建 run + model version → llmops 的 /versions 能读到它。"""
    name = _name("it-llmops-ver")
    with httpx.Client(base_url=llmops_url, timeout=DEFAULT_TIMEOUT) as client:
        created = client.post(
            "/api/v1/models", headers=AUTH, json={"name": name, "type": "base"}
        )
        assert created.status_code == 201, created.text
        model_id = created.json()["id"]

    with httpx.Client(base_url=MLFLOW_URL, timeout=DEFAULT_TIMEOUT) as mlflow:
        run_resp = mlflow.post(
            "/api/2.0/mlflow/runs/create",
            json={"experiment_id": "0", "start_time": int(time.time() * 1000)},
        )
        assert run_resp.status_code == 200, run_resp.text
        run_id = run_resp.json()["run"]["info"]["run_id"]
        source = f"runs:/{run_id}/model"
        ver_resp = mlflow.post(
            "/api/2.0/mlflow/model-versions/create",
            json={"name": name, "source": source, "run_id": run_id},
        )
        assert ver_resp.status_code == 200, ver_resp.text

    with httpx.Client(base_url=llmops_url, timeout=DEFAULT_TIMEOUT) as client:
        versions = client.get(f"/api/v1/models/{model_id}/versions", headers=AUTH)
        assert versions.status_code == 200, versions.text
        body = versions.json()
        assert len(body) == 1, body
        assert body[0]["version"] == 1
        assert body[0]["artifactUri"] == source
        assert body[0]["sourceRunId"] == run_id
