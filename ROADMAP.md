# 路线图

> 数据引擎大数据平台演进规划。本路线图描述 v1.1 至 v2.1 的主要里程碑与特性方向。
>
> **勾选语义图例**：`[x]` = 文档与骨架交付；`[x]✅` = 端到端验证通过（当前仅少数项适用）。
> 多数已勾选项仅为文档 / 骨架交付，逐组件真实状态见 [组件成熟度矩阵](docs/component-maturity.md)。
>
> 📐 **模块数口径说明**：本项目在不同维度下使用不同模块数计数，统一定义见 [模块数口径定义](docs/模块数口径定义.md)：
>
> - **设计模块数 49**（产品原型 §3.3）→ **自研组件数 47**（platform/ 构建文件实测）→ **矩阵实列 42**（governance 3合1、finops 3合1、karmada failover 2合1）→ **独立部署单元 42**（ADR-001）→ **platform/ 目录数 39**（一级子目录）。

## 版本规划总览

```mermaid
graph LR
    V100[v1.0.0 已发布] --> V110[v1.1 Bug修复与优化]
    V110 --> V120[v1.2 端到端PoC跑通]
    V120 --> V200[v2.0 已发布 RC（GA 勘误）]
    V200 --> V210[v2.1.0-RC 已发布（行业生态扩展+生产化加固）]

    style V100 fill:#90EE90
    style V110 fill:#90EE90
    style V120 fill:#90EE90
    style V200 fill:#FFD700
    style V210 fill:#90EE90
```

| 版本 | 主题 | 预计状态 |
| --- | --- | --- |
| v1.0.0 | 首个正式版本，21 组件 + 59 Chart + 43 设计文档 | 已发布（2026-08-06） |
| v1.1 | Bug 修复 + 性能优化 + 真实外部依赖接入 | 大部分完成（2026-08-13） |
| v1.2 | 端到端 PoC 真实跑通 + 更多集成测试 | 已完成（7/7链路落地） |
| v2.0 | 云原生增强 + AI 能力增强 + 数据联邦 + 实时数仓 + 更多行业模板 | 已发布 RC（2026-08-08，GA 勘误见 ERRATUM.md） |
| v2.1 | 行业生态扩展 + 生产化加固 + 性能调优 + 多集群联邦增强 | 已发布 RC（2026-08-27，22 组件标为 RC 候选（B0 前自评分级，非 GA） + 10 组件 Experimental）；按 B0 判据当前 `verified = 0`，见 [STATUS.yaml](STATUS.yaml) |

## 定位收敛声明（v0.5 新增）

> 目标：把"七大维度全量并行"收敛为"分版本聚焦有限维度"，避免 5 人团队在 12 个月内同时铺开七条战线导致工程失败。与 `design/多平台多租户大数据平台_产品原型设计_v0.4.md` §1.5 和 `design/定位收敛决策_v1.0.md` 三处一致。

| 版本 | 核心定位维度 | 非目标（明确不做） | 对应路线图里程碑 |
| --- | --- | --- | --- |
| **v2.1（当前）** | ① 本地数据中心交付 ② 湖仓集主链路跑通 ③ 多租户隔离与计量 ④ K8s 透明封装 | 信创全量适配、AI 一站式、公有云/私有云交付、SaaS 托管运营、数据资产流通 | v2.1.0-RC（已发布） |
| **v2.2（增量）** | 增量 ⑤ 信创优先适配 ⑥ AI 一站式（L4.5 智能数据层） | 公有云/私有云交付、SaaS 托管运营、数据资产流通 | v2.2（规划中） |
| **v2.3（增量）** | 增量 ⑦ 公有云/私有云交付 ⑧ 商业化闭环（SaaS 托管 + 资产流通） | — | v2.3（规划中） |

**收敛约束**：

- 每个版本只新增 1–2 个定位维度，新维度不得破坏既有维度的主链路。
- v2.1 的四维度是"能卖私有化"的最小集；v2.2 的信创 + AI 是差异化护城河；v2.3 的公有云 + 商业化是规模放大。
- 七大维度优先级排序依据、资源分配比例与非目标声明详见 `design/定位收敛决策_v1.0.md`。

## v1.1.0 - Bug 修复与性能优化

**主题**：稳定化与真实依赖接入，替换 Mock 实现。

### Bug 修复

- [x] 修复封装层 Workspace / Project / Task 的 K8s 资源翻译边界条件（createNamespace 空/非法校验 + 单测，add2030）。
- [x] 修复 SQL 网关跨源结果归并中的列对齐与类型转换问题。
- [x] 修复规则引擎并发执行时的租户上下文串扰（排查确认：AgentContext 不可变参数传递，非 ThreadLocal，已设计规避）。
- [x] 修复资产目录全文检索中文分词准确率问题。
- [x] 修复前端工作空间上下文切换时的状态残留（JobManagement/QuotaManagement watch workspace 重载，add2030）。

### 性能优化

- [x] 封装层 informer watch（Namespace phase cache-aside，默认关，513b58c）。
- [x] SQL 网关引入查询结果缓存（Caffeine 60s TTL + 租户隔离键，495f65c；物化视图待续）。
- [x] 规则引擎异步批量（parallelStream 并行 + 失败隔离 + 批量端点，8fa64d1）。
- [x] 资产目录检索引入 Elasticsearch 倒排索引加速（encaps-layer /search 已接本地 ES 7.17 容器，d11c9f9）。
- [x] 前端路由懒加载细化至组件级（37 路由全动态 import，构建 49 分包）。
- [x] Helm Chart 全部启用资源 requests / limits 与 HPA（67 chart autoscaling 配置，32f6412；原记录 82 经核实修正为 67）。

### 真实外部依赖接入

- [x] 封装层接入真实 K8s client（fabric8 真实翻译已实现 + k3s IT 测试，d8dfd68）。
- [x]✅ SQL 网关接入真实 Trino / Doris / Spark / Flink 后端（替换 Mock 后端代理，744080b9 + Docker容器化集成测试 BackendProxyRealIT 8用例）。
- [x] 规则引擎接入真实数据源执行（JdbcTemplate 已注入 + H2 集成测试，a75c006）。
- [x] 资产目录接入真实 PostgreSQL / Elasticsearch 存储（部分完成：PostgreSQL 已接入 `gorm.io/driver/postgres`，环境变量 `CATALOG_DB=postgres://...` 切换生产存储；Elasticsearch 倒排索引待接入，当前仅 SQLite/PG 关系存储）。
- [x] 元数据采集器接入真实引擎 Hook（Hive/Doris JDBC 已真实 + Iceberg REST Hook 新增，66bea99）。
- [x] 血缘解析器接入真实 SQL 解析（手写递归下降等价）与图存储（NebulaGraphClient 完整 + 降级验证，d230f57）。
- [x] Keycloak Realm 配置落地，JWT 鉴权全链路打通（部分完成：Keycloak Helm Chart 已就绪 `design/deploy/charts/keycloak/`；encaps-layer 已实现 `OidcJwtDecoder`（NimbusJwtDecoder + JWKS 轮换）、`JwtAuthFilter`（双模式 OIDC/HMAC 回退）、`AuthController`（Keycloak password flow 代理）、`SecurityConfig`、`JwtKeyRotationService`+`DualKeyManager`（P3.3 RSA 2048 双密钥自动轮换调度，@Scheduled 90 天周期 + 7 天过渡期，默认关 `security.jwt.rotation.enabled`）；`application.yml` 已配 `keycloak.realm/auth-server-url/oidc.jwks-uri/issuer-uri`；待办：Realm JSON 导入、`OIDC_ENABLED` 默认开启、APISIX keycloak-auth 联调）。
- [x] APISIX 插件链配置落地（key-auth→jwt-auth→limit-req→熔断→计量 + keycloak-auth 参考，00e1040）。

### 预期成果

- 全部自研组件接入真实外部依赖，Mock 实现清零。
- 端到端 API 调用链路可独立验证（单组件级）。
- 性能基准基线建立。

## v1.2.0 - 端到端 PoC 真实跑通

**主题**：端到端数据流联调目标，覆盖集成测试（目标，非已达成结论）。

### 端到端数据流

- [x] 数据集成链路：MySQL 容器真实数据 + SeaTunnel chart 配置渲染校验（e2e-seatunnel.sh，3270654；SeaTunnel 容器待环境）。
- [x] 批计算链路：Iceberg → Spark → Doris（OLAP）真实跑通（DorisOlapClient 真实调用 FE HTTP API + BatchPipelineOrchestrationService 端到端编排 + verify-batch-pipeline.sh 验证脚本，2026-08-21）。
- [x] 流计算链路：Kafka 3.7 容器真实生产/消费 → flink-cdc 解析 → Iceberg WAL 落盘（CdcKafkaWalIT，676ee81）。
- [x] 交互查询链路：sql-gateway → Trino（tpch.tiny 真实查询，E2E 脚本+IT，a810336）。
- [x]✅ 治理闭环链路：采集(/collect)→资产→质量→血缘→质量分回写(PUT)，E2E 脚本+集成测试，0e276b5/dba114e）。
- [x] BI 可视化链路：Superset 3.1.0 真实运行 + 登录/CSRF 打通（e2e-superset.sh，3270654；数据源连接待同网）。
- [x]✅ 多租户链路：租户→工作空间(K8s)→数据隔离(token)→配额，E2E 脚本+MultiTenantIsolationTest，40cc71e）。

### 集成测试扩展

- [x] 新增封装层 K8s 资源翻译集成测试（Namespace / ResourceQuota / NetworkPolicy 生成验证）（`K8sWorkspaceTranslatorIT.java` 真实 k3s 集成测试 + `K8sWorkspaceTranslatorTest.java` 单测覆盖边界条件）。
- [x]✅ 新增 SQL 网关联邦查询集成测试（跨 Trino + Doris 联邦）（`tests/integration/test_federated_query.py` 验证引擎列表含 trino/doris + 跨源 JOIN 执行）。
- [x] 新增治理闭环集成测试（元数据 → 质量 → 血缘 → 资产目录全链路）（`tests/integration/test_governance_closed_loop.py` 覆盖资产 CRUD + 质量分回写 + 血缘查询 + 租户隔离 401）。
- [x] 新增多租户隔离集成测试（跨租户访问拒绝、资源配额超限拒绝）（分散于 `test_finops.py` 的 `test_tenant_isolation/test_tenant_b_isolation/test_tenant_isolation_namespace_grouping`、`test_data_virtualization.py` 的 `test_15_tenant_isolation`、`test_finops_dashboard.py` 的 `test_tenant_isolation_top10`）。
- [x] 新增四环境一致性集成测试（信创 / 本地 / 公有云 / 私有云 Profile 验证）（`tests/integration/test_four_env_profiles.py` 校验 4 个 profile 文件存在 + 核心配置键 + 合法 YAML + 无占位符）。
- [x] 集成测试扩展（联邦查询/治理闭环/四环境 + 多租户 token 隔离，0daa62b）。

### PoC 验证脚本增强

- [x] PoC SQL 占位符渲染逻辑实现，表命名衔接修复（sql_placeholder_renderer.py 支持 ${var}/{{var}}/:var 三种语法 + TableNameMapping 表命名衔接 Iceberg↔Doris↔Catalog + 25 个单测全通过，2026-08-21）。
- [x] PoC 验证脚本覆盖完整端到端数据流（verify-e2e-dataflow.sh 覆盖 V1~V7、V4.5、V5.5 全部验证点 + verify-batch-pipeline.sh 批计算链路验证 + run-poc.sh 集成新阶段，2026-08-21）。
- [x] PoC 验收标准与设计文档对齐（ACCEPTANCE_CRITERIA.md 对照设计文档 §11 验收标准逐项映射到 PoC 验证脚本验证点，2026-08-21）。

### 预期成果

- 端到端数据流（MySQL → Iceberg → Spark → Doris → 治理闭环 → 统一 SQL → BI 看板）真实跑通。
- 集成测试覆盖核心链路，CI 中自动运行。
- 平台达到 MVP（最小可运行产品）标准。

## v2.0.0 - 云原生与 AI 增强（已发布 RC，GA 勘误）

**主题**：云原生能力增强、AI 能力深化、数据联邦与实时数仓、行业生态扩展。

**状态**：已于 2026-08-08 发布 RC（Release Candidate），GA 定级已修订为 RC（详见 releases/v2.0.0/ERRATUM.md），生产化加固进行中。

> **完成度口径**（三项分母不同、互不可比，全仓文档共用）：
>
> - ⚠️ **以下三项均为项目自评口径，分母各异，不得横向相加或相互换算**。可核验的独立口径以 CI 各 job 结论、部署验证记录与 [KNOWN-FAILURES](docs/KNOWN-FAILURES.md) 台账为准。
> - **80% 端到端可用** — 分母：无（估计值）｜来源：项目自评（含端到端联调、真实环境部署、外部依赖对接等因素）｜可复现性：无独立复现方法。相关实测：四环境交付验证 1/4（仅本地数据中心，见 [环境验证状态](docs/环境验证状态.md)）；GA 清单"四环境零改动"检查项 0/6 通过（台账 #9）
> - **74.1% 功能模块完成** — 分母：54 项 GA 检查清单条目；分子：40 项通过｜来源：`releases/v2.0.0/ga-checklist.md`｜可复现性：可（按清单逐项核）
> - **100% 本地基础功能** — 分母：22 个"真实可部署"组件（**不是 47 个自研组件**）｜来源：`docs/component-maturity.md` §一｜可复现性：可（按组件清单本地起服务）

### 云原生增强

- [x] **Service Mesh**：引入 Istio / Linkerd，实现服务间 mTLS、流量治理（灰度 / 熔断 / 重试）、可观测增强。
- [x] **Serverless**：引入 Knative / OpenFaaS，支持事件驱动的数据处理函数（如轻量 ETL、Webhook 处理）。
- [x] **GitOps**：引入 ArgoCD / Flux，实现部署声明式 Git 驱动与自动漂移回滚。
- [x] **多集群联邦**：引入 Karmada / KubeFed，支持跨集群数据联邦与故障迁移。
- [x] **FinOps**：引入成本可视化与优化建议，按租户 / 工作空间 / 任务维度计量计费。

### AI 能力增强

- [x]（演示模式，见 component-maturity） **Agent 编排**：支持多 Agent 协作编排，实现复杂数据分析任务的自主规划与执行。
- [x]（演示模式，见 component-maturity） **RAG 增强**：知识工程支持多模态 RAG（文本 / 表格 / 图像）、混合检索（向量 + 关键词 + 图谱）、重排序。
- [x]（演示模式，见 component-maturity） **多模态**：大模型网关支持文本 / 图像 / 语音 / 视频多模态输入输出。
- [x]（演示模式，见 component-maturity） **模型评测**：LLMOps 支持自动化模型评测（准确率 / 召回率 / 延迟 / 成本），评测报告可视化。
- [x]（演示模式，见 component-maturity） **模型微调**：LLMOps 支持 LoRA / QLoRA / 全参微调，微调任务 on K8s 编排。
- [x]（演示模式，见 component-maturity） **AI 数据分析助手**：控制台集成 AI 助手，支持自然语言转 SQL、智能数据解读、智能图表推荐。

### 数据联邦

- [x] **跨源联邦查询**：SQL 网关基于手写 SQL 解析 + 跨源归并引擎实现跨 Iceberg / Doris / Trino / IoTDB / Elasticsearch 联邦查询与下推优化。
- [x] **跨集群联邦**：支持跨 K8s 集群数据联邦查询，数据不动查询动。
- [x] **数据虚拟化**：支持不迁移数据即对外提供统一查询接口。

### 实时数仓

- [x] **实时入仓**：Flink CDC → Iceberg V2 表（行级 upsert）实时入仓，延迟秒级。
- [x] **流批统一编排（执行分治）**：同一份 Iceberg 表同时支撑批计算（Spark，读固定 snapshot）与流计算（Flink，读最新 snapshot），无需双份存储。
- [x] **实时 OLAP**：Doris 实时物化视图自动同步 Iceberg 变更，查询延迟毫秒级。
- [x] **实时治理**：元数据 / 血缘 / 质量规则实时触发，治理闭环延迟从分钟级降至秒级。

### 行业模板扩展

- [x] **金融行业模板**：风控数据集市 + 监管报表 + 客户画像 DDL + DAG + Dashboard。
- [x] **制造行业模板**：设备 OEE 分析 + 质量追溯 + 供应链协同。
- [x] **零售行业模板**：商品画像 + 会员分析 + 营销效果评估。
- [x] **能源行业模板**：设备监测 + 用能分析 + 碳排放核算。
- [x] **政务行业模板**：人口分析 + 经济运行 + 民生服务。
- [x] 行业模板数量从 0 扩展至 9 套（目标 9 套，3 套已实现 + 6 套骨架已交付），覆盖主要数据密集型行业。

### 其他增强

- [x] **数据资产流通**：资产登记 / 上架 / 流通 / 变现 / 分账全流程落地，支持数据交易。
- [x] **开放 API 服务目录**：API 发布管理 + 服务目录 + 订阅计费落地。
- [x] **安全合规**：等保三级 + 密评 + 数据合规三线框架落地，SecurityFacade 统一封装。
- [x] **国密支持**：SM2 / SM3 / SM4 可插拔，CryptoSpiFactory 抽象落地。
- [x] **可观测增强**：Grafana 双视图（平台方全局 + 客户方业务健康）、Alertmanager 分级路由、统一查询 API。

### 预期成果

- 平台从 MVP 演进至 RC（Release Candidate），GA 待生产化加固完成。
- AI 能力成为企业版核心差异化卖点。
- 行业生态初步形成，覆盖 5+ 行业。
- 云原生能力对标主流数据平台。

## v2.1.0 - 行业生态扩展与生产化加固

**主题**：在 v2.0.0（RC，见 releases/v2.0.0/ERRATUM.md）基础上深化行业生态、加固生产化能力、性能调优与多集群联邦增强。

### 行业生态深化

- [x] **医疗行业模板**：电子病历 NLP 结构化 + 医疗质控 + DRG/DIP 分组（med_emr.py，5a9481f）。
- [x] **交通行业模板**：路网流量预测 + 车辆轨迹分析 + 信号调度（trans_traffic.py，5a9481f）。
- [x] **教育行业模板**：学情画像 + 教学质量评估 + 资源调度（edu_student.py，5a9481f）。
- [x] **农牧行业模板**：物联监测 + 气象关联 + 产量预测（agri_crop.py，5a9481f）。
- [x] 行业模板数量扩展（3 套基础模板已实现 + 6 套骨架已交付，目标 9 套，各模板 chart 包装，5a9481f）。

### 生产化加固

- [x] **灰度发布增强**：基于 Argo Rollouts 实现金丝雀 + 蓝绿 + 流量镜像多策略发布。
- [x] **故障演练**：引入 Chaos Mesh 进行稳态验证与故障注入测试，建立 SLO 量化基线。
- [x] **容量规划**：基于历史负载数据建立容量预测模型，提前预警扩容需求。
- [x] **配置中心**：引入 Apollo / Nacos 集中化管理多环境配置，支持热更新与回滚。
- [x] **审计合规增强**：操作审计日志全链路覆盖，满足等保三级与金融行业审计要求。

### 性能调优

- [x] **SQL 网关性能**：查询计划缓存命中率优化至 80%+，复杂跨源查询延迟降低 30%。
- [x] **存储层优化**：Iceberg 小文件合并策略优化，CBO 统计信息自动采集。
- [x] **向量化执行**：Doris / Trino 向量化执行引擎调优，OLAP 查询性能提升 2x。
- [x] **资源弹性**：基于 KEDA 自定义指标触发弹性伸缩，峰值响应延迟 < 30s。
- [x] **网络优化**：Cilium eBPF 数据路径优化，跨节点吞吐提升 40%。

### 多集群联邦增强

- [x] **联邦调度策略**：基于 Karmada 调度策略增强，支持亲和性 / 反亲和性 / 拓扑感知调度。
- [x] **跨集群事务**：支持跨集群 ACID 事务（基于 Iceberg Snapshot Isolation）。
- [x] **联邦治理**：跨集群元数据 / 血缘 / 质量规则统一治理视图。
- [x] **多集群灾备**：基于 Velero + Karmada 实现跨集群备份与一键恢复。

### 预期成果

- 行业生态覆盖 9 套行业模板，覆盖主要数据密集型行业，形成跨数据密集型行业生态闭环。
- 平台具备完整生产化能力，SLO 量化基线建立。
- 性能基准全面优化，关键链路延迟显著降低。
- 多集群联邦能力对标主流多云数据平台。

## 骨架冻结期（v2.1 ~ v2.2）

> **冻结声明**：v2.1 ~ v2.2 周期内不再新增骨架组件（skeleton / Mock-default），现有 **12 个骨架组件**（另有 3 个已降级为规划并移至 design/planned/：model-finetuning/registry/knative）统一标记为 `frozen-until-mvp`，按处置决策分类管理，避免骨架无序膨胀稀释工程资源。
>
> 冻结期目标：把工程精力集中在"真实可部署 22 组件 + 服务级 7 组件"的主链路加固上，待 v2.2 MVP 验收后再按处置决策逐项激活或淘汰骨架组件。

### 冻结范围与处置分类

| 处置决策 | 适用组件 | v2.2 动作 |
| --- | --- | --- |
| **优先激活**（有真实需求） | knowledge-engine、llm-gateway | v2.2 切真实实现（NebulaGraph / 真实 LLM Provider） |
| **合并降维** | karmada 三子模块 → 单一 karmada-federation（见 A-14）；llm-gateway-evaluation 并入 llm-gateway | 合并构建单元，矩阵条目收敛 |
| **降级为规划** | model-finetuning、registry、knative | 从 `platform/` 移至 `design/planned/` 目录，退出 CI 构建矩阵 |
| **保留骨架** | industry-templates（模板资产天然骨架）、vector-engine（Milvus 已接，默认 Mock 合理）、llmops、ml-platform | 维持现状，不投入额外资源 |

### 冻结约束

- 冻结期内禁止新增 `platform/` 下的骨架组件；新能力一律以"设计文档 + design/planned/ 规划目录"形式承载。
- 冻结期内禁止对 `frozen-until-mvp` 组件做大规模重构（仅允许安全 / 兼容性修复）。
- v2.2 验收时逐项复审：优先激活项须切真实实现，降级为规划项须确认无激活需求方可长期搁置。

> 逐组件处置决策详见 [组件成熟度矩阵 - 骨架/Mock 默认](docs/component-maturity.md)。

## 长期愿景

- **数据操作系统**：将数据引擎大数据平台打造为数据领域的"操作系统"，屏蔽底层引擎复杂性，让数据从业者聚焦业务价值。
- **开源生态**：核心组件开源，吸引社区贡献，建立数据平台开源生态。
- **信创标杆**：成为信创环境下大数据平台的事实标准，推动国产化替代。
- **AI 原生**：从"数据平台 + AI 能力"演进为"AI 原生数据平台"，AI 贯穿数据全生命周期。

## 反馈

路线图会根据社区反馈与实际进展动态调整。欢迎在 GitHub Issue 中提出建议，标注 `roadmap` 标签。

## 前后端接线缺口（评估报告 §5.3/§7 待办）

> 前端 24 个 API 模块均为真实 axios 调用，但部分模块后端尚未实现（"前端先行、后端待补"）。
> 已接通后端：ai-assistant（新服务）、ops/health-overview、sql-gateway、encaps-layer(auth/tenants)。
> 以下为待补后端（按优先级）：

- [x] **作业管理 /jobs**：stream-batch-scheduler 已有 /dags 端点，需将 develop.ts runJob 语义映射到 DAG 提交。
- [x] **数据源 /datasources**：连接元数据 CRUD（复用 encaps-layer 数据源实体）。
- [x] **工作空间 /workspaces、项目 /projects**：封装层已有多租户实体，需暴露 REST 端点。
- [x] **集群 /cluster**：节点/组件状态聚合（observability query-api 已有组件健康，可扩展）。
- [x] **数据质量 /quality/rules**：rule-engine 已有规则实体，需补 REST 端点。
- [x] **分析看板 /dashboards、API 目录 /apis、资产流通 /assets**：catalog/asset-exchange 扩展。
- [x] **知识 /knowledge**（LLMOps/向量待续）：对应组件已有实现，补 HTTP 端点。
- [x] **检索 /search、安全 /sec、标准 /standards、配额 /quotas、模板 /templates**：对应组件补 REST。

完成标准：上述每个 BASE 路径在 platform/ 下有对应 controller/router，且前端页面真实交互（非 toast 占位）。

### 基础设施层"半真实实现"待接线（评估报告 6.4）

以下为骨架/半实现，依赖真实外部环境才能完整（与"前后端接线缺口"并列的待办）：

- [x] **infra-provider-cloud**: `waitForVMsRunning` 真实轮询（9580423）。SKE 引导打日志部分仍需真实 SSH 执行。
      需接真实云 API 轮询 VM 状态 + SSH 执行 /opt/ske/bootstrap.sh。
- [x] **karmada/federated-query**: 远端为 mock-cluster（按 SQL 关键字返回硬编码行）。
      已接真实 Karmada 联邦查询（961ac843 + RealClusterMetadataProvider/LineageProvider/QualityExecutor + RealClusterIT 9用例 + kind多集群脚本）。
- [x] **lineage-analyzer**: NebulaGraph `enabled:false` 默认不连（本地用内存邻接表）。
      已接真实 NebulaGraph 存储（a927db13 + NebulaGraphClientIT 10用例 + LineageGraphWriterIT 端到端血缘 + Docker容器化验证）。
- [x] **business-portal / ml-platform**: 仓库 mock（jobCount=120、accuracy=0.875 硬编码）。
      已接真实 MLflow 指标来源（f2629cc3 + MLflowBackend/ExperimentStore + business-portal MLflowMetricsProvider + 集成测试）。
- [x] **stream-batch-scheduler Flink/Spark**: 真实提交路径已实现（realSubmitEnabled=true），
      Docker 容器化下集成用例见记录（744080b9 + FlinkRestClientIT 7用例 + SparkBatchSubmitterIT 6用例）；结果为单次容器内执行，生产规模与真实依赖未验证。
