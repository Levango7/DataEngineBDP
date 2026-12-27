# 安全保证盘点（2026-12-26）

> 目的：把 v2.2.0-RC 发布后仍可能被问到的「到底安不安全」收敛到一份可核对清单。
> **边界**：本文是证据盘点与残留风险登记，**不构成「项目安全」结论**。Mimosa 深扫覆盖仍为 `partial` / `inconclusive`，且 7 条上游无修复版 CVE 仍以豁免/缓解形式存在。

## 1. 扫描证据清单（以 PR #1060 CI 结论为最近证据）

| 层 | 工具 / 工作流 | 最近结论 | 覆盖与局限 |
| --- | --- | --- | --- |
| 代码 SAST（Java/Go/Python/JS） | CodeQL（Analyze ×4）、Semgrep OSS、Semgrep SAST Scan | pass | 覆盖 4 语言；静态分析不等同运行时安全 |
| Go 专项 | Go Security Lint（golangci-lint）、Go Vulnerability Check（govulncheck） | pass | Go 模块依赖面 |
| 依赖 SCA | Java OWASP Dependency-Check、Trivy FS Scan、Trivy Image Vulnerability Scan、Trivy Vulnerability Scan、Python pip-audit、Dependency Review | pass | OWASP 含 7 条 suppression（R1–R7，见 §2）；Trivy 镜像基座另有 `docs/trivy-image-ignore.yaml` |
| 密钥 | Gitleaks Scan | pass | 扫描提交历史与工作树 |
| 独立静态扫描 | Semgrep（p/security-audit + p/owasp-top-ten + p/secrets） | 3 findings → 修复后复扫 0 | 2026-12-27 本地补跑 531 rules / 2298 targets；3 条 K8s `allowPrivilegeEscalation` 缺失已修（见 `docs/security-deep-audit-2026-12-27.md`） |
| 本地密钥扫描 | Gitleaks `--no-git` | no leaks found | ~33.34 MB 工作树扫描 |
| 运行时/DAST | ZAP DAST Scan | pass | 覆盖被测端点，不等于全量渗透测试 |
| 深度审计 | Mimosa 深扫（`scan-2026-12-15T02-24-55.451Z-5df5120477b8`） | `completeness=partial` / `runStatus=inconclusive` | 解析 2723 文件、125 候选；26 条 business-logic 已逐条复核（1 条真缺口已修），其余为误报/接受/inconclusive |
| 告警面 | Dependabot alerts | open = 0（API 实测） | 仅反映 GitHub Advisory 已知告警，不等于无漏洞 |

## 2. 残留安全风险（已登记，2026-12-26 上游复核）

| Issue | 包 / CVE | 严重度 | 上游状态（2026-12-26 Maven Central 复核） | 当前处置 | 解锁条件 |
| --- | --- | --- | --- | --- | --- |
| #1031 | hive-jdbc 4.0.0 / CVE-2026-53561 | 7.4 HIGH | 最新 4.2.1；修复版需 JDK 21（class file 65） | **已修复并关闭**（2026-12-28）：全仓 JDK 17→21 + `hive-jdbc.version` 4.0.0→**4.2.1**，CVE-2026-53561 豁免已删除；CI 9/9 required success；本地 Temurin 21.0.13.1 metadata-collector 62/62 PASS | 已闭环 |
| #1032 | Jetty websocket 9.4.58 / CVE-2026-2332、CVE-2026-10050、CVE-2026-5795 | 9.1/8.7/7.4 | 9.4 线最新仍 9.4.58；9.4.60/9.4.63 未发布 | **已修复并关闭**（2026-12-28）：metadata-collector 排除 hadoop-yarn-client 传递的 websocket-client/common/api，源码无消费方，`dependency:tree` 零命中，62/62 测试 PASS | 保留 R2 suppression 作扫描器兜底；hadoop-yarn-client 升 Jetty 12 后可删排除 |
| #1033 | hadoop-client-runtime 3.4.2 shade / jackson 2.12.7.1、jetty 9.4.57、jline 3.9.0 | 多条 | 最新 3.5.0 仍 shade 旧库（jackson 2.18.6 < 2.18.8） | R3 suppression | 上游更新 shade，或换坐标/排除链 |
| #1034 | spark-core 3.5.9 shade / jetty 9.4.58、guava 14.0.1 | 多条 | 最新 3.5.10 仍相同 shade（已试） | R4 suppression | Spark 新版本更新 shade |
| #1035 | Spark / CVE-2018-17190 | 9.8 CRITICAL | NVD 标 all versions，无修复版 | R5 接受 | Spark 官方 ACL/修复，或补网络隔离评估 |
| #1036 | Parquet / CVE-2026-73334 | — | 最新 1.18.2 仍受影响（1.12.2+ 无上限） | R6 suppression + **可达性证据**：全仓 grep `org.apache.parquet.crypto`/`parquet.crypto.keytools` 零命中，受影响代码路径不可达 | Apache Parquet 发修复版 |
| #1037 | swagger-ui 5.36.0 内嵌 DOMPurify 3.4.17 / CVE-2026-144292 | 10.0 CRITICAL | swagger-ui 最新 5.36.0 仍带 3.4.17 | R7 suppression + prod profile 关闭 springdoc.api-docs/swagger-ui（`SpringdocProdDisabledIT` 三类断言守护） | swagger-ui 新版本带 DOMPurify 3.5.0+ |
| — | jjwt-impl 0.13.0 / GHSA-j78m-9g88-c867 | HIGH | Maven Central 最新仍 0.13.0 | 主理人签字 `tolerable_risk` dismiss 16 条 + 豁免账（expired_at 2027-01-31） | jjwt 上游发修复版 |

## 3. 为什么不能宣称「项目安全」

1. **Mimosa 覆盖不完整**：`coverage.json` 显示 `completeness=partial`、`runStatus=inconclusive`（threatModel / findingDiscovery partial）；26 条 business-logic 候选中除已修审计读端点外均为 inconclusive。
2. **5 条上游阻塞 CVE 仍在豁免**：#1033/#1034/#1035/#1036/#1037 是「有缓解 + 有解锁条件」的接受风险；#1031（JDK 21 + hive-jdbc 4.2.1）与 #1032（排除无消费方 websocket 三件套）已于 2026-12-28 真修关闭。
3. **无第三方渗透测试报告**：本仓安全结论来自 CI 扫描 + 内部分诊，未见外部独立评估。
4. **运行时缓解未全部真机验证**：prod profile 关闭 swagger 端点、Spark Standalone 仅内网等是配置层缓解，未在真实生产环境逐项验证。

## 4. 后续动作

- 上游监控：Jetty 9.4.60/9.4.63、swagger-ui 带 DOMPurify 3.5.0+、Spark shade 更新、Parquet 修复版、jjwt 修复版发布即升级并删除对应豁免。
- GA 前建议：真实集群部署 + 升级演练（本轮 RC 验收未跑真实集群）。
- 如需更强保证：引入独立 SAST/渗透测试（第三方），或升级 Mimosa 引擎后重扫完整审计。

## 5. 结论

- **可交付**：v2.2.0-RC 的 CI 安全门禁（CodeQL / Semgrep / OWASP / Trivy / pip-audit / Gitleaks / ZAP）全绿，Dependabot open = 0，E2E 主链路 6/6 PASS。
- **不可宣称**：项目安全。残留风险逐条登记在 §2，Mimosa 覆盖 partial/inconclusive。
- **GA 决定**：需主理人签字；签字前可先完成真实集群验收。
