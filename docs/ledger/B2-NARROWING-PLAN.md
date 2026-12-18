# B2 资产收窄 —— 决策与执行计划

> 生成：2026-12-16（B2 规划，**未执行**）
> 前置：`docs/COMPLETION-CRITERIA.md`（B0 判据）、`STATUS.yaml`（唯一事实源）
> 原则：`platform/` 只减不增；每减一项，必须在同一提交里清掉它的所有引用，否则 CI 红。

---

## 一、事实纠正（相对最初的 B2 假设）

| 原计划项 | 实际情况（实测） | 结论 |
|---|---|---|
| 删除 `platform/registry` | `platform/registry` **不存在**；`design/planned/registry` 存在，`tests/integration/docker-compose.yml:398` 已指向 `design/planned/registry` | **已完成**，无需动作 |
| 删除 `platform/model-finetuning` | 同上，`design/planned/model-finetuning/loop`（compose:357） | **已完成** |
| 删除 `knative` | 仅 `design/planned/` 下模板，`platform/` 无 | **已完成** |
| 删除 karmada 全家 | **仍存在**：`platform/karmada/{karmada-api,failover/*,federated-query}`、`design/deploy/charts/{karmada-api,failover-api,failover-engine,federated-query,karmada-controlplane}` | **待做** |
| 9 骨架移出 `platform/` | 全部仍存在 | **待做，但被引用** |

---

## 二、引用清单（决定迁移代价）

### 2.1 已被停用（umbrella 中 `enabled: false`）

`design/deploy/charts/dataenginebdp-umbrella/README.md:63,69` 明确列出禁用集：
`ai-assistant / knowledge-engine / llm-gateway / llmops / ml-platform / nl2sql / tag-engine / vector-engine`
`business-portal / asset-exchange / finance-template / industry-templates / finops / open-api-catalog / registry / storage-io / infra-orchestrator / infra-provider-* / dqctl / keycloak`

⇒ **这些组件在生产装载体里已经不参与部署**，留在 `platform/` 只影响：CI 预算、阅读时的"看起来有 40 个组件"、以及镜像/测试维护成本。

### 2.2 仍被运行时引用（迁移前必须同步改）

| 组件 | 引用点 | 性质 |
|---|---|---|
| karmada 四服务 | `tests/integration/docker-compose.yml:543-656`（`profiles: ["karmada-extra"]`）+ `tests/integration/test_karmada_services.py` + ci.yml Integration Test 的 `--profile karmada-extra` | 集成测试 |
| industry-templates | `it-k3s.yml:44`、`nightly-e2e.yml:352,389`、`ci.yml:2702`、`ci.yml:1087,1156`（chart roots） | 集成/E2E/chart 门禁 |
| knowledge-engine | `ci.yml:2702`、`nightly-e2e.yml:352,389` | E2E |
| nl2sql | `local-e2e.yml:123`、`nightly-e2e.yml:352,389` | 本地 E2E / nightly |
| open-api-catalog | `ci.yml:2702`、`local-e2e.yml:123` | E2E |
| data-standard / master-data / vector-engine / llm-gateway / llmops / ml-platform | `docker-compose.yml`（集成测试服务定义） | 集成测试 |

### 2.3 CI 矩阵是动态的（重要）

`ci.yml` 的 Java/Go/Python 构建腿用 `find platform -name pom.xml|go.mod|pyproject.toml` 遍历（如 `ci.yml:1303`、`build.yml:201`、`_reusable-setup-java-maven.yml:51`），**没有硬编码模块矩阵** ⇒ 目录移走，CI 作业数自动下降，无需改矩阵。

但 2.2 的**点名引用**不会自动失效，必须同批修改。

---

## 三、分批方案

### B2-a（零风险，可立即合入）

无代码删除，只固化"哪些不该装"：

1. `STATUS.yaml` 已标注 skeleton/dormant —— 已完成。
2. umbrella `values.yaml` 把仍为 `enabled: true` 的骨架组件逐个关掉；核对 `requirements.yaml` 的 `condition` 拼写。
3. 在 `README.md` 组件清单里把 skeleton 标注为"设计资产，不参与交付"。

**验收**：`helm template` 渲染出的 Deployment 数不变（因为这些本来就没装）；README 组件表与 `STATUS.yaml` 的 state 一一对应。

### B2-b（低风险，需一次 CI）

移除 **karmada**（已裁"不装"、状态 dormant、且不在 umbrella）：

1. 删 `platform/karmada/`、5 张 karmada chart
2. 删 `tests/integration/docker-compose.yml` 的 4 个 `karmada-extra` 服务与 profile
3. 删 `tests/integration/test_karmada_services.py`
4. 删 ci.yml Integration Test 里的 `--profile karmada-extra`
5. 删 `docs/karmada-federation.md` 或标注"已退役"

**验收**：`pytest tests/integration -q` 全绿；`helm template` 全量渲染绿；`ls platform | wc -l` 39→38；chart 数 107→102。

### B2-c（中风险，需多轮 CI）

把 **9 个骨架** 移入 `design/planned/`，逐个组件、逐个引用点改：

优先级（引用越少越先做）：`ml-platform`（仅 compose）→ `llmops` → `llm-gateway` → `vector-engine` → `master-data` → `data-standard` → `open-api-catalog` → `nl2sql` → `knowledge-engine` → `industry-templates`（引用最多，最后做）。

每移动一个组件，同批改：compose 服务定义 → 对应 workflow 的点名 → chart roots 列表 → umbrella 条目 → `STATUS.yaml`。

**验收**：每轮 PR 只动 1–2 个组件，CI 全绿后再下一个。**不要一次移 9 个**——引用链会互相掩盖。

---

## 四、执行脚本

`scripts/repo/narrow-b2.ps1`（原生 PowerShell，不需要 WSL/bash）：

```powershell
# 只看会做什么
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\repo\narrow-b2.ps1

# 只做 B2-b（karmada）
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\repo\narrow-b2.ps1 -Stage b -Apply

# 做 B2-c 的某一个组件
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\repo\narrow-b2.ps1 -Stage c -Components ml-platform,llmops -Apply
```

脚本只做"移动"，不删数据：平台目录移到 `design/planned/platform-<name>/`，chart 移到 `design/planned/charts-<chart>/`。还原只需反向移动。

**脚本不会自动改 workflow/compose** —— 那些是人工判断（点名引用散落在 6 个 workflow 里，且带条件与注释），由 `docs/ledger/B2-NARROWING-PLAN.md` §2.2 的清单逐条处理。

---

## 五、为什么现在不执行

执行删除需要：① 移动目录（进程）；② 跑 `helm template` / `pytest` 验证（进程）。本会话两条通道均不可用（WSL `/bin/bash` 缺失；cua 审批被自动拒绝）。

**结论**：B2-a 可立即落（纯文件编辑）；B2-b/B2-c 必须在能跑 CI 的环境里做，**盲改会打断流水线**。

---

## 六、实测纠偏：B2-b 不能按原方案单独切（2026-12-16）

实测发现，把 karmada 单独移除**不成立**，已据此回滚全部尝试改动：

### 6.1 `federated-query` 运行时依赖 karmada 控制面

`tests/integration/docker-compose.yml` 原 639 行：

```yaml
federated-query:
  profiles: ["karmada-extra"]
  environment:
    - KARMADA_API=http://karmada-api:8090
  depends_on:
    karmada-api:
      condition: service_healthy
```

⇒ **联邦查询（P1-16 需求、`test_req_federated_query`、跨域 e2e `test_nl2sql_to_federated_query` /
`test_federated_query_to_materialized_view`、perf SLA `federated_query_latency`）在运行时强依赖
`karmada-api`**。拆掉 karmada，等于连带砍掉一个已声明需求，而非"收窄资产"。

### 6.2 引用面远超原估计

除 `platform/karmada` 与 4 张 chart 外，karmada 域实际触达：

| 触达面 | 位置 |
|---|---|
| conftest URL / fixtures | `tests/integration/conftest.py:61-66,561-575`（含 `federated_query`） |
| docker 集成测试 | `tests/integration/docker/test_karmada.py`、`test_federated_query.py` |
| e2e 需求用例 | `test_e2e_all_requirements.py` 的 `test_req_data_federation` / `test_req_multi_cluster` / `test_req_failover` |
| 跨域 e2e | `test_e2e_cross_domain.py` 两例 |
| perf SLA | `tests/integration/perf/test_sla_verification.py`、`perf_report.py` |
| workflow go.sum 缓存 | `_reusable-setup-go.yml:29-31`、`ci.yml:99-101,1665-1667` |
| workflow 集成测试 profile | `ci.yml:2803-2842`（`--profile karmada-extra`） |
| workflow markdown lint | `ci.yml:3158-3166`（`platform/karmada/**/*.md`） |

### 6.3 修正后的 B2-b 方案（二选一，都需集成测试验证）

- **方案一（推荐）：整域退役。** 连同 `federated-query` 一起移除，同时把 P1-16 / 跨域 e2e / perf SLA
  对应的用例转为"已退役跳过桩"，并在需求台账登记"该需求随 karmada 域一并裁撤"。代价：需求覆盖减少，
  需要逐条确认这些需求不再对外承诺。
- **方案二：只摘控制面，保留联邦查询。** 保留 `federated-query` 模块与 chart，移除 `karmada-api` /
  `failover-*`，并把 `federated-query` 的 `KARMADA_API` 依赖改造成可选/降级。代价：要改联邦查询运行时
  语义，需真实控制面验证，工程量更大。

**在能跑集成测试之前，两个方案都不落地。** 已执行的删除/移动尝试全部回滚，工作区恢复干净。

---

## 七、B2-c 实测前置核查（2026-12-16）：9 骨架不能一刀切

对 9 个骨架组件实测 umbrella 启用状态与前端接线，结论：

| 组件 | umbrella enabled | 前端 api 层接线 | 处置 |
|---|---|---|---|
| master-data | **true** | 无 | **需产品决策，暂不动**（已部署） |
| data-standard | **true** | 有（standard.ts /standard） | **需产品决策，暂不动**（已部署） |
| operations-api | **true** | 无（但 /contracts 页面在用） | **需产品决策，暂不动**（已部署） |
| ml-platform | false | 有（dev-ml.ts） | 可搬（端点默认即 404） |
| llmops | false | 有（llmops.ts） | 可搬 |
| llm-gateway | false | 有（dev-ml.ts） | 可搬 |
| vector-engine | false | 有（vector.ts） | 可搬 |
| knowledge-engine | false | 有（knowledge.ts） | 可搬 |
| industry-templates | false | 有（template.ts） | 可搬 |

**原则**：只搬 `enabled:false` 的 6 个。搬走后端不会让前端**构建/测试**失败——这些端点在默认部署下本来就是 404，前端接线属于"已失效的调用"，留作历史。`enabled:true` 的 3 个是**已部署能力**，搬走是功能退化，需单独决策（是否连同前端页面一起裁）。

**为什么不算前端接线的破坏**：前端 api 模块是类型化 HTTP 封装，不 import 后端；后端目录移走不影响前端 `tsc`/`vitest` 通过，只影响运行时（而该运行时端点默认本就不可达）。

---

## 六、两个容易踩的坑（实测补充）

### 6.1 骨架 ≠ 未装：`master-data` / `data-standard` 在 umbrella 里是 `enabled: true`

`design/deploy/charts/dataenginebdp-umbrella/values.yaml:60,66` 两者都是 `enabled: true`，
注释写明 2026-11-12 补入的理由：**APISIX 路由 `/api/v1/master-data/**`、`/api/v1/standard-categories/**`
已指向这两个服务，不进 umbrella 则这些前缀生产不可达（404）**。

而 `docs/component-maturity.md:87-88` 把两者定为"骨架（CRUD 骨架）"。
两者并不矛盾：**判据（能否交付）与装载体（是否部署）是两个维度**。B0 判据判它们 skeleton 是对的
（缺审批流/分发/校验引擎），但**不能因此顺手把它们从 umbrella 关掉** —— 关掉的直接后果是路由 404。

⇒ B2-c 移动这两个组件时，必须**同时**处理 APISIX 路由（删路由或改指向），否则是"功能退化"而不是"收窄资产"。

### 6.2 CI 矩阵是动态的，但**点名引用**不是

`ci.yml` 用 `find platform -name pom.xml|go.mod|pyproject.toml` 遍历（`ci.yml:1303`、`build.yml:201`），
目录移走作业数自动下降；但仍有 6 个 workflow 硬编码组件名（见 §2.2），
其中 `it-k3s.yml:44`、`nightly-e2e.yml:352,389`、`local-e2e.yml:123`、`ci.yml:2702` 是**运行期点名**，
不改必红。
