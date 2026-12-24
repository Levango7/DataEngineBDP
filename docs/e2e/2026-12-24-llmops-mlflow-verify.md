# llmops × 真 MLflow 试点验证（2026-12-24）

> 触发：2026-12-24 B2-c 反向恢复 llmops（迁回 platform/llmops，接线 + STATUS + compose 一并还原）后，按 B0 判据补「完善」：之前它是 skeleton（c2_real_dep/c4_recent_run=false）。
> 结果：**链路打通** —— llmops 以 `LLMOPS_STORE_TYPE=mlflow` 连真实 MLflow Tracking/Registry server（SQLite backend）→ 注册模型落库 → 列表/详情反查 → 建 MLflow run + model version → /versions 读回 → 删除 → MLflow 里也消失。

## 栈

| 项 | 值 |
|---|---|
| 被测 | `platform/llmops`（FastAPI，宿主 18107 → 容器 8080） |
| 真实依赖 | MLflow Tracking/Registry server（`mlflow==3.18.0`，`mlflow server --backend-store-uri sqlite:////tmp/mlflow.db`，宿主 15000 → 容器 5000） |
| compose 存储配置 | `LLMOPS_STORE_TYPE=mlflow`、`LLMOPS_MLFLOW_URI=http://mlflow:5000`（不是内存 Mock） |
| 鉴权 | `AUTH_MODE=jwt` + `JWT_SECRET`（it-auth-mode 棘轮门禁；业务路由不带 Bearer token → 401） |
| 健康检查 | `GET /health` → `{"status":"ok","store":"mlflow","version":"0.1.0"}`（health router 不带 `/api/v1` 前缀） |
| 镜像 | `platform/llmops/Dockerfile`（`pip install ".[mlflow]"` 已装 mlflow 3.18.0）；compose 的 `mlflow` 服务复用同一镜像，command 覆盖为 `mlflow server` |

## 实测结果（2026-12-24 23:38–23:40 本地 WSL Ubuntu 24.04 / Docker 29.1.3）

本机 WSL venv（Python 3.12.3；按 `platform/llmops/requirements.txt` 安装，mlflow 3.18.0）：

- 单测：`python -m pytest -q` → **236 passed / 5 skipped**（`platform/llmops`，跳过的是需 `LLMOPS_TEST_POSTGRES_URL` 的 PG 用例）
- 起 MLflow：`mlflow server --host 127.0.0.1 --port 15000 --backend-store-uri sqlite:////tmp/mlflow-it.db --default-artifact-root /tmp/mlflow-artifacts` → `GET /health` **200 OK**
- 起 llmops：`LLMOPS_STORE_TYPE=mlflow LLMOPS_MLFLOW_URI=http://127.0.0.1:15000 AUTH_MODE=jwt JWT_SECRET=… python main.py` → `GET /health` → `{"status":"ok","store":"mlflow","version":"0.1.0"}`
- `pytest tests/integration/test_llmops.py -q` → **5 passed**：
  1. `test_health_reports_mlflow_store`：health 报 store=mlflow；
  2. `test_business_route_requires_token`：无 token 401，带 admin token 200；
  3. `test_register_model_lands_in_mlflow_registry`：`POST /api/v1/models` 201 → 直接问 MLflow `GET /api/2.0/mlflow/registered-models/get?name=…` 200，`sq.llmops.id` tag 与业务 id 相等；
  4. `test_list_get_delete_model_roundtrip`：注册 → list/get → delete 204 → get 404，MLflow 里 registered model 也 404；
  5. `test_model_versions_read_from_real_mlflow`：在 MLflow 建 run + model version（`source=runs:/<run_id>/model`）→ `GET /api/v1/models/{id}/versions` 读回 version=1、artifactUri/sourceRunId 一致。
- 真 MLflow 反证：`GET http://127.0.0.1:15000/api/2.0/mlflow/registered-models/get?name=it-llmops-…` 能查到 llmops 经 API 注册的模型（内存 Mock 不会有）。

## 踩到的坑（已确认/已修）

1. **MLflow README 说的默认 storeType 已不适用**：代码 `Settings` 默认 `storeType=mock`，compose 必须显式 `LLMOPS_STORE_TYPE=mlflow` + `LLMOPS_MLFLOW_URI`。
2. **MLflow 3.x 返回类型**：RegisteredModel.tags 是 dict（2.x 是 Tag 列表）；`mv.version` 是字符串需 `int()`；刚注册未 transition 的 version 不在 `latest_versions`，要用 `search_model_versions`——组件代码已处理（`llmops/repositories/mlflow/store.py` 注释）。
3. **mlflow server 依赖**：`mlflow==3.18.0` 是 `pyproject` 的 `[mlflow]` extra（Dockerfile `pip install ".[mlflow]"`）；requirements.txt 也列了它。
4. **compose 的 mlflow 服务镜像**：本机直连 ghcr.io 拉 `ghcr.io/mlflow/mlflow:v3.18.0` 半小时未完成 → 改为复用 llmops 镜像（已含 mlflow）+ command 覆盖，避免额外镜像依赖。

## 复现

```bash
cd tests/integration
BASE_REGISTRY=docker.m.daocloud.io docker compose build llmops
docker compose up -d --wait llmops mlflow
python3 -m pytest test_llmops.py -q
docker compose down
```
