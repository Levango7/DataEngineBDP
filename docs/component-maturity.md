# 组件成熟度矩阵

> ⚠️ **本文件自 2026-12-14（B0 批次）起降级为历史盘点，不再作为完成度依据。**
> 唯一事实源已改为 [`STATUS.yaml`](../STATUS.yaml)，派生视图 [`docs/STATUS.generated.md`](STATUS.generated.md)，
> 判据见 [`docs/COMPLETION-CRITERIA.md`](COMPLETION-CRITERIA.md)。
> 本文件保留原因：它记录了 2026-09-15 时的逐组件技术栈、默认持久层与"关键缺口"判断，
> 对追溯"当时认为的缺口"仍有价值；但其中「真实可部署（23 个）」是**按"有构建产物 + 有 chart"**
> 划分的，与 B0 判据（可起 / 可验证真实依赖 / 可停 / 有 ≤30 天运行记录）**分母不同**，
> 两者不可换算。最新值只看 `docs/STATUS.generated.md`；本文件为历史盘点，不记录也不复制当前统计。
>
> 数据引擎大数据平台 `platform/` 全部 **47 个自研组件**（**历史口径，已退役**；当前事实源为 `STATUS.yaml` 组件 38 + planned 3 = 41，platform/ 构建单元实测 44。含子模块拆分：governance 3 + finops 3 + karmada 4，矩阵实列 42 条；Java 25 / Go 10 / Python 12，按构建文件 pom.xml / go.mod / pyproject.toml 实测口径）的真实成熟度盘点，用于校正 README、ROADMAP 与发布物料中的能力表述。
>
> **更新日期: 2026-09-15** — 5个预存Java编译错误已全部修复（BillSummary/CollectionSchedulerService/NebulaLineageGraphClient/FieldLineageTest/K8sClientService），`mvn package -Dmaven.test.skip=true` 全项目通过。R17-R23共7轮审查修复153个问题，6维度收敛。
>
> 📐 **模块数口径**：五种口径（设计模块数 49 / 自研组件数 47【已退役】/ 矩阵实列 42【历史】/ 独立部署单元 42【历史】/ platform 目录数 39）统一定义见 [模块数口径定义](模块数口径定义.md)；当前唯一对外口径为 `STATUS.yaml` 组件 38 + planned 3 = 41。
>
> **完成度口径**（三项分母不同、互不可比，全仓文档共用）：
>
> - ⚠️ **以下三项均为项目自评口径，分母各异，不得横向相加或相互换算**。可核验的独立口径以 CI 各 job 结论、部署验证记录与 [KNOWN-FAILURES](KNOWN-FAILURES.md) 台账为准。
> - **80% 端到端可用** — 分母：无（估计值）｜来源：项目自评（含端到端联调、真实环境部署、外部依赖对接等因素）｜可复现性：无独立复现方法。相关实测：四环境交付验证 1/4（仅本地数据中心，见 [环境验证状态](环境验证状态.md)）；GA 清单"四环境零改动"检查项 0/6 通过（台账 #9）
> - **74.1% 功能模块完成** — 分母：54 项 GA 检查清单条目；分子：40 项通过｜来源：`../releases/v2.0.0/ga-checklist.md`｜可复现性：可（按清单逐项核）
> - **100% 本地基础功能** — 分母：本矩阵 §一 中 23 个"真实可部署"组件（**不是 47 个自研组件**）｜来源：本文件 §一｜可复现性：可（按组件清单本地起服务）
>
> - 成熟度分级：**真实可部署**（含库形态）/ **服务级**（SQLite/H2 或部分功能）/ **骨架**（Mock 默认或模板集）/ 规划中。
> - 除表中单独注明外，全部组件的**四环境部署与升级验证均未在真实环境执行**（见 [V2.0.0 勘误公告](../releases/v2.0.0/ERRATUM.md)）。
> - 技术栈与默认持久层依据各模块构建文件与配置核实（Spring Boot 4.1.1 / Go 1.26+ / Python 3.11 + FastAPI 为主）。

## 一、历史分级·真实可部署（23 个 · B0 前口径，现按 B0 判据均为 partial）

| 组件 | 技术栈 | 成熟度 | 默认持久层 | 关键缺口 |
| --- | --- | --- | --- | --- |
| sql-gateway | Java 17 · Spring Boot 4.1.1（WebFlux 引擎代理 + JPA + Caffeine 结果缓存） | 历史分级·真实可部署（B0 前） | H2 文件（`./data/sql-gateway-db`），`DB_URL` 切 PostgreSQL | — |
| encaps-layer | Java 17 · Spring Boot 4.1.1（JPA + OpenTelemetry + 国密 BC + springdoc） | 历史分级·真实可部署（B0 前） | H2 文件（`./data/encaps-layer-db`），prod profile 切 PostgreSQL | 保留 K8s 模拟开关；Keycloak Realm 导入 / OIDC 默认开启 / APISIX 联调待办（ROADMAP v1.1 记录） |
| encaps-tenant | Java 17 · Spring Boot 4.1.1（JPA + fabric8 kubernetes-client + BouncyCastle 国密） | 历史分级·真实可部署（B0 前） | H2 文件（`./data/encaps-tenant-db`），`DB_URL` 切 PostgreSQL | 少量 Mock 分支待清理 |
| catalog | Go 1.26+ · Gin + GORM | 历史分级·真实可部署（B0 前） | SQLite（glebarez 纯 Go 驱动），`CATALOG_DB=postgres://...` 切 PostgreSQL | Elasticsearch 倒排检索加速待接入（ROADMAP v1.1 记录） |
| rule-engine | Java 17 · Spring Boot 4.1.1（JPA + JdbcTemplate 真实数据源执行） | 历史分级·真实可部署（B0 前） | H2 文件双库（规则库 + 质量库 `./data/rule-engine-*-db`），prod profile 切 PostgreSQL | — |
| governance | Java 17 · Spring Boot 4.1.1 三模块：metadata-collector / lineage-analyzer / real-time-pipeline（手写 SQL 血缘解析 + NebulaGraphClient） | 历史分级·真实可部署（B0 前） | metadata-collector：H2 文件 → PostgreSQL；lineage-analyzer：H2 内存 + 内存邻接图；real-time-pipeline：H2 内存 | NebulaGraph 图存储默认关闭（内存图降级），生产需显式启用并实测 |
| tag-engine | Java 17 · Spring Boot 4.1.1（JPA + MySQL 协议驱动对接 Doris 宽表） | 历史分级·真实可部署（B0 前） | H2 文件（`./data/tag-engine-db`），prod profile 切 PostgreSQL | Doris 宽表链路需真实 Doris 环境 |
| stream-batch-scheduler | Java 17 · Spring Boot 4.1.1 | 历史分级·真实可部署（B0 前） | H2 文件（`~/.shuqing/scheduler-data`），`SCHEDULER_DB_URL` 可切 | Flink/Spark 真实提交已经容器化集群验证，生产规模调度待实际环境验证 |
| infra-orchestrator | Java 17 · Spring Boot 4.1.1（JPA，ArgoCD 集成） | 历史分级·真实可部署（B0 前） | H2 文件（`./data/orchestrator-db`），`DB_URL` 切 PostgreSQL | ArgoCD 生产联动待实际环境验证 |
| infra-provider-baremetal | Go 1.26+ · Gin + GORM | 历史分级·真实可部署（B0 前） | SQLite 文件（`./data/baremetal.db`），`POSTGRES_DSN` 切 PostgreSQL | — |
| infra-provider-cloud | Java 17 · Spring Boot 4.1.1（阿里云 ECS SDK、华为 / 腾讯云 Provider、WebFlux） | 历史分级·真实可部署（B0 前） | H2 文件（`./data/infra-cloud-db`），prod profile 切 PostgreSQL | SKE 引导仍需真实 SSH 执行环节（ROADMAP 记录）；云 API 需真实账号联调 |
| infra-provider-private | Java 17 · Spring Boot 4.1.1（OpenStack Keystone V3 + vCenter REST，WebClient） | 历史分级·真实可部署（B0 前） | H2 文件（`./data/infra-provider-private-db`），`DB_URL` 切 PostgreSQL | OpenStack / vSphere 真实环境联调待执行 |
| infra-provider-xinchang | Java 17 · Spring Boot 4.1.1（IPMI Redfish 客户端 + K8s 引导服务） | 历史分级·真实可部署（B0 前） | H2 文件（`./data/xinchang-provider-db`），`DB_URL` 切 PostgreSQL | Redfish 带外管理需真实硬件联调 |
| observability | Go 1.26+ query-api（Gin + Prometheus client/common）+ Grafana / Alertmanager 配置与告警规则 | 历史分级·真实可部署（B0 前） | 无自有持久化（代理查询 Prometheus，`PROMETHEUS_URL`） | — |
| dqctl | Go 1.26+ CLI（cobra + viper，HTTP 调用 rule-engine API） | 历史分级·真实可部署（B0 前） | 无本地存储 | — |
| nl2sql | Python 3.11 · FastAPI + Pydantic（LLM 经 llm-gateway OpenAI 兼容协议） | 历史分级·真实可部署（B0 前） | 无持久化（会话内存 LRU + TTL） | 真实生成质量依赖配置真实 LLM Provider（llm-gateway 缺省兜底 Mock） |
| open-api-catalog | Python 3.11 · FastAPI（APISIX 配置联动 + AK/SK 计量） | 历史分级·真实可部署（B0 前） | SQLite（`data/openapi_catalog.db`），`OPENAPI_CATALOG_STORE_TYPE` 可切 mock | 管理面已补鉴权；网关策略下发需真实 APISIX 环境 |
| asset-exchange | Python 3.11 · FastAPI（发布 / 订阅 / 结算全流程仓储接口） | 历史分级·真实可部署（B0 前） | SQLite（`data/asset_exchange.db`），`ASSET_EXCHANGE_STORE_TYPE` 可切 mock | 单文件 SQLite 仅适用轻量负载，生产级数据库切换待做 |
| flink-cdc | Java 17 库（Flink CDC connectors + Debezium embedded；管道模板 YAML + 启动脚本） | 历史分级·真实可部署（B0 前） | 不适用（作业提交至 Flink 运行时；Kafka / Iceberg 为外部依赖） | — |
| common-security | Java 17 库（Spring Security 自动装配 starter + JJWT 0.13） | 历史分级·真实可部署（B0 前） | 不适用 | — |
| storage-io | Java 17 库（AWS S3 SDK） | 历史分级·真实可部署（B0 前） | 不适用 | — |
| encaps-shared-model | Java 17 库（encaps 域 20 张实体表共享模型，切断 encaps-data/gateway/tenant 实体扫描重叠；commit `d23e00f5` 2026-10-13 抽出） | 历史分级·真实可部署（B0 前） | 不适用 | 测试覆盖薄（仅 1 个测试文件），待补实体契约测试 |
| batch-pipeline | Python 3.11 · FastAPI（AutoBatch 归并：五阶段 + 8 类 DQ 规则 + 水位/Iceberg 增量 + OpenLineage 血缘） | 历史分级·真实可部署（B0 前） | 无持久化（任务态内存 + Iceberg 表） | 490+ 测试；生产规模批处理需真实 Spark/Iceberg 环境 |

## 二、服务级（7 个）

| 组件 | 技术栈 | 成熟度 | 默认持久层 | 关键缺口 |
| --- | --- | --- | --- | --- |
| business-portal | Python 3.11 · FastAPI | 服务级 | 默认 SQLite（`BP_STORE_TYPE=sqlite`，`data/business_portal.db`），MLflow 指标源可选注入 | 指标数据依赖真实 MLflow 实例，缺省回退 Mock 仓储 |
| encaps-data | Java 17 · Spring Boot 4.1.1（依赖 encaps-layer / common-security + kafka-clients） | 服务级（部分功能） | H2 文件（`./data/encaps-data-db`），`DB_URL` 切 PostgreSQL | 数据服务域功能覆盖不全；Kafka 事件链路待真实环境验证 |
| encaps-gateway | Java 17 · Spring Boot 4.1.1（封装层薄壳，复用 encaps-layer / common-security） | 服务级（薄壳） | H2 文件（`./data/encaps-gateway-db`），`DB_URL` 切 PostgreSQL | 能力依赖 encaps-layer，自身路由 / 聚合面较薄 |
| ai-assistant | Go 1.26+ · Gin + GORM | 服务级 | 会话 SQLite（GORM） | 对话经 nl2sql / sql-gateway 下游代理；回复润色依赖 llm-gateway（失败回退规则文案） |
| chunker | Python 3.11 库（多模态切片 + embedding 适配器 + RAG 混合检索） | 独立工具库（2026-09-01 决策） | 无持久化 | 定位为可独立引用的分块工具库（text/table/image/audio/asr 五模态 + rag 混合检索，516 测试）；不强行接入主链路——待 RAG 链路真实需求出现时由 knowledge-engine/chunker 按需集成 |
| finops | Java 17 三服务 billing / cost-model / dashboard（Spring Boot 4.1.1 + JPA）+ exporters 与 Prometheus 告警规则 YAML | 服务级（部分功能） | H2 文件（billing / cost-model / dashboard 各自 `./data/*-db`），`DB_URL` 切 PostgreSQL | 成本归集依赖 Prometheus / Kubernetes 指标真实采集 |
| operations-api | Python 3.11 · FastAPI + Pydantic（合同管理 CRUD，完整 MVC：models / repositories / services / api/routers） | 服务级 | 内存 dict（`ContractRepository` 骨架），TODO 替换 PostgreSQL | 内存存储骨架，生产需替换 PostgreSQL；缺 CORS 中间件 / Prometheus 指标（**鉴权已接入**：`contracts.py:24,41,44` `getAuthContext` + `requireAdmin`） |

## 三、骨架 / Mock 默认（12 个，另有 3 个已降级为规划并移至 design/planned/）

> 🧊 **骨架冻结期（v2.1 ~ v2.2）**：以下 12 个骨架组件（另有 3 个已降级为规划并移至 design/planned/：model-finetuning/registry/knative）统一标记为 `frozen-until-mvp`，冻结期内不新增骨架组件、不做大规模重构。处置决策见下表最后一列，详见 [ROADMAP.md - 骨架冻结期](../ROADMAP.md#骨架冻结期v21--v22)。

| 组件 | 技术栈 | 成熟度 | 默认持久层 | 关键缺口 | 处置决策（frozen-until-mvp） |
| --- | --- | --- | --- | --- | --- |
| vector-engine | Go 1.26+ · Gin（Milvus SDK v2 已引入） | 骨架（真实实现需 build tag） | **默认 `STORE_TYPE=milvus`**（`internal/config/config.go:52`）；真实 Milvus 实现需 `-tags milvus_enabled` 编译，未启用时 **fail-fast 报错**（不再静默回退 Mock） | Milvus 生产实现需专用构建产物，默认构建（无 tag）不可用 | **保留骨架**：Milvus 已接但需 build tag 产出 |
| llm-gateway | Go 1.26+ · Gin（openai / qianwen / wenxin / zhipu / mock 五种 Provider 适配器） | 骨架（Provider 已备，默认 Mock 兜底） | 无持久化（路由 / 计量为内存态） | 未配置任何真实 Provider 时兜底 Mock，开箱响应非真实模型输出 | **优先激活**：v2.2 切真实 LLM Provider |
| llm-gateway-evaluation | Python 3.11 · FastAPI（大模型网关评测子模块） | 骨架（评测脚手架） | 无持久化 | 评测指标采集与 llm-gateway 联调待完善 | **合并降维**：并入 llm-gateway |
| llmops | Python 3.11 · FastAPI | 骨架（真实实现需外部 MLflow） | **默认 `storeType=mlflow`**（`config/settings.py:54`），`LLMOPS_MLFLOW_URI` 默认 `http://localhost:5000`；Mock 为显式 opt-in（`AI_MODE=mock` 或 `LLMOPS_STORE_TYPE=mock`） | 默认指向 MLflow 后端，**MLflow 实例未就绪时服务不可用** | **保留骨架**：mlflow 已接但依赖外部实例 |
| ml-platform | Python 3.11 · FastAPI（sklearn / Spark / MLflow 多后端设计） | 骨架（本地后端默认） | `ML_BACKEND_TYPE=sklearn` 默认；MLflow 总开关默认 false | 训练 / 实验 / 特征存储的真实规模运行需外部 MLflow / Spark 环境 | **保留骨架**：维持现状 |
| knowledge-engine | Python 3.11 · FastAPI | 骨架（fail-fast，需真实 NebulaGraph） | Dockerfile 已改为 fail-fast（不烘焙 mock，未配置真实 NebulaGraph 时启动失败）；代码配置默认指向 nebula/llm | NebulaGraph 图谱与 LLM 抽取需显式配置真实环境并实测 | **优先激活**：v2.2 切真实 NebulaGraph 实现 |
| model-finetuning | Python 3.11 · FastAPI（PEFT / LLaMA-Factory / DeepSpeed 适配器 + Volcano 调度配置模板） | 骨架（Mock 默认） | `FINETUNE_MOCK_MODE=true` 默认（任务态内存） | 真实微调需 GPU 节点池与训练框架环境 | **降级为规划**：移至 `design/planned/` |
| registry | Python 3.11 · FastAPI | 骨架（部署假闭环） | 模型 / 部署元数据为内存 dict | DeploymentManager 默认 `mock_mode=True`：不实际启动容器即标记 running 并伪造 endpoint | **降级为规划**：移至 `design/planned/` |
| industry-templates | Python 3.11 包（金融 / 能源 / 政务等模板元数据 DDL + DAG + Dashboard）+ 8 个行业 Helm Chart 包装 | 骨架（chart+SQL 包） | 不适用（模板资产） | 模板安装落地依赖目标引擎真实可用 | **保留骨架**：模板资产天然骨架 |
| karmada-api | Go 1.26+ · Gin + GORM | 骨架（策略 CRUD 未接控制面） | SQLite（GORM sqlite driver） | PropagationPolicy CRUD 仅落本地库，未对接 Karmada 控制面实际下发 | **合并降维**：并入 karmada-federation（见 A-14） **2026-10-31 主理人裁：冻结保留（dormant）**——摘除三环境 karmada-api Application 与 values（chore/rulings-20261031）；复活条件=①真实多集群功能诉求出现 ②控制面资源决策（台账 #90 定案③的反向） |
| karmada-federated-query | Java 17 · Spring Boot 4.1.1（跨集群联邦查询模块） | 骨架（查询编排未接真实多集群） | H2 文件 | 跨集群查询路由与结果归并需真实 Karmada 控制面环境 | **合并降维**：并入 karmada-federation（见 A-14） **2026-10-31 主理人裁：冻结保留（dormant）**——摘除三环境 karmada-api Application 与 values（chore/rulings-20261031）；复活条件=①真实多集群功能诉求出现 ②控制面资源决策（台账 #90 定案③的反向） |
| karmada-failover | Go 1.26+（含 failover/api + failover/engine 两子模块） | 骨架（故障转移引擎脚手架） | 无持久化（故障转移策略内存态） | 故障检测与切换执行需真实多集群环境验证 | **合并降维**：并入 karmada-federation（见 A-14） **2026-10-31 主理人裁：冻结保留（dormant）**——摘除三环境 karmada-api Application 与 values（chore/rulings-20261031）；复活条件=①真实多集群功能诉求出现 ②控制面资源决策（台账 #90 定案③的反向） |
| knative | 函数运行时模板集（Go/Gin、Java/Spring、Python 三语言 runtime + KafkaSource / CronJobSource / PingSource / KService examples） | 骨架（模板集） | 不适用 | 需要 Knative 就绪集群方可部署验证 | **降级为规划**：移至 `design/planned/` |
| data-standard | Java 17 · Spring Boot 4.1.1（JPA + 数据标准 CRUD + 分类管理 + JSON Schema 约束） | 骨架（标准 CRUD 骨架） | H2 文件（`./data/data-standard-db`），`DB_URL` 切 PostgreSQL | L3.2 数据标准治理层骨架模块；标准定义 / 分类 / 版本管理已就绪，标准校验与映射待完善 | **保留骨架**：L3.2 层基础骨架，待标准校验引擎接入 |
| master-data | Java 17 · Spring Boot 4.1.1（JPA + 主数据模型定义 + 主数据记录 CRUD） | 骨架（主数据 CRUD 骨架） | H2 文件（`./data/master-data-db`），`DB_URL` 切 PostgreSQL | L3.6 主数据管理层骨架模块；模型定义 / 记录 CRUD 已就绪，审批流与分发待完善 | **保留骨架**：L3.6 层基础骨架，待主数据审批与分发接入 |

## 口径对照表

> 四种模块数口径的映射关系，统一定义见 [模块数口径定义](模块数口径定义.md)。

| 口径 | 数值 | 与本矩阵的关系 |
| --- | --- | --- |
| 设计模块数 | 49 | 产品原型 §3.3 逻辑模块清单（含未实现规划模块），本矩阵不含规划模块 |
| 自研组件数 | 47【已退役】 | 本矩阵组件数（含子模块拆分：governance 3 + finops 3 + karmada 4 + operations-api + data-standard + master-data + ai-assistant + observability/query-api + encaps-shared-model） |
| 矩阵实列 | 42【历史】 | 本矩阵表格数据行数（平台内，不含 3 行"降级为规划"项）：47 − 2（governance 3 合 1）− 2（finops 3 合 1）− 1（karmada failover 2 合 1）= **42** |
| 独立部署单元 | 42【历史】 | ADR-001 定义（47 − 5 库形态组件：common-security / storage-io / flink-cdc / chunker / encaps-shared-model） |
| platform/ 目录数 | 39 | platform/ 一级子目录数（governance / finops / karmada 子模块嵌套，非一级目录；encaps-shared-model 为一级目录） |
| **当前组件数** | **41** | `STATUS.yaml` components 38 + planned 3（唯一事实源） |

映射链（历史）：**49** →（−2 规划未落地）→ **47**【已退役】→（−2 governance 合并）→（−2 finops 合并）→（−1 karmada failover 合并）→ **42** 矩阵实列 →（−5 库形态）→ **42** 部署单元 / **39** 目录数。**当前对外只用 41（STATUS.yaml）**。

## 子模块拆分说明

部分一级目录下含多个独立构建的子模块，子模块有独立构建文件但共享父目录：

| 一级目录 | 子模块 | 构建文件 | 语言 | 矩阵中的表现 |
| --- | --- | --- | --- | --- |
| governance | metadata-collector / lineage-analyzer / real-time-pipeline | 各自 pom.xml | Java | 合并为 1 行（governance），因共享治理中台业务边界与 NebulaGraph 图存储依赖 |
| finops | billing / cost-model / dashboard | 各自 pom.xml | Java | 合并为 1 行（finops），因共享 FinOps 成本运营业务边界（billing 为计费与结算子模块） |
| karmada | api / federated-query / failover（failover 下含 api / engine 两构建单元） | go.mod / pom.xml / go.mod ×2 | Go + Java | 拆为 3 行（karmada-api / karmada-federated-query / karmada-failover），因分属不同语言与不同成熟度阶段；failover 两单元合 1 行 |

- governance 3 个子模块在矩阵中合并为 1 行，矩阵实列 −2。
- finops 3 个子模块（billing / cost-model / dashboard）在矩阵中合并为 1 行，矩阵实列 −2。
- karmada 4 个构建单元（api / federated-query / failover-api / failover-engine）在矩阵中为 3 行（failover 两子模块合并为 1 行），矩阵实列 −1。
- 合计：47（自研组件，历史口径已退役）− 2（governance 合并）− 2（finops 合并）− 1（karmada failover 合并）= **42 矩阵实列**（历史值）。当前组件数以 `STATUS.yaml` 为准（38 + 3 = 41）。

## 附：评级说明

- **评级日期**：2026-08-26
- **评定依据**：本仓安全 / 质量审计结论（`docs/PROJECT-AUDIT-REPORT.md`、`docs/项目体检报告.md`、CHANGELOG 安全加固记录），并对各组件构建文件（pom.xml / go.mod / pyproject.toml）、默认配置（application.yml / settings.py / config.yaml）与核心实现逐项读码核实。
- 本矩阵仅描述当前仓库状态，随组件演进动态更新；勾选语义对照见 [ROADMAP.md](../ROADMAP.md)。
