# production_ready 缺口盘点与试点建议（2027-01-02）

> 口径：`docs/PRODUCTION-READINESS.md`（PR-1）/ 机器记录 `docs/production-readiness.json`。
> 基线：v2.2.0 GA（tag `v2.2.0` → main `9d6612ca`，2027-01-02）。
> **本盘点不改 `production_ready`（仍为 `[]`）**：没有凑齐七项硬证据就不登记——门禁不做「到期豁免」。

## 1. 现状

- `docs/production-readiness.json`：`production_ready: []`（0 个组件）。
- `STATUS.yaml` 的 13 个 `verified` 组件（asset-exchange / catalog / encaps-layer / encaps-tenant / finops /
  knowledge-engine / llmops / ml-platform / open-api-catalog / rule-engine / sql-gateway /
  stream-batch-scheduler / vector-engine）**只达到 B0 证据门槛**（c1–c4），不等于生产就绪。
- 全仓目前**没有**任何组件按 PR-1 递交过七项证据包；本文件是第一次系统盘点。

## 2. PR-1 七门槛 × 现有证据

| 门槛 | 现有可复用证据（仓内） | 缺口 |
| --- | --- | --- |
| P1 范围与 Owner | `STATUS.yaml` 各组件 `verified_scope` / `known_gaps` / `verified_at`；`docs/e2e/*` 的验证报告 | 缺**组件级范围声明文档**（支持版本、规模边界、排除项、Owner）；`STATUS.yaml` 无 Owner 字段 |
| P2 SLO / 容量 / 压测 | `docs/SLA-PERF-BASELINE-2026-09-01.md`（**已超 90 天**）；`tests/performance/`（k6/vegeta 脚本与历史结果） | 缺**≤90 天、≥预期峰值**的组件级压测报告（p50/p95/p99、错误率、资源饱和）；无组件级 SLO 书面口径 |
| P3 HA / 故障恢复 | `docs/e2e/2027-01-02-dr-real-postgres-backup-restore.md`（kind + PostgreSQL 16 的 `pg_dump`→恢复→校验全闭环，`tests/disaster-recovery/backup-restore-test.sh`）；`docs/e2e/2026-12-29-dr-drill-evidence-boundary.md`（边界声明） | 缺**组件级**多实例/降级模式与故障转移演练、按组件 RPO/RTO；现有 DR 证据是 PostgreSQL 场景、非端到端组件演练 |
| P4 数据生命周期 | `docs/db-migration-backlog.yaml`；Flyway 迁移（`check-db-migration-coverage.py` 门禁）；`docs/e2e/2026-12-29-iceberg-rest-catalog-persistence-default.md` | 缺组件级**升级迁移 + 回滚 + 恢复**实测报告（生产同型存储、≤90 天） |
| P5 安全 | `docs/security-assurance-2026-12-26.md`、`docs/security-deep-audit-2026-12-27.md`、`docs/security-vuln-triage.md`、`docs/security/`；CI 门禁（CodeQL/Semgrep/Trivy/pip-audit/OWASP/Gitleaks/Secret scan + Bandit #1098）；Mimosa 深扫（`scan-2027-01-01T22-02-57.604Z-7863fe6f6ca8`，partial） | 缺**组件级**认证/授权/租户隔离测试证据包与威胁模型（仓级有盘点、无「单组件威胁模型」文档） |
| P6 可观测与 Runbook | Prometheus 规则 + `check-alert-metric-coverage.py` / `check-alert-rule-contract.py` 门禁；Grafana 双视图测试 | 缺 `docs/runbooks/`（当前不存在）——无组件 Runbook、无告警触达/演练记录 |
| P7 运行与配置边界 | `releases/v2.2.0-RC/rc-checklist.md`（40/41，另 1 项为非阻断观测腿）；GA 发布证据（release run 53219203013 10/10）；`STATUS.yaml`；Helm Chart（requests/limits/HPA/PDB） | 基本具备；补组件级 `known defects` 清单与配置/环境一致性证据即可 |

## 3. 试点建议

**首选试点：`sql-gateway`**（Java / 31,171 LOC / 1,333 测试）

理由：

- 有较多现成证据：`docs/e2e/chain-20261217-044620.md`（E2E 6/6 含引擎清单与 SQL AST）、
  `docs/e2e/2026-12-18-k3s-pg-chain-verify.md`（k3s + PG 写→读→直查表，`/api/v1/health` 200）、
  `tests/integration/docker-compose.yml`；
- 依赖面相对清晰（PG / 引擎），做 P2–P4 的组件级演练的边际成本最低；
- `verified_scope` / `known_gaps` 已在 `STATUS.yaml` 写明，P1 只需补 Owner 与范围文档。

**备选：`catalog`（Go，体量小、入口少）**、`vector-engine`。

### sql-gateway 试点需要补的 7 件事（每项一份 ≤90 天、可核对的报告）

1. **P1** 组件范围声明（支持版本 / 规模边界 / 排除项 / Owner）→ 新建 `docs/production-readiness/sql-gateway-scope.md`
2. **P2** SLO 定义 + 在 ≥ 峰值下的压测报告（p50/p95/p99、错误率、瓶颈）→ `reports/perf/sql-gateway-<日期>.md`
3. **P3** 多实例/降级模式 + 故障转移演练；备份恢复 RPO/RTO（可复用并扩展 2027-01-02 的 PG 演练）
4. **P4** 升级迁移 / 回滚 / 恢复实测（生产同型存储，Flyway 迁移回滚）→ `reports/db/...`
5. **P5** 组件级认证/授权/租户隔离测试 + 威胁模型（可引用全局 security-assurance 与 Mimosa 深扫）
6. **P6** `docs/runbooks/sql-gateway.md`（指标/日志/追踪/告警/值班/排障/回滚 + 告警触达演练记录）
7. **P7** 组件级配置边界清单（requests/limits、扩缩容、配置一致性、已知缺陷）→ 引用 `releases/v2.2.0-RC/rc-checklist.md`

全部就绪后：在 `docs/production-readiness.json` 的 `production_ready` 加入条目（`component` / `since` / `owner` / `evidence` 七路径），
并跑 `python3 scripts/check-production-readiness.py` 验证。

## 4. 本次不做 / 边界

- 不改 `production_ready`（仍为空）、不新建任何「生产就绪」的对外表述；
- 不把「B0 verified」写成「生产就绪」；
- 本文件仅为盘点与排期，不构成任何「达到 PR-1 门槛」的声明。

## 5. 参考

- 口径与证据要求：`docs/PRODUCTION-READINESS.md`
- 机器记录：`docs/production-readiness.json`；门禁：`scripts/check-production-readiness.py`
- 组件事实源：`STATUS.yaml` / `docs/STATUS.generated.md`
- 相关证据索引：`docs/security-assurance-2026-12-26.md`、`docs/e2e/2027-01-02-dr-real-postgres-backup-restore.md`、
  `releases/v2.2.0-RC/rc-checklist.md`
