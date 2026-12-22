# ml-platform × 真 sklearn 试点验证（2026-12-22）

> 触发：2026-12-22 B2-c 反向恢复 ml-platform（revert 4df295b9）后，按 B0 判据补「完善」：
> 之前它从未进过 integration compose / 也没有集成测试（c1–c4 全 false）。
> 结果：**链路打通** —— compose 起 ml-platform（ML_BACKEND_TYPE=sklearn 真 scikit-learn）→ 建训练任务 → 训练成功（accuracy=1.0）→ 用该模型批量预测（含概率）→ compose down。

## 栈

`tests/integration/docker-compose.yml` 新增 `ml-platform` 服务（默认 profile，宿主机 18106 → 容器 8080）：

| 项 | 值 |
|---|---|
| 镜像 | 由 `platform/ml-platform/Dockerfile` 构建（`docker compose build ml-platform`）→ `shuqing/ml-platform:0.1.0` |
| 后端 | `ML_BACKEND_TYPE=sklearn`（真 scikit-learn，不是 mock） |
| 其它 | `ML_FEATURE_STORE_TYPE=mock`、`ML_EXPERIMENT_STORE_TYPE=mock`（默认 redis/mlflow 需外部服务，本栈不接，显式降级） |
| 鉴权 | `AUTH_MODE=jwt` + `JWT_SECRET`（it-auth-mode 棘轮门禁要求；业务路由带 Bearer token，不带 → 401） |
| 健康检查 | `GET /health` → `{"status":"ok","backend":"sklearn",...}`（health router **不带** `/api/v1` 前缀） |

## 实测结果（2026-12-22 08:50–09:00 本地，WSL Ubuntu 24.04 / Docker 29.1.3）

- `docker compose up -d --wait ml-platform` → **Healthy**
- `pytest tests/integration/test_ml_platform.py` → **5 passed**（健康 / 真 sklearn 训练 / 批量预测 / 行式入参预测 / 无 token 401）
- `GET /health` → `{"status": "ok", "backend": "sklearn", "featureStore": "mock", "experimentStore": "mock", "version": "0.1.0"}`
- `POST /api/v1/training/jobs`（logistic_regression，params 带 `_inline_data`）→ **201**，`status=succeeded`，`metrics={"accuracy": 1.0}`，`modelId=5b0e8b00-…`
- `POST /api/v1/models/{id}/predict` → **200**（predictions 长度 2，probabilities 非空）
- `docker compose down` → 容器与网络移除（c3）

## 踩到的坑（已修）

1. **Dockerfile HEALTHCHECK 是坏的**：它写 `curl -fsS http://localhost:8080/api/v1/health`，但（a）runtime 镜像里没有 curl（slim 基座），（b）health router 实际路径是 `/health` 不是 `/api/v1/health` → 容器永远 unhealthy。已改成 venv 的 python urllib 探 `/health`。
2. **compose healthcheck 同样不能用 curl** → 用 `python -c urllib.request…` 覆盖。
3. **AUTH_MODE 门禁**：`check-it-auth-mode.py` 要求自带 jwt_auth 的服务钉 `AUTH_MODE=jwt`（基线只减不增）→ compose 设 `AUTH_MODE=jwt` + `JWT_SECRET`；测试用 admin role 的 HS256 token（ml-platform 的 jwt_auth 读 `role` claim，不是 realm_access.roles）。
4. **sklearn 后端要求内联训练数据**：`config.params["_inline_data"] = {"X": [...], "y": [...]}`；不传则 job `status=failed`（`真实场景应实现数据集加载逻辑`）。集成测试里带了 6 条 2 特征样本。

## 复现

```bash
cd tests/integration
BASE_REGISTRY=docker.m.daocloud.io docker compose build ml-platform
docker compose up -d --wait ml-platform
python3 -m pytest test_ml_platform.py -q
docker compose down
```

本地 pytest 环境装了 scikit-learn 1.10.0 跑模块单测：120 passed / 10 skipped（`platform/ml-platform`）。
