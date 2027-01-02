# 第三方审计前材料包（2027-01-02）

> 目的：GA 后补课项「第三方审计（客户场景触发）」的**前置材料**——外部审计机构/客户安全评估开始时可直接发。
> 本文件**不是审计报告**，也不构成「项目安全」结论；只是把已公开的证据与边界整理成一份可核对的入口。
> 触发条件：出现客户/采购/投标要求的第三方安全评估时启动（需外部预算、合同与供应商——不由仓库侧自行发起）。

## 1. 审计对象与版本

| 项 | 值 |
| --- | --- |
| 仓库 | `Levango7/DataEngineBDP`（私有） |
| 版本 | `v2.2.0` GA（tag `v2.2.0` → commit `9d6612ca`，2027-01-02；Release 430 资产，`isPrerelease=false`） |
| 代码规模 | 后端非测试源码 ~22 万行（Java / Go / Python）+ 前端 `src` ~6 万行（数字见 README，口径 `scripts/count-source-lines.py`） |
| 组件清单 / 状态 | `STATUS.yaml`（唯一事实源）→ 生成物 `docs/STATUS.generated.md`（verified 13 / partial 20 / skeleton 5 / planned 3） |
| 生产就绪口径 | `docs/PRODUCTION-READINESS.md`（PR-1）；当前 `production_ready: []`（见 `docs/production-readiness-gap-2027-01-02.md`） |

## 2. 建议的审计范围

- **在范围（建议）**：`platform/**` 全部源码；部署 Chart（`design/deploy/charts/**`）；CI/CD 工作流（`.github/workflows/**`）与安全门禁脚本（`scripts/check-*.py`）
- **不在范围（建议）**：`design/planned/**` 规划件；`tests/**` 夹具；文档 / 发布归档（`releases/**`）
- **环境**：静态代码审计 + CI 门禁证据复核；如需要动态/集群审计，见 §5 的外部前置

## 3. 证据索引（可直接核对）

| 主题 | 入口 |
| --- | --- |
| 安全保证盘点 | `docs/security-assurance-2026-12-26.md`（扫描证据清单 + 残留风险） |
| 独立深扫 | `docs/security-deep-audit-2026-12-27.md`（Semgrep 531 规则 / 2298 目标，修复后复扫 0；Gitleaks 无泄露） |
| Mimosa 深扫 | `docs/mimosa-coverage-decision-memo-2026-12-31.md`（partial 三维边界 + 选项 A 口径）+ 2027-01-01 深扫 `scan-2027-01-01T22-02-57.604Z-7863fe6f6ca8`（105 findings，partial；新增 6 条全误报） |
| 漏洞豁免账 | `docs/dependency-vuln-exemptions.yaml`（豁免条目 + 到期日）；`docs/security-vuln-triage.md` |
| CI 安全门禁 | `.github/workflows/ci.yml` / `security.yml` / `codeql.yml`：CodeQL 4 语言、Semgrep、Trivy（FS/镜像）、pip-audit、OWASP Dependency-Check、Gitleaks、Bandit Python SAST（#1098） |
| 授权/租户隔离 | PR #1100（nGQL 只读护栏）、#1101（chart 凭据）、#1105（milvus auth）；`docs/e2e/` 相关验证报告 |
| 供应链 | `docs/trivy-image-watermark.yaml` / `docs/trivy-image-ignore.yaml`、SBOM（release 资产 `sbom.cyclonedx.json` / `sbom.spdx.json`） |
| 发布门禁与证据 | `releases/v2.2.0-RC/rc-checklist.md`（40/41，另 1 项为非阻断观测腿）、release run `53219203013`（10/10 success） |
| 灾备演练 | `docs/e2e/2027-01-02-dr-real-postgres-backup-restore.md`（kind + PG16 的 backup→restore→校验）；`docs/e2e/2026-12-29-dr-drill-evidence-boundary.md`（边界） |
| 缺陷/风险登记 | `docs/ledger/blocking.md`（B-21 / B-22）、`docs/KNOWN-FAILURES.md`、`docs/dependency-vuln-exemptions.yaml` |

## 4. 已知边界（审计前须如实披露）

1. **Mimosa 覆盖 partial**：`project_model/python_ast_unavailable`、`library_source_unavailable`、`callgraph_fact_partial`
   —— 这是引擎 1.0.4 的覆盖边界（同版重跑不变），**不能宣称「完整审计通过」**；口径按决策 memo 选项 A（接受 partial + 独立扫描基线）。
2. **`production_ready` 为空**：13 个 `verified` 只达 B0；PR-1 七门槛未做（缺 SLO/压测、组件级 HA、迁移回滚、runbook、组件级威胁模型）——见
   `docs/production-readiness-gap-2027-01-02.md`。
3. **上游依赖豁免**：`docs/dependency-vuln-exemptions.yaml` 中登记的条目（如 jjwt-impl 0.13.0 按主理人 tolerable_risk 签字）。
4. **B-21**：llm-gateway 缺 CI 可达的真实上游（GA 后已备 CI 接线 #1108，需 Secret 才真跑）。
5. **B-22**：四环境真机交付轴 1/4（真机硬件依赖外部资源）。
6. **无正式威胁模型文档**（仅安全盘点 + Mimosa 结果）——建议审计机构以 STRIDE 或同行评审方式补；
   无 `docs/runbooks/`（组件 Runbook 缺失，见 gap 文档 P6）。
7. **非宣称**：本仓任何文档都不构成「项目安全」保证；README 明确「CI 通过 ≠ 人工逐行审查」。

## 5. 审计前的待决/外部前置

- 供应商、预算、合同（客户/采购侧完成）；
- 若需动态审计/集群环境：四环境真机（B-22 外部资源）；
- 若需看完整 Mimosa 审计：Mimosa 引擎升级（选项 B，未选）。
- 提供方联系人与材料授权：主理人（Levango7）。

## 6. 建议的审计工作包（供报价/计划参考）

1. 静态审计：`platform/**` Java/Go/Python 源码 + 部署 Chart + CI 工作流；
2. 安全门禁复核：抽样核对 CodeQL/Semgrep/Trivy/Bandit 结论与豁免账；
3. 授权/租户隔离专项：knowledge-engine nGQL 护栏、OAC 订阅面、asset-exchange 审批门禁、chart 凭据卫生；
4. 数据面：PostgreSQL 备份恢复演练（2027-01-02）的复核；
5. 报告：Findings（Critical/High/Medium/Low）+ 修复建议 + 复核结论。
