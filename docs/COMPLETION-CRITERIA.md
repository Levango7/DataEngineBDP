# 完成判据（Completion Criteria）· B0-v1

> 生效日期：2026-12-14
> 唯一事实源：`STATUS.yaml`
> 机器读者：`scripts/gen-status.py`、`scripts/check-completion-claims.py`、`scripts/check-ledger-budget.py`、`scripts/check-maturity-claims.py`

---

## 0. 为什么需要这份文件

在此之前，"完成"的判据是**交付物存在**：有 chart 就算"可部署"，有文档就算"已设计"，mock 通了就算"已跑通"，门禁绿了就算"质量达标"。

这条判据一旦成立，**铺宽度的边际成本趋近于零**（建目录、写文档、加 chart 模板、挂 mock 分支），而做纵深的边际成本极高（真机、真依赖、真数据）。于是资源分配必然滑向铺宽度，结果是 47 个组件里 12 个骨架、3 个降级、4 个 dormant（**2026-09 历史口径**；当前事实源为 `STATUS.yaml` 组件 38 + planned 3 = 41），而全局无法回答"今天能不能给客户装一次"。

本文件把"完成"改成**可被一条命令证伪**的四条判据。

---

## 1. 四条判据

| 编号 | 判据 | 判定方法（机器可读） | 反例（不算） |
|---|---|---|---|
| **c1_up** | 一条命令可起 | 组件在 `tests/integration/docker-compose.yml` 在册，或组件自带 `up` 脚本并被 README 引用 | 只有 Dockerfile、只有 chart、只有"本地手工跑过" |
| **c2_real_dep** | 有对**真实依赖**的自动化测试 | 测试文件存在 **且** 该测试在最近一次 CI 的 required job 中实际执行（不是默认 skip），**且** 测试断言在真实依赖不可用时失败（不是 degrade 到 mock 也算过） | 只有 mock 路径测试；"无真实引擎时返回 DEGRADED 属预期"这类断言；只被 env 开启、CI 永远 skip 的真实测试 |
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
>
> **verified 的边界（2026-12-26 补充）**：`verified` 只表示上面四条 B0 证据判据通过，**不等于生产就绪**。每个 `state: verified` 组件必须在 `STATUS.yaml` 中填写 `verified_scope`（已验证范围）与 `known_gaps`（已知未覆盖/边界）；缺少任一字段即 `gen-status.py` 失败，并渲染到 `docs/STATUS.generated.md` 的「verified 验证范围」表。生产级 SLA/HA/备份恢复/容量不作为 B0 `verified` 的隐含承诺。
>
> **kind 边界（2026-12-26 补充）**：每个组件必须声明 `kind` ∈ `service | library | cli | job | template`。c1（可起）与 c3（可停）按服务入口定义，不单独适用于 library/template；这些类型不得因为 c1/c3 不成立而被永久读成“未完成服务”。`gen-status.py` 按 kind 分别输出计数，解释服务就绪度时只看 `kind=service`。

### 1.1 kind 类型化验收（B-24，2026-12-28 生效）

**一条总边界**：B0 的 c1–c4 是**服务入口**判据。`kind=service` 的 **components（不含 planned）** 才计入“服务就绪度”；`library` / `cli` / `job` / `template` 按其类型化判据验收，**不得把它们的 c1/c3 原始 false 计入服务未完成**。`STATUS.yaml` 继续保留原始 c1–c4 布尔值供审计，但 `docs/STATUS.generated.md` 的「服务就绪度」只统计 `kind=service`，并单列各非服务类型。类型化字段尚未落地前，非服务组件**不晋升为 `verified`**（避免用错尺子“补绿”）。

| kind | 验收判据（全部满足才算该类型就绪） | 明确不适用 / 边界 | 证据与未来字段方向 |
|---|---|---|---|
| **service** | B0 的 **c1_up / c2_real_dep / c3_down / c4_recent_run**；证据 ≤30 天；另需 `verified_scope` / `known_gaps` | — | 现有 `c1_up`..`c4_recent_run`；服务就绪度只看本 kind（不含 planned） |
| **library** | L1 至少一个**已部署消费者**引用（依赖声明 / import 可查）；L2 对外契约（公开 API / 类型 / 错误语义）有文档，契约或集成测试在 required CI 执行；L3 随消费者版本发布，回滚通过消费者/版本钉住；L4 有 ≤30 天被消费者真实调用或集成验证的证据（纯构建期库可用下游构建证据） | 不要求独立 `up`（c1）或 `down`（c3）；不得因为没有独立入口而标“服务未完成” | 现有证据字段 + `consumed_by` 清单；后续 `l1..l4` 机器字段 |
| **cli** | C1 一条命令可调用并有可判定退出码（含 `--help` / dry-run）；C2 命令契约/行为测试在 required CI；C3 无残留退出或可卸载/回滚；C4 有 ≤30 天真实调用记录 | 不要求常驻服务 / 健康检查；不进入服务就绪度 | 后续 `cli_c1..c4` 字段；当前无已登记 `kind=cli` 组件 |
| **job** | J1 可被调度器或手工触发一次并产出一致结果；J2 真实依赖（或明确的外部输入）测试在 required CI；J3 重复执行安全、失败可清理/重跑；J4 有 ≤30 天真实运行记录 | 不要求长期 `up`；不进入服务就绪度 | 后续 `job_j1..j4` 字段 |
| **template** | T1 模板有版本、参数/schema 与适用范围；T2 在**目标引擎真实环境**执行渲染/安装测试（不能只静态 lint 或 mock）；T3 卸载/重装幂等或可回滚；T4 有 ≤30 天真实安装记录 | 不适用服务 c1/c3；模板资产不是服务组件 | 现有 `industry-templates` 证据 + 后续 `t1..t4` 字段 |

> 服务就绪度的计数与名单只看 `docs/STATUS.generated.md` / `docs/status.json` 的 `service_readiness`；任何页面不得自行计算或把全量 `verified` / `partial` 数当成“服务可用了多少”。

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

对外陈述的组件状态与数量**只能**以 `STATUS.yaml` 派生视图为准：`docs/STATUS.generated.md` / `docs/status.json`。README 不再复制名单/数字，只链接派生视图；任何被引用的 `verified = N` / `partial = N` 等断言必须与派生结果一致（由 `scripts/check-maturity-claims.py` 校验）。`verified_components` 只是状态计数，**不是综合完成度/生产就绪评分**。

历史口径（49 设计模块 / 47 自研组件 / 42 矩阵实列 / 42 部署单元 / 39 目录）保留在 `docs/模块数口径定义.md` 作历史说明，但**不得出现在 README 的特性表与发布物料中**——它们的分母是"目录/构建文件"，不是"能用"。

### 2.3 状态变更必须留痕

任何组件的 `state` 变更（升或降）都必须在 `docs/ledger/blocking.md` 或对应 PR 描述里写一句：`state: partial → verified（证据：<path>，<date>）`。没有留痕的升格视为无效。

---

## 3. 判据对工程资产的约束

1. **chart 与 state 绑定**：`skeleton` / `planned` / `dormant` 的组件，其 chart **不得**进入 umbrella `requirements.yaml`、ArgoCD `applications.yaml` 主线、以及网关公网路由（`exposure.restricted_states`，见 `STATUS.yaml`）。
2. **CI 与 state 绑定**：`planned` / `dormant` 不占 CI 矩阵；`skeleton` 只跑 lint + build，不占集成/覆盖率泳道。
3. **新增能力只进 `design/planned/`**：任何新组件必须先以设计形式存在于 `design/planned/`，跑通一条端到端链路后才允许进 `platform/`，并在 `STATUS.yaml` 注册。**这是防止再次铺宽的唯一结构性约束。**
4. **`platform/` 只减不增**（B2 起生效；维护模式下长期冻结新增表面，表面积门禁见阻塞台账 B-25）。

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

## 5. 当前基线（不在此复制数字）

当前 state 分布、kind 分组、verified 名单及每个组件的 `verified_scope` / `known_gaps` **一律看
[STATUS.generated.md](STATUS.generated.md)**（由 `scripts/gen-status.py` 生成）；本文不写快照数字，避免再次漂移。

- `docs/status.json` 是同一事实源的机器可读视图（含 `counts`、`by_kind`）。
- `state: verified` 是 B0 证据门槛（见 §1 的边界说明），不是生产就绪；独立的生产就绪定义与证据门槛见 [PRODUCTION-READINESS.md](PRODUCTION-READINESS.md)（PR-1，当前 `production_ready` 为空）。
- `scripts/check-completion-claims.py --ratchet` 的基线见 `docs/ledger/claims-baseline.json`；只允许下降，新增一条即 CI 红。

---

## 6. 与既有文档的关系

| 既有文档 | 处理方式 |
|---|---|
| `docs/component-maturity.md` | 保留为**历史盘点**，顶部加"已被 STATUS.yaml 取代"指针；不再作为完成度依据 |
| `docs/模块数口径定义.md` | 保留为**历史口径说明**；对外只用 `verified_components` |
| `docs/环境验证状态.md` | 事实性文档，保留；口径与 `STATUS.yaml` 对齐（B1 已订正端到端数据流一行） |
| `docs/KNOWN-FAILURES.md` | B1 起改为**索引**，正文拆到 `docs/ledger/blocking.md` + `docs/ledger/archive/` |
| `ROADMAP.md` | 自 2026-12-26 起为**历史归档**（顶部有归档横幅，旧快照数字已失效）；当前状态只看 `STATUS.generated.md` 与 `blocking.md` |
