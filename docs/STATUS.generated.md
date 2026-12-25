# 组件状态（自动生成，勿手工编辑）

> 生成自 `STATUS.yaml`，as_of **2026-12-14**，判据版本 `B0-v1`。
> 重新生成：`python3 scripts/gen-status.py`；校验：`python3 scripts/gen-status.py --check`。

## 汇总

| state | 组件数 | 含义 |
|---|---|---|
| verified | 13 | 四条判据全真且证据 ≤30 天 |
| partial | 20 | 至少可起或可对真实依赖验证 |
| skeleton | 5 | 代码/接口在，主链路未闭环 |
| dormant | 0 | 已裁「不装」，资产仍在 |
| planned | 3 | 仅设计（design/planned/） |

- 非测试源码合计：**220,565** 行；其中 verified 部分 **109,863** 行（占 49.8%）。

## verified（13）

| 组件 | 语言 | 行数 | chart | 判据 c1/c2/c3/c4 | 说明 |
|---|---|---|---|---|---|
| `asset-exchange` | python | 7,135 | asset-exchange | ✓/✓/✓/✓ | 单文件 SQLite 仅适用轻量负载；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `catalog` | go | 1,552 | catalog | ✓/✓/✓/✓ | ES 倒排检索待接入；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `encaps-layer` | java | 19,148 | encaps-layer | ✓/✓/✓/✓ | 2026-12-18 按 B0 判据转 verified：c1-c4 全真，证据 chain-20261217-044620.md + k3s-pg-chain-verify.md（≤30 天） |
| `encaps-tenant` | java | 3,540 | encaps-tenant | ✓/✓/✓/✓ | 少量 Mock 分支待清理（component-maturity 自述）；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `finops` | java | 6,997 | finops | ✓/✓/✓/✓ | 成本归集依赖 Prometheus/K8s 真实采集；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `knowledge-engine` | python | 2,922 | knowledge-engine | ✓/✓/✓/✓ | 2026-12-25 按 B0 判据转 verified（compose 在册 + 真依赖测试 + down + 证据）；KE_EXTRACTOR_TYPE=mock（LLM 抽取依赖 llm-gateway 尚未验证） |
| `llmops` | python | 5,762 | llmops | ✓/✓/✓/✓ | 2026-12-24 按 B0 判据转 verified：compose 在册 + 真 MLflow Registry 集成测试 + compose down + 证据；训练/部署仓储仍是骨架（本地内存状态机） |
| `ml-platform` | python | 4,217 | ml-platform | ✓/✓/✓/✓ | 2026-12-22 按 B0 判据转 verified：compose 在册 + 真 sklearn 训练/预测集成测试 + compose down + 证据；集成栈 feature/experiment 显式 mock |
| `open-api-catalog` | python | 6,334 | open-api-catalog | ✓/✓/✓/✓ | 网关策略下发需真实 APISIX 环境；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `rule-engine` | java | 12,336 | rule-engine | ✓/✓/✓/✓ | 2026-12-18 按 B0 判据转 verified：c1-c4 全真，证据 rule-engine-run-2026-12-18.md + k3s-pg-chain-verify.md（≤30 天） |
| `sql-gateway` | java | 31,171 | sql-gateway | ✓/✓/✓/✓ | 2026-12-18 按 B0 判据转 verified：c1-c4 全真，证据 docs/e2e/chain-20261217-044620.md + 2026-12-18-k3s-pg-chain-verify.md（≤30 天） |
| `stream-batch-scheduler` | java | 5,896 | stream-batch-scheduler | ✓/✓/✓/✓ | Flink/Spark 真实提交仅自评；2026-12-18 按 B0 判据转 verified（c1-c4 全真，证据 docs/e2e/2026-12-18-integration-run.md） |
| `vector-engine` | go | 2,853 | vector-engine | ✓/✓/✓/✓ | 2026-12-21 按 B0 判据转 verified：c1-c4 全真；真 Milvus 证据 docs/e2e/2026-12-20-vector-engine-milvus-verify.md + nightly vector-milvus-e2e（≤30 天）；mock 仅默认集成栈 |

## partial（20）

| 组件 | 语言 | 行数 | chart | 判据 c1/c2/c3/c4 | 说明 |
|---|---|---|---|---|---|
| `ai-assistant` | go | 1,284 | ai-assistant | ✓/✓/✓/· | 依赖 nl2sql / sql-gateway 下游；回复润色失败回退规则文案 |
| `batch-pipeline` | python | 12,713 | batch-pipeline | ·/✓/·/· | 生产规模批处理需真实 Spark/Iceberg |
| `business-portal` | python | 3,999 | business-portal | ✓/·/✓/· | 指标源缺省回退 Mock 仓储 ⇒ c2 不成立；22 个 TODO |
| `chunker` | python | 10,905 | chunker | ·/✓/·/· | 独立工具库（2026-09-01 决策），不接主链路；无运行入口 ⇒ c1/c3 不成立 |
| `common-security` | java | 4,041 | — | ·/✓/·/· | 库形态，无 chart；JwtAuthFilter/SecurityConfig 为全仓认证底座 |
| `encaps-data` | java | 4,802 | encaps-data | ✓/✓/✓/· | Kafka 事件链路待真实环境验证 |
| `encaps-gateway` | java | 645 | encaps-gateway | ✓/·/✓/· | 薄壳（645 行 / 5 测试），c2 不成立：测试不覆盖真实依赖 |
| `encaps-shared-model` | java | 158 | — | ·/·/·/· | 20 张实体共享模型；测试覆盖薄 |
| `flink-cdc` | java | 13,176 | flink-cdc | ·/✓/·/· | 库形态；K3s 报告记其“跳过构建（无主类）”，无独立运行入口 ⇒ c1/c3 不成立 |
| `governance` | java | 10,354 | governance | ✓/✓/·/· | c3 不成立：三子模块无统一 down 脚本；NebulaGraph 生产路径未验证 |
| `infra-orchestrator` | java | 5,711 | infra-orchestrator | ✓/✓/✓/· | ArgoCD 生产联动待实际环境验证 |
| `infra-provider-baremetal` | go | 3,462 | infra-provider-baremetal | ·/✓/·/· | c1/c3 不成立：无 compose 在册、无显式 down |
| `infra-provider-cloud` | java | 2,480 | infra-provider-cloud | ·/·/·/· | 云 API 需真实账号联调；c2 不成立 |
| `infra-provider-private` | java | 2,394 | infra-provider-private | ·/·/·/· | OpenStack/vSphere 真实环境联调待执行 |
| `infra-provider-xinchang` | java | 1,906 | infra-provider-xinchang | ·/·/·/· | Redfish 带外管理需真实硬件 |
| `mcp-governance` | java | 384 | — | ·/·/·/· | 384 行 / 无 chart / 无 compose；分布式限流依赖 PG 行级 CAS（2026-12 新增） |
| `nl2sql` | python | 3,547 | nl2sql | ·/✓/·/· | 真实生成质量依赖真实 LLM Provider；网关缺省兜底 mock |
| `observability` | go | 2,282 | observability | ✓/✓/✓/· | 告警是否真响过无证据（docs/监控告警闭环验证报告.md 为自评） |
| `storage-io` | java | 1,042 | storage-io | ·/✓/·/· | 库形态（S3 SDK 抽象）；上层真实使用证据不足 |
| `tag-engine` | java | 3,580 | tag-engine | ·/·/·/· | Doris 宽表链路需真实 Doris；不在 compose 在册 |

## skeleton（5）

| 组件 | 语言 | 行数 | chart | 判据 c1/c2/c3/c4 | 说明 |
|---|---|---|---|---|---|
| `data-standard` | java | 1,199 | data-standard | ·/·/·/· | 标准定义/分类/版本 CRUD 已就绪；标准校验与映射未完善 |
| `industry-templates` | python | 9,952 | industry-templates | ✓/·/✓/· | 模板资产（DDL/DAG/Dashboard），安装落地依赖目标引擎真实可用 |
| `llm-gateway` | go | 8,666 | llm-gateway | ✓/·/✓/✓ | 2026-12-25 本地真实上游验收通过（真 chat 往返，health UP）；但 c2 仍缺 CI 真上游凭据（GitHub-hosted 不可达本机网关），保持 skeleton、不升 verified；默认 compose/CI 仍走 mock 模式 |
| `master-data` | java | 1,168 | master-data | ·/·/·/· | 模型定义/记录 CRUD；审批流与分发未做 |
| `operations-api` | python | 852 | operations-api | ·/·/·/· | 有鉴权但存储为内存骨架；B1 起按 restricted 暴露 |

## planned（3）

| 组件 | 语言 | 行数 | chart | 判据 c1/c2/c3/c4 | 说明 |
|---|---|---|---|---|---|
| `knative` | — | 0 | knative-serving | ·/·/·/· | 函数运行时模板集 |
| `model-finetuning` | — | 0 | model-finetuning | ·/·/·/· | Mock 默认；降级为规划（component-maturity §三） |
| `registry` | — | 0 | registry | ·/·/·/· | B-9：mock_mode=True 伪造 endpoint 的部署假闭环；已按 B2 降级为规划（design/planned/registry），不参与构建/CI/网关暴露 |
