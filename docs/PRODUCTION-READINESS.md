# 生产就绪定义与证据清单（PR-1）

> 版本：PR-1｜生效：2026-12-28
> 适用范围：本仓（Levango7/DataEngineBDP）。与 FlintSpark 无关。
> 唯一机器可读记录：`docs/production-readiness.json`（`production_ready` 列表）
> 机器门禁：`scripts/check-production-readiness.py`

## 1. 为什么另立口径

B0 的 `verified`（`STATUS.yaml` 的 c1–c4）只回答：**能不能起来、有没有在最近 CI 跑过真实依赖自动化测试、能不能停、最近 30 天有没有运行证据**。它不回答生产问题：SLO、容量、HA、备份恢复、升级回滚、安全审计、值班与告警。

因此：

- **B0 `verified` ≠ 生产就绪**。`verified_scope` / `known_gaps` 只说明 B0 验证覆盖了什么。
- **生产就绪是独立判定（PR-1）**，只认 `docs/production-readiness.json` 的 `production_ready` 列表；未列入的组件不得在 README、发布物料、对外文档或页面中被称为“生产可用”“可承载生产负载”“生产就绪”。
- 截至 2026-12-28，`production_ready` 为 **空**（0 个组件）；当前所有 `verified` 组件都只达到 B0 证据门槛。

## 2. PR-1 硬门槛（全部满足才可列入）

| # | 门槛 | 最低证据要求（必须可验证、带日期/路径） |
|---|---|---|
| P1 | **范围与 Owner** | `verified_scope`、`known_gaps` 最新；明确支持的版本、规模边界、排除项与 Owner；声明不超出 B0 已验证范围。 |
| P2 | **SLO / 容量 / 压测** | 写明 SLO（延迟、错误率、可用性、吞吐）与预期峰值；在 >= 预期峰值（或正式容量目标）下做负载测试，报告 p50/p95/p99、错误率、资源饱和与瓶颈，证据 ≤90 天。 |
| P3 | **HA / 故障恢复** | 多实例或明确降级模式；故障转移/重启演练；备份与恢复实测（RPO/RTO）；证据 ≤90 天。 |
| P4 | **数据生命周期** | 在生产同型存储（如 PostgreSQL）验证升级迁移；升级/回滚/恢复路径实测；不丢数据；证据 ≤90 天。 |
| P5 | **安全** | 认证/授权与租户隔离测试；密钥不落库明文；依赖/镜像扫描无未豁免 Critical/High；完成安全评审或威胁模型；证据 ≤90 天。 |
| P6 | **可观测与 Runbook** | 指标、日志、追踪、告警规则与值班 Runbook 齐备；告警触达/演练有记录；排障与回滚命令可执行；证据 ≤90 天。 |
| P7 | **运行与配置边界** | 资源 requests/limits、扩缩容、配置/环境一致性、依赖版本锁定、已知缺陷清单齐备；最近 CI 所有 required 门禁成功。 |

> 证据必须是仓库内可取得的报告/脚本/CI 记录路径与提交；不接受“自评”“我记得跑过”“截图无出处”。超过 90 天的证据视为过期，需重跑或重新签核。

## 3. 如何登记一个 production-ready 组件

在 `docs/production-readiness.json` 的 `production_ready` 数组中加入对象（**没有有效证据不要加**）：

```json
{
  "component": "sql-gateway",
  "since": "2027-01-15",
  "owner": "BDP 平台组",
  "evidence": {
    "scope_owner": "docs/e2e/<scope-file>.md",
    "slo_load": "reports/perf/<load-report>.md",
    "ha_restore": "reports/dr/<dr-report>.md",
    "migration_rollback": "reports/db/<migration-rollback>.md",
    "security": "docs/security/<review>.md",
    "observability_runbook": "docs/runbooks/<runbook>.md",
    "config_release": "reports/release/<checklist>.md"
  }
}
```

门禁会校验：组件存在且 `state: verified`；Owner 与 `since` 有效；七个 evidence 字段非空且仓库路径存在。**只验证证据存在与结构，不替代内容评审**；写的人对证据真实性负责。

## 4. 当前状态与撤销

- 当前 `production_ready: []`（0 个）。
- 未达门槛的组件：前台只能出现 B0 `verified` 的“证据门槛通过，不等于生产就绪”表述，不得出现“生产可用/可承载生产负载/生产就绪”等肯定句。
- 任一门槛失效（如安全豁免过期、SLO 回归、证据超过 90 天、关键依赖变更）应立即从列表移除并记录；重新达标后方可再列入。
- 本定义不放宽 B0；它只增加更严格的门槛。

## 5. 机器门禁

- `python3 scripts/check-production-readiness.py`：校验 JSON schema、引用组件/definition、七项 evidence 路径；扫描前台文档中无否定/定义限定的“生产可用/可承载生产负载/生产就绪”表述。
- 失败即 CI 红；没有豁免入口（生产就绪不接受“到期豁免”，只能不声称）。
