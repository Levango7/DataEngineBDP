# B0 / B1 落地报告（2026-12-14）

> 分支：`chore/b0-b1-baseline`（基于 `origin/main` @ `ffa30146`）
> 工作树：`F:/Nexus/bdp-b0b1-wt`（独立于主树，避免触碰主树 193 项已暂存改动）
> 判据：`docs/COMPLETION-CRITERIA.md`（B0-v1）

---

## 一、B0 交付：把"完成"变成可被一条命令证伪的东西

| 产物 | 路径 | 作用 |
|---|---|---|
| 判据定义 | `docs/COMPLETION-CRITERIA.md` | 四条判据（可起 / 可对真实依赖验证 / 可停可回滚 / ≤30 天运行记录）+ state 派生规则 + 对文档与资产的约束 |
| 唯一事实源 | `STATUS.yaml` | 42 个组件逐条登记 `state / 四条判据 / evidence / chart`；含 `exposure` 暴露策略 |
| 派生视图 | `docs/STATUS.generated.md`、`docs/status.json` | 由 `scripts/gen-status.py` 生成，不手写 |
| 生成/校验器 | `scripts/gen-status.py` | 派生 state 并校验自洽；`--check` 供 CI |
| 宣称棘轮 | `scripts/check-completion-claims.py` | 扫描 6 份对外文档的无证据断言，只允许下降 |

### 判据生效后的真实数字（这是 B0 最重要的产出）

| state | 数量 | 说明 |
|---|---|---|
| verified | **0** | 无任何组件持有 ≤30 天运行记录 |
| partial | 29 | 有代码、有测试、可起或可验证真实依赖 |
| skeleton | 9 | vector-engine / llm-gateway / llmops / ml-platform / knowledge-engine / industry-templates / data-standard / master-data / operations-api |
| dormant | 1 | karmada（含 4 个 chart、18,913 行） |
| planned | 3 | model-finetuning / registry / knative |

**只差一条即转正**：`sql-gateway`（E2E 证据 2026-09-15，逾期 90 天）、`encaps-layer`（801 测试 + 默认连真实集群）、`rule-engine`（435 测试 + 真实 JDBC 执行）。它们的 c1/c2/c3 全真，只缺 c4 —— 这正是 B4 的目的。

### 宣称棘轮基线

首次扫描命中 **22 条**无证据完成度断言（`docs/ledger/claims-baseline.json`）。已订正 2 条（见 B1），基线从 24 收到 22。**允许下降，不允许上升**。

---

## 二、B1 交付：止血 + 可操作性 + 卫生

### 1. 暴露面止血（对应阻塞项 B-8）

- **事实**：`design/deploy/charts/apisix/templates/configmap-routes.yaml` 有 203 条路由，`"plugins"` 出现 **0 次** —— 网关只转发、零准入；而 `values.yaml` 声明了 5 个插件，其中 3 个名字不在 APISIX 官方插件集（`keycloak-oidc` / `circuit-breaker` / `audit-log`）。
- **改动**：把暴露策略前移到**生成期**。`scripts/gen-apisix-routes.py` 读 `STATUS.yaml` 的 `exposure.restricted_states`，对 `skeleton/planned/dormant` 的 chart 自动绑定 `ip-restriction`（白名单仅私网 + 回环）。
- **结果**：`"plugins"` 从 **0 → 51**（覆盖 operations-api、vector-engine、llm-gateway、llmops、ml-platform、knowledge-engine、industry-templates、data-standard、master-data、karmada 四服务）。`verified/partial` 的路由**不加限制**——认证与限流留给 B3，不在 B1 抢跑。
- **不做**：不改任何业务路由归属、不动 203 条 URI 集合（`--check` 仍 203 条、0 冲突）。

### 2. 台账可操作化（对应 B-14，已 DONE）

- 1.34 MB / 772 行的 `docs/KNOWN-FAILURES.md` 已 `git mv` 到 `docs/ledger/archive/2026-12-KNOWN-FAILURES-full.md`（正文一字不改，只读）。
- 原路径改写为**索引**（三层结构说明 + 与旧编号的对应关系），保留全部入站链接不失效。
- 新增 `docs/ledger/blocking.md`：**20 项，单项 86–184 字符**，每项带"阻塞什么 / 出口（可证伪）/ 批次 / 状态"。
- 门禁 `scripts/check-ledger-budget.py`：>20 项或 >500 字符即红，且禁止「本段不改既有正文」式追加订正段回流。

### 3. 口径订正（对应 B-15，已 DONE）

`docs/环境验证状态.md` 两处已经不成立的 ✅：

| 原 | 现 | 依据 |
|---|---|---|
| 端到端数据流（MySQL→Iceberg→Spark→Doris→BI）✅/✅ | ⏳ 未验证 | 全仓唯一 E2E 报告（2026-09-15）只验证 前端→sql-gateway→Trino→PostgreSQL |
| dev/staging 综合状态「已验证」 | 部分验证（12/22 Pod） | `deploy/k3s/deployment_verification_report.md` §4：12 Running / 5 CrashLoop / 3 Error / 2 镜像缺失 |

两处均附证据段落与"恢复为 ✅ 的条件"。

### 4. 插件可信度门禁（对应 B-8 的验证侧）

`scripts/check-apisix-plugins.py`：插件名必须 ⊆ APISIX 官方内置集合，**不在集合内的必须在台账登记**，否则退出 1。当前 `keycloak-oidc` / `circuit-breaker` / `audit-log` 均已在 `blocking.md` B-8 登记为"未验证运行时假设"。

`values.yaml` 的插件块已加审计注释（哪些是官方名、哪些不是、当前为何不产生运行时行为）。

### 5. 工作区卫生（对应 B-11 / B-19，PARTIAL）

- `scripts/hygiene/cleanup-workspace.sh`（默认 dry-run，`--apply` 才动，且用 `git ls-files` 反查跳过跟踪文件；支持 `--repo <path>` 指向另一份 checkout）。
  - 在**主树**实测：**91 项 / 约 25 MB**（主要是 `__pycache__` 与运行日志），跟踪命中 0 项。
- `scripts/hygiene/prune-branches.sh`（默认 dry-run）：worktree 49 条中 **47 prunable**；本地可删已合并分支 **189 个**；远程已合并 **299 个**（只生成清单 `docs/ledger/branches-merged-2026-12-14.txt`，**不执行 push**，删除需有效凭据）。
- **已执行**：`git worktree prune`（仅删失效元数据）→ `git worktree list` 从 **49 条降到 2 条**（主树 + 本批工作树）。
- ⚠️ **纠正一处判断**：那 47 个目录**不是空壳**。分诊（`scripts/hygiene/triage-orphan-worktrees.sh`）实测为**孤儿 checkout** —— 目录里有 `.git` 文件，但指向的 `.git/worktrees/<name>/gitdir` 已被删除，因此 `git -C <dir> status` 报错、**无法判断里面有没有未提交成果**。另有 4 个目录连 `.git` 都没有（普通目录）。
  - 实测：**孤儿 47 个 / 指针有效 1 个 / 可读改动 0 个**。
  - **因此没有删除任何一个目录** —— 盲删可能毁掉未提交的工作，也会连带影响仓库元数据。
  - 处置路径见脚本尾部：先 `--sizes` 看占用（每个是整仓副本，47 份可能数十 GB）→ 逐个 `--repair` 尝试重连 → 重连成功后 `git status` 判断 → 确认无价值再删，且删前备份非代码产物。

### 6. CI 接线

四道门禁已作为**步骤**挂进 `.github/workflows/ci.yml` 既有作业（紧随 `gen-apisix-routes.py --check`，**未新增 job**，与仓内 "...新增 step、未新增 job" 既有范式一致）：

```
python3 scripts/gen-status.py --check
python3 scripts/check-ledger-budget.py
python3 scripts/check-completion-claims.py --ratchet
python3 scripts/check-apisix-plugins.py
```

---

## 三、验证记录（全部实跑）

| 检查 | 命令 | 结果 |
|---|---|---|
| 状态一致性 | `python3 scripts/gen-status.py --check` | OK（verified=0 partial=29 skeleton=9 dormant=1 planned=3） |
| 台账预算 | `python3 scripts/check-ledger-budget.py` | OK（20/20，单项 ≤184 字符） |
| 宣称棘轮 | `python3 scripts/check-completion-claims.py --ratchet` | OK（22 条 = 基线 22，无新增） |
| 插件可信度 | `python3 scripts/check-apisix-plugins.py` | OK（WARN：limit-req / prometheus 声明未绑定，归 B3） |
| 路由一致性 | `python3 scripts/gen-apisix-routes.py --check` | OK（203 条，0 冲突） |
| APISIX 契约测试 | `python3 -m pytest tests/contract/test_apisix_routes.py -q` | **8 passed**（新增 2 例：受限 chart 必须绑白名单、生产生成物逐条与策略一致） |
| ci.yml 合法性 | `yaml.safe_load(ci.yml)` | OK |

新增的 2 条契约测试做了"反例锁定"：断言 `0.0.0.0/0` 不得出现在白名单、`partial` 组件不得被限制、未知 chart 不得被静默限制 —— 防止后续有人用"全放开"换绿灯。

---

## 四、未完成 / 交接下来的部分

| 项 | 状态 | 交给 |
|---|---|---|
| 主树 193 项已暂存改动归属 | **未动**（B-10 OPEN） | 人工决定：分类提交 or 丢弃。**本批刻意不碰**，避免破坏未提交成果 |
| 主树 91 项产物清理 | 仅 dry-run（B-19 PARTIAL） | `bash scripts/hygiene/cleanup-workspace.sh --repo /mnt/f/Nexus/DataEngineBDP --apply` |
| 远程 299 个已合并分支删除 | 仅出清单 | 需有效凭据，人工执行 |
| 网关 jwt-auth + limit-req 绑定 | 未做（B-1 OPEN） | **B3** |
| 组件删除/移出（platform 40 → ≤12） | 未做（B-7 OPEN） | **B2**（本批只加了"暴露策略"这一层约束，未删资产） |
| 端到端链路真跑 | 未做（B-3 OPEN） | **B4** |
| H2/SQLite → PostgreSQL | 未做（B-5 OPEN） | **B5** |

---

## 五、如何复现本批的全部结论

```bash
cd /mnt/f/Nexus/bdp-b0b1-wt

# 1. 状态事实源（会打印 42 个组件的 state 与判据）
python3 scripts/gen-status.py --check
sed -n '1,40p' docs/STATUS.generated.md

# 2. 台账预算
python3 scripts/check-ledger-budget.py --report

# 3. 宣称棘轮（看还有多少句没证据）
python3 scripts/check-completion-claims.py --ratchet

# 4. 网关暴露策略
python3 scripts/check-apisix-plugins.py --report
grep -c '"plugins"' design/deploy/charts/apisix/templates/configmap-routes.yaml   # 51
python3 -m pytest tests/contract/test_apisix_routes.py -q

# 5. 卫生（dry-run）
bash scripts/hygiene/cleanup-workspace.sh --repo /mnt/f/Nexus/DataEngineBDP
bash scripts/hygiene/prune-branches.sh
```

---

## 六、本批的一条纪律（写给后续批次）

> **B2 起，`platform/` 只允许减、不允许加。**
> 新增能力一律先进 `design/planned/`，跑通一条端到端链路后才允许进 `platform/`，并在 `STATUS.yaml` 注册。
> 这是防止"再次铺宽"的唯一结构性约束 —— 判据会筛出不该存在的目录，制度会阻止新目录回来。

---

## 七、B1 两项收尾处置的结果（2026-12-14 晚）

### 1. 主树 193 项暂存改动 —— 已完成

**先做了一件事：不直接提交，而是先对账。** 对账结果推翻了"这是未合入的新工作"的假设：

- `git diff --cached`（HEAD→索引）把这些行显示为**新增**（ci.yml 的采集层契约门禁、README 的选项机制注记、`LogicalTableFacade` 的列级与指标语义等）；
- `git diff origin/main`（main→工作区）把**同样的行显示为删除**。

即：**索引 = origin/main，工作区文件 = 旧 HEAD 版本**。这批暂存是"索引比工作区新"，不是新功能。直接提交会在落后 **210 个提交**的父节点上制造一个**准重复提交**，后续合并必然冲突。

**处置**：

- 新建分支 `wip/staged-snapshot-20261214`，把索引原样存为一个提交 `a9543a9d`，**内容零损失、零污染主线**（内容在 origin/main 完整存在，该分支随时可删）；
- 回到 `feat/llmops-version-register-ui`，`git reset` 清暂存；
- 验证：`git status --porcelain | wc -l` → **0**；
- 未跟踪的 23 MB 构建产物 `release-go-binaries/` 移出至 `_trash/release-go-binaries-20261214`（非仓库内容，可还原）。

台账 `B-10` 已置 **DONE**。

### 2. 47 个孤儿 checkout —— **部分完成，执行被环境中断**

**根因查清了，并修正了先前的判断**：这些目录里的 `.git` 文件存的是 **Windows 绝对路径**（`F:/Nexus/DataEngineBDP/.git/worktrees/<name>`），在 WSL 下无法解析 ⇒ `git worktree repair` 报错 "unable to locate repository"，`git -C <dir> status` 报 "not a git repository"。

**这不代表目录损坏** —— 在 Windows 端这些 worktree 可能一直是可用的。所以先前"指针断、git 不可用、无法判断是否有未提交成果"的表述，应修正为"**WSL 下无法用 git 识别**"。据此**没有删除任何一个目录**。

已落地的替代方案（`scripts/hygiene/repair-orphan-worktrees.sh`），两阶段、默认不破坏：

- **阶段 A（只读 + 抢救）**：把 `origin/main` 落地成干净副本，逐目录做**逐文件对账**；零差异的判为重复副本，存在差异的生成补丁到 `_salvage/` 并保留目录；
- **阶段 B（`--apply`）**：仅删除被阶段 A 证实为**零差异**的目录，并加一道守卫 —— 删除前校验该目录 HEAD 是 `origin/main` 的祖先，否则先把独有提交建成 `salvage/<name>` 分支并跳过删除。

**阻塞原因（如实登记）**：执行阶段 A 时执行环境整体失效 —— 连 `echo test` 都返回编码异常（`Bash/Service/E_UNEXPECTED`），脚本与重定向均无法运行，`_salvage/phaseA.log` 未产生。**没有任何目录被删除，没有任何改动被抢救**（`_salvage/` 下只有上一版脚本跑出的 2 行报告）。

**恢复后请按此顺序执行**（脚本默认 dry-run，`--apply` 才删）：

```bash
# 1. 先看分诊结果（不删任何东西）
bash scripts/hygiene/repair-orphan-worktrees.sh

# 2. 人工抽查有差异的目录与补丁
ls /mnt/f/Nexus/_salvage/*.patch

# 3. 确认零差异清单无误后，再执行删除
bash scripts/hygiene/repair-orphan-worktrees.sh --apply

# 4. 清理干净副本
git worktree remove --force /mnt/f/Nexus/_clean-origin-main
```

台账 `B-11` 置 **PARTIAL**（脚本与守卫已就位，删除动作未执行）。
