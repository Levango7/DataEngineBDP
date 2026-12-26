# 已知失败与待决项（索引）

> **本文件自 2026-12-14（B1 批次）起降级为索引，不再承载正文。**
>
> 历史原因：本文件曾是单文件 772 行 / **1.34 MB** 的台账，单条登记（#89）上万字、含多轮
> "本段不改既有正文，仅追加订正"的叠加结构。它证明了团队的自省能力，但也使"今天到底
> 哪几件事在阻塞交付"无法被阅读。B1 按预算化原则拆分为三层。
>
> 2026-12-18 合并 main：main 在旧正文上的增量修改（#69/#72 等）不再并入本索引
> （旧正文只读归档 + git 历史）；追溯见 merge 的 main 侧提交 `ae571033`。

## 三层结构

| 层 | 位置 | 用途 | 预算 |
|---|---|---|---|
| **阻塞层** | [`docs/ledger/blocking.md`](ledger/blocking.md) | **仅当前未决项**，一行一项，带 Owner、可证伪出口与复核日期 | **≤20 项，每项 ≤500 字符**（`scripts/check-ledger-budget.py` 强制） |
| **归档层** | [`docs/ledger/archive/2026-12-KNOWN-FAILURES-full.md`](ledger/archive/2026-12-KNOWN-FAILURES-full.md) | 历史全量正文（772 行原样保留，只读，不再追加订正段） | 无限制 |
| **基线层** | [`docs/ledger/claims-baseline.json`](ledger/claims-baseline.json) | 无证据完成度断言的棘轮基线 | 只允许下降 |

## 使用约定

1. **新增问题**：先进 `blocking.md`（若未超预算），否则必须**同时**关掉一项旧的或降级进归档。
2. **关闭问题**：**立即移入归档**（`docs/ledger/archive/YYYY-MM-DD-*.md`，新表头链接该文件）—— 当前表不再保留 DONE；`blocking.md` 中出现 DONE 即门禁红。2026-12-26 关闭的 B-1..B-20 已归档到 [`ledger/archive/2026-12-26-blocking-done-B1-B20.md`](ledger/archive/2026-12-26-blocking-done-B1-B20.md)。
3. **不再追加订正段**：历史正文一字不改；新事实写进 `blocking.md` 的新行，或写进对应 PR 描述。
4. **预算与未决门禁**：`python3 scripts/check-ledger-budget.py` 在 CI 中执行；超预算、缺少 Owner/可证伪出口/复核日期、复核日期已过期、状态非法或出现 DONE 均红。

## 与历史编号的对应

归档层保留了旧编号（`#1` ~ `#142`，含 `1b/1c/1d` 子行）。`blocking.md` 使用新编号（`B-1` ~ `B-20`），
**两者不一一对应**：新行是"当前阻塞"，旧行是"历史登记"。若需追溯某条旧编号的现状，
在归档层按 `#<编号>` 搜索即可；需要在新层表达时，在 `blocking.md` 的说明里写 `(旧 #<编号>)`。

## 机器读者

- `scripts/check-ledger-budget.py` —— 预算校验
- `scripts/check-completion-claims.py --ratchet` —— 无证据断言棘轮
- `scripts/gen-status.py --check` —— 组件状态一致性

## 其它安全记录

- [`docs/security/2026-12-20-owasp-dc-residual-risks.md`](security/2026-12-20-owasp-dc-residual-risks.md) —— OWASP Dependency-Check 豁免与残留风险（2026-12-18→20 批次；7 项接受风险 + CPE 误报清单 + 解锁条件）
