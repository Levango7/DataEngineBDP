# rule-engine 真实运行记录（c4 判据证据，2026-12-18）

> 日期：2026-12-18 ｜ 环境：WSL2 k3s v1.37.2，命名空间 `dataengine-staging`
> 用途：为 `rule-engine` 补 c4_recent_run（≤30 天真实运行记录），满足 B0 判据转 verified。

## 运行方式

- 服务来源：k3s 内 `rule-engine` Deployment（`staging-xinchuang` values，PostgreSQL 后端，
  schema `rule_engine`，Pod 2/2 Ready）。
- 访问：`kubectl port-forward -n dataengine-staging svc/rule-engine` 后真实 HTTP 调用（非 mock）。

## 实测结果

| 检查 | 结果 |
|---|---|
| `/api/v1/health` | **200** `{"version":"0.1.0","component":"rule-engine","status":"UP"}` |
| `GET /api/v1/agents`（无 token） | **401**（鉴权生效，拒绝优先，非放行） |
| `GET /api/v1/agents`（带 JWT） | **200** `["AUDIT","CODE","DOCUMENTATION","LINEAGE","PLANNING","QUALITY","SQL","VISUALIZATION"]` |
| `GET /api/v1/agents/describe`（带 JWT） | **200** 返回各角色实现与配额结构（PLANNING/SQL/VISUALIZATION…） |
| 持久层 | PG 内 `rule_engine.rules` 表存在（真实运行期建表，非 H2 回退） |

## 判据对照

- c1_up：`tests/integration/docker-compose.yml` 在册 ✅
- c2_real_dep：真实依赖自动化测试（JdbcTemplate 真实数据源执行；PG 建表）✅
- c3_down：`compose down` / `helm uninstall` ✅
- c4_recent_run：本记录时间 2026-12-18，≤30 天 ✅
