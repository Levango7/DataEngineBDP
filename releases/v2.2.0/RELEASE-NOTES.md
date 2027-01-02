# 数据引擎大数据平台 V2.2.0 发布说明

> 发布日期：2027-01-02　|　版本类型：**GA（工程级口径）**
> 仓库地址：https://github.com/Levango7/DataEngineBDP

---

## 1. 版本信息

| 项目 | 内容 |
| --- | --- |
| 产品名称 | 数据引擎大数据平台（DataEngineBDP） |
| 版本号 | V2.2.0 |
| 基线版本 | V2.2.0-RC |
| 发布日期 | 2027-01-02 |
| 版本类型 | GA（工程级口径；非生产就绪/项目安全结论） |
| 对应 tag | `v2.2.0`（commit `9d6612ca056c54ee0b85be8a1fb457f353fefcaa`） |
| GitHub Release | `v2.2.0`，publishedAt `2027-01-02T00:40:32Z`，430 个资产 |

---

## 2. 本版重点

### 安全与依赖治理

- 接入 Bandit Python SAST 门禁（#1098）：HIGH=0 硬门 + MEDIUM 基线棘轮。
- knowledge-engine 原生 nGQL 查询端点限定为单条只读语句（#1100），修复跨租户越权。
- chart 凭据门禁修复引用键豁免盲区（#1101）；milvus 开启自身认证并接通 vector-engine 凭据（#1105）；清理 NOTES 悬空引用。
- 合批 6 项 Dependabot 升级（#1104）：ws 8.23.4 / js-yaml 4.3.3 / glob 15.0.20 / minimatch 11.0.31 / otlptrace + otlptracegrpc 1.48.0；开放 Dependabot 告警 14 → 0。
- Parquet 加密模块在交付运行时物理剥离 + 缺席守卫（#1084，对应 #1036）。

### 部署可靠性与证据补齐

- ADR-DEPLOY-001 Phase 0：平台级 PriorityClass 四档 + 核心引擎 / 管控面 / 观测面多批 Chart 分档接入（#1097 / #1099 / #1103）；核心引擎补 HPA/PDB 与拓扑分散（#1096）。
- ADR-DEPLOY-002：PostgreSQL real 场景备份→破坏→恢复→校验真实闭环（#1107，kind + PostgreSQL 16）。
- 四环境 Profile 配置层部署验证 4/4（WSL2 k3s，非真机，见 [环境验证状态](../../docs/环境验证状态.md)）；k3s 核心 6 服务部署 + 冒烟通过（[2026-12-31-k3s-deploy-smoke.md](../../docs/e2e/2026-12-31-k3s-deploy-smoke.md)）。
- ADR-DEPLOY-003 等部署设计 ADR 与灾备口径落地（#1096）。

### 发布与版本

- 版本统一为 **2.2.0**（PR #1106）；`CHANGELOG.md` 增加 `[2.2.0] - 2027-01-02`。
- RC 清单最终统计：**40 / 41 ✅**、**0 ❌**；仅 2.6 `K3s burn-in` 为非阻断观测项 ⏳。详见 [RC Checklist](../v2.2.0-RC/rc-checklist.md)。

---

## 3. 已知限制与边界

- 本仓库自 2026-10-03 起处于**维护模式**；本项目是内部参考实现，商业化主线在独立项目 FlintSpark。
- **本版本是工程级 GA，不是生产就绪声明**：`docs/production-readiness.json` 的 `production_ready` 仍为空（0 个）。不得据此称任何组件“生产就绪/可承载生产负载”。
- **不构成“项目安全”结论**：Mimosa 深扫覆盖仍为 partial，已按 2027-01-02 主理人拍板的「选项 A（接受 partial + 独立扫描基线）」闭环；持续以 Bandit 门禁与独立扫描为基线，详见 [Mimosa 口径决策 memo](../../docs/mimosa-coverage-decision-memo-2026-12-31.md)。
- **四环境交付真机轴仍为 1/4**（仅本地数据中心部分验证）；配置层 4/4 为同一 WSL2 k3s 上的非真机部署，不能等同信创/公有云/私有云真机。见 [环境验证状态](../../docs/环境验证状态.md) 与 B-22。
- **GA 后补课项**：B-21（llm-gateway 的 CI 真实 LLM 上游凭据；当前 llm-gateway 仍为 skeleton）、B-22（四环境真机验证）。两项在 [blocking.md](../../docs/ledger/blocking.md) 跟踪，不因 GA 放行自动关闭。
- 本版无 schema / API 不兼容变更；升级走 Helm upgrade（镜像 tag 切换），真实升级演练待外部环境。未新增 `upgrade-script.sh`。

---

## 4. 参考

- [CHANGELOG.md](../../CHANGELOG.md)
- [v2.2.0-RC RC Checklist](../v2.2.0-RC/rc-checklist.md)
- [组件状态事实源](../../docs/STATUS.generated.md)
- [生产就绪定义与证据清单](../../docs/PRODUCTION-READINESS.md)
- [阻塞项台账](../../docs/ledger/blocking.md)
