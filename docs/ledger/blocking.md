# 阻塞项（当前未决）

> **预算：≤20 项，每项 ≤500 字符**（`scripts/check-ledger-budget.py` 强制）。
> **这里只放当前未决项**；关闭项立即移入 `archive/`，不再以 DONE 留在本表。
> 每项必须有 Owner、可证伪出口、复核日期；`复核日期 < 今天` 或状态非法即 CI 红。
> 历史已关闭 B-1..B-20 见 [`archive/2026-12-26-blocking-done-B1-B20.md`](archive/2026-12-26-blocking-done-B1-B20.md)。
> 2026-12-28 关闭 B-24 / B-25（出口已达成），见 [`archive/2026-12-28-closed-B24-B25.md`](archive/2026-12-28-closed-B24-B25.md)。
> 2026-12-28 关闭 B-23（Karmada 退役域 8 条前端死调用已删除，契约未匹配清零），见 [`archive/2026-12-28-closed-B23.md`](archive/2026-12-28-closed-B23.md)。
> 2026-12-28 关闭 B-26（发布 PR-1 生产就绪定义、机器记录与 CI 门禁；`production_ready` 当前为空），见 [`archive/2026-12-28-closed-B26.md`](archive/2026-12-28-closed-B26.md)。
> 2026-12-28 关闭 B-27（llm-gateway/evaluation 构建镜像源超时回退与干净环境复现脚本已实测），见 [`archive/2026-12-28-closed-B27.md`](archive/2026-12-28-closed-B27.md)。
> 2026-12-29 关闭 B-29（Local E2E Profile Render Check 改为共享 schema cache，4 Chart 假红已查清并本地复验），见 [`archive/2026-12-29-closed-B29.md`](archive/2026-12-29-closed-B29.md)。
> 2026-12-29 关闭 B-30（spark-cluster 的 pyspark 安装保持 300s 总预算，增加 pypi.org 重试与阿里云镜像兜底；预算单测 35/35 与本地整镜像构建通过），见 [`archive/2026-12-29-closed-B30.md`](archive/2026-12-29-closed-B30.md)。
> 2026-12-29 关闭 B-28（catalog 改 `BUILDPLATFORM` 原生交叉编译，Trivy FROM 解析兼容 `--platform`；PR #1075 合并后 main 的 `Build & Push Go Images` 成功），见 [`archive/2026-12-29-closed-B28.md`](archive/2026-12-29-closed-B28.md)。
> 2026-12-29 关闭 B-31（evaluation pip 改 pypi.org 优先、每源 150s 限时、阿里云兜底；PR CI 与 post-merge CI 均通过），见 [`archive/2026-12-29-closed-B31.md`](archive/2026-12-29-closed-B31.md)。
> 最后复核：**2027-01-02**。

| # | 阻塞项 | 阻塞什么 | 出口（可证伪） | Owner | 复核日期 | 状态 |
|---|---|---|---|---|---|---|
| B-21 | **llm-gateway c2 缺 CI 可达的真实上游**：本地真 model 通过，但 GitHub-hosted CI 无 Secret、不能访问本机网关；llm-gateway 仍为 skeleton | nl2sql / ai-assistant / knowledge-engine 的真实 LLM 链无法闭环，AI 能力只能按 mock 宣传 | 注入 GitHub Actions Secret 或自托管 runner 的 OpenAI 兼容上游，`test_llm_gateway_real.py` 在 required CI job 非 skip 通过；否则保持 skeleton | 主理人（凭据/runner） | 2027-01-09 | WAITING-EXTERNAL |
| B-22 | **四环境交付验证仅 1/4**：仅本地数据中心有真实验证，信创/公有云/私有云的硬件、KMS/TLCP、云账号依赖外部资源 | 对外“四环境零改动”无真机证据 | 其余三环境各提交真机报告且启动/冒烟/停止退出 0；不可达项写清除外；未满足前只声明已验证的环境 | 交付线/主理人 | 2027-01-31 | OPEN |
