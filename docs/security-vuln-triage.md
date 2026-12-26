# 依赖漏洞 triage 运营文档（DataEngineBDP）

本文记录 GitHub Security tab / Dependabot 依赖漏洞告警的**处置口径、分类规则与豁免模板**。适用场景：Security tab 出现新告警（如默认分支出现 39 条告警：2 CRITICAL / 4 HIGH / 28 MEDIUM / 5 LOW），需要在不破坏 CI 门禁的前提下逐条决策。

---

## 一、现状基线（已落地）

| 项目 | 状态 | 说明 |
|---|---|---|
| Dependabot 安全更新 | ✅ 已开启 | `.github/dependabot.yml` 移除了全部 version-updates 条目，依赖面**只保留安全更新一个入口**。安全更新由仓库设置 `automated-security-fixes` 驱动，出现真实漏洞会自动开安全 PR，不受本文件影响。 |
| CI Trivy 依赖门禁 | ✅ 已落地 | `.github/workflows/security.yml`：`trivy fs --severity CRITICAL,HIGH --ignore-unfixed`，`exit-code: '1'`，仅 CRITICAL/HIGH 阻断。MEDIUM 只进 SARIF 不阻断。 |
| SARIF 渲染脚本 | ✅ 已落地 | `scripts/trivy-sarif-report.py`：把 Trivy SARIF 渲染成按严重级排序的漏洞清单，带 `--gate` / `--fail-on` 门禁模式，文件缺失/解析失败/runs 为空区分 rc=3（环境失败）与 rc=0（无漏洞）。 |
| 镜像 CVE 豁免 | ✅ 已落地 | `docs/trivy-image-ignore.yaml`：18 条镜像 CVE，`expired_at: 2026-12-01`，到期未清自动重新判红。 |

> **注意**：GitHub Security tab 的告警是按 analysis key 累积的，历史上会出现来自已失效 commit 的僵尸告警。triage 前务必先确认告警是否作用于当前 HEAD（见 §三）。

---

## 二、分类与处置规则

收到告警后，按以下顺序分类，每条只落一个类别：

### 2.1 可直接修（升级依赖）

**条件**：上游已发布修复版本，且本仓直接或间接引用了受影响版本。

**处置**：

1. 查看 Dependabot 是否已自动开安全 PR（Security → Dependabot alerts → 该 CVE 的 "Dependabot security updates" 字段）。
2. 若已开 PR：审查 diff，仅升级受影响版本，不顺带拉大版本；合并后告警应自动关闭。
3. 若未开 PR：手动升级对应 `pom.xml` / `go.mod` / `requirements*.txt` / `package.json`，提交并推，触发 CI Trivy 门禁复验。

**记录**：在本文 §五「已修复」表格追加一行（CVE、包、旧版→新版、处理日期、PR 链接）。

---

### 2.2 间接依赖，不影响本仓（无需升级）

**条件**：漏洞命中的是**传递依赖**，且本仓代码不调用受影响的类/函数，或受影响版本本仓未引用（`ignore-unfixed` 口径下 Trivy 不应报它，若报了通常是 SARIF 僵尸）。

**处置**：

1. 用 `scripts/trivy-sarif-report.py --gate --fail-on 0 <sarif>` 确认该条是否作用于当前 HEAD 的具体 `pom.xml` / `go.mod` 等清单文件。
2. 若清单文件路径不存在于当前 HEAD，标记为“僵尸告警”，不处理。
3. 若存在但本仓不调用受影响 API，可在 `docs/trivy-image-ignore.yaml` 风格下加一条**长期豁免**（不设 expired_at，附理由）。

---

### 2.3 上游无修复版（暂不可修）

**条件**：Trivy `Fixed Version` 为空，或上游尚未发布修复。

**处置**：

1. 该条不会被 `--ignore-unfixed` 门禁阻断（CI 已过滤）。
2. 加入 `docs/trivy-image-ignore.yaml` 风格的豁免表，`expired_at` 设为距今 1–3 个月（视严重度），到期未清自动重新判红，防止静默烂掉。
3. 每月复核一次，上游发布修复后按 §2.1 升级。

---

### 2.4 僵尸告警（历史 commit 遗留）

**条件**：告警作用于已失效的 commit，不作用于当前 HEAD。

**处置**：不处理，不豁免。GitHub Security tab 上可手动关闭或等 Dependabot/Trivy 自然下架。记录在本文 §五「已关闭（僵尸）」以免重复 triage。

---

## 三、triage 作业流（每条告警）

1. **打开告警**：GitHub → Security → Dependabot alerts，记录 CVE ID、包名、已装版本、严重度。
2. **确认作用域**：本地跑 `scripts/trivy-sarif-report.py --gate --fail-on 0 <最新 SARIF>`，或在 CI artifact 中下载 `trivy-fs-detail.json`，核对该条命中的清单文件是否在当前 HEAD。
3. **分类**：按 §二四类之一入桶。
4. **执行**：
   - 可直接修 → 升级依赖 → 提交 → CI 验证 → 告警关闭。
   - 间接依赖/无修复/僵尸 → 加豁免或标记不处理。
5. **记录**：在 §五相应表格追加一行，附 CVE、包、版本、处置、日期、PR/豁免链接。

---

## 四、豁免条目模板（仿 `docs/trivy-image-ignore.yaml`）

若需在仓里记录长期豁免，按以下 YAML 追加（文件位置可沿用 `docs/trivy-image-ignore.yaml` 或新建 `docs/dependency-vuln-exemptions.yaml`）：

```yaml
vulnerabilities:
  - id: CVE-XXXX-YYYY
    package: org.example:lib-name
    installed: "1.2.3"
    fixed: "1.2.4"            # 空表示上游无修复
    severity: HIGH
    reason: "传递依赖，本仓未调用受影响 API；或上游暂无修复版本"
    expired_at: 2026-12-31    # 到期未清自动重新判红；长期豁免省略本行并附理由
    source: "GitHub Security tab / Dependabot alert #NNN"
```

> **原则**：到期日统一设较短（1–3 个月）。到期若还在，要么修、要么续期并附新理由，不能把 expired_at 无限往后挪——挪日期等于把门禁重新关掉。

---

## 五、告警处置台账

### 5.1 待处理（当前 0 条）

> **2026-10-23 订正——下面这段原话是错的，原文保留以示留痕，不作数。**
>
> 原文：「Dependabot alerts 页面（`Security → Dependabot alerts`）已核对：Open 未解决 = 0，Closed 已关闭 = 0。仓库当前无未处理的依赖告警。」
>
> **实测（同一 API，2026-10-23）**：`GET /repos/{owner}/{repo}/dependabot/alerts?state=open` 返回 **30 条**未关闭告警——严重度分布 **HIGH 4 / MEDIUM 24 / LOW 2**，按「advisory × package」去重后 **23 条**。所以「Open = 0」不成立。
>
> **为什么会错**：这句话写下的时点（2026-10-10 那批）确实清过一轮，但 Dependabot 的安全告警是**按 analysis key 累积**的——仓库后来新引入的依赖（以及上游新发布的 advisory 覆盖到既有版本）会继续产生 open 告警，而本文件不会自己更新。**教训：这条数字必须现查，不能引用历史结论。**
>
> 复核命令（需有 Security 读权限）：
>
> ```
> gh api "repos/<owner>/<repo>/dependabot/alerts?state=open&per_page=100" --jq 'length'
> gh api "repos/<owner>/<repo>/dependabot/alerts?state=open&per_page=100" \
>   --jq '[.[].security_advisory.severity] | group_by(.) | map("\(.[0])=\(length)") | join(" ")'
> ```
>

**2026-10-23 分诊结果（30 条告警 / 23 个去重条目）**

| 分类 | 条目 | 处置 |
|---|---|---|
| ① 已修（本批） | `echarts`（GHSA-fgmj-fm8m-jvvx，→ 6.1.0）、`@vitest/mocker`（GHSA-qxg6-89mg-rqv8 / GHSA-xp26-3454-mjgp，→ 4.1.12）、`pytest`（GHSA-6w46-j5rx-g56g，→ 9.0.3，4 份清单）、`python-multipart`（GHSA-v9pg-7xvm-68hf，→ 0.0.31）、`github.com/quic-go/quic-go`（GHSA-vvgj-x9jq-8cj9，→ 0.59.1）、`poi-ooxml`（GHSA-gmg8-593g-7mv3，→ 5.5.1） | 见 §5.2 |
| ② 僵尸 / 已在 HEAD 修掉 | `scikit-learn`（GHSA-jw8x-6495-233v，HEAD 已是 `>=1.5.0`）、`pytest` 在 `platform/business-portal` 与 `platform/llmops` 两处（HEAD 已是 `>=9.0.3`） | 见 §5.3 |
| ③ 上游无修复版 | `org.lz4:lz4-java`（7 条，含 2 HIGH）、`mysql:mysql-connector-java`（1 条 HIGH） | `docs/dependency-vuln-exemptions.yaml` |
| ④ 不可达 / 升它会打穿别的组件 | `black`（受影响面是本仓未使用的 GitHub Action）、`io.debezium:debezium-core`（跨三个大版本，连接器绑定 1.9.x）、`brace-expansion`（5.x 一支）、`postcss-selector-parser`、`uuid` | `docs/dependency-vuln-exemptions.yaml`（每条都写了实测反证） |

> **③④ 都不是「不修」，是「本仓现在修不动」**：每一条都带 `expired_at`，到期未清会重新判红；续期必须同时说明上游进展，不许只挪日期。

| CVE | 包 | 已装版本 | 严重度 | 分类 | 处置 | 日期 | PR/豁免 |
|---|---|---|---|---|---|---|---|
| GHSA-fgmj-fm8m-jvvx 等 | 见上表 | — | — | ① | 已升 | 2026-10-23 | 本批 PR |
| GHSA-mcr4-qmvw-px4g 等 7 条 | org.lz4:lz4-java | 1.8.1 | HIGH×2 / MEDIUM×4 / LOW×1 | ③ | 限期豁免 | 2026-10-23 | dependency-vuln-exemptions.yaml |
| GHSA-m6vm-37g8-gqvh | mysql:mysql-connector-java | 8.0.33 | HIGH | ③ | 限期豁免 | 2026-10-23 | dependency-vuln-exemptions.yaml |
| GHSA-cg8m-r9f2-5wm2 | black | 26.5.1 | HIGH | ④ | 豁免（路径不可达） | 2026-10-23 | dependency-vuln-exemptions.yaml |
| GHSA-hvw5-3mgw-7rcf | io.debezium:debezium-core | 1.9.7.Final | MEDIUM | ④ | 豁免（跨大版本，带解锁条件） | 2026-10-23 | dependency-vuln-exemptions.yaml |
| GHSA-q2hr-2g5m-vwhr | brace-expansion (5.x 一支) | 5.0.9 | MEDIUM | ④ | 豁免（强推打穿 minimatch，已实测） | 2026-10-23 | dependency-vuln-exemptions.yaml |
| GHSA-rj75-hqrm-r3gf | postcss-selector-parser | 6.1.5 | MEDIUM | ④ | 豁免（强推打穿 eslint-plugin-vue，已实测） | 2026-10-23 | dependency-vuln-exemptions.yaml |
| GHSA-w5hq-g745-h8pq | uuid | 9.0.1 | MEDIUM | ④ | 豁免（仅 storybook 开发期使用） | 2026-10-23 | dependency-vuln-exemptions.yaml |
| GHSA-834v-8h66-3h79（happy-dom） | happy-dom | 20.14.6 → **21.0.4** | HIGH | ①（dev-only，修复只在大版本 21.0.4） | 已升：`frontend/package.json` + lock 两行，实测双版本 vitest FAIL 清单逐条一致 | 2026-10-24 | PR #736（并行线落地同内容；本批保留验收与对账） |

**2026-10-24 复核（#726 合入 main `b63bb529` 之后，同一 API 现查）**：`state=open` 由 30 降到 **20**。构成可对账：豁免账 13 个 id（lz4-java 7 条 + mysql + black + debezium + brace-expansion + postcss-selector-parser + uuid）+ 僵尸 3 条（`platform/business-portal` 与 `platform/llmops` 的 pytest、`platform/ml-platform` 的 scikit-learn，HEAD 早已是修复版，等 Dependabot 重扫）+ 新增 4 条 = 20。新增的是两条新公告：`GHSA-wqmh-qccw-pqwf`（mlflow，HIGH，`<=3.17.1` → fix 3.17.2，命中 3 份 requirements）与 `GHSA-834v-8h66-3h79`（happy-dom，HIGH，`>=17.0.0, <=21.0.3` → fix 只有 21.0.4）。mlflow 属同 minor 补丁，已随 #736 升；happy-dom 是 `frontend/package.json` 直接声明的 devDependency（`^20.14.6`，vitest 的 peer 是 `*`），只有大版本修复。兼容性实测后按「真升」处理，理由与数据：在干净 worktree（基于 main `b63bb529`）先跑基线 `vitest run` = 2 failed files / 12 failed / 483 passed，再 `npm install happy-dom@^21.0.4` 重跑 = 同样 12 failed / 483 passed，且两份 FAIL 清单（剥 ANSI 后逐条排序）**diff 为空**；那 12 条是本机 Node 24 下 `localStorage` 未定义的存量红（theme.test.ts 11 条 + AuthDashboardAnalyze.test.ts 1 条），与本刀无关 ⇒ 判为无新增红，进 ① 类真升，不写豁免。

**一条口径提醒（本轮现查所得）**：fs 门禁（Security 的 `Trivy Vulnerability Scan` 与 `ci.yml` 的 `Trivy FS Scan`）没有挂任何 ignorefile（`.trivyignore` 在本仓不存在，`security.yml` 的 fs job 只传 `severity` 与 `ignore-unfixed`），所以「进依赖豁免账」**不等于**「门禁不红」——门禁只认版本。此刻 main 上这两条尚未判红（trivy 侧 advisory DB 收录滞后于 Dependabot），属**潜伏红**，先记账，不等它红起来才处理。

**2026-11-03 复核（main `d2339e63`，同一 API 现查，open 共 14 条）**

> 读数构成（`GET /dependabot/alerts?state=open` 逐条取 `package.name` 计数）：`org.lz4:lz4-java` **7**（HIGH×2 / MEDIUM×4 / LOW×1）、`pytest` **2**（medium）、`minimatch` **1**、`postcss-selector-parser` **1**、`brace-expansion` **1**、`io.debezium:debezium-core` **1**、`uuid` **1** = 14。上一轮在账上的 `black`、`mysql:mysql-connector-java` 两条**已不在 open 列表**（分别由升版与换坐标 `com.mysql:mysql-connector-j:8.2.0` 消解）。
>
> - **两条 HIGH 的复验结论**：本机重跑 `mvn -o dependency:tree`（26 模块，BUILD SUCCESS）——`org.lz4:lz4-java` **0 命中**、`at.yawk.lz4:lz4-java` **10 命中且全为 1.12.0**；本地仓库 `org/lz4/lz4-java/1.8.1/` **只有 pom 无 jar** 且 pom 内 `<relocation>` 指向 `at.yawk.lz4`（1.8.0 才有真 jar）；Maven Central 该坐标最新就是 1.8.1，且 Dependabot 对这 7 条的 `first_patched_version` **全部为 null** ⇒ 维持「坐标口径误报 + 上游无修复版」，**不存在可升版本**。剩下唯一能清掉告警的动作是在 Security tab 逐条 dismiss 并附证据，属仓库对外可见面，**等主理人签字**，本轮不做。
> - **`minimatch` 此前漏入账**（GHSA-g3hv-75wg-m249，`< 11.0.1`）：锁内三份副本 3.1.5 / 9.0.9 / 10.2.6，声明方分 `^3`（eslint 系）/ `^9`（glob、@vue/language-core、editorconfig）/ `^10`（finops 的 eslint、@typescript-eslint）三个大版本，都接不了 11.x ⇒ 已补进 `docs/dependency-vuln-exemptions.yaml` 并写清判据。
> - **`postcss-selector-parser` 现在是两份**：根 `eslint-plugin-vue` 要 `^6.0.15`（落 6.1.5），finops-dashboard 的 `eslint-plugin-vue` 要 `^7.1.4`（落 7.1.5）。告警 #100 指的是 7.x 那份，7.1.5→7.1.6 虽是补丁级，但要 scoped override ＋真 `npm ci` 复验才敢确认不打穿 lint 链，**本轮没做这项验证就不登记成「已修」**，列为待办。
> - **`pytest` 2 条可修**（`first_patched 9.0.3`）：把 `tests/integration/{,e2e,perf}/requirements.txt` 与 `design/planned/registry/tests/requirements.txt` 的 `>=8.0 / >=7.4.0` 收紧到 `>=9.0.3,<10.0` 即可，CI 实测早已跑 9.0.3/9.2.0，属零运行行为变更。这条由 `fix/dep-advisory` 线在其 worktree 内进行，**本文件只记状态，不重复改、不代提交**。
> - 数字纪律照旧：上面每个计数都是当轮现查；引用历史结论（含本文件上一节的 20/30 条）一律注明时点。

**2026-11-03 dismiss 执行（主理人签字，Qoder 代操作）**：`#74`（GHSA-cmp6-m4wj-q63q）与 `#80`（GHSA-mcr4-qmvw-px4g）已 `PATCH` 为 `state=dismissed / dismissed_reason=inaccurate`，dismiss 正文（254 字符）写的是三条可复核判据：relocation 存根（本地仓库 `org/lz4/lz4-java/1.8.1/` 只有 pom 无 jar，pom 内 `<relocation>` 指向 `at.yawk.lz4`）、全反应堆 26 模块 `org.lz4` 0 命中 / `at.yawk.lz4` 10 命中全为 1.12.0、Central 最新即 1.8.1 且 `first_patched_version=null`。**现查 open 由 14 → 12（MEDIUM×11 / LOW×1），HIGH 清零。**

> **两条 API 侧的坑（下次别再踩）**：① 本仓 `dismissed_reason` 的**实际允许值**（以 422 报错回显为准）是 `fix_started / inaccurate / no_bandwidth / not_used / tolerable_risk`——**`not_applicable` 会被拒**，坐标口径型误报用 `inaccurate`；② `dismissed_comment` 有 **280 字符硬上限**（实测 572 字符同样 422），所以证据要压成短句、细节留在台账 #105。
>
> **为什么只 dismiss 了两条**：同族 7 条 lz4 告警里只有这两条是 HIGH，主理人的授权范围就是 `#74 / #80`；**余下 5 条（MEDIUM×4 / LOW×1）仍是 open**，它们与这两条同源同证据，但 MEDIUM 不挡 Trivy 门禁也不挡合并，是否一并 dismiss 由主理人决定，本批不自作扩大范围。
>
> **反噬条件**：pin 仍在根 pom（且承重，删它会让我方解析到带真 jar 的 `org.lz4:1.8.0`）。若 Dependabot 日后重扫并把这两条重新打开，处置是**按同一组证据复核**，而不是直接续豁免、更不是删 pin。
>
> **2026-11-03 第二批**：经主理人「可以」，同族余下 5 条（`#75/#76/#77/#78` MEDIUM、`#79` LOW）以同一理由（`inaccurate`，正文 253 字符）一并 dismiss，**lz4 这一族 7 条全部关闭**。**取数纪律补一条**：第一批 dismiss 后同一 API 两次读数不一致（先 `open=9 / low=1`，再 `open=7 / 全 medium`），是 Dependabot 侧的最终一致性延迟 ⇒ 这类计数必须同轮复读再落文档。**当前 open = 7 条，全 MEDIUM**：pytest 2、minimatch 1、postcss-selector-parser 1、brace-expansion 1、debezium 1、uuid 1。
>
> **2026-11-03 pytest 那 2 条的落地说明**：上面写的「由 `fix/dep-advisory` 线在其 worktree 内进行」实际停在那棵树的未提交状态约 4.5 小时（`bdp-deps-wt`，分支 `fix/dep-advisory-20261029`，4 个 requirements 文件 dirty）。经主理人「提交 pytest 的改动」，本刀把**那 4 行原样**落到分支 `chore/pytest-lower-bound`（逐文件比对内容与那棵树**字节一致**，仅保留各自 BOM/LF 形态），**没有改动也没有代提交那棵树里的东西**——它仍保持原 dirty 状态。落地前后的证据：`packaging.requirements.Requirement` 解析 4 行均得 `<10.0,>=9.0.3`；CI 的 Integration Test 作业日志实测早已跑 `pytest-9.0.3` / `pytest-9.2.0`（收紧下界属零运行行为变更）；同文件其余插件（`pytest-html>=4.1`、`pytest-xdist>=3.5`、`pytest-progress>=1.2`、`pytest-junit-xml>=2.7`、`pytest-asyncio>=0.23`）都是开区间，与仓内既有先例「pytest 9 需 pytest-asyncio ≥1.4」不冲突（解析取新版即满足）。消解结果以 Dependabot 重扫为准。

**2026-12-01 复核与实修（主理人指令「4 条全部尝试修」，main `526c8622`）**

> 现查（`GET /dependabot/alerts?state=open`）：**open 恰 4 条、全 MEDIUM**——`#104` minimatch（`GHSA-g3hv-75wg-m249` / CVE-2026-118764）、`#100` postcss-selector-parser（`GHSA-rj75-hqrm-r3gf` / CVE-2026-104844）、`#32` brace-expansion（`GHSA-q2hr-2g5m-vwhr` / CVE-2026-102277）、`#44` io.debezium:debezium-core（`GHSA-hvw5-3mgw-7rcf` / CVE-2023-1419）；远端 Dependabot open PR 总数 **0**；`dependabot_security_updates = enabled`。4 条在 `docs/dependency-vuln-exemptions.yaml` 均有登记。
>
> - **#100 postcss-selector-parser（7.1.5 → 7.1.6，已修）**：受影响的是 **finops-dashboard 嵌套那一份**（根 eslint-plugin-vue 的 6.1.5 **不在**受影响区间 `>= 7.0.0, < 7.1.6`）。修法＝锁文件**条目级定向改写**（只改 finops 嵌套那一份的 version / resolved / integrity），不动根那一份。
> - **#32 brace-expansion（5.0.9 → 5.0.12，已修）**：命中 finops-dashboard 嵌套那一份 5.0.9；其余 2.1.7 / 1.1.21 两支本就不在受影响区间 `>= 4.0.0, < 5.0.12`。修法同上＝条目级定向改写。
> - **#104 minimatch（9.0.9 / 10.2.6 → 11.0.10，已修）**：锁内**没有任何一条依赖边声明的区间容纳 11.0.1**（`^9.0.4` / `^9.0.3` / `^9.0.1` / `^10.2.4` / `^10.2.5` / `^10.2.2` 全不容纳），且 minimatch 11 新增依赖 `@isaacs/nonrecursive-glob-match`（树内没有）⇒ **纯字节改写产不出完整树**，必须走 npm `overrides` 重新解析：`frontend/package.json` 增 `"minimatch@>=7 <11.0.1": "^11.0.1"`。键语义一手取证＝本机 npm 内置 arborist `override-set.js:98-117` 的 `getEdgeRule` 用 `edge.rawSpec`（依赖方声明的区间）与 `rule.keySpec` 做 `semver.intersects`；实测命中矩阵＝**只命中 6 条受影响边**，三条 `^3.1.5` 的 minimatch 3.1.5 副本原封不动。
>
> **两条历史反证被本轮实测推翻（原文保留、不改写）**：① 上文 2026-11-03 记的「postcss 强推 6→7 ⇒ `context.getSourceCode is not a function`」，在本轮**0 改动干净树**上同样出现（台账 #94），属**既存故障**被误记为 override 后果；且真正受影响的那份是 finops 的 7.1.5（区间容纳 7.1.6），根的 6.1.5 根本不在区间 ⇒ #100 属「可修」。② 豁免账里 brace-expansion 条目记的「用 overrides 把 `brace-expansion@^5.0.0` 强推到 ^5.0.12 ⇒ minimatch@10 解析不到嵌套 5.x、回落根 2.1.7 ⇒ `TypeError: (0, brace_expansion_1.expand) is not a function`」只覆盖 **blanket overrides**；本轮用**条目级定向改写**只动 finops 嵌套那一份 ⇒ **未复现**那条报错。
>
> **复验签名（本地实测，与基线逐字比对）**：#100+#32 一轮、#104 一轮，**两轮均为** `npm ci` rc=0；lint rc=0（211 warnings / 0 errors）、prettier rc=0、typecheck rc=0、build rc=0、finops-typecheck rc=0、finops-build rc=0；两道**既存红**签名逐字不变——`Test Files  2 failed | 61 passed (63)` / `Tests  12 failed | 507 passed (519)`（theme.test.ts 11 例 + AuthDashboardAnalyze.test.ts 1 例），finops-lint rc=2 且恒为 `ConfigError: Config "vue/base/setup": Key "plugins": Cannot redefine plugin "vue".`。⇒ 本批未新增红。**口径边界**：finops-dashboard 的 lint 在 main 上本身就是坏的（台账 #94，2026-11-02 冻结豁免）⇒ **不能当验收门禁**，只能与基线做同签名比对；finops 侧只有编译期 + 同签名比对，**无独立绿门禁**。
>
> **npm audit 对照**：改前锁文件单独 audit ⇒ **16 条 moderate**；改后 ⇒ **2 条 moderate**（`glob` 自身 advisory「AbortSignal cancellation bypass allows post-timeout filesystem traversal」，区间 9.0.0 - 13.0.6，本仓 10.5.0 仍受影响；`js-beautify` 经 glob 传导）。**glob 版本本轮未动**（改前改后同为 10.5.0）⇒ 属**既存面**、不在这 4 条告警内，本轮只记录、不擅自扩大范围（glob ≥ 13.0.7 属大版本跃迁，风险与收益需主理人另裁）。
>
> **#44 io.debezium:debezium-core（1.9.7.Final → 2.3.0.Alpha1）实测修不动，维持豁免**：① 上游阻塞——Maven Central 上 `flink-connector-mysql-cdc` 最新为 **3.7.0-2.2**，而 **3.7.0-1.20 与 3.7.0-2.2 的 POM 都是 `io.debezium:debezium-connector-mysql:1.9.8.Final`** ⇒ 已覆盖到最新发行线，Flink CDC 3.x 全线未切 Debezium 2.x；② 强抬实测——临时把 `<debezium.version>` 改到 2.3.0.Alpha1，`mvn -f platform/flink-cdc/pom.xml test` ⇒ **BUILD FAILURE，Tests run: 832, Failures: 0, Errors: 6, Skipped: 2**，6 个错误全为 `NoClassDefFoundError: io/debezium/relational/history/DatabaseHistory`（LaneSourceDispatchTest 1 例 + PostgresSourceConnectorTest createSource 5 例），`dependency:tree` 显示 classpath **1.9/2.x 混装**（core/api/embedded = 2.3.0.Alpha1，connector-mysql/postgres/oracle = 1.9.8.Final）⇒ 强抬会打穿**本模块自己的单测**；③ 回退复验——同命令在 1.9.7.Final 下复跑 ⇒ **832 / 0 / 0 / 2 + BUILD SUCCESS**（与基线同签名）⇒ 那 6 个红由强抬造成；④ 类面对比——连接器引用而 1.9.7.Final 提供的 **142** 个类中，2.3.0.Alpha1 只提供 **134** 个，**8 个已删**（`io.debezium.relational.history.*` 6 个 + `io.debezium.schema.DataCollectionId` + `io.debezium.util.SchemaNameAdjuster`）。⇒ **绝不合并 Alpha runtime 依赖**；本条继续留在 `docs/dependency-vuln-exemptions.yaml`（证据已按 2026-12-01 实测重写），**dismiss 需主理人签字，本轮（2026-12-01 当轮）未做**——该条已于 **2026-12-02** 经主理人签字后执行 dismiss（见下节「2026-12-02 dismiss 执行」）。
>
> **本机环境差异声明（属本机差异，非仓库问题）**：本机 Node **v26.8.2** / npm **12.2.0**，CI 为 Node 22 / npm 10 ⇒ npm 12 需官方 `--allow-remote=all` 放开远程取包策略（**未改仓库文件**，CI 用 npm 10 无此策略）；maven 全局 `settings.xml` 的 `<mirrorOf>*</mirrorOf>` 会吞掉 pom 声明的 OSGeo 仓库，本轮用自写 `settings`（`*,!osgeo`）适配。
>

**2026-12-01 续：Quality Gate 红因定位 + fastjson 潜伏红实修（主理人授权「在 #911 内一并修」）**

> **Quality Gate 红因（直证）**：PR #911 首轮 required 9 项里 8 项绿、`Quality Gate` 红（check-run `142396204817` = completed/failure）。`Quality Gate` 是独立聚合工作流（`.github/workflows/quality-gate.yml`，run `46575262675`），它把四个前置在 PR head SHA `e6486e41` 上的结论做聚合：CI `46572465601` = failure、Security `46572465756` = failure、CodeQL `46572465607` = success、SonarQube `46572465634` = success ⇒ 判据 `overall=failure` / `fail_count=2` / `failed_count=2`。CI 内的两个红 job：`Trivy FS Scan (依赖漏洞扫描)`（`142386687143`）与 `Integration Test`（`142393873135`）；Security 内的红 job：`Trivy Vulnerability Scan`（`142386687304`）。
>
> **红因归属：都不是本 PR 引入（直证 + 机制推断分层）**。① `Integration Test` 红于 **Maven Central HTTP 429**（`mvn -B -q install -N` 拉 `spring-boot-starter-parent:pom:4.1.1` 得 `status code: 429, reason phrase: Too Many Requests`）⇒ 传输类，仓内先例（台账 L696「传输类、零改动重跑转绿」）。② 两个 Trivy 门禁红于**同一条**：`com.alibaba:fastjson @ 1.2.83` [CRITICAL] `CVE-2026-16723`，修复版 **1.2.84**；Security 的 `trivy-fs-detail` artifact 实测 **总 64 条（MEDIUM 60 + CRITICAL 4），HIGH = 0**，4 条 CRITICAL 全是 fastjson，命中清单 `pom.xml` / `platform/governance/lineage-analyzer/pom.xml` / `platform/governance/real-time-pipeline/pom.xml`。**首轮**（head `e6486e41`）的 diff 恰 6 文件、**零 `pom.xml`**；fastjson 全仓无显式声明（`git grep fastjson` 在 `*.xml`/`*.yaml` 上零命中 ⇒ 传递依赖），本 PR 未改任何 Java 依赖 ⇒ **非本 PR 引入（直证）**。③ **「潜伏红兑现」（机制推断，机理有据）**：本文件 2026-11-03 段早就写明 fs 门禁「此刻 main 上这两条尚未判红（trivy 侧 advisory DB 收录滞后于 Dependabot），属**潜伏红**」；main 尖 `526c8622` 的 push run 在 2026-11-30T23:20:56Z 时 CI `46535790211` 与 Security `46535790885` **双双 success** ⇒ 同一棵树当时是绿的，之后 Trivy DB 收录了该 CVE 才转红 ⇒ **新收录，不是代码退化**。本条此前**未进 Dependabot 告警集**（open 仍为 4 条 npm 告警），故不在 `docs/dependency-vuln-exemptions.yaml` 的登记口径内；按「可修的不许进表」，本次直接修、不进豁免账。
>
> **修法与实测（主理人授权「在 #911 内一并修」）**：沿用仓内同款集中 pin 先例（根 `pom.xml` 的 `dependencyManagement` 已有 bouncycastle / lz4 / commons-compress / avro / guava / snappy 等批次），加 `com.alibaba:fastjson:1.2.84`。引入链（两条上游都声明 fastjson 1.2.83）：`com.vesoft:client:3.8.4`（其 pom 内 `fastjson.version=1.2.83`）→ `lineage-analyzer` + `real-time-pipeline`；`com.ververica:flink-connector-mysql-cdc:3.0.1`（real-time-pipeline 自带 `flink.cdc.version=3.0.1`）→ `real-time-pipeline`。实测：修复版在 Maven Central **存在**（`maven-metadata.xml` 版本列表含 `1.2.84`，`latest=2.0.66`，1.2.x 线修复版为 1.2.84，同线 patch 级），`mvn dependency:get` BUILD SUCCESS；全反应堆 `dependency:tree -Dincludes=com.alibaba:fastjson` ⇒ **fastjson 全部解析 1.2.84、1.2.83 残留 0**，BUILD SUCCESS；CI 同口径复验（父 POM install → 5 个库 install → 每模块 `mvn -f <pom> test`）⇒ `lineage-analyzer` **Tests run 80, Failures 0, Errors 0, Skipped 0**、`real-time-pipeline` **Tests run 70, Failures 0, Errors 0, Skipped 0**，BUILD SUCCESS；**回退基线同口径复跑签名逐字一致**（80/0/0/0 与 70/0/0/0）⇒ pin 不改变行为。
>
> **口径边界（盲区声明）**：「Trivy 门禁在 pin 后转绿」目前是**机制推断**（依据：两个门禁的 CRITICAL/HIGH 集合唯一命中项就是 fastjson，抬到修复版后该集合应为空），**尚未由 CI 实跑闭环**——须等本 PR 新一轮 CI 的 `Trivy FS Scan` 与 Security `Trivy Vulnerability Scan` 双双实跑为绿才能销号。另一口径：本轮 CI 的 `Markdown Lint` job 因 needs 链断被 **skip**（不是绿），下一轮必须确认它**真正跑过且绿**，才能宣布 9/9。
>
> **续：main 前移与 PR 冲突消解（2026-12-01 当轮实测）**：落笔与提交期间 `origin/main` 由 `526c8622` 前移到 `e970cd33`（他人 PR：`afe70f0e fix(encaps-data): 修复 Doris/ES 引擎配置键与检索链路` + `ea551b31 docs(encaps-data)` + `9862175c docs(doris)`，合并 commit `e970cd33`）⇒ PR #911 的 base 随之变化。`git merge-tree --write-tree origin/main 454e39b6` 实测 **`frontend/package.json` CONFLICT (content)**，GitHub API 同步报 `mergeable=False / mergeable_state=dirty`。**副作用（直证）**：PR 存在冲突时 GitHub 无法生成 `pull_request` 的 merge ref ⇒ `pull_request` 工作流不排队 ⇒ 推送 head `454e39b6` 后 `actions/runs?head_sha=454e39b6` 实测 **0 条**（同一时段 `check-runs` 只有 1 条 `Macroscope - Correctness Check` = skipped）——此前「推送后无新 run」**不是触发失败，而是冲突阻断排队**。
>
> **消解（两侧语义不重叠，取并集）**：main 侧在 `frontend/package.json` 顶层新增 `allowScripts` 块（`vue-demi@0.14.10` / `esbuild@0.25.12`），本 PR 侧只在 `overrides` 内新增一行 `"minimatch@>=7 <11.0.1": "^11.0.1"` ⇒ 手工合并为两者并存。消解后：严格冲突标记扫描（`^(<<<<<<< |>>>>>>> |=======$)`）**0 命中**；`frontend/package.json` JSON 可解析（`overrides` 4 键 + `allowScripts` 2 键）；**本 PR 的 4 份文档 + 根 `pom.xml` + `frontend/package-lock.json` 在本次合并中逐字未动**（`git diff 454e39b6 --stat -- pom.xml frontend/package-lock.json docs/` 只列出 main 自己的 `docs/user-guide/doris-lite-local.md`）；合并 commit `f5c64fe5` 当时**相对新 main 的改动面为 7 文件**（+`pom.xml`）；其后本 PR 另修 main 继承的 `docs/user-guide/doris-lite-local.md`（MD032，见下段）⇒ **本 PR 最终相对新 main 的改动面为 8 文件**。
>
> **main 前移带来的新增依赖（复验已覆盖）**：main 给 `platform/encaps-data/pom.xml` 新增 `com.mysql:mysql-connector-j`（`runtime` scope，版本由 spring-boot 父 POM 管理）⇒ Java 复验**在合并后的树**上重跑（而非仅在首轮基线上）。**合并后树复验（本轮实跑）**：Java 侧 CI 同口径 8 条命令全 rc=0（父 POM install -N → 5 库 install → 每模块 mvn test），`lineage-analyzer` Tests run: 80, Failures: 0, Errors: 0, Skipped: 0、`real-time-pipeline` Tests run: 70, Failures: 0, Errors: 0, Skipped: 0，均 BUILD SUCCESS；前端侧 `npm ci` rc=0，lint rc=0、prettier rc=0、typecheck rc=0、build rc=0、finops-typecheck rc=0、finops-build rc=0 全 rc=0，两道既存红签名逐字不变（`Test Files  2 failed \| 61 passed (63)` / `Tests  12 failed \| 507 passed (519)`；finops-lint 的 `ConfigError: Cannot redefine plugin "vue"`）。
>
> **口径订正**：上文「本 PR 的 diff 恰 6 文件、零 `pom.xml`」限定为**首轮 head `e6486e41`** 的状态；合并 commit `f5c64fe5` 时本 PR 相对 main 的改动面为 7 文件且**含** `pom.xml`——那正是本次 fastjson 修复本身，不是红因；加上其后本 PR 代修的 main 继承文件 `docs/user-guide/doris-lite-local.md`（MD032，见下段）⇒ **本 PR 最终相对新 main 的改动面为 8 文件**。
>
> **续：main 尖自身的 `Markdown Lint` 潜伏红（本 PR 代修）**：main 尖 `e970cd33` 带入的 `docs/user-guide/doris-lite-local.md` 带 MD032 违规，但 main 的 `Markdown Lint` job **从未真正跑过**——CI run `46585564819` 的 job `142446955912 Markdown Lint` = **skipped**（needs 链被同 run 的 `Trivy FS Scan (依赖漏洞扫描)` `142430493522` = failure 打断；该 run 的 27 个 job 中仅 Trivy 一红）。本 PR pin fastjson 后 Trivy 转绿 ⇒ 该 job 会真正跑 ⇒ **不修则本 PR 的 9/9 required 必红**。**实测**：本机 `markdownlint-cli 0.49.1`（与 CI `npm install -g markdownlint-cli@0.49.1` 同版本）+ 仓内 `.markdownlint.json` ⇒ 修前 `docs/user-guide/doris-lite-local.md:174` 报 `error MD032/blanks-around-lists`（L173「**修复方向**（择一）：」与 L174 列表项之间缺空行）；修法＝在两者之间补 1 个空行（**纯格式、零语义**；文件 8257 → 8258 B、191 → 192 行、无 BOM、纯 LF）；修后按 CI 同口径双 glob（`markdownlint '*.md'` + `markdownlint 'docs/**/*.md'`）**全 rc=0 / 0B**。⇒ 本 PR 最终相对新 main `e970cd33` 的改动面为 **8 文件**。

**2026-12-02 复核与实修（mlflow high 三条，main `6cb6090c`）**

> 现查（`GET /dependabot/alerts?state=open`）：**open 恰 4 条**——`#111` / `#110` / `#109` **mlflow（high）**、`#44` io.debezium:debezium-core（medium）。三条 mlflow 告警**同属一个 advisory**：`GHSA-wqmh-qccw-pqwf` / **CVE-2026-53995**，CWE-22 路径穿越，CVSS v3 **8.2** / v4 **8.8**，EPSS 0.58%，影响区间 `< 3.18.0`、修复版 **3.18.0**，scope = runtime，manifest 分别是 `platform/business-portal/requirements.txt`、`platform/llmops/requirements.txt`、`platform/ml-platform/requirements.txt`。
>
> **这是同一 advisory 的「静默重开」，不是新漏洞（直证）**：该 advisory `published_at` = **2026-10-20T00:31:59Z**，当时的正文写「MLflow **3.17.1 and earlier** contains a path traversal vulnerability in the FileStore tracking backend」，本仓已在 2026-10-24 用 PR #736 把三组件从 3.17.0 抬到 **3.17.2**（见 §5.2 同 GHSA 那行）⇒ **当时的钉版正是该漏洞的修复版**。但同一 advisory 的 `updated_at` = **2026-12-01T14:28:58Z**（`withdrawn_at` = null）⇒ 结构化字段 `vulnerable_version_range` 被**扩写为 `< 3.18.0`**、`first_patched_version` 改为 **3.18.0** ⇒ **3.17.2 本身落回受影响区间**，Dependabot 才在 2026-12-01T17:17:10Z 建出 #109/#110/#111。**上游正文的「3.17.1 and earlier」与结构化区间 `< 3.18.0` 此刻并不一致（正文未同步扩写），本仓一律以结构化字段为准**——这点必须留痕，否则下一个人会误以为「这条我们修过」。
>
> **main 红因直证（因果链闭合）**：main 尖 `6cb6090c` 上 **CI run `46701268611` = completed/success**（27 个 job 全绿，含 `Integration Test`）、**Security run `46701268795` = failure 且唯一红 job = `Python Dependency Audit (pip-audit)` `142835136915`**（其余 job 全 success）；Quality Gate run `46719411309` = failure（由 Security 前置失败派生，非独立红因）。pip-audit 日志逐字为「business-portal 存在已知漏洞」「llmops 存在已知漏洞」「ml-platform 存在已知漏洞」（各 `Found 1 known vulnerability in 1 package`）→「::error::共有 3 个 Python 组件存在已知漏洞或 pip-audit 失败，阻断 CI」⇒ exit code 1。**该门禁扫的是全仓所有 Python 组件**（business-portal / llmops / ml-platform 等），不是「本 PR 改过的那几个」⇒ **单组件 PR 必红**。
>
> **Dependabot 三个 PR 互锁（谁都合不掉）**：Dependabot 分别为三组件开了 **#913**（ml-platform，head `a28d3974`）/ **#914**（llmops，head `1968e767`）/ **#915**（business-portal，head `d2dd5632`），各 1 commit / 2 文件 / +3/−3，base 均为 `6cb6090c`，`mergeable=True` 但 `mergeable_state=blocked`；三者各自的 `Python Dependency Audit (pip-audit)` **全部 failure**——只修一个 ⇒ 另两个组件仍判红。直证（#913 的 pip-audit job `142836282418` 日志）：「business-portal 存在已知漏洞」「llmops 存在已知漏洞」「共有 2 个 Python 组件存在已知漏洞或 pip-audit 失败，阻断 CI」（ml-platform 自己已通过）。
>
> **本刀修法：三组件一次性一起抬到 3.18.0（＝ 告警的 `first_patched_version`）**，改动**逐字复用 Dependabot 三份 PR 的原文**（fetch `refs/pull/913` / `914` / `915` 的 head 后逐文件 blob 比对：6/6 文件 **bytes_equal = True**、逐行 diff = 0；相对 main 的改动 = 9 行修改（9 增 9 删 = 18 条 diff 行）、6 文件）。**不自创依赖选择**，也不引入 Dependabot 之外的新版本。
>
> **版本可得性（一手取证）**：`https://pypi.org/pypi/mlflow/3.18.0/json` ⇒ version 3.18.0、`yanked: false`、`requires_python: ">=3.10"`、上传时间 2026-11-03T23:46:06Z、wheel `mlflow-3.18.0-py3-none-any.whl`（12,614,865 B，sha256 `be7d84ba0d0b12392f5b53260cdb3e6d7b7ef4b80c29da90a89b5a1f6db7102f`）、sdist 亦在、PyPI `vulnerabilities: []`。
>
> **受影响面在本仓的形态（按 advisory 原文 + 仓内 grep）**：漏洞点在 **FileStore tracking backend**（服务端），advisory 正文另注明「FileStore 在 3.7.0 之前是默认后端、之后需显式选择」；全仓 grep（`FileStore` / `file-store` / `datastore_uri` / `file_store`，排除 node_modules）**0 命中** ⇒ 仓内**未见**显式启用 FileStore 的配置证据。但 mlflow 在三个组件里都是 **runtime** 依赖（requirements.txt 与 pyproject.toml 双份钉版），且 llmops 侧是真实 SDK 调用（`platform/llmops/llmops/repositories/mlflow/client.py:33-50` 构造 `MlflowClient`，`platform/llmops/llmops/services/registry.py:100-102` 取 `settings.mlflowUri`）⇒ **不按「不可达」降级处置**，按 advisory 的 `first_patched_version` 抬版。
>
> **本刀复验与盲区（如实声明）**：本地可核的只有**依赖面**——6 文件字节数不变（844 / 2300 / 950 / 1959 / 639 / 1811）、无 BOM、CRLF = 0、U+FFFD = 0、三组件 `requirements.txt` 与 `pyproject.toml` 的钉版逐字一致。**三组件「一起抬到 3.18.0」的组合树本机未实跑**（本机无真集群，Docker Hub 全域不可达）⇒ 组合树的行为以**本 PR 自身的 CI** 为权威；逐组件证据来自 Dependabot 三个 PR 各自 head 上已 success 的 `Python Test` / `Python Lint` / `Integration Test`（**注意：那是「单组件已修」的证据，不等于「三组件同时抬」的证据**）。
>
> **#44 未动**：本轮 open 集合里 `#44`（io.debezium:debezium-core，medium）**状态不变**——2026-12-01 已实测修不动（强抬 2.3.0.Alpha1 ⇒ flink-cdc 单测 6 个 `NoClassDefFoundError`）⇒ 维持豁免；**dismiss 仍需主理人签字，本轮（2026-12-02 mlflow 那轮）未做**——该条已于同日经主理人签字后执行 dismiss（见下节「2026-12-02 dismiss 执行」）。

**2026-12-02 dismiss 执行（主理人签字，MCode 代操作）**

> **签字原文**：主理人在本会话的决策卡上回「**签字，no_bandwidth**」⇒ 授权范围＝本条 `#44`，理由＝`no_bandwidth`，载荷＝下段 256 字符全文（**逐字执行，未改写**）。执行方＝MCode（代操作），依据本文件 `:154`「dismiss 需主理人签字」与 `:160` 的先例（「主理人签字，Qoder 代操作」）。
>
> **执行前复核（直证）**：执行前 `#44` = `state=open / dismissed_reason=None / dismissed_at=None / fixed_at=None`。
>
> **执行与回读（API 为准）**：`PATCH repos/Levango7/DataEngineBDP/dependabot/alerts/44 -f state=dismissed -f dismissed_reason=no_bandwidth -f dismissed_comment=<256 字符>` ⇒ **rc=0**，GitHub 回包 `state=dismissed`；回读 `#44` ⇒ `state=dismissed / dismissed_reason=no_bandwidth / dismissed_at=2026-12-01T22:01:37Z`（＝ CN 2026-12-02 06:01:37），`dismissed_comment` **256 字符、与签字载荷逐字节相等（bytes_equal=True）**。**执行纪律留痕**：本会话早前一次误重跑的重复 PATCH 被 GitHub 以 **HTTP 409「Alert 44 is already dismissed」** 拒绝 ⇒ 状态未变、无副作用；复核脚本随后改为**幂等**（已是目标态即跳过 PATCH），留档日志 `dismiss_44_output.txt` 记的是**回读核验**那一版。
>
> **载荷全文（256 字符，逐字执行）**：按仓内分诊文档实测：修复版 2.3.0.Alpha1 与 flink-connector-mysql-cdc 3.x 传递依赖的 debezium-connector-mysql 1.9.8.Final 不兼容，强抬后 flink-cdc 单测 6 个 NoClassDefFoundError（DatabaseHistory），回退复跑 832/0/0/2 BUILD SUCCESS；上游最新 3.7.0-2.2 仍为 1.9.8.Final，无兼容修复版。暂无带宽等上游切 Debezium 2.x，暂缓。
>
> **为什么是 `no_bandwidth` 而不是 `tolerable_risk`**：备选稿里有一句「影响面限于 CDC 反序列化路径，风险可控」——**该句无直证**：advisory 实为 script injection（"Debezium database connector has a script injection vulnerability"），而 API 的 `reachability.verdict=disabled` 只说明**本仓未启用 reachability 扫描**，不等于「影响面受限」；故按顾问复核意见删掉该句，改用 `no_bandwidth`（上游无兼容修复版 + 无带宽等上游切 Debezium 2.x，两条各有直证）。
>
> **取数纪律（同 `:168` 记的最终一致性延迟坑）**：dismiss 后同轮两次读 `GET /dependabot/alerts?state=open` ⇒ 第一次仍读到 `#44`（open count=1），第二次读到 **0** ⇒ 计数必须同轮复读再落文档；复核时（2026-12-02 06:05 CN）**两次均为 0 ⇒ open 集合为空**。
>
> **依赖面不变（别误读）**：dismiss 只作用于 **Dependabot 告警面**，**不改变依赖面**——`platform/flink-cdc/pom.xml` 仍钉 `debezium-core / debezium-embedded 1.9.7.Final`，本条**继续留在** `docs/dependency-vuln-exemptions.yaml`（按该文件 `:8-11` 规则「可修的不许进表」，而本条实测修不动 ⇒ 留表正确）。
>
> **反噬条件（照 `:166` 体例）**：若 Dependabot 日后重扫并把 `#44` 重新打开，处置是**按同一组证据复核**（强抬 2.3.0.Alpha1 ⇒ flink-cdc 单测 6 个 `NoClassDefFoundError`；回退 832/0/0/2 BUILD SUCCESS；上游 3.7.0-2.2 仍为 1.9.8.Final），**不是直接续 dismiss、也不是删豁免**。

### 5.2 已修复

| CVE | 包 | 旧版 → 新版 | 处理日期 | PR 链接 |
|---|---|---|---|---|
| GHSA-fgmj-fm8m-jvvx（ECharts XSS） | echarts | 5.6.0 → 6.1.0 | 2026-10-23 | 本批 PR（`frontend/package.json` + 两个 workspace，同一份 lockfile） |
| GHSA-qxg6-89mg-rqv8 / GHSA-xp26-3454-mjgp（Vitest mock 注入与 Windows 路径穿越） | @vitest/mocker（随 vitest 家族） | 4.1.11 → 4.1.12 | 2026-10-23 | 本批 PR |
| GHSA-6w46-j5rx-g56g（pytest） | pytest | 8.3.4 / 8.1.1 → 9.0.3 | 2026-10-23 | 本批 PR（4 份清单；pytest-asyncio 同批抬到 1.4.0，否则不可解析） |
| GHSA-v9pg-7xvm-68hf（python-multipart） | python-multipart | 0.0.30 → 0.0.31 | 2026-10-23 | 本批 PR |
| GHSA-vvgj-x9jq-8cj9（quic-go QPACK） | github.com/quic-go/quic-go | 0.59.0 → 0.59.1 | 2026-10-23 | 本批 PR（`go mod tidy` 后 `go build ./...` 通过） |
| GHSA-gmg8-593g-7mv3（POI OOXML） | org.apache.poi:poi-ooxml | 5.2.5 → 5.5.1 | 2026-10-23 | 本批 PR（等价 dependabot #636） |
| GHSA-wqmh-qccw-pqwf（mlflow） | mlflow | 3.17.0 → 3.17.2 | 2026-10-24 | PR #736（`platform/business-portal`、`platform/llmops`、`platform/ml-platform` 三份 requirements 同步；同 minor 补丁，CI 的 Python Test 覆盖这三组件） |
| GHSA-wqmh-qccw-pqwf / CVE-2026-53995（mlflow FileStore trace ID 路径穿越与任意文件写；**同一 advisory 的区间于 2026-12-01 由「3.17.1 and earlier」扩写为** `< 3.18.0`，**上一行即本次重开的前身**——不是新漏洞） | mlflow | 3.17.2 → 3.18.0（`platform/business-portal`、`platform/llmops`、`platform/ml-platform` 三组件同步） | 2026-12-02 | 本批 PR（三组件合一；改动逐字复用 Dependabot #913 / #914 / #915 原文，6 文件 blob 逐字节相等；三组件同时抬的组合树以本 PR 自身 CI 为权威） |
| GHSA-834v-8h66-3h79（happy-dom） | happy-dom | 20.14.6 → 21.0.4 | 2026-10-24 | PR #736（`frontend/package.json` + `frontend/package-lock.json`；vitest 双版本 FAIL 清单逐条一致，本地 495 例微测件与基线同集） |
| CVE-2026-108106 / CVE-2026-93451（snappy-java） | org.xerial.snappy:snappy-java | 1.1.10.5 / 1.1.10.7 → 1.1.10.9 | 2026-10-29 | PR #739（根 `pom.xml` dependencyManagement 统一抬版；`mvn dependency:tree` 实测 flink-cdc / metadata-collector / encaps-layer 三处解析到 1.1.10.9） |
| CVE-2026-102554（guava） | com.google.guava:guava | 27.0 / 30.1.1 / 32.0.0 / 33.4.8-jre → 33.7.2-jre | 2026-10-29 | PR #739（同上；本仓 9 个 pom 均为传递依赖、无直接声明。maven 基座自带的 33.6.0-jre 改不了，另记 `docs/trivy-image-ignore.yaml` 限期豁免） |
| CVE-2026-92392（curl/libcurl） | nginx:alpine 基座内 curl | 8.22.0-r0 → 8.23.0-r0 | 2026-10-29 | PR #739（`frontend/Dockerfile` 运行时层 `apk upgrade --no-cache curl`；Alpine v3.24 main 仓 APKINDEX 实测 `V:8.23.0-r0`，并记基座豁免） |
| CVE-2026-118256（门禁侧记作 CVE-2026-118257，上游 id 有碰撞） | vue-i18n + @intlify/core-base/shared | 10.0.8 → 11.4.16 | 2026-10-30 | PR #739（跨大版本；`devMl.{en-US,zh-CN}.json` 的 JSON 示例值改用 `{'}{'}…{'}}'}` 字面量转义，`t()` 渲染值与原字符串一致；双版本 vitest FAIL 清单逐条相等 + `vue-tsc`/`vite build` rc=0） |

| GHSA-g3hv-75wg-m249 / CVE-2026-118764（minimatch globparts 放大 DoS） | minimatch | 9.0.9 / 10.2.6 → 11.0.10（3.1.5 的三条 eslint 链副本不在受影响区间，保持 3.1.5 不变） | 2026-12-01 | 本批 PR（`frontend/package.json` 增 `"minimatch@>=7 <11.0.1": "^11.0.1"` + 锁文件重解析；arborist `override-set.js:98-117` 键语义取证 + 6 条命中边实测） |
| GHSA-rj75-hqrm-r3gf / CVE-2026-104844（postcss-selector-parser 二次复杂度 CPU 耗尽） | postcss-selector-parser | 7.1.5 → 7.1.6（finops-dashboard 嵌套那一份；根 eslint-plugin-vue 的 6.1.5 不在受影响区间，未动） | 2026-12-01 | 本批 PR（锁文件条目级定向改写，diff 12 行、零换源；两道既存红签名逐字不变） |
| GHSA-q2hr-2g5m-vwhr / CVE-2026-102277（brace-expansion `{a},b}` 二次时间 CPU DoS） | brace-expansion | 5.0.9 → 5.0.12（finops-dashboard 嵌套那一份；根 2.1.7 → 5.1.2 随 minimatch 11 的 `^5.0.12` 依赖面上抬） | 2026-12-01 | 本批 PR（同上） |
| CVE-2026-16723（fastjson） | com.alibaba:fastjson | 1.2.83 → 1.2.84（传递依赖：`com.vesoft:client:3.8.4` 与 `com.ververica:flink-connector-mysql-cdc:3.0.1` 两条上游声明） | 2026-12-01 | 本批 PR（根 `pom.xml` dependencyManagement 集中 pin；`dependency:tree` 全反应堆解析 1.2.84 / 1.2.83 残留 0；lineage-analyzer 80 例与 real-time-pipeline 70 例在 pin 与回退基线两轮签名逐字一致） |
| GHSA-ghv9-86vm-4v8m（cross-spawn：Windows 下 spawn batch 文件时的命令注入） | cross-spawn | 7.0.6 → 7.1.2（修复版） | 2026-12-02 | 本批提交（`frontend/package.json` 增 `overrides` 强制 `^7.1.2` + lockfile 重解析，diff 仅 3 行、零连带变更；选 7.1.2 而非 8.0.0 因后者是 ESM-only 且 engines 要求 node>=22.13，CJS 的 eslint 9 require 会直接 ERR_REQUIRE_ESM 打断 lint/build）。暴露面仅开发与 CI 环境：该包只被 eslint 与 foreground-child 依赖，均为 devDependency，且不进生产镜像（`frontend/Dockerfile` 最终阶段只 `COPY --from=build /build/dist`）。验证：`npm install --dry-run` 解析通过、`npm run lint` 0 errors、`npm run build` 成功；告警状态已转 fixed |
| 2026-12-02 批次摘要（cross-spawn / mlflow / postcss-selector-parser 处置总览） | — | 见 Issue #919 | 2026-12-02 | 本批提交 |
| GHSA-37g9-w4hg-h9qr / CVE-2026-140009（ws：帧长未校验导致资源耗尽，CWE-400/770，CVSS 3.1 = 7.5 HIGH） | ws | 8.21.3 → 8.23.1（dev-only 传递依赖，三条消费边：`@storybook/core` ^8.2.3、`happy-dom` ^8.21.0、`jsdom` ^8.18.0） | 2026-12-03 | 本批 PR（`frontend/package.json` 的 `overrides` 增 `"ws": "^8.23.1"`；受影响区间 `< 5.2.8` / `>= 6.0.0 < 6.2.7` / `>= 7.0.0 < 7.5.14` / `>= 8.0.0 < 8.23.0`，8.23.1 不命中；锁文件用 CI 同代 npm 10.9.11（Node 22.23.2）重解析；prod 依赖树零变化；`npm audit --registry=https://registry.npmjs.org/` ⇒ vulnerabilities total=0） |
| GHSA-3g3m-2fjr-6pw4 / CVE-2026-118773（glob：模式匹配导致的高 CPU 消耗，CWE-400 MEDIUM） | glob | 10.5.0 → 15.0.0（dev-only 传递依赖，链路 `@vue/test-utils` 2.4.11 → `js-beautify` 1.15.4 → `glob` ^10.4.2） | 2026-12-03 | 本批 PR（`frontend/package.json` 的 `overrides` 增 `"glob": "^15.0.0"`；受影响区间 `>= 9.0.0 < 13.0.7` 与 `>= 14.0.0 <= 14.0.1`，15.0.0 不命中；13 / 14 的 dist-tag 均为 legacy、latest = 15.0.0；js-beautify 用到的 `hasMagic` / `globSync` 在 v15 保留并实测在位） |
| 2026-12-03 批次摘要（ws / glob 两条 npm 告警实修总览） | — | 见 Issue #920 | 2026-12-03 | 本批提交 |
| GHSA-m6vm-37g8-gqvh（MySQL Connectors takeover vulnerability） | mysql:mysql-connector-java → com.mysql:mysql-connector-j | 8.0.33 → 8.2.0（旧坐标已 relocation，本仓走新坐标并抬版本） | 2026-12-03 | 本批提交（豁免账出表；仓内实版本 platform/flink-cdc/pom.xml 的 mysql.connector.version = 8.2.0，声明见同文件 :162-166） |
| GHSA-cg8m-r9f2-5wm2（black GitHub Action 未校验 required-version） | black | 26.5.1 → 26.10.1 | 2026-12-03 | 本批提交（豁免账出表；仓内实版本 requirements-lint.txt:40 = black==26.10.1） |
| GHSA-w5hq-g745-h8pq（uuid） | uuid | 9.0.1 → 11.1.1 | 2026-12-03 | 本批提交（豁免账出表；仓内实版本 frontend/package-lock.json 的 node_modules/uuid = 11.1.1，声明见 frontend/package.json 的 overrides） |
| 2026-12-03 批次摘要（豁免账漂移清理：mysql / black / uuid 三条已 fixed 条目出表 + 3 条 PYSEC 隐形豁免撤除，见 Issue #920） | — | 见 Issue #920 | 2026-12-03 | 本批提交 |

### 5.3 已关闭（僵尸/不影响）

| CVE | 包 | 关闭理由 | 日期 |
|---|---|---|---|
| GHSA-rj75-hqrm-r3gf / CVE-2026-104844（postcss-selector-parser 二次复杂度 CPU 耗尽；**eslint-plugin-vue 链那一份**） | postcss-selector-parser | 根 eslint-plugin-vue 嵌套的那份锁定 6.1.5 本身即 GHSA-rj75 的修复版（OSV fixed_in 6.1.5 / 7.1.3），与 5.2 表中 finops-dashboard 链（7.1.5 → 7.1.6）不是同一条依赖，不受影响。Dependabot 反复报此条是**升级路径断裂**所致：6.x 内无更高版本，7.x 是 major 且会打破 eslint-plugin-vue（与 5.2 表末行同源判断）。已在 `.github/dependabot.yml` 对该包加 ignore，**仅阻断无解的版本升级路径，安全更新通道不受影响**；锁文件未改、运行时行为未变 | 2026-12-02 |
| PYSEC-2026-3865（mlflow AI Gateway SSRF via unvalidated api_base） | mlflow | 隐形豁免撤除：OSV introduced=3.13.0、last_affected=3.15.2 ⇒ 本仓三组件现钉 mlflow 3.18.0，不在受影响区间；本机 12 个 Python 组件不带豁免跑 pip-audit 全绿 | 2026-12-03 |
| PYSEC-2026-3552（cryptography PKCS#7 EnvelopedData Bleichenbacher oracle） | cryptography | 隐形豁免撤除：OSV introduced=44.0.0、fixed=50.0.0 ⇒ 实测 12 个组件的解析闭包里没有 cryptography | 2026-12-03 |
| PYSEC-2026-3447（setuptools MANIFEST.in NFC/NFD 归一化不一致） | setuptools | 隐形豁免撤除：OSV introduced=0、fixed=83.0.0 ⇒ 实测 12 个组件的解析闭包里没有 setuptools（非运行时依赖） | 2026-12-03 |
| 2026-12-03 批次摘要（3 条 PYSEC 隐形豁免撤除 + 依赖豁免账漂移门禁上线，见 Issue #920） | — | 见 Issue #920 | 2026-12-03 |

### 5.4 2026-12-24 jjwt Dependabot dismiss 执行（主理人签字，tolerable_risk）

> **签字原文**：主理人在本会话决策卡上选择「签字按 tolerable_risk dismiss」⇒ 授权范围＝GHSA-j78m-9g88-c867 的 16 条告警（#132–#147），理由＝`tolerable_risk`。
>
> **上游无修复版证据**：OSV GHSA-j78m-9g88-c867（JWT vulnerable to memory exhaustion through unbounded JWE decompression；CWE-400）affected `last_affected=0.13.0`；2026-12-24 查询 Maven Central `io.jsonwebtoken:jjwt-impl` `maven-metadata.xml` 最新版本即 `0.13.0`；本仓 16 个模块直接声明 `jjwt-impl 0.13.0`（runtime scope），无法升版。已登记 `docs/dependency-vuln-exemptions.yaml`（`GHSA-j78m-9g88-c867`，16 个 `declared` 块，`expired_at: 2027-01-31`）。
>
> **执行与回读**：PATCH `repos/Levango7/DataEngineBDP/dependabot/alerts/{132..147}` `state=dismissed` + `dismissed_reason=tolerable_risk` + 188 字符 `dismissed_comment`（含 GHSA、上游无修复版与豁免账指针）⇒ **16/16 ok**；随即复核 `state=open` 集合已无 `io.jsonwebtoken:jjwt-impl`。
>
> **依赖面不变**：dismiss 只作用于告警面，16 个模块仍声明 `0.13.0`；上游发布修复版后按同一豁免复核并升级，不直接续 dismiss、不删豁免前先证明已修复。

### 5.5 2026-12-26 上游阻塞项复核（7 条 open security issues）

> 对 #1031–#1037 逐条用 Maven Central `maven-metadata.xml` 复核（2026-12-26）：
> hive-jdbc 最新 4.2.1（需 JDK 21）、Jetty 9.4 线最新 9.4.58、hadoop-client-runtime 最新 3.5.0（仍 shade 旧库）、spark-core 最新 3.5.10（shade 同 3.5.9）、Parquet 最新 1.18.2（仍受影响）、swagger-ui 最新 5.36.0（仍内嵌 DOMPurify 3.4.17）、Spark CVE-2018-17190 仍无修复版。
> 结论：**7 条均维持原豁免/接受**，解锁条件不变；复核结论已逐条回写 issue 评论。
> 完整证据盘点与残留风险见 [`docs/security-assurance-2026-12-26.md`](security-assurance-2026-12-26.md)。

---

## 六、已知局限

- 本机（本会话）无法直接访问 GitHub Security tab（服务端配额限制 429/410），但已由拥有 GitHub 权限的人现场核对：Dependabot alerts Open = 0，Closed = 0，仓库当前无未处理依赖告警。
  > **2026-10-23 订正**：这条同样不成立——原文保留留痕。实测同一 API 为 **30 条 open**（HIGH 4 / MEDIUM 24 / LOW 2），复核命令与分诊结果见 §5.1。另：本轮是通过 **REST API**（`gh api .../dependabot/alerts`）取的数，不是网页 Security tab，因此「本机无法访问 Security tab」这一限制**不影响取数**——该局限的表述本身也过时了。
- 镜像基座 CVE（`docs/trivy-image-ignore.yaml` 已记 18 条，到期 2026-12-01）与本文的依赖 CVE 是两张表，不混用。
- **2026-10-23 新增**：*依赖包*的限期豁免统一记在 `docs/dependency-vuln-exemptions.yaml`（新文件），本文只做分诊与结论；两处不要各记一份，免得对不上。
- **2026-10-23 新增**：`(owner)/(repo)` 的 Dependabot 安全更新开关（`automated_security_fixes`）本轮现查**不在 `security_and_analysis` 返回里**（即未启用），这解释了为什么 `black` / `pytest` / `echarts` 这些有修复版的告警长期没有 Dependabot 自己开安全 PR。是否重新打开属仓库设置变更，本批未动，留作独立决定。

---

## 相关文件

- `.github/dependabot.yml` — Dependabot 配置（维护模式，仅安全更新）
- `.github/workflows/security.yml` — Trivy 依赖与镜像扫描，CRITICAL/HIGH 门禁
- `scripts/trivy-sarif-report.py` — SARIF 渲染与门禁脚本
- `docs/trivy-image-ignore.yaml` — 镜像 CVE 豁免账（模板参考）
- `SECURITY.md` — 安全政策与报告流程
- [`docs/security/2026-12-20-owasp-dc-residual-risks.md`](security/2026-12-20-owasp-dc-residual-risks.md) — OWASP Dependency-Check 豁免与残留风险（2026-12-18→20 批次，解锁条件/复核）
