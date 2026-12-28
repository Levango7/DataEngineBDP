# 组件状态（自动生成，勿手工编辑）

> 生成自 `STATUS.yaml`，as_of **2026-12-28**，判据版本 `B0-v1`。
> 重新生成：`python3 scripts/gen-status.py`；校验：`python3 scripts/gen-status.py --check`。
> **读法**：`verified` 只表示 B0 四判据的证据门槛通过（可起 / 真实依赖自动化测试在最近 CI 执行 / 可停 / 近 30 天运行证据），**不等于生产就绪**。
> 每个 verified 组件的验证范围与已知未覆盖见下方「verified 验证范围」；**服务就绪度只统计 `kind=service` 的 components（不含 planned）**，`kind=library/template` 另有类型化验收口径，不因 c1/c3 原始值被算成“未完成服务”。

## 汇总

| state | 组件数 | 含义 |
|---|---|---|
| verified | 13 | B0 四判据全真且证据 ≤30 天（证据门槛，≠生产就绪） |
| partial | 20 | 至少可起或可对真实依赖验证 |
| skeleton | 5 | 代码/接口在，主链路未闭环 |
| dormant | 0 | 已裁「不装」，资产仍在 |
| planned | 3 | 仅设计（design/planned/） |

- 非测试源码合计：**220,565** 行；其中 verified 部分 **109,863** 行（占 49.8%）。

- `kind=service`：verified 13 / partial 14 / skeleton 4 / dormant 0 / planned 2
- `kind=library`：verified 0 / partial 6 / skeleton 0 / dormant 0 / planned 0
- `kind=template`：verified 0 / partial 0 / skeleton 1 / dormant 0 / planned 1

- **服务就绪度（仅 kind=service 的 components，不含 planned；在册 31 个）**：verified 13 / partial 14 / skeleton 4 / dormant 0
- **非服务类型 `library`（不计入服务就绪度）**：verified 0 / partial 6 / skeleton 0 / dormant 0 / planned 0；验收定义见 COMPLETION-CRITERIA.md
- **非服务类型 `template`（不计入服务就绪度）**：verified 0 / partial 0 / skeleton 1 / dormant 0 / planned 1；验收定义见 COMPLETION-CRITERIA.md
- **生产就绪（PR-1，独立于 B0）**：0 个；B0 `verified` 是证据门槛，**不等于生产就绪**；定义与证据清单见 `docs/PRODUCTION-READINESS.md` / `docs/production-readiness.json`

## verified（13）

| 组件 | kind | 语言 | 行数 | chart | 判据 c1/c2/c3/c4 | 说明 |
|---|---|---|---|---|---|---|
| `asset-exchange` | service | python | 7,135 | asset-exchange | ✓/✓/✓/✓ | 单文件 SQLite 仅适用轻量负载；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `catalog` | service | go | 1,552 | catalog | ✓/✓/✓/✓ | ES 倒排检索待接入；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `encaps-layer` | service | java | 19,148 | encaps-layer | ✓/✓/✓/✓ | 2026-12-18 按 B0 判据转 verified：c1-c4 全真，证据 chain-20261217-044620.md + k3s-pg-chain-verify.md（≤30 天） |
| `encaps-tenant` | service | java | 3,540 | encaps-tenant | ✓/✓/✓/✓ | 少量 Mock 分支待清理（component-maturity 自述）；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `finops` | service | java | 6,997 | finops | ✓/✓/✓/✓ | 成本归集依赖 Prometheus/K8s 真实采集；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `knowledge-engine` | service | python | 2,922 | knowledge-engine | ✓/✓/✓/✓ | 2026-12-25 按 B0 判据转 verified（compose 在册 + 真依赖测试 + down + 证据）；KE_EXTRACTOR_TYPE=mock（LLM 抽取依赖 llm-gateway 尚未验证） |
| `llmops` | service | python | 5,762 | llmops | ✓/✓/✓/✓ | 2026-12-24 按 B0 判据转 verified：compose 在册 + 真 MLflow Registry 集成测试 + compose down + 证据；训练/部署仓储仍是骨架（本地内存状态机） |
| `ml-platform` | service | python | 4,217 | ml-platform | ✓/✓/✓/✓ | 2026-12-22 按 B0 判据转 verified：compose 在册 + 真 sklearn 训练/预测集成测试 + compose down + 证据；集成栈 feature/experiment 显式 mock |
| `open-api-catalog` | service | python | 6,334 | open-api-catalog | ✓/✓/✓/✓ | 网关策略下发需真实 APISIX 环境；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `rule-engine` | service | java | 12,336 | rule-engine | ✓/✓/✓/✓ | 2026-12-18 按 B0 判据转 verified：c1-c4 全真，证据 rule-engine-run-2026-12-18.md + k3s-pg-chain-verify.md（≤30 天） |
| `sql-gateway` | service | java | 31,171 | sql-gateway | ✓/✓/✓/✓ | 2026-12-18 按 B0 判据转 verified：c1-c4 全真，证据 docs/e2e/chain-20261217-044620.md + 2026-12-18-k3s-pg-chain-verify.md（≤30 天） |
| `stream-batch-scheduler` | service | java | 5,896 | stream-batch-scheduler | ✓/✓/✓/✓ | Flink/Spark 真实提交仅自评；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `vector-engine` | service | go | 2,853 | vector-engine | ✓/✓/✓/✓ | 2026-12-21 按 B0 判据转 verified：c1-c4 全真；真 Milvus 证据 docs/e2e/2026-12-20-vector-engine-milvus-verify.md + nightly vector-milvus-e2e（≤30 天）；mock 仅默认集成栈 |

## partial（20）

| 组件 | kind | 语言 | 行数 | chart | 判据 c1/c2/c3/c4 | 说明 |
|---|---|---|---|---|---|---|
| `ai-assistant` | service | go | 1,284 | ai-assistant | ✓/✓/✓/· | 依赖 nl2sql / sql-gateway 下游；回复润色失败回退规则文案 |
| `batch-pipeline` | service | python | 12,713 | batch-pipeline | ·/✓/·/· | 生产规模批处理需真实 Spark/Iceberg |
| `business-portal` | service | python | 3,999 | business-portal | ✓/·/✓/· | 指标源缺省回退 Mock 仓储 ⇒ c2 不成立；22 个 TODO |
| `chunker` | library | python | 10,905 | chunker | ·/✓/·/· | 独立工具库（2026-09-01 决策），不接主链路；无运行入口 ⇒ c1/c3 不成立 |
| `common-security` | library | java | 4,041 | — | ·/✓/·/· | 库形态，无 chart；JwtAuthFilter/SecurityConfig 为全仓认证底座 |
| `encaps-data` | service | java | 4,802 | encaps-data | ✓/✓/✓/· | Kafka 事件链路待真实环境验证 |
| `encaps-gateway` | service | java | 645 | encaps-gateway | ✓/·/✓/· | 薄壳（645 行 / 5 测试），c2 不成立：测试不覆盖真实依赖 |
| `encaps-shared-model` | library | java | 158 | — | ·/·/·/· | 20 张实体共享模型；测试覆盖薄 |
| `flink-cdc` | library | java | 13,176 | flink-cdc | ·/✓/·/· | 库形态；K3s 报告记其“跳过构建（无主类）”，无独立运行入口 ⇒ c1/c3 不成立 |
| `governance` | service | java | 10,354 | governance | ✓/✓/·/· | c3 不成立：三子模块无统一 down 脚本；NebulaGraph 生产路径未验证 |
| `infra-orchestrator` | service | java | 5,711 | infra-orchestrator | ✓/✓/✓/· | ArgoCD 生产联动待实际环境验证 |
| `infra-provider-baremetal` | service | go | 3,462 | infra-provider-baremetal | ·/✓/·/· | c1/c3 不成立：无 compose 在册、无显式 down |
| `infra-provider-cloud` | service | java | 2,480 | infra-provider-cloud | ·/·/·/· | 云 API 需真实账号联调；c2 不成立 |
| `infra-provider-private` | service | java | 2,394 | infra-provider-private | ·/·/·/· | OpenStack/vSphere 真实环境联调待执行 |
| `infra-provider-xinchang` | service | java | 1,906 | infra-provider-xinchang | ·/·/·/· | Redfish 带外管理需真实硬件 |
| `mcp-governance` | library | java | 384 | — | ·/·/·/· | 384 行 / 无 chart / 无 compose；分布式限流依赖 PG 行级 CAS（2026-12 新增） |
| `nl2sql` | service | python | 3,547 | nl2sql | ·/✓/·/· | 真实生成质量依赖真实 LLM Provider；网关缺省兜底 mock |
| `observability` | service | go | 2,282 | observability | ✓/✓/✓/· | 告警是否真响过无证据（docs/监控告警闭环验证报告.md 为自评） |
| `storage-io` | library | java | 1,042 | storage-io | ·/✓/·/· | 库形态（S3 SDK 抽象）；上层真实使用证据不足 |
| `tag-engine` | service | java | 3,580 | tag-engine | ·/·/·/· | Doris 宽表链路需真实 Doris；不在 compose 在册 |

## skeleton（5）

| 组件 | kind | 语言 | 行数 | chart | 判据 c1/c2/c3/c4 | 说明 |
|---|---|---|---|---|---|---|
| `data-standard` | service | java | 1,199 | data-standard | ·/·/·/· | 标准定义/分类/版本 CRUD 已就绪；标准校验与映射未完善 |
| `industry-templates` | template | python | 9,952 | industry-templates | ✓/·/✓/· | 模板资产（DDL/DAG/Dashboard），安装落地依赖目标引擎真实可用 |
| `llm-gateway` | service | go | 8,666 | llm-gateway | ✓/·/✓/✓ | 2026-12-25 本地真实上游验收通过（真 chat 往返，health UP）；但 c2 仍缺 CI 真上游凭据（GitHub-hosted 不可达本机网关），保持 skeleton、不升 verified；默认 compose/CI 仍走 mock 模式 |
| `master-data` | service | java | 1,168 | master-data | ·/·/·/· | 模型定义/记录 CRUD；审批流与分发未做 |
| `operations-api` | service | python | 852 | operations-api | ·/·/·/· | 有鉴权但存储为内存骨架；B1 起按 restricted 暴露 |

## planned（3）

| 组件 | kind | 语言 | 行数 | chart | 判据 c1/c2/c3/c4 | 说明 |
|---|---|---|---|---|---|---|
| `knative` | template | — | 0 | knative-serving | ·/·/·/· | 函数运行时模板集 |
| `model-finetuning` | service | — | 0 | model-finetuning | ·/·/·/· | Mock 默认；降级为规划（component-maturity §三） |
| `registry` | service | — | 0 | registry | ·/·/·/· | B-9：mock_mode=True 伪造 endpoint 的部署假闭环；已按 B2 降级为规划（design/planned/registry），不参与构建/CI/网关暴露 |

## verified 验证范围（B0 证据 ≠ 生产就绪）

| 组件 | verified_scope（已验证范围） | known_gaps（已知未覆盖 / 边界） |
|---|---|---|
| `asset-exchange` | B0 集成栈：发布/订阅/结算 API 冒烟与鉴权链路；SQLite 单文件仓储（docs/e2e/2026-12-18-integration-run.md） | 单文件 SQLite 仅适用轻量负载；生产级数据库切换、容量与高可用未验证 |
| `catalog` | B0 集成栈：目录登记/查询 API 与数据库冒烟（docs/e2e/2026-12-18-integration-run.md） | Elasticsearch 倒排检索加速未接入；生产规模、高可用未验证 |
| `encaps-layer` | 真实写→读租户主链路（chain 6/6）、JWT 拒绝优先、K3s PostgreSQL 持久化验证 | 保留 K8s 模拟开关；Keycloak Realm/OIDC/APISIX 联调待办；生产规模与高可用未验证 |
| `encaps-tenant` | 租户管理 API、鉴权与数据库集成冒烟（docs/e2e/2026-12-18-integration-run.md） | 少量 Mock 分支待清理；生产规模与高可用未验证 |
| `finops` | FinOps 计费/成本 API 冒烟（docs/e2e/2026-12-18-integration-run.md） | 成本归集依赖 Prometheus/K8s 真实指标采集；外部采集稳定性与生产规模未验证 |
| `knowledge-engine` | 真 NebulaGraph 3.6.0：建 space→写顶点/边→读→删（docs/e2e/2026-12-25-knowledge-engine-nebula-verify.md） | KE_EXTRACTOR_TYPE=mock；真实 LLM 抽取依赖 llm-gateway（当前 skeleton）；生产规模未验证 |
| `llmops` | 真 MLflow Registry：注册/列表/详情/run/版本/删除闭环（docs/e2e/2026-12-24-llmops-mlflow-verify.md） | 训练/部署仓储仍为本地内存骨架；PG 用例需 LLMOPS_TEST_POSTGRES_URL 默认跳过；生产规模未验证 |
| `ml-platform` | 真 scikit-learn：训练→批量预测闭环（docs/e2e/2026-12-22-ml-platform-sklearn-verify.md） | feature/experiment 仍为显式 mock；MLflow/Spark 外部后端与生产规模未验证 |
| `open-api-catalog` | Open API 目录/管理 API 冒烟与鉴权（docs/e2e/2026-12-18-integration-run.md） | 网关策略下发需真实 APISIX 环境；生产规模未验证 |
| `rule-engine` | 规则 CRUD、真实数据源执行与运行记录；K3s PostgreSQL 持久化验证 | 生产规模与高可用未验证；当前验证范围见证据文档 |
| `sql-gateway` | SQL 代理/执行主链路、K3s PostgreSQL 持久化验证（chain 6/6 + k3s-pg-chain-verify） | 生产规模、高可用与全量 SQL 方言兼容未验证；当前验证范围见证据文档 |
| `stream-batch-scheduler` | 调度 API 与集成栈冒烟（docs/e2e/2026-12-18-integration-run.md） | Flink/Spark 真实提交仅自评；生产规模调度待实际环境验证 |
| `vector-engine` | 真 Milvus：建集合→插向量→检索→stats（docs/e2e/2026-12-20-vector-engine-milvus-verify.md）；nightly vector-milvus-e2e | 默认集成栈仍为 mock；真 Milvus 走 nightly/专用 compose；生产规模未验证 |
