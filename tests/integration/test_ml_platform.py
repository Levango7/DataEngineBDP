"""ML Platform（platform/ml-platform）集成测试 —— sklearn 真后端训练/预测链路。

被测组件：platform/ml-platform（FastAPI，默认端口 8080）
启动方式：tests/integration/docker-compose.yml 的 ml-platform 服务（宿主 18106 → 容器 8080）

compose 里 ML_BACKEND_TYPE=sklearn（真 scikit-learn，不是 mock）——scikit-learn 不可用或
训练失败时 /api/v1/training/jobs 不会是 succeeded，本文件的断言会失败。

健康检查：GET /health → {"status": "ok", "backend": "sklearn", ...}
（health router 不带 /api/v1 前缀。）
"""
from __future__ import annotations

import uuid

import httpx

import time

import jwt

DEFAULT_TIMEOUT = 30.0

# compose 里 AUTH_MODE=jwt（自带 jwt_auth 的服务必须钉 jwt）——业务路由要带 Bearer token。
# ml-platform 的 jwt_auth 读 role claim（不是 realm_access.roles）；ModelInfo 无 tenantId 字段，
# 非 admin 用户查询模型会 404 → 用 admin token（与 ml-platform 自带 jwt 测试一致）。
JWT_SECRET = "it-test-jwt-secret-at-least-32-bytes-long"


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


def _create_training_job(client: httpx.Client) -> dict:
    """建一个 logistic_regression 训练任务并返回 job（真 sklearn 训练）。"""
    name = f"it-lr-{uuid.uuid4().hex[:8]}"
    resp = client.post(
        "/api/v1/training/jobs",
        headers=AUTH,
        json={
            "algorithm": "logistic_regression",
            "dataset": "it-ml-platform",
            "outputModelName": name,
            "features": ["f1", "f2"],
            "params": {
                "C": 1.0,
                # sklearn 真后端：不接外部数据集加载，训练数据由 params._inline_data 内联提供。
                "_inline_data": {
                    "X": [[0.0, 0.0], [0.1, 0.2], [0.2, 0.1], [2.0, 2.1], [2.2, 1.8], [1.9, 2.2]],
                    "y": [0, 0, 0, 1, 1, 1],
                },
            },
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_health_reports_sklearn_backend(ml_platform_url):
    """健康检查：status=ok 且 backend=sklearn（证明这套栈不是 mock 后端）。"""
    with httpx.Client(base_url=ml_platform_url, timeout=DEFAULT_TIMEOUT) as client:
        resp = client.get("/health")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "ok"
    assert body["backend"] == "sklearn"


def test_training_job_runs_on_real_sklearn(ml_platform_url):
    """创建训练任务 → sklearn 真训练成功 → 可查询任务结果。"""
    with httpx.Client(base_url=ml_platform_url, timeout=DEFAULT_TIMEOUT) as client:
        job = _create_training_job(client)
        assert job["status"] == "succeeded", job
        result = job["result"]
        assert result["modelName"].startswith("it-lr-")
        assert result.get("modelId")
        assert "accuracy" in result.get("metrics", {})
        got = client.get(f"/api/v1/training/jobs/{job['id']}", headers=AUTH)
        assert got.status_code == 200, got.text
        assert got.json()["status"] == "succeeded"


def test_predict_with_trained_model(ml_platform_url):
    """用 sklearn 训出来的模型做批量预测，返回与输入同长的预测与概率。"""
    with httpx.Client(base_url=ml_platform_url, timeout=DEFAULT_TIMEOUT) as client:
        job = _create_training_job(client)
        model_id = job["result"]["modelId"]
        resp = client.post(
            f"/api/v1/models/{model_id}/predict",
            headers=AUTH,
            json={"data": {"f1": [1.0, 2.0], "f2": [3.0, 4.0]}},
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["modelId"] == model_id
        assert len(body["predictions"]) == 2
        assert body["probabilities"] is not None
    
    
    # 模型本体也存在（模型注册表）
    with httpx.Client(base_url=ml_platform_url, timeout=DEFAULT_TIMEOUT) as client:
        got = client.get(f"/api/v1/models/{model_id}", headers=AUTH)
        assert got.status_code == 200, got.text
        assert got.json()["id"] == model_id


def test_model_row_oriented_predict(ml_platform_url):
    """行式入参（list[dict]）也能预测（API 兼容的另一种形态）。"""
    with httpx.Client(base_url=ml_platform_url, timeout=DEFAULT_TIMEOUT) as client:
        job = _create_training_job(client)
        model_id = job["result"]["modelId"]
        resp = client.post(
            f"/api/v1/models/{model_id}/predict",
            headers=AUTH,
            json={"data": [{"f1": 1.0, "f2": 3.0}, {"f1": 2.0, "f2": 4.0}]},
        )
        assert resp.status_code == 200, resp.text
        assert len(resp.json()["predictions"]) == 2



def test_business_route_requires_token(ml_platform_url):
    """AUTH_MODE=jwt：不带 token 的业务路由必须 401（不是匿名 admin 放行）。"""
    with httpx.Client(base_url=ml_platform_url, timeout=DEFAULT_TIMEOUT) as client:
        resp = client.get("/api/v1/training/jobs")
    assert resp.status_code == 401, resp.text
    with httpx.Client(base_url=ml_platform_url, timeout=DEFAULT_TIMEOUT) as client:
        resp = client.get("/api/v1/training/jobs", headers=AUTH)
    assert resp.status_code == 200, resp.text
