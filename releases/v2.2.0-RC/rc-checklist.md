# V2.2.0-RC 发布检查清单 (RC Checklist)

> 版本：RC-01 ｜ 日期：2026-12-26 ｜ 基线：V2.1.0-RC
> 事实源：本清单只登记**可核对**的证据（命令 / 运行号 / 提交号 / 资产计数）。
> 本清单最初作为 **Release Candidate** 证据；2027-01-02 主理人按 §10.2/§11 拍板
> 「选项 A + GA 放行（工程级口径）」，最终发布版本为 **2.2.0**（GA 发布说明见
> [`../v2.2.0/RELEASE-NOTES.md`](../v2.2.0/RELEASE-NOTES.md)）。本清单仍**不构成「项目安全」结论**
> （Mimosa 覆盖按选项 A 接受 partial + 独立扫描基线，见 §7.3）。
> 与 V2.1.0-RC 清单的差异：V2.2.0-RC 是安全/依赖治理 + 授权隔离收口版，
> 无 schema / API 不兼容变更项，故**未新增 upgrade-script.sh**；
> 升级路径走 Helm upgrade（镜像 tag 切换），真实升级演练待外部环境（见 §6.4）。

## 1. 版本基线检查

| 编号 | 检查项 | 标准 | 结果 | 备注 |
| --- | --- | --- | --- | --- |
| 1.1 | pom 版本统一 | 28 个 `pom.xml`（root `<version>` + 各模块 `<parent><version>`）均为 `2.2.0-RC` | ✅ | 实测 `find . -name pom.xml` = 28；`git grep -l '<version>2.2.0-RC</version>'` 命中 28 |
| 1.2 | frontend 版本统一 | `frontend/package.json`、`frontend/package-lock.json`、`frontend/finops-dashboard/package.json` 均为 `2.2.0-RC` | ✅ | 实测 5 处 `"version": "2.2.0-RC"`（package.json ×2、package-lock ×3） |
| 1.3 | 部署版本引用 | `deploy/local/values-local-core.yaml imageTag`、`deploy/local-up.sh`、`docker/docker-compose.core.yml` 注释、`README.md` 当前版本 | ✅ | 实测 `imageTag: v2.2.0-RC`；README 第 51 行「当前版本：2.2.0-RC（Release Candidate，2026-12-25）」 |
| 1.4 | 残留版本 | live manifests 无残留 `2.1.0-RC` 版本声明 | ✅ | `platform/**` 中 `2.1.0-RC` 残留 0 处（本次验收顺手订正 `platform/data-standard/Dockerfile`、`platform/master-data/Dockerfile` 两处注释）；`deploy/local/values-local-core.yaml:3` 保留的「继承 v2.1.0-RC 增补」为历史说明，非版本声明 |
| 1.5 | CHANGELOG | `CHANGELOG.md` 存在 `[2.2.0-RC] - 2026-12-25` 章节 | ✅ | Security / 授权 / CI 发布三类摘要齐全 |
| 1.6 | RELEASE-NOTES | `releases/v2.2.0-RC/RELEASE-NOTES.md` 存在 | ✅ | 52 行，含版本信息 / 本版重点 / 已知限制 |
| 1.7 | Git tag | `v2.2.0-RC` 指向 main 合并提交 `6e8856a6` | ✅ | 本地 `git rev-parse v2.2.0-RC^{}` = `6e8856a6f24b6cca36c522a015e2caf74e30a1a3`；远端 tag object `95dbe23994c547733e68fa38fc35a4a8599c6956`（由旧 `9a8a3522` 重指） |

## 2. CI/CD 流水线检查

| 编号 | 检查项 | 标准 | 结果 | 备注 |
| --- | --- | --- | --- | --- |
| 2.1 | main CI | `6e8856a6` 上 `ci.yml` 全绿 | ✅ | run `51793647542` conclusion=success |
| 2.2 | Release 流水线 | tag 触发 `release.yml` 全绿 | ✅ | run `51794395643` conclusion=success，10/10 job success（CI Gate / Build Frontend / Build Go Binaries / Build & Verify SKE / Build Python Packages / Package Helm Charts / Build Java Artifacts / Generate SBOM / Create GitHub Release / Release Summary） |
| 2.3 | 安全门禁 | Trivy / pip-audit / OWASP 在 CI 中无阻断 | ✅ | PR #1047 / #1059 合并前 required 上下文全 success；`open Dependabot alerts = 0`（API 实测，见 §7.1） |
| 2.4 | 代码分析 | CodeQL（java/go/python/javascript）| ✅ | 随 CI run `51793647542` success |
| 2.5 | 质量门 | Quality Gate success | ✅ | 随 CI / Release 周期 success（聚合 Security/CI/CodeQL/SonarQube） |
| 2.6 | K3s burn-in | nightly-e2e 的 `K3s Suite (burn-in)` 为 `continue-on-error` | ⏳ | 属非阻断观测腿，不阻塞 RC；不作为本清单判据 |

## 3. 发布资产检查

| 编号 | 检查项 | 标准 | 结果 | 备注 |
| --- | --- | --- | --- | --- |
| 3.1 | Release 存在性 | GitHub Release `v2.2.0-RC` 已发布、非 draft | ✅ | publishedAt `2026-12-25T13:54:19Z`；`isDraft=false`、`isPrerelease=true` |
| 3.2 | 资产数量 | 发布资产完整 | ✅ | 437 个资产 |
| 3.3 | 资产构成 | chart / jar / wheel / Go 二进制 / SBOM 齐备 | ✅ | 100 个 Helm chart tgz、33 个 JAR、11 个 wheel、12 个 Go 二进制、`sbom.cyclonedx.json` + `sbom.spdx.json` |
| 3.4 | 代表性资产可下载 | 抽查 4 个资产非空且格式合法 | ✅ | `dataenginebdp-umbrella-0.1.0.tgz`（275,154 B，含 `Chart.yaml`）、`sbom.spdx.json`（2,138,185 B，SPDX-2.3，1,024 packages）、`sq_llmops-0.1.0-py3-none-any.whl`（94,071 B，55 条目，含 llmops 与 mlflow-skinny 引用）、`bootstrap.sh`（5,621 B，Bash 脚本） |
| 3.5 | 生产/集成镜像口径 | 生产服务用 `mlflow-skinny`，集成 mlflow server 用完整 mlflow | ✅ | `platform/llmops/Dockerfile` `ARG INSTALL_MLFLOW_SERVER=0` 默认走 skinny；`tests/integration/docker-compose.yml` 的 mlflow 服务 `INSTALL_MLFLOW_SERVER=1` + 独立镜像 `shuqing/llmops-mlflow:0.1.0` |

## 4. 组件状态与门禁

| 编号 | 检查项 | 标准 | 结果 | 备注 |
| --- | --- | --- | --- | --- |
| 4.1 | 状态事实源 | `STATUS.yaml` 自洽、生成物一致 | ✅ | `scripts/gen-status.py --check`：OK（verified=13 / partial=20 / skeleton=5 / dormant=0 / planned=3） |
| 4.2 | 组件矩阵 | `releases/v2.2.0-RC/component-matrix.md` 与 `STATUS.yaml` 一致 | ✅ | 由 STATUS.yaml 派生（38 components + 3 planned = 41） |
| 4.3 | 豁免账漂移 | `scripts/check-dep-exemptions-drift.py` rc=0 | ✅ | 一致：豁免账 9 条、workflow `--ignore-vuln` 与仓内实际声明逐字对齐 |
| 4.4 | 版本运行时 | `scripts/check-versions.sh` 绿 | ✅ | Go 1.26 / Java 17 / Node 22 全部一致（该脚本检查运行时版本，不检查应用版本） |
| 4.5 | 完成度宣称 | `scripts/check-completion-claims.py` 无新增无证据断言 | ✅ | 扫描 6 份对外文档：违规 0 条（基线 0 条） |

## 5. 功能验收检查

| 编号 | 检查项 | 标准 | 结果 | 备注 |
| --- | --- | --- | --- | --- |
| 5.1 | E2E 主链路 | `scripts/e2e/run-chain.sh` 退出 0 且产出带时间戳报告 | ✅ | 2026-12-26 实测 `rc=0`，**6/6 段 PASS**（A 无 token 401 / B1 创建租户 201 / B2 读回命中 / C catalog 分页 / D sql-gateway 引擎 `['trino','doris']` / E SQL AST）；报告 `reports/e2e/chain-20261226-030859.md` |
| 5.2 | 单元/集成测试 | CI 各语言 Build & Test 腿全绿 | ✅ | 以 main CI run `51793647542` 为据（本清单未在本机重跑全量测试） |
| 5.3 | 授权隔离 | OAC 订阅管理面租户隔离 + asset-exchange 审批所有权门禁 | ✅ | 代码与测试随 PR #1043/#1042 合并入 main；`6e8856a6` 上 CI 全绿 |
| 5.4 | 前端构建 | Release 流水线 `Build Frontend` job | ✅ | run `51794395643` 中 success |

## 6. 部署验证检查

| 编号 | 检查项 | 标准 | 结果 | 备注 |
| --- | --- | --- | --- | --- |
| 6.1 | Helm Chart lint | umbrella chart `helm lint --strict` 通过 | ✅ | `helm lint design/deploy/charts/dataenginebdp-umbrella --strict`：1 chart linted, 0 failed（rc=0） |
| 6.2 | Chart 打包 | Release 流水线 `Package Helm Charts` job | ✅ | run `51794395643` success，产出 100 个 chart tgz |
| 6.3 | 核心子集渲染 | `helm template` 四环境（无 kind）成功 | ✅ | xinchuang / onprem / publiccloud / privatecloud 均渲染成功（核心子集 19 个资源） |
| 6.4 | Schema 校验 | `kubeconform -strict` 四环境 | ✅ | **三线证据（2026-12-31）**：① 本地 schema 镜像复验（raw.githubusercontent 仍被重置，改镜像代理下载 schema + 本地 HTTP 源）：四环境各 19 资源 **Valid 19 / Invalid 0 / Errors 0**（见 `docs/e2e/2026-12-31-k3s-deploy-smoke.md` §4）；② CI Local E2E Profile Render Check（helm template 四环境 + kubeconform -strict）在 RC tag 提交 `6e8856a6` run 51793647482 success；③ 同一 job 在 main `2fd218e1` run 52624690630 success |
| 6.5 | 真实集群部署 | k3s / kind 部署 + 冒烟 | ✅ | **三线证据（2026-12-31）**：① 本机 k3s v1.30.8（WSL docker 内，单节点）helm 部署核心 6 服务，6/6 Pod 1/1 Running，`scripts/smoke-test.sh` 全部 PASS（5 服务健康 + 非root + GHCR 镜像 + JWT 密钥 + 四环境渲染），见 `docs/e2e/2026-12-31-k3s-deploy-smoke.md`；② CI Kind Smoke Test 在 RC tag 提交 `6e8856a6` run 51793647482 success（kind + CI 内构建 6 镜像 + 部署 + smoke）；③ 同一 job 在 main `2fd218e1` run 52624690630 success。**边界**：本机 k3s 为 x86_64 单节点，不等同信创/公有云/私有云真机（四环境交付轴口径不变） |
| 6.6 | 升级脚本 | `releases/*/upgrade-script.sh` 语法 | ✅ | `bash -n releases/v2.1.0-RC/upgrade-script.sh` rc=0；本版未新增升级脚本（无 schema/API 不兼容变更，真实升级演练待外部环境） |

## 7. 安全合规检查

| 编号 | 检查项 | 标准 | 结果 | 备注 |
| --- | --- | --- | --- | --- |
| 7.1 | Dependabot 告警 | open 告警 = 0 | ✅ | API 实测 `state=open` count = 0；#123/#124/#126/#127 由 PR #1047 修复；#132–#147（jjwt-impl）按主理人签字 `tolerable_risk` dismiss 16/16 |
| 7.2 | 豁免账 | `docs/dependency-vuln-exemptions.yaml` 9 条且漂移门禁通过 | ✅ | `check-dep-exemptions-drift.py` rc=0；jjwt-impl 0.13.0 条目 expired_at 2027-01-31 |
| 7.3 | Mimosa 覆盖 | 完整安全审计 | ✅ | **2027-01-02 主理人拍板：选项 A（接受 partial + 独立扫描基线）**（`docs/mimosa-coverage-decision-memo-2026-12-31.md`）；2027-01-01 Mimosa 对 main 快照深扫 `scan-2027-01-01T22-02-57.604Z-7863fe6f6ca8`（105 findings partial，对比 12-15 基线 125 新增 6 条逐条核为误报）；Bandit 门禁 #1098 / nGQL 护栏 #1100 / chart 凭据 #1101 #1105 已入。**仍不宣称项目安全**。 |
| 7.4 | OWASP 报告 | Security 工作流产出 `java-depcheck-reports` | ✅ | 随 PR #1030 修复 `-Dodc.outputDirectory`，Security 工作流可产出 artifact |

## 8. 已知限制确认

| 编号 | 限制项 | 文档已披露 | 结果 | 备注 |
| --- | --- | --- | --- | --- |
| 8.1 | 发布边界：工程级 GA，非生产就绪/项目安全结论 | `releases/v2.2.0/RELEASE-NOTES.md` §3 | ✅ | 2027-01-02 GA（工程级口径）；`production_ready=[]`；B-21/B-22 为 GA 后补课；四环境真机轴仍 1/4 |
| 8.2 | jjwt-impl 0.13.0 上游无修复版，按 tolerable_risk 豁免 | `docs/dependency-vuln-exemptions.yaml` + `docs/security-vuln-triage.md` §5.4 | ✅ | |
| 8.3 | 原 7 条 open security issues（#1031–#1037）：上游无修复版或需 JDK 21 | 各自 issue + 豁免账 | ✅ | **2026-12-29/30 更新：#1031–#1037 已全部关闭**——#1031（JDK21+hive-jdbc 4.2.1 真修）/ #1032（Jetty websocket 传递排除）/ #1033+#1035（删未用 spark-core/sql 依赖）/ #1034（xmlschema-core 升级 + 上游阻塞豁免治理）/ #1037（swagger-ui 物理移除）/ #1036（parquet crypto 运行时物理剥离根治，PR #1084） |
| 8.4 | 组件状态以 `STATUS.yaml` / `docs/STATUS.generated.md` 为唯一事实源 | `RELEASE-NOTES.md` §3 | ✅ | |

## 9. E2E 主链路实测

> 执行命令：`bash scripts/e2e/run-chain.sh`（拉起 compose 测试栈 → 逐段 HTTP → down）。
> 判据：退出码 0 且产出带时间戳报告 `reports/e2e/chain-<stamp>.md`。

**2026-12-26 实测**：

- 执行：`PATH=/tmp/py3shim:$PATH bash scripts/e2e/run-chain.sh --only`（本机 `python3` 解析到缺 `encodings` 的运行时，首次执行报 `ModuleNotFoundError: No module named 'encodings'`；改用 `/e/dev-tools/python-3.14.3/python.exe` 的 shim 后重跑）——**环境性失败已排除，非产品失败**。
- 结果：`rc=0`，栈就绪耗时 2s，**6/6 段 PASS**：
  - A. encaps-layer 无 token → 401（733ms）
  - B1. encaps-layer 创建租户 → 201 id=1（5846ms）
  - B2. encaps-layer 读回该租户 → 200 命中=True（743ms）
  - C. catalog 列出数据库 → 200 分页=True（86ms）
  - D. sql-gateway 引擎清单 → 200 `['trino','doris']`（4314ms）
  - E. sql-gateway 解析 SQL → 200 AST=True（877ms）
- 报告：`reports/e2e/chain-20261226-030859.md`（含 24 个 compose 服务运行快照）。
- 判据达成：退出码 0 + 带时间戳报告 + 写→读回 + 跨 3 服务 + 鉴权拒绝优先。

## 10. 本地验证结果汇总

### 10.1 统计总览

| 状态 | 数量 | 占比 | 说明 |
| --- | --- | --- | --- |
| ✅ 通过 | 40 | 97.6% | 本地或 CI 已出结论（§1–§8 中标记 ✅ 的项目；6.4/6.5 于 2026-12-31 补齐三线证据后转 ✅） |
| ⏳ 待外部环境/决策 | 1 | 2.4% | 2.6（非阻断观测腿，不作为判据） |
| ❌ 失败 | 0 | 0.0% | 无判定失败项 |
| **合计可判定** | **41** | 100% | 第 1–8 节检查项 |

> 统计口径：§1–§8 的表格检查项中，✅=本地或 CI 已出结论；⏳=依赖外部环境/未执行/待决策。
> §5.1 E2E 主链路已完成实测并转 ✅（6/6）。
> 2026-12-31：6.4/6.5 转正（本地 k3s 部署+冒烟 + 本地 schema 镜像 kubeconform + CI 双提交证据，见 `docs/e2e/2026-12-31-k3s-deploy-smoke.md`）。

### 10.2 验证结论

- **阻断项：0**（无 ❌）。
- **环境受阻项：0**（原 2 项已于 2026-12-31 收口：kubeconform 走本地 schema 镜像 + CI 证据；真实集群部署走本机 k3s + CI kind-smoke 双提交证据）。
- **待决策项：0**（7.3 已由主理人于 2027-01-02 拍板选项 A 闭环）。
- **已完成实测**：E2E 主链路 6/6 PASS（`reports/e2e/chain-20261226-030859.md`）；k3s 部署 + 冒烟全 PASS（`docs/e2e/2026-12-31-k3s-deploy-smoke.md`）。
- **建议**：RC 候选通过；**2027-01-02 主理人已拍板：选项 A + GA 放行（工程级口径）**。原「先完成真实集群部署/升级演练与 Mimosa 完整审计（或等效独立扫描）后再转 GA」的两个前置中，真实集群部署已收口（本机 k3s，边界见 6.5）；Mimosa 口径按决策 memo 三选一后即闭环（选项 A 无额外工作量）。**仍待外部环境**：四环境真机交付轴（B-22，与 GA 签字独立评估）。

## 11. 签字确认

| 角色 | 签字 | 日期 | 备注 |
| --- | --- | --- | --- |
| 主理人 | Levango7 | 2027-01-02 | 「那就做啊，确定是在不能做的更好再放行」（工程级口径 GA 放行；签字见 memory/对话） |
| 架构负责人 | —（单维护者仓库；同主理人） | 2027-01-02 | 见上 |
| 开发负责人 | —（同主理人） | 2027-01-02 | 见上 |
| 测试负责人 | —（同主理人） | 2027-01-02 | 见上 |
| 安全负责人 | —（同主理人） | 2027-01-02 | 见上 |
| 发布工程师 | —（同主理人） | 2027-01-02 | 见上 |
| 产品负责人 | —（同主理人） | 2027-01-02 | 见上 |

## 12. GA 发布补记（2027-01-02）

- 最终版本统一为 **2.2.0**（28 个 `pom.xml` / frontend manifests / deploy imageTag；PR #1106，merge `9d6612ca`）。
- tag `v2.2.0` → `9d6612ca056c54ee0b85be8a1fb457f353fefcaa`；GitHub Release `v2.2.0` 已发布（非 draft、非 prerelease；publishedAt `2027-01-02T00:40:32Z`，430 个资产）。RC tag/release `v2.2.0-RC`（2026-12-25，437 个资产）保持不变。
- 发布口径：工程级 GA（选项 A + 独立扫描基线）；`production_ready` 仍为空（0 个），不构成生产就绪或项目安全结论。B-21（CI 真实 LLM 上游）与 B-22（四环境真机）继续在 [blocking.md](../../docs/ledger/blocking.md) 跟踪，不因 GA 签字自动关闭。
- 详细说明见 [`../v2.2.0/RELEASE-NOTES.md`](../v2.2.0/RELEASE-NOTES.md)。
