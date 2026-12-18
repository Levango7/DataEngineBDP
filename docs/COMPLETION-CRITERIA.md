# 完成判据（Completion Criteria）· B0-v1

> 生效日期：2026-12-14
> 唯一事实源：`STATUS.yaml`
> 机器读者：`scripts/gen-status.py`、`scripts/check-completion-claims.py`、`scripts/check-ledger-budget.py`

---

## 0. 为什么需要这份文件

在此之前，"完成"的判据是**交付物存在**：有 chart 就算"可部署"，有文档就算"已设计"，mock 通了就算"已跑通"，门禁绿了就算"质量达标"。

这条判据一旦成立，**铺宽度的边际成本趋近于零**（建目录、写文档、加 chart 模板、挂 mock 分支），而做纵深的边际成本极高（真机、真依赖、真数据）。于是资源分配必然滑向铺宽度，结果是 47 个组件里 12 个骨架、3 个降级、4 个 dormant，而全局无法回答"今天能不能给客户装一次"。

本文件把"完成"改成**可被一条命令证伪**的四条判据。

---

## 1. 四条判据

| 编号 | 判据 | 判定方法（机器可读） | 反例（不算） |
|---|---|---|---|
| **c1_up** | 一条命令可起 | 组件在 `tests/integration/docker-compose.yml` 在册，或组件自带 `up` 脚本并被 README 引用 | 只有 Dockerfile、只有 chart、只有"本地手工跑过" |
| **c2_real_dep** | 有对**真实依赖**的自动化测试 | 测试文件存在 **且** 该测试在最近一次 CI 中被执行（对应 job 出现在 workflow 中），**且** 测试断言在真实依赖不可用时失败（不是 degrade 到 mock 也算过） | 只有 mock 路径测试；"无真实引擎时返回 DEGRADED 属预期"这类断言 |
| **c3_down** | 一条命令可停/可回滚 | `compose down`、`helm uninstall`、或组件自带 `down`/`rollback` 脚本 | 只能"删 pod"、只能"重启" |
| **c4_recent_run** | 有 ≤30 天的真实运行记录 | `STATUS.yaml` 的 `evidence` 里存在带时间戳的日志/报告路径，且时间 ≥ `as_of - 30d` | 三个月前的报告；手工粘贴的截图；"我记得跑过" |

**state 的派生规则**（`scripts/gen-status.py` 强制执行）：

```
四条全真 且 evidence 时间在 30 天内  → verified
至少 c1 或 c2 为真                  → partial
代码/接口在但主链路未闭环            → skeleton
仅有设计、已移 design/planned/       → planned
已决策「不装」但资产仍在             → dormant
```

> 关键推论：**"有 Helm chart" 不构成任何一条判据。** chart 只表示"能渲染出一个 Deployment 对象"，不表示"能起来、能验证、能停"。

---

## 2. 判据对文档的约束

### 2.1 禁止无证据的完成度宣称

以下断言词出现在任何对外文档中，**必须**指向 `STATUS.yaml` 里 `state: verified` 的组件，或显式标注"自评/未验证"：

`已验证` `已交付` `已通过` `真实可部署` `RC 就绪` `GA` `端到端跑通` `生产可用`

执行方式：`scripts/check-completion-claims.py --ratchet`

- 统计违规行数，与 `docs/ledger/claims-baseline.json` 比对；
- **违规数只允许下降**，新增一条即 CI 红；
- 清理后跑 `--update-baseline` 收紧基线。

### 2.2 模块数只有一个数

对外陈述的模块数**只能**用 `STATUS.yaml` 派生出的一个值：`verified_components`。

历史口径（49 设计模块 / 47 自研组件 / 42 矩阵实列 / 42 部署单元 / 39 目录）保留在 `docs/模块数口径定义.md` 作历史说明，但**不得出现在 README 的特性表与发布物料中**——它们的分母是"目录/构建文件"，不是"能用"。

### 2.3 状态变更必须留痕

任何组件的 `state` 变更（升或降）都必须在 `docs/ledger/blocking.md` 或对应 PR 描述里写一句：`state: partial → verified（证据：<path>，<date>）`。没有留痕的升格视为无效。

---

## 3. 判据对工程资产的约束

1. **chart 与 state 绑定**：`skeleton` / `planned` / `dormant` 的组件，其 chart **不得**进入 umbrella `requirements.yaml`、ArgoCD `applications.yaml` 主线、以及网关公网路由（`exposure.restricted_states`，见 `STATUS.yaml`）。
2. **CI 与 state 绑定**：`planned` / `dormant` 不占 CI 矩阵；`skeleton` 只跑 lint + build，不占集成/覆盖率泳道。
3. **新增能力只进 `design/planned/`**：任何新组件必须先以设计形式存在于 `design/planned/`，跑通一条端到端链路后才允许进 `platform/`，并在 `STATUS.yaml` 注册。**这是防止再次铺宽的唯一结构性约束。**
4. **`platform/` 只减不增**（B2 起生效，直到 `verified_components ≥ 8`）。

---

## 4. 如何升级一个组件（标准路径）

```bash
# 1. 起（若尚未在 compose 在册，先补 compose service）
docker compose -f tests/integration/docker-compose.yml up -d <svc>

# 2. 验（真实依赖，不是 mock）
pytest tests/integration/test_<svc>_real.py -q      # 或对应语言的集成测试

# 3. 停
docker compose -f tests/integration/docker-compose.yml down

# 4. 留证据（带时间戳，落盘，可被脚本读）
./scripts/e2e/run-chain.sh --component <svc> | tee "docs/e2e/<svc>-$(date +%F).log"

# 5. 改 STATUS.yaml（state + evidence + 日期），跑校验
python3 scripts/gen-status.py --check
python3 scripts/check-completion-claims.py --ratchet
```

四步全过之后才允许把 `state` 改为 `verified`。**不允许先改 state 再补证据。**

---

## 5. 当前基线（2026-12-14，由 `scripts/gen-status.py` 实测生成）

见 `docs/STATUS.generated.md`。摘要：

| state | 数量 |
|---|---|
| verified | 0 |
| partial | 29 |
| skeleton | 9 |
| dormant | 1 |
| planned | 3 |

> `verified = 0` 不是悲观，是**判据第一次生效的必然结果**：全仓没有任何组件持有 ≤30 天的真实运行记录。其中 3 个（`sql-gateway` / `encaps-layer` / `rule-engine`）只差 c4 一条，重跑一次链路即可转正。

同时：`scripts/check-completion-claims.py` 首次扫描 6 份对外文档命中 **22 条**无证据完成度断言
（基线见 `docs/ledger/claims-baseline.json`）。这批断言不要求一次清零，而是**只允许下降** ——
每清理一条就跑一次 `--update-baseline` 收紧基线，新增一条即 CI 红。

---

## 6. 与既有文档的关系

| 既有文档 | 处理方式 |
|---|---|
| `docs/component-maturity.md` | 保留为**历史盘点**，顶部加"已被 STATUS.yaml 取代"指针；不再作为完成度依据 |
| `docs/模块数口径定义.md` | 保留为**历史口径说明**；对外只用 `verified_components` |
| `docs/环境验证状态.md` | 事实性文档，保留；口径与 `STATUS.yaml` 对齐（B1 已订正端到端数据流一行） |
| `docs/KNOWN-FAILURES.md` | B1 起改为**索引**，正文拆到 `docs/ledger/blocking.md` + `docs/ledger/archive/` |
| `ROADMAP.md` | `[x]` 语义改为"骨架交付"，不再暗示"已验证"；由 gen-status 校验 |
