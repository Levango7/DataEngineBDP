# E2E 用例清单（真实计数，B-16 收口）

> 生成日期：2026-12-18 ｜ 口径：`tests/integration/e2e/` 下 pytest 用例
> 目的：取代此前 GA 清单/发布说明中无来源的「787+ E2E 用例 0 失败」宣称，改为**可核对的实数**。

## 汇总

| 文件 | 用例函数 | 参数化展开 | 合计用例 |
|---|---|---|---|
| test_b5_pg_core_components.py | 4 | 1 个 ×4（SCHEMAS 4 组件） | 7 |
| test_e2e_all_requirements.py | 25 | 0 | 25 |
| test_e2e_cross_domain.py | 10 | 0 | 10 |
| test_e2e_p2_landed.py | 3 | 0 | 3 |
| test_e2e_real_storage.py | 3 | 0 | 3 |
| **合计** | **45** | — | **48** |

> 说明：`test_component_creates_tables_in_its_own_pg_schema` 经
> `@pytest.mark.parametrize("component,schema", sorted(SCHEMAS.items()))` 展开为 4 例
> （encaps-layer / encaps-tenant / sql-gateway / rule-engine），故 45 函数 → 48 用例。

## 逐用例

### test_b5_pg_core_components.py（7）
- test_component_creates_tables_in_its_own_pg_schema × 4（encaps-layer / encaps-tenant / sql-gateway / rule-engine）
- test_no_component_fell_back_to_h2_files
- test_business_write_read_on_pg
- test_probe_row_is_physically_in_postgres

### test_e2e_all_requirements.py（25）
test_req_cn_native / test_req_ai_inference / test_req_finetuning / test_req_data_federation /
test_req_realtime_warehouse / test_req_industry_template / test_req_security_compliance /
test_req_unified_observation / test_req_cost_management / test_req_multi_cluster /
test_req_serverless / test_req_serverless_runtime / test_req_failover / test_req_finops_dashboard /
test_req_model_evaluation / test_req_federated_query / test_req_loop / test_req_stream_batch /
test_req_realtime_governance / test_req_manufacturing / test_req_retail / test_req_asset_exchange /
test_req_open_api / test_req_grafana_dual / test_req_multimodal

### test_e2e_cross_domain.py（10）
test_nl2sql_to_federated_query / test_federated_query_to_materialized_view /
test_materialized_view_to_ai_interpretation / test_finetuning_to_evaluation_to_deployment /
test_data_governance_to_quality_check / test_cost_collection_to_finops_dashboard /
test_multi_cluster_failover_to_query_recovery / test_stream_batch_unified_scheduling /
test_asset_registration_to_exchange / test_open_api_subscription_to_billing

### test_e2e_p2_landed.py（3）
test_req_data_virtualization / test_req_energy_template / test_req_government_template

### test_e2e_real_storage.py（3）
test_catalog_write_read_via_postgres / test_catalog_row_survives_process_restart /
test_s3_object_write_read_byte_level

## 与旧宣称的关系

- 旧「787+ E2E 用例 0 失败」无任何生成清单或运行记录支撑，**无来源**，已下调为实数 **48**。
- 运行归档：`reports/e2e/chain-20261217-*.md`（主链路）、`docs/e2e/2026-12-18-k3s-pg-chain-verify.md`（PG 链路）。
- 本清单为静态计数（pytest 收集口径）；实际运行结果以 CI 的 integration-test job 为准。
