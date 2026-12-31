# Mimosa 覆盖口径决策备忘（Decision Memo）

> 日期：2026-12-31 ｜ 状态：**待主理人三选一**（§4）｜ 关联：[rc-checklist §7.3](../releases/v2.2.0-RC/rc-checklist.md)、[security-assurance-2026-12-26](security-assurance-2026-12-26.md)、[security-deep-audit-2026-12-27](security-deep-audit-2026-12-27.md)

## 0. 一句话结论

Mimosa 深扫的 `partial / inconclusive` 是**这一版引擎的覆盖边界**（同版重跑结论不变），不是项目配置问题；受影响面已有仓内等效独立扫描覆盖。**是否接受「partial + 独立扫描基线」作为 GA 前置条件 7.3 的满足口径，是主理人的三项裁决之一**——rc-checklist §7.3 原文允许「Mimosa 完整审计**（或等效独立扫描）**」。

## 1. partial 的确切含义（量化）

| 维度 | 状态 | 缺口影响 |
|------|------|----------|
| `project_model` | partial（`python_ast_unavailable`） | 引擎未建成完整 Python AST 模型 ⇒ 对 Python 代码的业务逻辑推断（如审计读写端点的数据流）不可用 |
| `library_source` | partial（`library_source_unavailable`） | 引擎拿不到第三方库源码 ⇒ 无法判断库调用面的可达性/污点传播 |
| `callgraph` | partial（`callgraph_fact_partial`） | 调用图只有部分事实 ⇒ 跨模块/跨语言的调用链完整性不足 |

三者都是**引擎能力边界**：同一版本引擎对任意仓库重扫，结论仍为 partial（2026-12 多轮实测）；不是本仓配置、路径或代码结构造成，仓内无可消除项。

**实际产出仍被使用**：2026-12-15 深扫（scan-2026-12-15T02-24-55.451Z）解析 2723 文件、产出 125 条候选，其中 26 条 business-logic 候选已逐条人工复核（1 条真缺口=asset-exchange 审计读端点跨租户 IDOR，PR #1015 修复；2026-12-21 二轮 26 条复核再修 2 条真缺口，PR #1042）——partial 的「已产出部分」已消费完毕。

## 2. 受影响面的等效独立覆盖（已落地，零新增成本）

| 面 | 等效工具 | 证据 |
|----|----------|------|
| 密钥泄漏 | Gitleaks `--no-git` 全仓工作树 | no leaks（~33.34 MB） |
| 静态安全模式 | Semgrep p/security-audit + p/owasp-top-ten + p/secrets，531 rules / 2298 targets | 3 findings 全修 + 复扫 0 |
| 语义级 SAST | CodeQL（java/go/python/javascript，CI required） | 每 PR 必跑 |
| 依赖 CVE | OWASP dependency-check（CVSS≥7 阻断）+ Trivy FS/Image + pip-audit + govulncheck | CI 常态；2026-12 全部上游阻塞项已溯源真修或豁免登记（#1031–#1037 关闭） |
| 运行时 Web 面 | ZAP 基线 | CI security 工作流 |
| 业务逻辑授权 | 人工逐条复核（Mimosa 候选 26+26 条两轮 + OAC 订阅面 PR #1043） | docs/MIMOSA-FINDINGS-TRIAGE-2026-12-16.md |

**边界（如实写明）**：Semgrep 是静态模式匹配，0 findings 不等于无漏洞；独立扫描未覆盖 `design/`、`tests/`、`scripts/` 的文件型扫描；无第三方渗透测试报告。故即便选 §4-A，也**不构成「项目安全」宣称**——该口径长期有效。

## 3. 为什么引擎侧没有第四条路

- **升级/更换 Mimosa 引擎**：可行性未知（厂商能力边界），升级后仍不保证 `completeness=full`；需要工具链验证周期。
- **自建补齐三类 partial 事实**：等于自研一个完整 AST + 库源码解析 + 全调用图引擎，成本远超本项目体量，不现实。
- **什么都不做**：rc-checklist 7.3 停留在 ⏳，GA 无限期挂起——这正是本 memo 要消除的状态。

## 4. 三选项（请主理人勾选其一）

| 选项 | 内容 | 成本 | 风险 | 满足 7.3？ |
|------|------|------|------|-----------|
| **A（推荐）** | 接受「Mimosa partial + §2 独立扫描基线」口径；7.3 记为 ✅（等效独立扫描），Mimosa 完整覆盖作为**长期项**跟踪 | 0（材料已齐，本 memo 即证据） | 安全宣称仍受限（§2 边界）——与现状一致，不新增风险 | 是（按原文「或等效独立扫描」） |
| B | 升级/更换 Mimosa 引擎后重扫，拿到非 partial 结论再谈 GA | 引擎评估+采购+验证周期，不可预估 | 升级后可能仍 partial；GA 期间不可控 | 待重扫结果 |
| C | 立项第三方渗透测试/独立审计，以其报告替代 | 外部费用+排期 | 报告质量依赖乙方 | 是（更强证据） |

## 5. 决策后的动作（选 A 时）

1. `releases/v2.2.0-RC/rc-checklist.md` §7.3：⏳ → ✅，备注引用本 memo + §2 表；
2. GA 签字仍按既有流程：rc-checklist §10「GA 需主理人签字」不变；
3. 「不宣称项目安全」口径**不因本决策改变**（security-assurance 文档的边界声明继续有效）。
