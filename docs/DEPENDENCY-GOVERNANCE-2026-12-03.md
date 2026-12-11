# 依赖治理批次摘要（2026-12-03）归档

> 本文件是 GitHub Issue #920 正文的归档快照（导出时间 2026-12-03）。
> Issue 与本文若有出入，以 Issue 为准：https://github.com/Levango7/DataEngineBDP/issues/920
> 逐条告警的处置与验证见 `docs/security-vuln-triage.md`（5.2 已修复 / 5.3 已关闭），
> 限期豁免条目与解锁条件见 `docs/dependency-vuln-exemptions.yaml`。

- Issue: https://github.com/Levango7/DataEngineBDP/issues/920
- 状态: OPEN
- 创建: 2026-12-03
- 作者: Levango7

---

依赖治理批次摘要（2026-12-03）：ws / glob 两条 npm 告警实修 + 依赖豁免账漂移门禁

> 本 Issue 是本批次的唯一摘要口径；仓内归档快照 `docs/DEPENDENCY-GOVERNANCE-2026-12-03.md`（导出时间 2026-12-03，PR-B 合并后终态）与本文若有出入，以本文为准。

## 一、认领与排他核查

主理人授权「确定没有其他人做，那你就认领，尽可能彻底的解决」。认领前逐项核查（结论：无他线认领、无撞车）：

- 板面 `docs/messageboard/board.md` 全部非 done 行只有 zcode / 主理人（Qoder）/ Qoder 的旧条目，主题与 ws / glob / PYSEC 豁免 / 豁免账漂移门禁无重叠。
- 远端 open PR 仅 **#918**（head 分支 `docs/ledger-line2-closeout`，作者 Levango7）。它的 7 个文件 = 2 个 trivy 基座豁免 yaml + 5 个 URL 安全源码文件。与本批的依赖侧改动面零重叠；其中 2 个 trivy yaml 的处置见裁决点 F。
- 远端无 ws / glob 相关分支；唯一带 exemptions 字样的远端分支是 PR #788 的旧残留分支 `docs/788-residual-exemptions`（已合入，非本批主题）。Issue #919 的范围是 cross-spawn / mlflow / postcss-selector-parser，不含本批。
- main 尖 `cd9d67d0` 的 5 个新提交只碰 3 个文件（triage / 治理摘要 / dev-stack-up.sh），台账与板面自 `402347c1` 起逐字未变。

## 二、六个裁决点的选项对比与选定方案

### A. ws / glob 的修法

- **A1 `npm overrides`（`ws: ^8.23.1`、`glob: ^15.0.0`）** — 优：仓内两处先例（PR #788 的 postcss/brace、Issue #919 批次的 cross-spawn）；实测 audit 清零；prod 依赖树零变化；diff 最小（package.json 3+/1−）；不触碰上游依赖链。劣：override 是强制语义，上游未来若要求不兼容版本仍会撞；必须重解析锁文件。
- **A2 升级依赖链**（`@vue/test-utils` 2.6.0 → `js-beautify` 2.0.3 → `glob` ^13.0.6）— 优：无强制 override 语义，版本由上游原生决定。劣：glob 13 是 legacy dist-tag（latest 已是 15.0.0）；牵连整个 Vue 测试全家桶；改动范围远超本批两条告警；回归面不可控。
- **A3 只修 ws 或只修 glob** — 优：单点改动。劣：audit 仍留 1-2 条红；ws 的 HIGH 未修。
- **A4 不动** — 优：零改动、零风险。劣：告警继续在账；ws 是 HIGH，迟早被提为阻断。
- **选定 A1**。依据：隔离实验三条并存时 `npm audit` 的 `metadata.vulnerabilities` 全 0（含 info / low / moderate / high / critical / total），rc=0；锁文件版本变化仅 3 处且全为 dev=True，prod 树 0/0/0 变化；`hasMagic` / `globSync` 在 glob v13/v14/v15 均保留并实测在位。

### B. 豁免账漂移门禁怎么做

- **B1 纯本地可复算门禁**（隐形豁免 / 过期条目 / 声明一致 + `--self-test` + rc 0/1/2 三档）— 优：不依赖 GitHub API，runner 上可跑且行为确定；能覆盖本次查出的三类真实缺口；与仓内 `scripts/check-trivy-ignore-drift.py` 同范式（失明即 rc=2 不放行）。劣：要给账本补 `declared:` 块（schema 扩展）；声明解析器只覆盖已实现的生态，未列生态按失明处理。
- **B2 GitHub API 侧对账**（Dependabot alerts vs 账本）— 优：直接对齐告警真值。劣：需 API token 与网络；该端点实测不支持 `page` 参数；查不到时极易退化成「查不到就放行」的假绿；本机实测该端点受限。
- **B3 只做隐形豁免一项**（最小门禁）— 优：改动最小。劣：盖不住「账本写 8.0.33、仓里其实 8.2.0」这类真漂移——本次三条真漂移正是这一类。
- **B4 不做门禁，只人工清账** — 优：零维护成本。劣：漂移复发（11 条里 3 条已成死条目）；本批已实测「表头规则与实际版本不符」是常态而非个案。
- **选定 B1**。接线落点：`ci.yml` 的 `bash-check` 腿（与既有 Trivy 漂移门禁同腿；该 job 无 job 级 `if:`、无 continue-on-error ⇒ 该 job 红 ⇒ CI 工作流 failure ⇒ Quality Gate failure ⇒ 卡合并，阻断力已直证坐实）。

### C. 批次怎么切

- **C1 两个 PR（PR-A 依赖批 / PR-B 治理批）** — 优：失败归因清晰；门禁上线时 npm 侧漂移已清干净；PR-A 改动面小、易评审。劣：两条线串行，PR-A 合并后才能起 PR-B。
- **C2 单个 PR 全做** — 优：一次合并。劣：改动面混装（依赖 + workflow + 门禁脚本 + 账本 schema），失败归因不清；门禁若红会盖住依赖批的评审焦点。
- **C3 三个 PR（依赖 / 账本清理 / 门禁脚本）** — 优：粒度最细。劣：PR 数过多、评审负担大；门禁与账本 schema 必须同 PR 才自洽。
- **选定 C1**。

### D. finops 纳入 CI lint/build

- **D1 本批不做，保持 #94 CLOSED 冻结** — 优：不擅自解冻已裁决项（#94 = `frontend/finops-dashboard` 的 lint 在 main 上根本跑不起来，ESLint 10 vs eslint-plugin-vue 9.33.0）；解冻属主理人另裁事项。劣：finops 侧继续没有 CI 保护。
- **D2 本批顺手纳入 lint + build** — 优：扩大保护面。劣：需同时解决 ESLint 插件大版本兼容，属独立议题，与本批无关且会拖长合并链。
- **D3 只纳入 build、不动 lint** — 优：折中，且 build 走 vite/esbuild 不经 ESLint，技术上可行。劣：造出「以为有保护、实际只覆盖一半」的错觉，与 #94 的登记口径不一致。
- **选定 D1**。

### E. #917「远端分支已删」的留痕缺口怎么补

- **E1 以新行补记，不改历史行** — 优：符合「历史留痕不改写」纪律；与 #916 销号行的先例一致。劣：台账/板面会短暂出现同主题两行。
- **E2 直接改写 #917 的历史行** — 优：版面干净。劣：违反不改写纪律；#917 已合并，改写等于伪造历史。
- **E3 留到 PR-B 再补** — 优：PR-A 变更面更纯。劣：留痕滞后，且 PR-B 尚未开工。
- **选定 E1**（已在 PR-A 落笔）。

### F. main 尖红与 #918 的顺序死锁怎么解

- **F1 等主理人直推 MD012 修复 + #918 的基座豁免落地后本批自动转绿** — 优：不碰他人文件，零冲突风险。劣：**死锁不解**——#918 的 merge ref 含 main 尖的违规文件而它自己未改该文件 ⇒ 其 Markdown Lint 必红 ⇒ #918 合不掉；本批 PR 同样被同一个 MD012 卡住 ⇒ 谁都不动，只等不转。
- **F2 本 PR 一并携带 #918 当前 head 自己提交的两个 trivy yaml（逐字节一致）+ 代修 MD012** — 优：这是当前唯一无主理人介入即可解死锁的路径；携带内容取自 owner 自己的提交，且 owner 在同一 merge ref 上的 Security run 已绿；与 #918 自己的 diff 形状完全相同 ⇒ 合并后 #918 这两个文件零冲突。劣：动了 owner 的线；owner 若再推这两个文件需重新同步（已列为合并前义务）。
- **F3 另起一个 PR 专修 MD012 与基座水位** — 优：PR-A 保持纯净。劣：多一个 PR，且它自己也要过同一套门禁；等价于 F2 但增加往返。
- **选定 F2**（已按 F2 落笔）。

### 选定方案一览

| 裁决点 | 选定方案 |
|---|---|
| A | A1 `npm overrides`（`ws: ^8.23.1`、`glob: ^15.0.0`） |
| B | B1 纯本地可复算漂移门禁（rc 0/1/2 + `--self-test`） |
| C | C1 两个 PR（PR-A 依赖批 / PR-B 治理批） |
| D | D1 本批不做，保持 #94 CLOSED 冻结 |
| E | E1 以新行补记，不改历史行 |
| F | F2 本 PR 逐字节携带 #918 的两个 trivy yaml + 代修 MD012 |

## 三、PR-A：依赖批 + 解死锁的两项晚绑定代修（已合并，PR #921）

PR：https://github.com/Levango7/DataEngineBDP/pull/921（分支 `fix/dep-ws-glob-20261202`，3 个提交，9 个文件）。

变更面 9 文件：`frontend/package.json`（`overrides` 5 键 → 7 键）、`frontend/package-lock.json`、`docs/trivy-image-ignore.yaml`、`docs/trivy-image-watermark.yaml`、`docs/DEPENDENCY-GOVERNANCE-2026-12-02.md`（MD012 代修）、`docs/DEPENDENCY-GOVERNANCE-2026-12-03.md`（本 Issue 归档快照）、`docs/security-vuln-triage.md`（§5.2 三条）、`docs/messageboard/board.md`（认领行 + 范围扩充行 + #917 缺口补记行）、`docs/KNOWN-FAILURES.md`（变更日志三行）。

### 3.1 ws / glob 实修

- `ws`：`GHSA-37g9-w4hg-h9qr` / `CVE-2026-140009`，HIGH，CVSS 3.1 = 7.5，CWE-400/770，published 2026-12-01T18:12:48Z；受影响区间 `< 5.2.8` / `>= 6.0.0 < 6.2.7` / `>= 7.0.0 < 7.5.14` / `>= 8.0.0 < 8.23.0`；8.21.3 → 8.23.1 不命中。消费边三条：`@storybook/core` ^8.2.3、`happy-dom` ^8.21.0、`jsdom` ^8.18.0。dev-only，不进生产镜像。
- `glob`：`GHSA-3g3m-2fjr-6pw4` / `CVE-2026-118773`，MEDIUM，CWE-400，published 2026-10-30T23:09:11Z；受影响区间 `>= 9.0.0 < 13.0.7` 与 `>= 14.0.0 <= 14.0.1`；10.5.0 → 15.0.0 不命中。13 / 14 的 dist-tag 均为 legacy、latest = 15.0.0；链路 `@vue/test-utils` 2.4.11 → `js-beautify` 1.15.4 → `glob` ^10.4.2。

验证（本地，CI 同代 Node 22.23.2 + npm 10.9.11）：

- 锁文件用 npm 10.9.11 的 `install --package-lock-only` 重解析，rc=0；`git diff --numstat` = package.json 3+/1−、package-lock.json 15+/309−。
- 锁文件逐条比对：版本变化 3 处且全为 dev=True（glob 10.5.0 → 15.0.0、path-scurry 1.11.1 → 4.1.0、ws 8.21.3 → 8.23.1）；新增条目 0 条；移除 27 条全为 glob 10 的依赖子树；**prod（非 dev）依赖树 0/0/0 变化**。
- `npm audit --registry=https://registry.npmjs.org/` ⇒ rc=0，`metadata.vulnerabilities` 全 0（含 info / low / moderate / high / critical / total）。
- `npm ci` / `npm run lint` / `npm run type-check` / `npm run build` 全 rc=0；`npm run test -- --run` 的失败文件集与 12 个失败用例标题在基线与分支上**逐条一致**（同代 Node 22.23.2 下基线与分支同签名；台账「现状基线」表已登记该环境项、记「本机 11 例 / CI 预期 0」，本轮实测 12 例、计数差异未归因；PR #918 的 CI run 46913570535 的 Frontend Build job 143575291837 为绿）。
- 运行时探针：`glob` v15 仍导出 `hasMagic` / `globSync`（12 个导出，`hasMagic('src/components/**/*.ts')` = true、字面路径 = false，`globSync` 返回 21 个绝对路径）；`ws` 8.23.1 exports 13 项；`js-beautify` 1.15.4 保持 6 个键。
- **Linux runner 直接实测**（PR #921 的 Frontend Build job `143729400734`，2026-12-02T19:59:22Z 起，合并后的锁文件已在树上）：`npm ci` ⇒ added 587 packages / audited 589 packages in 8s；`npm run build` ⇒ vite v6.4.5、✓ built in 15.37s；`npm run test -- --run` ⇒ **Test Files 63 passed (63) / Tests 519 passed (519)**，Duration 27.15s；`npm run test:coverage` ⇒ 63 passed (63) / 519 passed (519)。⇒ **glob 15.0.0 / ws 8.23.1 / path-scurry 4.1.0 在 Linux CI 上全量 vitest 519/519 全绿**，本机 Windows 的 12 例失败在 Linux 上不复现 ⇒ 原「glob 15 在 Linux 上只有机制推断」的盲区**结掉**。

### 3.2 两项晚绑定代修（裁决点 F）

**MD012 代修**：`docs/DEPENDENCY-GOVERNANCE-2026-12-02.md`（main 尖 `cd9d67d0` 引入）末尾 2 个换行 → 1 个，0+/1−，纯格式、零语义。本机 markdownlint-cli 0.49.1（与 CI 同版本）+ 仓内 `.markdownlint.json` 按 CI 同口径双 glob（`markdownlint '*.md'` 与 `markdownlint 'docs/**/*.md'`）复现：修前唯一违规即该文件 `:60 MD012/no-multiple-blanks`，修后两条全 rc=0。

**基座 CVE 水位同步**（逐字节取自 #918 当前 head `84f719074833a55dc321ed1e957b3446e53722de`）：

| 文件 | main 尖 | #918 head（= 本 PR） | 相对 main 的 diff |
|---|---|---|---|
| `docs/trivy-image-ignore.yaml` | 24,504 B | 27,701 B | +68 / −0（纯增） |
| `docs/trivy-image-watermark.yaml` | 34,627 B | 38,678 B | +66 / −0（纯增） |

- 两个文件均无 BOM、纯 LF、U+FFFD=0；仓内 `scripts/check-trivy-ignore-drift.py` rc=0：「水位账与豁免文件逐字一致（17 条水位记录 / 43 条 CVE）」。
- 本 PR 相对 main 的 diff 形状与 #918 自己的 diff **完全相同**（+68/+66）⇒ 本 PR 合并后，#918 的这两个文件与 main 逐字节相同 ⇒ 合并 #918 时零冲突。
- 证据链：#918 在其 head 上于 18:17:34Z 触发的 7 个 run 中，Security `46938053731` = **success**（Trivy Image Scan 已绿）、SonarQube `46938053674` / CodeQL `46938054151` / Local E2E `46938053831` / Nightly E2E `46938053935` / Image Sign & SBOM `46938053627` 全 success；CI `46938054211` 复核时仍在跑。此前记录的 CI `46913570535` 与 Security `46913570803` 两个红灯属 **旧 head `affd6a57`（15:21Z）**，已作废。

**合并顺序**：本 PR 先合 → main 转绿（MD012 + 基座水位）→ #918 的 merge ref 继承 main → #918 转绿 → 再合 #918。**合并前义务已履行**：合并前重新比对 #918 head（`2f9ca6cee114aefea18f52ac0a4287ee6a16acb6`，自 19:47:40Z 未再前移）的两个文件，与本 PR head 的 blob SHA 逐字节一致（ignore `7ce459e57f55` / watermark `94aaae24ef32`）。

## 四、PR-B：治理批（撤死豁免 + 漂移门禁）—— 已合并，PR #922

**合并记录**：merge commit `8de223870168dddc6096e9971f123c7915a0862c`（两父 `e7318f80d5d42e36f1f9abc6fb04f2e97e833e1b` + `6245cd6128c001b267be7bec033d58a8635ac963`），merged_at `2026-12-02T22:07:45Z`（= CN 2026-12-03 06:07）；远端分支 `feat/dep-exemptions-gate-20261203` 已删（`git ls-remote --heads origin` 返回空）。

PR：https://github.com/Levango7/DataEngineBDP/pull/922（分支 `feat/dep-exemptions-gate-20261203`，3 个提交）。

### 4.1 撤 3 条隐形豁免

- 撤 `.github/workflows/security.yml` 两处 pip-audit 调用中的 **6 个** `--ignore-vuln` 旗标（3 个 ID 各 2 次）：`PYSEC-2026-3865` / `PYSEC-2026-3552` / `PYSEC-2026-3447`。
- 这三条**绕过**了豁免账：账本 11 条里 package ∈ {mlflow, cryptography, setuptools} 的命中数 = 0 ⇒ 属**隐形豁免**（豁免账管不到它们）。
- 撤除依据三条各自独立（OSV 一手数据 `api.osv.dev`）：
  - `PYSEC-2026-3865`（mlflow AI Gateway SSRF via unvalidated api_base）：introduced=3.13.0、last_affected=3.15.2（无 fixed 事件）⇒ 本仓三组件现钉 mlflow 3.18.0，不在受影响区间。
  - `PYSEC-2026-3552`（cryptography PKCS#7 EnvelopedData Bleichenbacher oracle）：introduced=44.0.0、fixed=50.0.0 ⇒ 实测 12 个 Python 组件的解析闭包里**没有 cryptography**。
  - `PYSEC-2026-3447`（setuptools MANIFEST.in NFC/NFD 归一化不一致）：introduced=0、fixed=83.0.0 ⇒ 实测闭包里**没有 setuptools**（非运行时依赖，只在 build 期出现）。
- 清白证据：**12/12** 组件逐个**不带任何 `--ignore-vuln`** 跑 `pip-audit --strict` ⇒ 全部 rc=0、vulns=[]、解析闭包 target_versions 全空 {}。
  （注：CI artifact `python-audit-reports`（run 46763633476 / artifact 15550110444）内那批 `*-audit.log` 是**带着** `--ignore-vuln` 跑出来的，不能当清白证据，故补跑无豁免版本。）

### 4.2 豁免账清 3 条真漂移（11 → 8）

- `GHSA-m6vm-37g8-gqvh`（mysql）：告警侧已 `fixed`，仓内实为新坐标 `com.mysql:mysql-connector-j` 8.2.0（`platform/flink-cdc/pom.xml` 的 `mysql.connector.version` = 8.2.0）。
- `GHSA-cg8m-r9f2-5wm2`（black）：告警侧已 `fixed`，`requirements-lint.txt:40` = `black==26.10.1`。
- `GHSA-w5hq-g745-h8pq`（uuid）：告警侧已 `fixed`，`frontend/package.json` overrides `^11.1.1`、锁内 `node_modules/uuid` = 11.1.1。
- 按表头 `:11`「有修复版且修得动的一律不进本表」必须删；空掉的「二、」组标题一并移除，组号不变（「一、」「三、」保留）。
- 8 条存活条目**全部补 `declared:` 块**：7 条 lz4（`pom.xml` = `org.lz4:lz4-java` 1.8.1）+ 1 条 debezium（`platform/flink-cdc/pom.xml` = `io.debezium:debezium-core`，`property: debezium.version` = 1.9.7.Final），供门禁逐字复算。

### 4.3 漂移门禁

- 新增 `scripts/check-dep-exemptions-drift.py`（42,211 B / 1002 行），5 类判据：隐形豁免 / 账本→workflow 仅 `pip_audit_ignore: true` / maven-python-npm-go 声明逐字比对 / installed 一致 / `expired_at` 未过期；另加账本自身合法性（YAML 坏 / 缺必填字段 / 缺 `declared` 块 ⇒ 失明）。
- 退出码 0 / 1 / 2，其中 **2 = 失明不放行**；`--self-test` **41 项全过 rc=0**（10 组变异，每组断言「真的改到了」）。
- 解析器逐字读仓内文件（pom.xml / requirements.txt / package.json / go.mod），**不执行** npm / mvn / pip ⇒ 可直接在 `bash-check` 里跑。
- 接线落点：`.github/workflows/ci.yml` 的 `bash-check` 腿（与既有 `scripts/check-trivy-ignore-drift.py` 同腿）。该 job **无 job 级 `if:`、无 continue-on-error** ⇒ 该 job 红 ⇒ CI 工作流 failure ⇒ Quality Gate failure ⇒ 卡合并，阻断力已直证坐实。
- **前后对照真跑**（同一脚本、同一仓，只差 `security.yml` 的旗标）：撤豁免前 ⇒ 失明 0 项 + 漂移 **3** 项（正是这 3 条隐形豁免，定位到 `.github/workflows/security.yml`）**rc=1**；撤豁免后 ⇒ 失明 0 项 + 漂移 0 项 **rc=0**。

## 五、遗留与盲区

- 本批两项晚绑定代修**已随 PR #921 合并**：MD012 的根因文件由主理人自己的 `cd9d67d0` 引入；基座水位的原始内容由 #918 的 owner 提交。本 PR 只做逐字节转录与纯格式修正，不改其政策语义。
- ~~glob 15 在 Linux CI 上的行为只有机制推断~~ **已结掉**：PR #921 的 Frontend Build job `143729400734` 在 Linux runner 上实测 `npm run test -- --run` ⇒ 63 个测试文件 / 519 个用例全绿（`npm run build` 亦 ✓ built in 15.37s）。
- SDK mlflow 3.18.0 × 服务端 2.16.1 的兼容矩阵仍未取证（服务端 chart tag 在 `design/deploy/charts/mlflow/values.yaml:8-11`，不在任何 PR 的升级路径上）。
- 本机无真集群、Trivy 本机不可用 ⇒ 相关结论只能来自 runner。
- `scripts/check-dep-exemptions-drift.py` 的自测在本机 Python 3.14.3 上跑通（41 项全过），代码按 3.8 兼容写但**未在真正的 3.8 解释器上实跑**。
- **撤死条款＝重新上膛，须主理人知情**：PYSEC 三条豁免删掉后，未来 cryptography<50.0.0 或 setuptools<83.0.0 或 mlflow<3.15.2 进入任一组件闭包会立即报出并打红 CI（预期行为，非回归）。

## 六、PR 清单与合并记录

| PR | 内容 | 状态 | 合并记录 |
|---|---|---|---|
| #921 | PR-A 依赖批（ws/glob overrides + 解 main 尖红死锁的两项晚绑定代修） | 已合并 | merge `e7318f80d5d42e36f1f9abc6fb04f2e97e833e1b`（两父 `cd9d67d0` + `744f7f18`），merged_at 2026-12-02T20:35:49Z（CN 2026-12-03 04:35）；远端分支 `fix/dep-ws-glob-20261202` 已删（`git ls-remote` 返回空） |
| #922 | PR-B 治理批（撤 3 条隐形豁免 + 豁免账清 3 条真漂移 + 漂移门禁上线） | 已合并 | merge `8de223870168dddc6096e9971f123c7915a0862c`（两父 `e7318f80d5d42e36f1f9abc6fb04f2e97e833e1b` + `6245cd6128c001b267be7bec033d58a8635ac963`），merged_at 2026-12-02T22:07:45Z（CN 2026-12-03 06:07）；远端分支 `feat/dep-exemptions-gate-20261203` 已删（`git ls-remote` 返回空） |

合并后回验（PR #921 合并后，对 main 尖 `e7318f80` 实测）：

- `required_status.py` ⇒ **GREEN=18 PENDING=0 RED=0 MISSING=0，rc=0**（9 唯一 required check × 2 套上下文）。
- **【2026-12-11 补注】** 上一行所引判据脚本为本地脚本，**未随仓提交**（`origin/main` 树与全历史均无该文件）⇒ 该行 GREEN=18 等结论数值与判定键未因本补注改动，仅补记该判据脚本的可取性。
- `Dependabot alerts?state=open` ⇒ **0 条**。
- main 尖红（MD012 + Trivy Image Scan node:24-alpine）已随 PR #921 一并解除。
- PR #921 合并后，**ws(#112) 与 glob(#107) 的 Dependabot 告警状态从 `auto_dismissed` 翻成 `fixed`**：回读 `#112` ⇒ `state=fixed` / `fixed_at=2026-12-02T21:15:11Z` / `auto_dismissed_at=null`；回读 `#107` ⇒ `state=fixed` / `fixed_at=2026-12-02T21:15:10Z` / `auto_dismissed_at=null`。即：仓内声明版本已落到 advisory 区间之外（ws `>= 8.0.0, < 8.23.0` 不含 8.23.1；glob `>= 9.0.0, < 13.0.7` 不含 15.0.0），**不是** GitHub 默认规则替我们把告警藏起来。
- Dependabot 全量状态分布（按 open / dismissed / fixed / auto_dismissed 分别拉取后合并统计，落笔时现测）⇒ **`fixed: 96` / `dismissed: 8` / `open: 0` / `auto_dismissed: 0`**（合计 104 条）。
- 合并后 main 尖回验：`required_status.py 8de223870168dddc6096e9971f123c7915a0862c` ⇒ **GREEN=18 / PENDING=0 / RED=0 / MISSING=0，rc=0**（组合树权威验证 = required contexts 全绿）；main 尖工作流级实测：8 个工作流中 8 个最新一条 run = success（Build / CI / CodeQL Security Analysis / Image Sign & SBOM / Local E2E (kind + Karmada Multi-cluster) / Quality Gate / Security / SonarQube Analysis）；Dependabot 全量分布（落笔时现测）⇒ **`fixed: 96` / `dismissed: 8` / `open: 0` / `auto_dismissed: 0`**（合计 104 条）。
- **【2026-12-11 补注】** 上一行所引判据脚本为本地脚本，**未随仓提交**（`origin/main` 树与全历史均无该文件）⇒ 该行 GREEN=18 等结论数值与判定键未因本补注改动，仅补记该判据脚本的可取性。
- **非 required 工作流的 Build 另记（实测，不粉饰）**：402347c193 PR #917 合并尖：run 46763633658 = success；f10c7647b7 PR #911 合并尖：run 46606777846 = success；73a30022bd PR #916 合并尖：run 46739544871 = success；cd9d67d06e main 尖（PR #921 之前）：run 46811034429 = failure；└─ 失败 job `CI Gate (等待 CI 通过)`（id 143221101785）；e7318f80d5 PR #921 合并尖：run 46965094730 = failure；└─ 失败 job `Build & Push Java Images`（id 143771543011）；└─ 日志定因：Plugin org.apache.maven.plugins:maven-clean-plugin:3.5.0 or one of its dependencies could not be resolved:。Build 不在 branch protection 的 required contexts 里 ⇒ 红了不卡合并；但「main 绿」只等于 required contexts 全绿，**不等于所有工作流全绿**。
