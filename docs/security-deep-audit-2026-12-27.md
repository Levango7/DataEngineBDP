# 独立深度审计补充报告（2026-12-27）

> 目的：在 Mimosa 深扫覆盖 `partial / inconclusive` 的边界内，补一层**独立工具**证据。
> **边界**：本报告是补充证据，不替代 Mimosa 完整审计，**不构成「项目安全」结论**。

## 1. 执行摘要

| 工具 | 范围 | 规则/规模 | 结果 |
| --- | --- | --- | --- |
| Semgrep（p/security-audit + p/owasp-top-ten + p/secrets） | `platform/` + `frontend/src/` | 531 rules / 2298 targets / ~99.9% parsed | **3 findings**（全部 K8s `allowPrivilegeEscalation` 缺失），本 PR 已修复并复扫 **0 findings** |
| Gitleaks（本地 `--no-git`） | 全仓工作树 | ~33.34 MB | **no leaks found** |
| CI 既有扫描 | PR #1063 | CodeQL / Semgrep OSS / Semgrep SAST / OWASP / Trivy / pip-audit / ZAP / Gitleaks | pass（以 CI 结论为准） |

## 2. Semgrep 发现与修复

| # | 文件 | 规则 | 修复 |
| --- | --- | --- | --- |
| 1 | `platform/finops/exporters/network-exporter-deployment.yaml:25` | `yaml.kubernetes.security.allow-privilege-escalation-no-securitycontext` | 容器级 `securityContext`：`allowPrivilegeEscalation: false`、`runAsNonRoot: true`、`runAsUser/Group: 65534`、`capabilities.drop: [ALL]` |
| 2 | `platform/minio-incluster.yaml:50` | 同上 | 容器级 `securityContext`：`allowPrivilegeEscalation: false`、`capabilities.drop: [ALL]`（pod 级 `runAsUser/Group/fsGroup: 10001` 保留） |
| 3 | `platform/minio-incluster.yaml:111` | 同上 | Job 容器 `securityContext`：`allowPrivilegeEscalation: false`、`capabilities.drop: [ALL]` |

复扫命令：`semgrep --config p/security-audit --config p/owasp-top-ten --config p/secrets --json -o /tmp/semgrep-recheck.json platform/finops/exporters/network-exporter-deployment.yaml platform/minio-incluster.yaml` ⇒ **Ran 65 rules on 2 files: 0 findings**。

## 3. 残留边界

- Semgrep 是静态模式匹配，不做数据流/上下文建模；0 findings 不等于无漏洞。
- 本轮只覆盖 `platform/` 与 `frontend/src/` 的文件型扫描；`design/`、`tests/`、`scripts/` 未纳入本轮 Semgrep 范围。
- Mimosa 深扫的 26 条 business-logic 候选中除已修审计读端点外仍为 inconclusive（引擎覆盖边界）。
- 7 条上游阻塞 CVE（#1031–#1037）仍 open，按 `docs/security-assurance-2026-12-26.md` §2 管理。

## 4. 结论

- 独立工具层证据补强：Semgrep 3 findings 已修 + 复扫 0；Gitleaks 0；CI 扫描 pass。
- **仍不可宣称项目安全**：Mimosa 覆盖 partial/inconclusive，且 7 条上游阻塞 CVE 未修复。
