# 依赖治理批次摘要（2026-12-02）归档

> 本文件是 GitHub Issue #919 正文的归档快照（导出时间 2026-12-02）。
> Issue 与本文若有出入，以 Issue 为准：https://github.com/Levango7/DataEngineBDP/issues/919
> 逐条告警的处置与验证见 `docs/security-vuln-triage.md`（5.2 已修复 / 5.3 已关闭），
> 限期豁免条目与解锁条件见 `docs/dependency-vuln-exemptions.yaml`。

- Issue: https://github.com/Levango7/DataEngineBDP/issues/919
- 状态: OPEN
- 创建: 2026-12-02
- 作者: Levango7

---

## 依赖治理批次摘要（2026-12-02）

本批次把前端与 Python 组件的依赖告警收敛到 **open 0 条**，每条处置均在台账留痕。

### 变更清单

| 提交 | 内容 |
|---|---|
| `82af8bac` | `ci(deps)`: `.github/dependabot.yml` 对 `postcss-selector-parser` 加 ignore（eslint-plugin-vue 链） |
| `6cb6090c` | `fix(deps)`: `frontend/package.json` 增 `overrides` 强制 `cross-spawn ^7.1.2` |
| `73a30022` / `b2d6b092` | `fix(deps)`: `mlflow` 3.17.2 → 3.18.0（三个 Python 组件的 `requirements.txt` + `pyproject.toml`） |
| `c7469704` | `docs(deps)`: 三个组件的 mlflow 依赖补注 GHSA 编号 |
| `e1dcc78e` | `docs(ledger)`: 补记 cross-spawn 实修与 eslint 链 postcss-selector-parser 关闭 |

### 处置要点

**cross-spawn（GHSA-ghv9-86vm-4v8m, critical）— 实修，非豁免**
Windows 下 spawn batch 文件时的命令注入。`overrides` 强制 `^7.1.2`（修复版），lockfile 重解析 **diff 仅 3 行、零连带变更**。
选 7.1.2 而非 8.0.0：后者是 ESM-only 且 `engines: node>=22.13`，CJS 的 eslint 9 `require` 会直接 `ERR_REQUIRE_ESM` 打断 lint/build。
暴露面仅开发与 CI 环境——只被 `eslint` 与 `foreground-child` 依赖，均为 devDependency，且不进生产镜像（`frontend/Dockerfile` 最终阶段只 `COPY --from=build /build/dist`）。

**mlflow（GHSA-wqmh-qccw-pqwf / CVE-2026-53995, high ×3）**
3.17.2 → 3.18.0，三个组件（`ml-platform` / `llmops` / `business-portal`）的 `requirements.txt` 与 `pyproject.toml` 同步。属同一 advisory 的区间被上游扩写后的"静默重开"，非新漏洞。

**postcss-selector-parser（GHSA-rj75-hqrm-r3gf）— 分两条依赖链**

- finops-dashboard 链：7.1.5 → 7.1.6（实修，锁文件条目级改写）
- eslint-plugin-vue 链：锁定 6.1.5 **本身即修复版**（OSV fixed_in 6.1.5 / 7.1.3），不受影响；Dependabot 反复报是**升级路径断裂**（6.x 内无更高版本，7.x 为 major 且会打破 eslint-plugin-vue），故加 ignore —— **仅阻断无解的版本升级路径，安全更新通道不受影响**，锁文件未改、运行时行为未变。

### 验证

- `npm install --dry-run` 解析通过（lock 仅 3 行变更）；`npm run lint` **0 errors**；`npm run build` 成功
- Dependabot 告警状态：cross-spawn / mlflow×3 / minimatch / follow-redirects / flink-table-runtime 全部 **fixed**
- **全仓 open 告警 0 条**

### 影响面

仅开发与 CI 依赖，未触碰任何生产运行时镜像内容；Python 侧为同 minor 补丁，三个组件同时抬版。

### 遗留

- mlflow 3.18.0 官方 breaking change 涉及 `search_logged_models` 过滤排序、`registered_model_meta`、MCP 版本大小写敏感 —— **均不涉及本仓用到的 API**（只用到 `MlflowClient` / `create_experiment` / `create_run` / `log_metric` 等核心稳定接口）；本仓只做外部 tracking server 客户端，**无需 `mlflow db upgrade`**
- `postcss-selector-parser` 的 eslint 链升级路径若上游后续发 eslint-plugin-vue 兼容版，可解除 ignore
- 其它活跃告警见 `docs/security-vuln-triage.md` 与 `docs/dependency-vuln-exemptions.yaml`

