# 数据引擎大数据平台 · DataEngineBDP

> ⚠️ **项目状态：MAINTENANCE（2026-10-03 起）**
>
> 本仓库已转入维护模式：**冻结发版，允许纵深修**——不再新增服务形态功能或交付单元；
> 允许在既有组件内按 `docs/维护模式口径说明.md` §2.2 补齐**已声明能力的实现缺口**
> （如安全修复、测试补齐、部署可靠性、口径订正），此类提交须在信息中显式标注归类。
> 事实核对（2026-12-17）：维护模式生效后仍有大量 `feat` 前缀提交（如 LLMOps 版本登记、
> 语义层指标展开、B5 PG 化等）；它们均属既有组件内的纵深修补而非新增交付面，
> 旧表述「不再新增功能」与实情不符，故按 B-4 订正口径为「冻结发版，允许纵深修」。
>
> 商业化主线已迁移至独立新项目 **燧火 FlintSpark**（`F:\Nexus\FlintSpark`）——独立品牌，与本项目无代码关联。
>
> 本仓库的**代码质量与工程治理经验（CI 门禁 / 缺陷台账 / 文档范式 / SKE 调优经验）仍具参考价值**，
> 燧火 FlintSpark 已按组件继承清单选择性继承（清单见 `F:\Nexus\FlintSpark\inventory\BDP继承清单.md`）。
>
> 处置依据：`F:\Nexus\FlintSpark\docs\adr\ADR-001-重做决策与资产继承.md`
>
> 维护模式下允许的例外情形与判定边界，见 `docs/维护模式口径说明.md`。
>
> **选项机制（Edition / FeatureFlag / DELIVERY_MODE / tierProfiles）不在本仓演进**：`design/交付模式决策_ADR.md` 记录的交付模式为 v2.3+ 设计意图，当前代码未实现；相关设计输入已移交商业化主线 FlintSpark，本仓仅保留 v2.1 既有实现。

## 平台概述

> 多平台、多租户、湖仓集一体的大数据平台。一套主代码，四环境交付（信创 / 本地数据中心 / 公有云 / 私有云），客户无感知 K8s。
>
> **环境验证状态：四环境交付已验证 1/4**（仅"本地数据中心"；本地开发环境不计入四环境，单列）｜ [验证详情](docs/环境验证状态.md)
>
> 拼音：数擎 = shù qíng → **Shuqing**（SKE = DataEngine Kubernetes Engine），非 Shuqian。

<!-- 项目徽章 -->
![Version](https://img.shields.io/badge/version-2.1.0--RC-blue)
![License](https://img.shields.io/badge/license-Apache--2.0-green)
![Tests](https://img.shields.io/badge/tests-7%2C599-brightgreen)
![CI](https://img.shields.io/badge/CI-15%20workflows-blue)
![Code](https://img.shields.io/badge/code-283K%20lines-orange)
![Language](https://img.shields.io/badge/lang-Java%20%7C%20Go%20%7C%20Python%20%7C%20Vue-blueviolet)

<!-- 姊妹仓库导航 -->
> 📌 **作者姊妹项目**：[Levango7/Corps](https://github.com/Levango7/Corps)（团队协作 SaaS）· [Levango7/Interaction](https://github.com/Levango7/Interaction)（本地优先 PWA）· **DataEngineBDP**（本项目 · 大数据平台）
>
> 📐 **模块数口径（B-12 统一，2026-12-17）**：历史上不同维度使用过多套模块数（设计/自研/矩阵/服务形态/可部署单元/目录数），易被读成数字注水。自本版起，**README 中的模块数只出现一个权威值：`verified_components`**（来自 `STATUS.yaml` 的派生统计，含义为「通过四条判据的真实可用组件数」）。其余维度的口径定义见 [模块数口径定义](docs/模块数口径定义.md)，仅作背景参考、不再在 README 中并列展示。
>
> 🧭 **唯一事实源（2026-12-14 起，B0 批次）**：目录数/构建文件数**不是"能用"**。
> 组件真实状态以 [`STATUS.yaml`](STATUS.yaml) 为唯一事实源，派生视图见 [`docs/STATUS.generated.md`](docs/STATUS.generated.md)，
> 判据见 [`docs/COMPLETION-CRITERIA.md`](docs/COMPLETION-CRITERIA.md)。四条判据为：一条命令可起 / 有对真实依赖的
> 自动化测试 / 一条命令可停可回滚 / 有 ≤30 天的真实运行记录。
> **按此判据当前 `verified_components = 9`**（2026-12-18：encaps-layer / sql-gateway / rule-engine / catalog / asset-exchange / open-api-catalog / finops / encaps-tenant / stream-batch-scheduler；其余 partial = 20、skeleton = 4、dormant = 0、planned = 3；以 `python3 scripts/gen-status.py` 输出为准）


- 仓库地址：https://github.com/Levango7/DataEngineBDP
- 当前版本：**2.1.0-RC（已发布）**，基于 v2.0.0 RC（GA 勘误见 releases/v2.0.0/ERRATUM.md）继续生产化加固
- 代码量（实测，2026-09-26）：后端非测试源码 **223,280 行**（Java 133,567 / Go 21,358 / Python 68,355）+ 前端 `src` **60,233 行**；含测试全量为 Java 207,454 / Python 106,297 行。口径与复现命令见 `scripts/count-source-lines.py`（按行计数，排除 `/src/test/`、`*_test.go`、`/tests/`、`/target/`、`/vendor/`）
- 测试规模（实测，2026-09-26）：后端 **7,599** 例（Java `@Test` 4,426 / Go `func Test` 795 / Python `def test_` 2,378）+ 前端单测 370 例。**用例数不等于通过数**：CI 现状与已知缺口见 [KNOWN-FAILURES](docs/KNOWN-FAILURES.md)
- 工程成熟度：**不设综合评分** —— 此前"72/100（B+）"是自评，无公开可复现的评分方法，易被当作客观结论引用；改以可核验项替代：CI 各 job 结论、[组件成熟度矩阵](docs/component-maturity.md)、[KNOWN-FAILURES](docs/KNOWN-FAILURES.md) 台账
- 开源协议：Apache License 2.0

> ℹ️ **状态说明**：本项目由 AI 辅助开发（华为云码道(CodeArts)代码智能体），经人工审查与验证。
> 2.1.0-RC 已发布（2026-08-27），基于 v2.0.0 RC 完成核心组件生产化加固（封装层 / SQL 网关 / 规则引擎 / 治理闭环 / 安全合规 / 镜像签名），
> 23 组件 **RC 就绪（"真实可部署"，非 GA）** + 19 组件 非 RC（7 服务级 + 12 骨架，另有 3 个已降级为规划），灰度发布/故障演练/性能调优/多集群联邦增强已交付。分档口径见 [组件成熟度矩阵](docs/component-maturity.md)。
> **完成度口径**（三项分母不同、互不可比，全仓文档共用）：
>
> - ⚠️ **以下三项均为项目自评口径，分母各异，不得横向相加或相互换算**。可核验的独立口径以 CI 各 job 结论、部署验证记录与 [KNOWN-FAILURES](docs/KNOWN-FAILURES.md) 台账为准。
> - **80% 端到端可用** — 分母：无（估计值）｜来源：项目自评（含端到端联调、真实环境部署、外部依赖对接等因素）｜可复现性：无独立复现方法。相关实测：四环境交付验证 1/4（仅本地数据中心，见 [环境验证状态](docs/环境验证状态.md)）；GA 清单"四环境零改动"检查项 0/6 通过（台账 #9）
> - **74.1% 功能模块完成** — 分母：54 项 GA 检查清单条目；分子：40 项通过｜来源：`releases/v2.0.0/ga-checklist.md`｜可复现性：可（按清单逐项核）
> - **100% 本地基础功能** — 分母：本地可起服务的组件（**不是全仓自研目录数**；口径见 `docs/component-maturity.md` §一）｜来源：`docs/component-maturity.md` §一｜可复现性：可（按组件清单本地起服务）
> ⚠️ 勘误：v2.0.0 的 GA 定级已修订为 RC（候选版本），详见 [V2.0.0 勘误公告](releases/v2.0.0/ERRATUM.md)。
> 详见 [路线图](ROADMAP.md)。

## 项目简介

数据引擎大数据平台（DataEngineBDP）是一个面向企业级数据治理与分析场景的多平台多租户大数据平台。平台以 SKE 交付底座（基于 kubeadm/kind 封装的 K8s）为底座，通过封装层将客户概念翻译为 K8s 资源，向上提供湖仓集一体的数据引擎层、数据治理层、数据开发与分析层，最终以多租户 SaaS 产品层对外交付。平台支持信创、本地数据中心、公有云、私有云四种环境零改动交付，并通过 Namespace + Quota + NetworkPolicy 实现租户隔离。

## 核心特性

下表按「**自研 / 集成 / 规划**」三列区分能力来源 —— **自研** = 本仓 `platform/` 下自行实现的组件；**集成** = 封装/编排的第三方引擎与中间件；**规划** = 设计态或尚未落地的部分。

| 核心特性 | 自研（`platform/` 组件） | 集成（第三方引擎 / 中间件） | 规划（设计态 / 待落地） |
| --- | --- | --- | --- |
| 多平台交付（四环境零改动） | 封装层（encaps-layer / encaps-gateway / encaps-tenant）、供给编排（infra-orchestrator）、四环境 Driver（infra-provider-xinchang / cloud / private / baremetal） | Kubernetes / Helm / 四环境 Profile 差异化配置 | 信创 / 公有云 / 私有云三环境的真实部署验证（四环境交付当前仅"本地数据中心"1/4 通过） |
| 多租户隔离 | JWT 鉴权 + 租户上下文、common-security、套餐 → ResourceQuota 翻译（encaps-tenant） | K8s Namespace + ResourceQuota + NetworkPolicy 三重隔离 | — |
| 湖仓集一体 | storage-io（对象存储 / 块存储抽象）、跨源归并引擎 | Iceberg（统一存储）+ Spark（批）+ Flink（流）+ Trino（交互查询）+ Doris（OLAP） | — |
| 智能数据层 | knowledge-engine（知识图谱）、llmops、llm-gateway、nl2sql、vector-engine | Milvus / MLflow / Elasticsearch | 10 个 AI / 模型组件标注 Experimental（默认 Mock 模式，非 GA） |
| SaaS 产品层 | industry-templates、business-portal、open-api-catalog、asset-exchange | Superset（BI）/ Eclipse Theia（IDE） | 主数据管理（L3.6）、安全合规（X2）为设计文档定义 |
| SKE 交付底座 | kubeadm/kind 封装脚本 + 内核/系统调优配置（`ske/`；无自研 K8s 核心代码，详见 [ske/README.md](ske/README.md)） | kubeadm / kind / Cilium | prod 自有 VM 镜像 / 裸金属 kubeadm 全量调优 |
| 统一 SQL 网关 | sql-gateway（手写 SQL 解析 + 跨源归并引擎） | Apache Calcite 优化器 | — |
| 治理闭环 | metadata-collector / lineage-analyzer / real-time-pipeline、rule-engine、dqctl、catalog | NebulaGraph（默认关闭，内存图降级）/ OpenLineage | 主数据分发链路（L3.6） |

## 技术栈

| 类别 | 技术选型 |
| --- | --- |
| 后端语言 | Java 17 / Go 1.26.0 / Python 3.11（组件 `pyproject.toml` 声明 `>=3.10`） |
| 后端框架 | Spring Boot **4.1.1**（`pom.xml` 实测）/ Gin / FastAPI / Pydantic |
| 前端 | Vue 3.5 / TypeScript 5.6 strict / Vite 6 / Pinia / Element Plus |
| 大数据引擎 | Spark 3.5.3 / Flink 1.20.0 / Trino 460 / Doris 2.1.7 / Kafka 3.8.1 / IoTDB 2.0.2 |
| 湖仓存储 | Iceberg / MinIO / Ceph / JuiceFS |
| 治理与智能 | NebulaGraph 3.6 / Milvus / Redis / Elasticsearch 7.17 |
| 认证与网关 | Keycloak 25.0 / Apache APISIX 3.9 |
| 调度与集成 | DolphinScheduler / SeaTunnel / Airflow |
| 开发与可视化 | Eclipse Theia 二开 / Apache Superset / ECharts |
| 容器与编排 | Kubernetes / Helm / Docker / SKE |
| 构建工具 | Maven 3.9 / Go modules / pip / npm |

## 项目结构

```
DataEngineBDP/
├── .github/workflows/          # CI/CD 流水线（ci.yml + release.yml）
├── design/                     # 设计文档
│   ├── 详细设计/               # 52 份模块详细设计文档
│   ├── deploy/                 # 部署设计态
│   │   ├── charts/             # 100 个 Helm Chart（全部含 templates 与 values）
│   │   ├── values/             # 各引擎 values 参数文件
│   │   ├── services/           # 运营后台 FastAPI 服务
│   │   ├── profiles/           # 四环境 Profile 配置
│   │   └── ci/                 # 镜像构建流水线
│   ├── 多平台多租户大数据平台_产品原型设计_v0.4.md
│   └── 数据引擎大数据平台_控制台原型_v0.3.html
├── platform/                   # 自研组件（47 个：Java 25 / Go 10 / Python 12）
│   ├── encaps-layer/           # 封装层（Java）
│   ├── sql-gateway/            # 统一 SQL 网关（Java）
│   ├── rule-engine/            # 规则引擎（Java）
│   ├── tag-engine/             # 标签引擎（Java）
│   ├── governance/             # 治理中台（Java）
│   │   ├── metadata-collector/ # 元数据采集器
│   │   └── lineage-analyzer/   # 血缘解析器
│   ├── infra-provider-xinchang/  # 信创供应（Java）
│   ├── infra-provider-cloud/     # 公有云供应（Java）
│   ├── infra-provider-private/   # 私有云供应（Java）
│   ├── infra-provider-baremetal/ # 裸金属供应（Go）
│   ├── infra-orchestrator/       # 供给编排（Java）
│   ├── catalog/                  # 资产目录（Go）
│   ├── dqctl/                    # 数据质量 CLI（Go）
│   ├── vector-engine/            # 向量引擎（Go）
│   ├── llm-gateway/              # 大模型网关（Go）
│   ├── llmops/                   # LLMOps（Python）
│   ├── knowledge-engine/         # 知识图谱服务（Python）
│   ├── ml-platform/              # 机器学习平台（Python）
│   ├── industry-templates/       # 行业模板（Python）
│   ├── business-portal/          # 业务线门户（Python）
│   ├── open-api-catalog/         # 开放 API 目录（Python）
│   ├── asset-exchange/           # 资产流通（Python）
│   ├── batch-pipeline/           # 批处理流水线引擎（Python，AutoBatch 归并）
│   ├── bootstrap.sh              # 平台引导脚本
│   └── minio-incluster.yaml      # 集群内 MinIO 配置
├── frontend/                   # Vue3 + TypeScript 前端
│   └── src/
│       ├── views/              # 视图页面
│       ├── api/                # API 客户端模块
│       ├── components/         # 通用组件库
│       ├── stores/             # Pinia 状态管理
│       ├── router/             # 路由配置
│       └── composables/        # 组合式函数
├── ske/                        # SKE 交付底座（kubeadm/kind 封装）
│   ├── ske.sh                  # SKE 主控脚本
│   ├── manifests/              # K8s 调优清单
│   ├── profiles/               # 四环境 Profile
│   ├── tuning/                 # 内核与系统调优
│   └── wsl2/                   # WSL2 部署支持
├── tests/integration/          # 集成测试（62 个）
├── scripts/poc/                # 端到端 PoC 验证脚本
├── docs/                       # 项目文档
├── CONVENTIONS.md              # 统一命名与约定
├── CHANGELOG.md                # 变更日志
├── CONTRIBUTING.md             # 贡献指南
├── ROADMAP.md                  # 路线图
└── LICENSE                     # Apache 2.0 协议
```

## 快速开始

### 前置条件

| 工具 | 最低版本 | 用途 |
| --- | --- | --- |
| JDK | 17 | Java 组件构建 |
| Maven | 3.9 | Java 组件构建 |
| Go | 1.22+ | Go 组件构建 |
| Python | 3.11 | Python 组件构建 |
| Node.js | 22 | 前端构建 |
| Docker | 24.0 | 容器镜像构建 |
| kubectl | 1.28 | 集群操作 |
| Helm | 3.14 | Chart 部署 |

### 克隆与构建

```bash
# 克隆仓库
git clone https://github.com/Levango7/DataEngineBDP.git
cd DataEngineBDP

# 构建全部 Java 组件
mvn -f platform/encaps-layer/pom.xml clean package
mvn -f platform/sql-gateway/pom.xml clean package
mvn -f platform/rule-engine/pom.xml clean package

# 构建全部 Go 组件
go -C platform/catalog build ./...
go -C platform/dqctl build ./...
go -C platform/vector-engine build ./...

# 构建全部 Python 组件
pip -C platform/llmops install -e .
pip -C platform/knowledge-engine install -e .

# 构建前端
cd frontend && npm install && npm run build && cd ..
```

### 部署（WSL2 本地环境）

```bash
# 拉起 SKE 集群
sudo bash ske/wsl2/setup-host.sh
sudo bash ske/ske.sh tune-host
sudo bash ske/ske.sh up --target wsl2 --profile local

# 引导平台运行时
bash platform/bootstrap.sh --profile local

# 部署 Helm Chart
helm install spark design/deploy/charts/spark -f design/deploy/values/spark-values.yaml
helm install trino design/deploy/charts/trino -f design/deploy/values/trino-values.yaml

# 运行端到端 PoC
bash scripts/poc/run-poc.sh
```

详细部署步骤参见 [部署指南](docs/deployment-guide.md)。

## 组件清单

平台组件状态以 [`STATUS.yaml`](STATUS.yaml) 为唯一事实源（派生视图 [`docs/STATUS.generated.md`](docs/STATUS.generated.md)）。**当前 `verified_components = 9`**（encaps-layer / sql-gateway / rule-engine / catalog / asset-exchange / open-api-catalog / finops / encaps-tenant / stream-batch-scheduler）；partial / skeleton / planned 的分布见派生视图。模块数口径见 [模块数口径定义](docs/模块数口径定义.md)（仅作背景参考，不再在 README 并列多种数字）。

> 下列清单由 STATUS.yaml 派生（2026-12-18，B2 收窄后 36 个组件：verified 9 / partial 20 / skeleton 4 / planned 3）；
> 更早按语言分列并含 karmada、llm-gateway、llmops、ml-platform、vector-engine 等已退役/迁出组件的旧清单已删除（B2/B7 收窄后失真）。

| 组件 | 语言 | 状态 | chart | 说明 |
| --- | --- | --- | --- | --- |
| encaps-layer | java | verified | encaps-layer | 2026-12-18 按 B0 判据转 verified：c1-c4 全真，证据 chain-20261217-044620.md + k3s-pg-chain-verify.md（≤30 天） |
| rule-engine | java | verified | rule-engine | 2026-12-18 按 B0 判据转 verified：c1-c4 全真，证据 rule-engine-run-2026-12-18.md + k3s-pg-chain-verify.md（≤30 天） |
| sql-gateway | java | verified | sql-gateway | 2026-12-18 按 B0 判据转 verified：c1-c4 全真，证据 docs/e2e/chain-20261217-044620.md + 2026-12-18-k3s-pg-chain-verify.md（≤30 天） |
| ai-assistant | go | partial | ai-assistant | 依赖 nl2sql / sql-gateway 下游；回复润色失败回退规则文案 |
| asset-exchange | python | partial | asset-exchange | 单文件 SQLite 仅适用轻量负载 |
| batch-pipeline | python | partial | batch-pipeline | 生产规模批处理需真实 Spark/Iceberg |
| business-portal | python | partial | business-portal | 指标源缺省回退 Mock 仓储 ⇒ c2 不成立；22 个 TODO |
| catalog | go | partial | catalog | ES 倒排检索待接入 |
| chunker | python | partial | chunker | 独立工具库（2026-09-01 决策），不接主链路；无运行入口 ⇒ c1/c3 不成立 |
| common-security | java | partial |  | 库形态，无 chart；JwtAuthFilter/SecurityConfig 为全仓认证底座 |
| encaps-data | java | partial | encaps-data | Kafka 事件链路待真实环境验证 |
| encaps-gateway | java | partial | encaps-gateway | 薄壳（645 行 / 5 测试），c2 不成立：测试不覆盖真实依赖 |
| encaps-shared-model | java | partial |  | 20 张实体共享模型；测试覆盖薄 |
| encaps-tenant | java | partial | encaps-tenant | 少量 Mock 分支待清理（component-maturity 自述） |
| finops | java | partial | finops | 成本归集依赖 Prometheus/K8s 真实采集 |
| flink-cdc | java | partial | flink-cdc | 库形态；K3s 报告记其“跳过构建（无主类）”，无独立运行入口 ⇒ c1/c3 不成立 |
| governance | java | partial | governance | c3 不成立：三子模块无统一 down 脚本；NebulaGraph 生产路径未验证 |
| infra-orchestrator | java | partial | infra-orchestrator | ArgoCD 生产联动待实际环境验证 |
| infra-provider-baremetal | go | partial | infra-provider-baremetal | c1/c3 不成立：无 compose 在册、无显式 down |
| infra-provider-cloud | java | partial | infra-provider-cloud | 云 API 需真实账号联调；c2 不成立 |
| infra-provider-private | java | partial | infra-provider-private | OpenStack/vSphere 真实环境联调待执行 |
| infra-provider-xinchang | java | partial | infra-provider-xinchang | Redfish 带外管理需真实硬件 |
| mcp-governance | java | partial |  | 384 行 / 无 chart / 无 compose；分布式限流依赖 PG 行级 CAS（2026-12 新增） |
| nl2sql | python | partial | nl2sql | 真实生成质量依赖真实 LLM Provider；网关缺省兜底 mock |
| observability | go | partial | observability | 告警是否真响过无证据（docs/监控告警闭环验证报告.md 为自评） |
| open-api-catalog | python | partial | open-api-catalog | 网关策略下发需真实 APISIX 环境 |
| storage-io | java | partial | storage-io | 库形态（S3 SDK 抽象）；上层真实使用证据不足 |
| stream-batch-scheduler | java | partial | stream-batch-scheduler | Flink/Spark 真实提交仅自评 |
| tag-engine | java | partial | tag-engine | Doris 宽表链路需真实 Doris；不在 compose 在册 |
| data-standard | java | skeleton | data-standard | 标准定义/分类/版本 CRUD 已就绪；标准校验与映射未完善 |
| industry-templates | python | skeleton | industry-templates | 模板资产（DDL/DAG/Dashboard），安装落地依赖目标引擎真实可用 |
| master-data | java | skeleton | master-data | 模型定义/记录 CRUD；审批流与分发未做 |
| operations-api | python | skeleton | operations-api | 有鉴权但存储为内存骨架；B1 起按 restricted 暴露 |
| knative | unknown | planned | knative-serving | 函数运行时模板集 |
| model-finetuning | unknown | planned | model-finetuning | Mock 默认；降级为规划（component-maturity §三） |
| registry | unknown | planned | registry | B-9：mock_mode=True 伪造 endpoint 的部署假闭环；已按 B2 降级为规划（design/planned/registry），不参与构建/CI/网关暴露 |

### 前端

| 模块 | 目录 | 描述 |
| --- | --- | --- |
| frontend | frontend/ | Vue3 + TypeScript strict 前端，72 个视图页面，Element Plus 组件库，Pinia 状态管理 |

## 文档导航

| 文档 | 内容 |
| --- | --- |
| [架构概览](docs/architecture.md) | 五层架构 + X 横切层，组件交互关系，多租户隔离机制 |
| [部署指南](docs/deployment-guide.md) | SKE 集群拉起，Helm Chart 部署，四环境 Profile 配置 |
| [开发指南](docs/development-guide.md) | 环境要求，构建命令，测试命令，代码规范，调试技巧 |
| [用户手册](docs/user-guide/user-manual.md) | 平台概述、快速入门、控制台操作、数据开发、治理、分析 |
| [API 参考文档](docs/user-guide/api-reference.md) | 封装层、SQL 网关、Catalog、规则引擎、数据虚拟化、行业模板 API 完整定义 |
| [运维手册](docs/user-guide/ops-manual.md) | 部署架构、监控告警、日志、容量、备份恢复、安全运维 |
| [升级指南](docs/user-guide/upgrade-guide.md) | V1.0 → V2.0 升级流程、回滚、验证 |
| [行业模板使用指南](docs/user-guide/industry-template-guide.md) | 金融、能源、政务三个行业模板使用说明 |
| [文档索引](docs/README.md) | 设计文档与项目文档完整索引 |
| [组件成熟度矩阵](docs/component-maturity.md) | 各组件的成熟度分级（真实可部署 / 服务级 / 骨架）、技术栈、默认持久层与关键缺口 |
| [变更日志](CHANGELOG.md) | 版本变更记录 |
| [贡献指南](CONTRIBUTING.md) | 开发规范，提交规范，PR 流程 |
| [安全加固记录](CHANGELOG.md) | P0 登录漏洞修复、四服务统一 JWT、租户隔离强制层、CI 安全门禁（2026-08-25） |
| [路线图](ROADMAP.md) | v2.0 演进规划 |
| [命名约定](CONVENTIONS.md) | 统一命名与版本号规范 |
| [SKE 交付底座](ske/README.md) | kubeadm/kind 封装的 K8s 底座说明 |
| [SKE WSL2 快速上手](ske/WSL2-QUICKSTART.md) | WSL2 真实 kubeadm 部署手册 |
| [部署骨架](design/deploy/README.md) | Helm Chart 部署设计态、四环境 Profile、多 Arch 镜像 |

## 仓库统计

| 指标 | 数值 |
| --- | --- |
| 组件状态（权威） | 见 [`docs/STATUS.generated.md`](docs/STATUS.generated.md)（**verified = 9**，2026-12-18：encaps-layer / sql-gateway / rule-engine / catalog / asset-exchange / open-api-catalog / finops / encaps-tenant / stream-batch-scheduler；partial / skeleton / planned 分布以该文件为准） |
| 构建组件目录 | 以 `STATUS.yaml` 为准（B2 收窄后 `platform/` 一级目录 36 个、骨架 4 个；数字随收窄变化，不在 README 硬编码） |
| 有 Chart 可部署单元 | 以 `STATUS.yaml` 各组件 chart 字段为准（`verified_components` 与 namespace 口径见派生视图） |
| Helm Chart | 以 `design/deploy/charts/` 实际 Chart.yaml 计数为准 |
| 详细设计文档 | 52 份 |
| 单元测试 | 约 6830（Java 4022 / Go 686 / Python 1936 / 前端 187，2026-09-01 grep 实测口径） |
| 前端 Playwright E2E | 10 个测试文件（夜间回归门禁，2026-09-01 实跑口径） |
| 集成测试 | 62 个文件（910 个用例，tests/integration 目录） |
| 前端视图页面 | 83 个 .vue（全部有实质内容，无占位页面） |
| 支持环境 | 4 种（dev / staging / pre-prod / prod，均为配置模板） |
| 框架基线 | Spring Boot 4.1.1 / Spring Framework 7.0.9 / Java 17 / Go 1.26.0 / Python 3.11 / Vue 3.5 + TS strict（均按 `mvn dependency:tree`、`go.mod`、`package.json` 实测） |
| 工程成熟度 | 覆盖率门禁 Java≥50%（分支≥35%）/ Go≥35% / Python≥65%（jacoco+pytest-cov 实测基线，2026-12-18 门槛） |

## 开发模式说明

本项目采用 AI 辅助开发模式，由华为云码道(CodeArts)代码智能体协助完成代码编写、测试生成与文档撰写。所有代码均经过人工审查与验证，确保功能正确性与安全性。

## 贡献

欢迎参与贡献。请先阅读 [贡献指南](CONTRIBUTING.md) 了解开发环境搭建、代码规范与提交规范。

## 开源协议

本项目基于 [Apache License 2.0](LICENSE) 开源。
