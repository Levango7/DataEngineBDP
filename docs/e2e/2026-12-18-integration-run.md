# 集成测试真实运行记录（c4 判据证据，2026-12-18）

> 时间：2026-12-18 19:50–20:20（Asia/Shanghai）
> 环境：WSL2 Ubuntu-24.04，`tests/integration/docker-compose.yml` 15 个容器 healthy；
> Python 3.12 / pytest 9.1.1
> 用途：为「只差 c4（≤30 天真实运行记录）」的组件补证据，按 B0 判据转 verified。

## 复现命令

```bash
cd tests/integration
docker compose up -d --wait
python3 -m pytest -q --tb=line test_asset_exchange.py test_business_portal.py test_catalog.py \
  test_encaps.py test_federated_query.py test_finops_billing.py test_four_env_profiles.py \
  test_governance_closed_loop.py test_industry_templates.py test_open_api_catalog.py \
  test_rule_engine.py test_sql_gateway.py
python3 -m pytest -q --tb=line docker/test_docker_encaps_tenant.py docker/test_stream_batch.py \
  docker/test_grafana_dual_view.py docker/test_realtime_governance.py
python3 -m pytest -q --tb=line e2e
```

## 实测结果

| 批次 | 结果 |
|---|---|
| 顶层 12 个测试文件 | 首次 35 passed / 12 skipped / 37 errors（缺 `uvicorn`、`loguru`）；`pip install uvicorn loguru` 后相关 4 文件 **37 passed** → 合计 **72 passed / 12 skipped / 0 errors** |
| docker/ 4 文件 | **58 passed / 34 skipped** |
| e2e/ | **11 passed / 37 skipped** |
| `run-chain.sh --only`（19:06） | **6/6 PASS**（详见 `chain-20261218-190621.md`） |

### docker/ 分文件

| 文件 | 结果 |
|---|---|
| test_docker_encaps_tenant.py | **14 passed** |
| test_stream_batch.py | **20 passed / 3 skipped** |
| test_grafana_dual_view.py | **20 passed / 3 skipped** |
| test_realtime_governance.py | 4 passed / 28 skipped |

### 顶层分组件（部分）

| 测试文件 | 结果 | 组件 |
|---|---|---|
| test_catalog.py | 11 passed | catalog |
| test_asset_exchange.py | 12 passed | asset-exchange |
| test_open_api_catalog.py | 9 passed | open-api-catalog |
| test_finops_billing.py | 6 passed | finops（cost-model / dashboard） |
| test_business_portal.py | 9 passed | business-portal |
| test_industry_templates.py | 7 passed | industry-templates |
| test_encaps.py | 9 passed | encaps-layer |
| test_rule_engine.py | 11 passed | rule-engine |
| test_sql_gateway.py | 7 passed | sql-gateway |
| test_governance_closed_loop.py | 5 passed | governance（仅部分） |
| test_federated_query.py | 6 passed | sql-gateway 联邦查询 |
| test_four_env_profiles.py | 3 passed | 四环境 profile |

## 据此转 verified 的组件（c1-c3 此前已为 true，本次补 c4）

| 组件 | 本轮运行证据 |
|---|---|
| catalog | 11 passed（`test_catalog.py`）；另 19:06 链路 C 段 200 |
| asset-exchange | 12 passed（`test_asset_exchange.py`） |
| open-api-catalog | 9 passed（`test_open_api_catalog.py`） |
| finops | 6 passed（`test_finops_billing.py`，cost-model + dashboard 健康/鉴权） |
| encaps-tenant | 14 passed（`docker/test_docker_encaps_tenant.py`） |
| stream-batch-scheduler | 20 passed / 3 skipped（`docker/test_stream_batch.py`） |

## 边界（如实）

- 这些是 **集成测试** 层运行记录（真实 HTTP 打 compose 容器），不是生产/信创真机验证。
- e2e 37 skipped、docker 34 skipped：多因依赖服务不在 compose 内（LLM 网关等）或环境条件不具备。
- `observability`（query-api）未被本轮测试实际覆盖 → 未改状态。
