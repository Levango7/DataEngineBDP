# V2.2.0-RC 组件状态矩阵

> 事实源：`STATUS.yaml`（`as_of: 2026-12-14`，判据 `B0-v1`），
> 由 `scripts/gen-status.py --check` 校验一致（verified=13 / partial=20 / skeleton=5 / dormant=0 / planned=3）。
> 本矩阵是 v2.2.0-RC 的发布快照；V2.1.0-RC 的版本对比矩阵保留在
> `releases/v2.1.0-RC/component-matrix.md`，不在这里改写历史口径。
>
> ⚠️ 本矩阵不重新声明「真实可部署」：`verified` 仅按 B0 判据
> c1_up / c2_real_dep / c3_down / c4_recent_run + 证据 ≤30 天；
> Mimosa 覆盖仍为 partial / inconclusive，不构成项目安全结论。

## 汇总

| state | 组件数 |
| --- | --- |
| verified | 13 |
| partial | 20 |
| skeleton | 5 |
| planned | 3 |

合计：components 38 + planned 3 = 41

## verified（13）

| 组件 | 语言 | chart | c1_up | c2_real_dep | c3_down | c4_recent_run | verified_at | 说明 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `asset-exchange` | python | asset-exchange | ✓ | ✓ | ✓ | ✓ | 2026-12-18 | 单文件 SQLite 仅适用轻量负载；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `catalog` | go | catalog | ✓ | ✓ | ✓ | ✓ | 2026-12-18 | ES 倒排检索待接入；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `encaps-layer` | java | encaps-layer | ✓ | ✓ | ✓ | ✓ | 2026-12-18 | 2026-12-18 按 B0 判据转 verified：c1-c4 全真，证据 chain-20261217-044620.md + k3s-pg-chain-verify.md（≤30 天） |
| `encaps-tenant` | java | encaps-tenant | ✓ | ✓ | ✓ | ✓ | 2026-12-18 | 少量 Mock 分支待清理（component-maturity 自述）；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `finops` | java | finops | ✓ | ✓ | ✓ | ✓ | 2026-12-18 | 成本归集依赖 Prometheus/K8s 真实采集；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `knowledge-engine` | python | knowledge-engine | ✓ | ✓ | ✓ | ✓ | 2026-12-25 | 2026-12-25 按 B0 判据转 verified（compose 在册 + 真依赖测试 + down + 证据）；KE_EXTRACTOR_TYPE=mock（LLM 抽取依赖 llm-gateway 尚未验证） |
| `llmops` | python | llmops | ✓ | ✓ | ✓ | ✓ | 2026-12-24 | 2026-12-24 按 B0 判据转 verified：compose 在册 + 真 MLflow Registry 集成测试 + compose down + 证据；训练/部署仓储仍是骨架（本地内存状态机） |
| `ml-platform` | python | ml-platform | ✓ | ✓ | ✓ | ✓ | 2026-12-22 | 2026-12-22 按 B0 判据转 verified：compose 在册 + 真 sklearn 训练/预测集成测试 + compose down + 证据；集成栈 feature/experiment 显式 mock |
| `open-api-catalog` | python | open-api-catalog | ✓ | ✓ | ✓ | ✓ | 2026-12-18 | 网关策略下发需真实 APISIX 环境；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `rule-engine` | java | rule-engine | ✓ | ✓ | ✓ | ✓ | 2026-12-18 | 2026-12-18 按 B0 判据转 verified：c1-c4 全真，证据 rule-engine-run-2026-12-18.md + k3s-pg-chain-verify.md（≤30 天） |
| `sql-gateway` | java | sql-gateway | ✓ | ✓ | ✓ | ✓ | 2026-12-18 | 2026-12-18 按 B0 判据转 verified：c1-c4 全真，证据 docs/e2e/chain-20261217-044620.md + 2026-12-18-k3s-pg-chain-verify.md（≤30 天） |
| `stream-batch-scheduler` | java | stream-batch-scheduler | ✓ | ✓ | ✓ | ✓ | 2026-12-18 | Flink/Spark 真实提交仅自评；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `vector-engine` | go | vector-engine | ✓ | ✓ | ✓ | ✓ | 2026-12-21 | 2026-12-21 按 B0 判据转 verified：c1-c4 全真；真 Milvus 证据 docs/e2e/2026-12-20-vector-engine-milvus-verify.md + nightly vector-milvus-e2e（≤30 天）；mock 仅默认集成栈 |

## partial（20）

| 组件 | 语言 | chart | c1_up | c2_real_dep | c3_down | c4_recent_run | verified_at | 说明 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `ai-assistant` | go | ai-assistant | ✓ | ✓ | ✓ | · | — | 依赖 nl2sql / sql-gateway 下游；回复润色失败回退规则文案 |
| `batch-pipeline` | python | batch-pipeline | · | ✓ | · | · | — | 生产规模批处理需真实 Spark/Iceberg |
| `business-portal` | python | business-portal | ✓ | · | ✓ | · | — | 指标源缺省回退 Mock 仓储 ⇒ c2 不成立；22 个 TODO |
| `chunker` | python | chunker | · | ✓ | · | · | — | 独立工具库（2026-09-01 决策），不接主链路；无运行入口 ⇒ c1/c3 不成立 |
| `common-security` | java |  | · | ✓ | · | · | — | 库形态，无 chart；JwtAuthFilter/SecurityConfig 为全仓认证底座 |
| `encaps-data` | java | encaps-data | ✓ | ✓ | ✓ | · | — | Kafka 事件链路待真实环境验证 |
| `encaps-gateway` | java | encaps-gateway | ✓ | · | ✓ | · | — | 薄壳（645 行 / 5 测试），c2 不成立：测试不覆盖真实依赖 |
| `encaps-shared-model` | java |  | · | · | · | · | — | 20 张实体共享模型；测试覆盖薄 |
| `flink-cdc` | java | flink-cdc | · | ✓ | · | · | — | 库形态；K3s 报告记其“跳过构建（无主类）”，无独立运行入口 ⇒ c1/c3 不成立 |
| `governance` | java | governance | ✓ | ✓ | · | · | — | c3 不成立：三子模块无统一 down 脚本；NebulaGraph 生产路径未验证 |
| `infra-orchestrator` | java | infra-orchestrator | ✓ | ✓ | ✓ | · | — | ArgoCD 生产联动待实际环境验证 |
| `infra-provider-baremetal` | go | infra-provider-baremetal | · | ✓ | · | · | — | c1/c3 不成立：无 compose 在册、无显式 down |
| `infra-provider-cloud` | java | infra-provider-cloud | · | · | · | · | — | 云 API 需真实账号联调；c2 不成立 |
| `infra-provider-private` | java | infra-provider-private | · | · | · | · | — | OpenStack/vSphere 真实环境联调待执行 |
| `infra-provider-xinchang` | java | infra-provider-xinchang | · | · | · | · | — | Redfish 带外管理需真实硬件 |
| `mcp-governance` | java |  | · | · | · | · | — | 384 行 / 无 chart / 无 compose；分布式限流依赖 PG 行级 CAS（2026-12 新增） |
| `nl2sql` | python | nl2sql | · | ✓ | · | · | — | 真实生成质量依赖真实 LLM Provider；网关缺省兜底 mock |
| `observability` | go | observability | ✓ | ✓ | ✓ | · | — | 告警是否真响过无证据（docs/监控告警闭环验证报告.md 为自评） |
| `storage-io` | java | storage-io | · | ✓ | · | · | — | 库形态（S3 SDK 抽象）；上层真实使用证据不足 |
| `tag-engine` | java | tag-engine | · | · | · | · | — | Doris 宽表链路需真实 Doris；不在 compose 在册 |

## skeleton（5）

| 组件 | 语言 | chart | c1_up | c2_real_dep | c3_down | c4_recent_run | verified_at | 说明 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `data-standard` | java | data-standard | · | · | · | · | — | 标准定义/分类/版本 CRUD 已就绪；标准校验与映射未完善 |
| `industry-templates` | python | industry-templates | ✓ | · | ✓ | · | — | 模板资产（DDL/DAG/Dashboard），安装落地依赖目标引擎真实可用 |
| `llm-gateway` | go | llm-gateway | ✓ | · | ✓ | ✓ | — | 2026-12-25 本地真实上游验收通过（真 chat 往返，health UP）；但 c2 仍缺 CI 真上游凭据（GitHub-hosted 不可达本机网关），保持 skeleton、不升 verified；默认 compose/CI 仍走 mock 模式 |
| `master-data` | java | master-data | · | · | · | · | — | 模型定义/记录 CRUD；审批流与分发未做 |
| `operations-api` | python | operations-api | · | · | · | · | — | 有鉴权但存储为内存骨架；B1 起按 restricted 暴露 |

## planned（3）

| 组件 | 语言 | 说明 |
| --- | --- | --- |
| `knative` |  | 函数运行时模板集 |
| `model-finetuning` |  | Mock 默认；降级为规划（component-maturity §三） |
| `registry` |  | B-9：mock_mode=True 伪造 endpoint 的部署假闭环；已按 B2 降级为规划（design/planned/registry），不参与构建/CI/网关暴露 |

> `dormant` 组件数为 0（`STATUS.yaml` 当前无 dormant 条目）。
