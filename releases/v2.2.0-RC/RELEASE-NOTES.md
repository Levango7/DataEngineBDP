# 数据引擎大数据平台 V2.2.0-RC 发布说明

> 发布日期：2026-12-25　|　版本类型：**Release Candidate（候选版本）**
> 仓库地址：https://github.com/Levango7/DataEngineBDP

---

## 1. 版本信息

| 项目 | 内容 |
| --- | --- |
| 产品名称 | 数据引擎大数据平台（DataEngineBDP） |
| 版本号 | V2.2.0-RC |
| 基线版本 | V2.1.0-RC |
| 发布日期 | 2026-12-25 |
| 版本类型 | Release Candidate（候选版本，非 GA） |
| 对应 tag | `v2.2.0-RC` |

---

## 2. 本版重点

### 安全与依赖治理

- Tomcat 11.0.25 → 11.0.29（CVE-2026-118028，CRITICAL）
- Spring Boot 4.1.1 → 4.1.4（CVE-2026-59414）
- axios 1.20.0 → 1.23.0（CVE-2026-139876）
- kafka-clients 3.9.2 → 4.2.2（CVE-2026-111108 / CVE-2026-111115，CRITICAL）
- postcss-selector-parser 6.1.5/7.1.6 → 6.1.6/7.2.1（CVE-2026-144684）
- business-portal / ml-platform / llmops 改用 `mlflow-skinny==3.18.0`（仅客户端 API），去掉完整 `mlflow` 的 `matplotlib → pillow` 传递闭包（CVE-2026-137940）；集成测试的 mlflow tracking server 单独以 `INSTALL_MLFLOW_SERVER=1` 构建完整 `mlflow==3.18.0`
- jjwt-impl 0.13.0 上游无修复版：按主理人签字 `tolerable_risk` 登记豁免并 dismissing Dependabot 告警（GHSA-j78m-9g88-c867），待上游发布修复版后升级
- OWASP Dependency-Check 报告输出路径修正（`-Dodc.outputDirectory`），Security 工作流可产出 `java-depcheck-reports` artifact

### 授权与隔离加固

- open-api-catalog 订阅管理面：`GET /subscriptions` 非 admin 强制本租户、`GET /subscriptions/{id}` 仅订阅方/提供方租户/admin 可见、`GET /apis/{id}/subscribers` 仅提供方/admin、`POST /apis/{id}/subscribe` 的 `subscriberTenantId` 绑定 JWT 租户
- asset-exchange `approve_subscription` 增加 `require_asset_owner`；open-api-catalog `approve/suspend/resume/revoke` 增加 `_require_subscription_manager`（提供方租户或 admin）
- Mimosa 26 条 business-logic 候选逐条复核结论落盘 `docs/MIMOSA-FINDINGS-TRIAGE-2026-12-16.md`

### CI / 发布链路

- `release.yml` 三处构建缺陷修复（Java reactor 聚合构建 / Go 主包定位 / SBOM artifact 命名），新增 `workflow_dispatch` `dry_run` 输入，dry-run 实际产出全部构建制品
- ml-platform / llmops / vector-engine 按 B0 判据升 `verified`（以 `STATUS.yaml` 为唯一事实源）
- `check-dep-exemptions-drift.py` 依赖豁免账漂移门禁持续运行

---

## 3. 已知限制与边界

- 本版本为 **Release Candidate**，非 GA；不构成"项目安全"结论（Mimosa 覆盖仍为 partial / inconclusive）。
- 上游无修复版的依赖告警（如 jjwt-impl 0.13.0）记录于 `docs/dependency-vuln-exemptions.yaml`，到期复核。
- 其余组件状态与限制以 `STATUS.yaml`、`docs/KNOWN-FAILURES.md` 与 `docs/component-maturity.md` 为准。
