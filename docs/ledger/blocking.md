# 阻塞项（当前未决）

> **预算：≤20 项，每项 ≤500 字符**（`scripts/check-ledger-budget.py` 强制）。
> **这里只放当前未决项**；关闭项立即移入 `archive/`，不再以 DONE 留在本表。
> 每项必须有 Owner、可证伪出口、复核日期；`复核日期 < 今天` 或状态非法即 CI 红。
> 历史已关闭 B-1..B-20 见 [`archive/2026-12-26-blocking-done-B1-B20.md`](archive/2026-12-26-blocking-done-B1-B20.md)。
> 最后复核：**2026-12-26**。

| # | 阻塞项 | 阻塞什么 | 出口（可证伪） | Owner | 复核日期 | 状态 |
|---|---|---|---|---|---|---|
| B-21 | **llm-gateway c2 缺 CI 可达的真实上游**：本地真 model 通过，但 GitHub-hosted CI 无 Secret、不能访问本机网关；llm-gateway 仍为 skeleton | nl2sql / ai-assistant / knowledge-engine 的真实 LLM 链无法闭环，AI 能力只能按 mock 宣传 | 注入 GitHub Actions Secret 或自托管 runner 的 OpenAI 兼容上游，`test_llm_gateway_real.py` 在 required CI job 非 skip 通过；否则保持 skeleton | 主理人（凭据/runner） | 2027-01-09 | WAITING-EXTERNAL |
| B-22 | **四环境交付验证仅 1/4**：仅本地数据中心有真实验证，信创/公有云/私有云的硬件、KMS/TLCP、云账号依赖外部资源 | 对外“四环境零改动”无真机证据 | 其余三环境各提交真机报告且启动/冒烟/停止退出 0；不可达项写清除外；未满足前只声明已验证的环境 | 交付线/主理人 | 2027-01-31 | OPEN |
| B-23 | **API 契约 291 匹配 / 8 未匹配**：无 owner、无处置、无到期豁免 | 前后端接口契约仍有缺口，`gen-api-contract --check` 返回 1 被当作常态 | 8 条逐条补后端/补前端/标为非契约/带 owner+到期日豁免；`docs/api-contract.md` 未匹配项有可校验 disposition 并归零 | BDP 治理线 | 2027-01-09 | OPEN |
| B-24 | **库/CLI/模板仍用服务判据**：chunker/storage-io/common-security/encaps-shared-model/flink-cdc 等无独立入口，c1/c3 永远不成立 | “partial 永远 partial”污染服务就绪度与产品口径 | 已加 `kind`（service/library/cli/job/template）；下一步在 COMPLETION-CRITERIA 写明每类验收定义并把非服务组件从服务就绪度中分离 | BDP 治理线 | 2027-01-09 | IN_PROGRESS |
| B-25 | **维护模式边界无门禁**：README 声明“冻结发版、只做纵深修”，但提交归类与表面增长靠自觉，B-4 记载冻结后仍有 237 条 feat | 无法证明没有新增服务/组件/中间件，容易重新拼装 | CI 增加表面积预算（组件/Chart/compose/workflow 数只降不升）与 feat 归类检查；任何增长需 ADR 白名单 | BDP 治理线 | 2027-01-16 | OPEN |
| B-26 | **生产就绪边界未定义**：本仓已为 13 个 verified 填 `verified_scope`/`known_gaps` 并明示“B0 不等于生产就绪”，但生产级门槛（SLO、HA、备份恢复、容量/压测、安全）尚无统一定义 | 读者仍可能把 B0 证据通过当作生产可用 | 发布生产就绪定义与证据清单；未达门槛的组件前台不出现“生产可用/可承载生产负载”表述 | BDP 治理线 | 2027-01-16 | IN_PROGRESS |
| B-27 | **干净环境 compose 构建脆弱**：本机 Docker 构建曾卡在 `apk add` 下载；CI Build 已绿但不证明任意网络可复现 | “一条命令起”依赖外部镜像/网络，脱离 CI 缓存可能失败 | 锁定/缓存基础镜像或镜像源并给出干净环境复现脚本；或明确把 Docker compose 完整启动移出支持面，只保留 CI 镜像路径 | 平台/构建 | 2027-01-23 | OPEN |
