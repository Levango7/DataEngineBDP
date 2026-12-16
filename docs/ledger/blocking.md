# 阻塞项（Blocking Ledger）

> **预算：≤20 项，每项 ≤500 字符**（由 `scripts/check-ledger-budget.py` 强制）。
> 超出预算的不许进本文件 —— 要么关掉，要么降级进 `archive/`。
> 历史全量正文：`docs/ledger/archive/2026-12-KNOWN-FAILURES-full.md`（772 行 / 1.34 MB，只读不追加）。
> 最后同步：2026-12-14（B1）

| # | 阻塞项 | 阻塞什么 | 出口（可证伪） | 批次 | 状态 |
|---|---|---|---|---|---|
| B-1 | **网关路由从未生效**：`apisix-routes` ConfigMap 未被 Deployment 挂载（模板无任何 volume/mount），160 条路由与 ip-restriction 全为空转 | 网关只是装饰；多租户越权面完全敞开 | **已修**：产 standalone 正文 `files/apisix.yaml`（含 `#END`）+ subPath 挂载至 `conf/apisix.yaml` + `APISIX_STAND_ALONE`；limit-req 已绑全部非受限路由，真 APISIX 3.11 实测 8/8（洪泛 598/600 得 429）。**残余**：jwt 强制暂关——AK/SK 的 invoke 与管理端点共用 `/api/v1/apis/**`，前缀级路由无法只豁免前者 ⇒ 需更细粒度路由或 forward-auth | B1/B3 | PARTIAL |
| B-2 | 四环境交付 1/4：`values/env/staging-{xinchuang,publiccloud,privatecloud}/` 仓库实际不存在 | "一套主代码四环境零改动"无真机证据；招标即失分 | 第二个环境真机部署 + `env-deploy-smoke-test.sh` 退出 0 + 链路报告 | B6 | OPEN |
| B-3 | 端到端主链路曾无 ≤30 天证据：旧 E2E 报告（2026-09-15）只到 Trino→PostgreSQL | 无法回答"今天能不能装一次"；`verified` 组件数为 0 | **已达成**：`scripts/e2e/run-chain.sh` 退出 0 且产出带时间戳报告。实测两轮——完整模式起栈 112s（15 服务全 healthy）后 6/6 段通过；`--only` 复用栈 6/6。链路含**写→读回**（创建租户后读回同名）与**跨 3 服务**调用（encaps-layer / catalog / sql-gateway），并验证鉴权为拒绝优先（无 token 401）。报告：`reports/e2e/chain-20261217-044620.md` | B4 | DONE |
| B-4 | 维护模式名存实亡：2026-10-03 后 1548 次提交中 237 条 `feat` | 口径与事实冲突，对外承诺不可信 | `docs/维护模式口径说明.md` 改为「冻结发版，允许纵深修」，或停止 feat | B0 | OPEN |
| B-5 | 默认持久层 H2/SQLite，PostgreSQL 路径无 CI 覆盖 | 只能 demo，不能承压 | **核心 5 组件已 PG 化并实跑通过**：real-storage override 把 encaps-layer / encaps-tenant / sql-gateway / rule-engine 的 DB_URL 指向真 PG（各自独立 schema），并在 postgres 初始化脚本显式建 schema（currentSchema 只改搜索路径、不建 schema）。取证：7 容器 healthy；PG 内表数 encaps_layer 18 / encaps_tenant 4 / sql_gateway 5 / rule_engine 1；test_b5_pg_core_components.py **7 passed**（含写→读回、探针行直查库、「未回退 H2」反证）。**残余**：泳道仍 nightly/dispatch，不在 PR 必检 | B5 | PARTIAL |
| B-6 | 覆盖率门禁曾 40/18、30、55；台账称 Java ~44%/28%、Go ~45%、Py ~66% | 门禁为"能过"而非"够用" | **门槛已提**：Java 行 50、分支 35、Go 35、Py 63（coverage-gate.sh 与 ci.yml 五处同步）。依据实跑非拍脑袋：分支最低 39.7%（tag-engine）、Go 最低 55.7%（query-api）、Java 行最低 45.6%（infra-provider-private，已带理由进排除清单）。**并发现 baseline 系统性低报**（common-security 记 49 实测 67.3、query-api 记 32 实测 55.7），已按实测更新。**残余**：Py 目标 65 仅到 63（chunker）；「3 个绿周」是时间条件，故维持 PARTIAL | B6 | PARTIAL |
| B-7 | 资产收窄：karmada 域 + 5 个 enabled:false 骨架已迁出（`platform/` 40→36，骨架 9→4） | CI 107 作业/5h；"有 chart"被误读为"能用" | **已完成**：karmada 整域退役；llmops/ml-platform/llm-gateway(含 evaluation)/vector-engine/knowledge-engine 移入 `design/planned/b2c/`，逐轮清 umbrella/dependabot/compose/conftest/e2e/perf/k3s/告警/workflow 后六门禁全绿。**待决策**：master-data/data-standard/operations-api（umbrella `enabled:true`，已部署能力，搬走即功能退化）；industry-templates（9 套模板 chart 有 P-05 运行中门禁，搬走即删证据） | B2 | PARTIAL |
| B-8 | APISIX values 声明 5 插件，其中 3 个非官方名（`keycloak-oidc` / `circuit-breaker` / `audit-log`）且 0 条路由绑定 | 策略声明与生效不一致；接入启用列表可能启动失败 | **已修**：values 只留官方 2 项（limit-req / prometheus），三个非官方名删除；`check-apisix-plugins.py` 绿（声明 4 项、实际绑定 2 项）；limit-req 已绑全部非受限路由并有运行时 429 证据 | B1/B3 | DONE |
| B-9 | registry `DeploymentManager.mock_mode=True`：不启容器即标 running 并伪造 endpoint | 假闭环，最容易被演示误导 | 目录删除（已降级为规划） | B2 | OPEN |
| B-10 | 主树 `F:/Nexus/DataEngineBDP` 有 193 项已暂存改动，归属未定 | 工作成果有丢失风险；分支无法回归 main | 对账结论：暂存内容是 **origin/main 的同源快照**（工作区文件反而是旧 HEAD 版本），直接提交会在落后 210 提交的父节点上造准重复提交 ⇒ 已落为分支 `wip/staged-snapshot-20261214`（commit `a9543a9d`）；主树已 `git reset` 并回到 `feat/llmops-version-register-ui`，`git status --porcelain` = **0**；23 MB 构建产物 `release-go-binaries/` 移出至 `_trash/`（非仓库内容，可还原） | B1 | DONE |
| B-11 | 47 个孤儿 checkout + 4 个普通目录；677 个分支（远程 438 / 本地 239，300 已合并） | 仓库卫生崩坏；盲删有丢掉未提交成果的风险 | 已查明根因：`.git` 存 **Windows 绝对路径**，WSL 不可解析 ⇒ 真实 HEAD/index 随元数据删除而丢失，**无法确定基线**。实测"拿 origin/main 对账"生成 89k~103k 行补丁（全是历史漂移，非未提交改动）⇒ 该方案作废。改用**可回收归档**（整目录 mv 到 `_trash/worktrees-<日期>/`，同盘秒级、可 `--restore` 还原）：`scripts/hygiene/archive-orphan-worktrees.sh`。**尚未执行，47 个目录仍在原处** | B1 | PARTIAL |
| B-12 | 模块数五套口径（49/47/42/42/39）同时出现在对外文档 | 表述成本高，易被读成数字注水 | README 内模块数只出现 `verified_components` 一个值 | B0 | OPEN |
| B-13 | 对外文档 24 条无证据完成度断言（README/ROADMAP/component-maturity/环境验证状态） | 系统性高估完成度，审查方据此误判 | `check-completion-claims.py --ratchet` 违规数逐批下降至 0 | B0 | OPEN |
| B-14 | 台账曾为单文件 1.34 MB / 772 行，单条（#89）上万字不可操作 | 新人无法判断"今天卡在哪" | 拆为 blocking（≤20 项）+ archive；预算门禁 | B1 | DONE |
| B-15 | `docs/环境验证状态.md` 曾声称「MySQL→Iceberg→Spark→Doris→BI ✅已验证」 | 口径失真且无对应报告 | 已订正为 ⏳ 未验证并指向 E2E 报告 §5 | B1 | DONE |
| B-16 | GA 清单称「787+ E2E 用例 0 失败」，但仓库无生成该数字的清单或运行记录 | 数字不可复现 | 产出 E2E 清单 + 运行归档，或下调为实数 | B4 | OPEN |
| B-17 | 等保三级 / 密评 / 复测均为内部自评，无第三方报告 | 政企交付硬门槛；`releases/v2.0.0/ga-checklist.md` 1.3.1/1.3.2/1.3.4 全 △ | 第三方测评受理单或明确"不做"决策 | 长期 | OPEN |
| B-18 | `releases/*/upgrade-script.sh` 曾有 97 处变量被吞的坏件（台账 #76），现仅靠全仓 `bash -n` 兜底 | 发布物可能再次损坏且无人察觉 | `releases/*/upgrade-script.sh` 逐份 `bash -n` 进 CI required | B7 | OPEN |
| B-19 | 前端产物噪声：`frontend/*.log`、`vitest.config.ts.timestamp-*.mjs`、`test-results/`、根目录 10+ 未跟踪日志（`dbl.log` 8.4 MB 等） | 工作区观感差，误提交风险 | `ls *.log frontend/*.log` 为空 + `.gitignore` 覆盖 | B1 | PARTIAL |
| B-20 | 判据 c4（≤30 天运行记录）生效后 `verified=0`，与对外"23 组件真实可部署"落差 | 诚实但刺眼；需一次真实运行把头部组件转正 | `sql-gateway`/`encaps-layer`/`rule-engine` 任一转 verified | B4 | OPEN |