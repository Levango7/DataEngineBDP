# Markdown Lint 门禁范围契约

> 口径版本：v1（2026-12-08）· 状态：生效 · 配套账本：`scripts/markdown-lint-scope.json`
>
> 本文件是「哪些 Markdown 必须被 markdown-lint 校验」的口径解释与裁决记录。事实源分三处，各管一件事：

| 角色 | 落点 | 管什么 |
| --- | --- | --- |
| 覆盖事实源 | `.github/workflows/ci.yml` 的 `Markdown Lint` 作业 | 每条 `markdownlint '<glob>'` 调用 = 一个已纳入范围 |
| 账本 | `scripts/markdown-lint-scope.json` | 延期 / 排除两类路径，以及理由、账量、下一批 |
| 机器校验 | `scripts/check-markdown-lint-scope.py` | 红线 R1–R7，CI 必跑（`bash-check` 作业） |

改口径的顺序：先改本文件，再改账本与 `ci.yml`，三者必须同 PR 落地。

## 一、为什么立这份契约

四个已发生过的失效，都由本契约堵住：

1. **覆盖面账目靠人工数，而且数错过**。2026-12-08 实测：`git ls-tree -r --name-only HEAD`（文本模式）在 `core.quotePath` 下把中文路径转义并加引号，`endswith('.md')` 失配，全仓 `.md` 被数成 **311**（实为 **475**），漏算 **164** 个中文路径文件。清单口径从此固定为 `git ls-tree -r --name-only -z HEAD`（NUL 分隔）。
2. **违规统计口径也会错**。markdownlint 逐文件路径调用会假绿（单文件不加载目录上下文），早期探针因此报「零违规」。所有统计必须按**目录 glob** 调用后再按文件归组。
3. **glob 拼错等于静默空转**。PR #949 的 `compgen -G "platform/batch-pipeline/docs/**/*.md"` 在 globstar 默认关闭时命中 0 个 ⇒ 恒走 else 分支空转，runner 日志只留下 `::warning::…跳过`。现役 35 处含 `**` 的判空守卫（全部在 `Markdown Lint` 作业内，2026-12-10 实测；口径：`Markdown Lint` 作业内 `if compgen -G "<含 ** 的 glob>"` 的守卫行数；实测守卫 35、`shopt -s globstar` 35、守卫缺 globstar 0 处、作业外守卫与 `shopt -s globstar` 各 0 处）均已显式 `shopt -s globstar`，且由 R6 机器强制。
4. **新增 `.md` 默认落在盲区**。此前没有任何机制阻止在未纳入目录里新增文档、改坏了不红。R1 就是堵这个洞。

## 二、三分类口径

每个 tracked 的 `.md` 必须且只能落在一类：

| 分类 | 判定条件 | 事实源 | 违反后果 |
| --- | --- | --- | --- |
| 已纳入 | 被某条 `markdownlint '<glob>'` 覆盖 | `ci.yml` | 违规 ⇒ lint 作业红 |
| 延期 | 未被覆盖，但在账本登记（带理由、账量、下一批） | `scripts/markdown-lint-scope.json` | 账量漂移 ⇒ R3 红 |
| 排除 | 明确不纳入（带理由，可带机器守卫） | `scripts/markdown-lint-scope.json` | 守卫失守 ⇒ R4 红 |

**未登记 = 红（R1）**：既没被任何 glob 覆盖、也没登记在账本里 ⇒ 门禁红。新增 `.md` 必须落在已纳入范围内，或先在账本登记延期，这是本契约的核心约束。

## 三、账目基线（2026-12-08 实测，origin/main `3057294f` + 第七批改动）

| 项 | 数 | 口径 |
| --- | --- | --- |
| tracked `.md` | 476 | `git ls-tree -r --name-only -z HEAD` |
| `ci.yml` glob | 36 | `Markdown Lint` 作业内的 `markdownlint` 调用数 |
| 已纳入 | 189 | 根 7 / `docs` 90 / `platform` 54 / `scripts` 5 / `docker` 1 / `deploy` 1 / `examples` 1 / `ske` 3 / `frontend` 5 / `tests` 22 |
| 延期 | 285 个 `.md` / 959 处违规 | `design` 278/865、`releases` 7/94 |
| 排除 | 2 个 `.md` / 43 处违规 | `.github/pull_request_template.md` 1/2、`.zcode/plans` 1/41 |
| 未登记 | 0 | R1 实测通过 |

未纳入集合（延期 959 + 排除 43 = **1002 处**）的规则分布：MD032×384、MD022×214、MD047×160、MD056×117、MD031×92、MD055×11、MD058×8、MD028×6、MD012×5、MD037×4、MD041×1。

## 四、分层裁决（每目录一档）

| 档 | 范围 | `.md` | 违规 | 判定 | 理由与证据 |
| --- | --- | --- | --- | --- | --- |
| T1 | 根 / `docs` / `platform` / `scripts` / `docker` / `deploy` / `examples` / `ske` / `frontend` / `tests` | 189 | 0 | 已纳入且已绿 | 36 条 glob 覆盖，第七批后各 glob 实测 rc=0；`tests` 于 2026-12-08 由 T2 升入 T1（原 T2 档 37 处违规已清零，见第八节第七批行） |
| T2 | `releases` | 7 | 94 | 延期·含表格语义 | 65 处是表格问题：`ga-checklist.md` 55 处 MD056 为「表头声明 5 列、数据行 6 列」；`RELEASE-NOTES.md` 10 行表格被拆行（行尾 `\` 接次行首）连带 MD055×11 / MD056×10 |
| T3 | `design` | 278 | 865 | 延期·大工程 | 原 311 处（MD025×117 / MD050×182 / MD024×12）不是文档问题，而是 `design/详细设计/` 下 8 个文件头部有 **2 个 BOM**（`ef bb bf ef bb bf`）导致的 linter 解析错位；**2026-12-08 已字节级剥掉多余的 1 个 BOM**（2 → 1，正文逐字未动），该 311 处随之归零（目录级因果实测 1176 → 865）。余下 865 处里 MD056×52 仍需逐表判断 |
| T4 | `.github/pull_request_template.md`、`.zcode/plans` | 2 | 43 | 排除 | 见第六节 |

T1–T3 全部是「在册」，T4 是「在册但明确不纳入」。两者的区别是：T4 必须带守卫或后续裁决入口，不能只是「暂时不管」。

## 五、纳入规则（体例）

1. **每目录一条校验步**，glob 形如 `<目录>/**/*.md`；仓库根目录用 `*.md`。
2. **判空必须显式 `shopt -s globstar`**：`globstar` 默认关闭时 `**` 只匹配一层，会让「有文件」被判成「无文件」而空转。**由 R6 机器强制**——含 `**` 的判空守卫所在 shell 块内若没有先于守卫的 `shopt -s globstar`，门禁判红。
3. **不设 `--ignore`，不在 `.markdownlint.json` 增豁免项**：违规要么修掉，要么走第六节的排除登记。
4. **统计口径**：目录 glob 调用 markdownlint 后按文件归组；清单口径用 `git ls-tree -r --name-only -z HEAD`。
5. **修法边界**：只改 Markdown 格式与 `ci.yml`，不改可执行代码逻辑、依赖 pin、config 内容；Markdown 改动不得改变文档语义。表格列数与断行属**内容边界动作**，须单独裁决后执行。
6. **留痕**：台账 `docs/KNOWN-FAILURES.md` §六 #104 续段（不新增编号）+ 变更日志追加 1 行 + 板面 `docs/messageboard/board.md` 置顶 1 行，作者 `zcode`。
7. **生成物口径**：脚本产出的 Markdown **不豁免、也不单独排除** —— 先把生成器的输出改 lint 干净，再随所在目录一并纳入。理由：门禁管的是会被评审与合并的仓库内容，生成物的格式责任在代码侧。实例：`tests/nl2sql-benchmark/accuracy_report.md:109` 的行尾空格来自生成器在 HTTP 失败时拼出空错误串（`tests/nl2sql-benchmark/run_benchmark.py` 渲染报告的分支），改生成器即可根治；`tests/performance/benchmark_report.md` 当前 0 违规，但生成器每次重跑都会覆盖它（`ci.yml:3812` 运行、`:3814-3821` 上传 artifact）。

8. **判空守卫与 lint 调用必须同源**：守卫按 glob A 判空、实际 `markdownlint` 按 glob B 校验 ⇒ A 命中 0 时该步恒走 else 分支（只 `echo "::warning::…跳过"`，不 fail）⇒ 目录被静默跳过而机器全绿。**由 R7 机器强制**——同一 shell 块内守卫的 glob 与紧随其后的 `markdownlint` 调用 glob 不一致即判红；根目录守卫 `*.md` 同样纳入判定。

## 六、排除规则

1. 只允许**文件级 / 显式路径**排除；目录级整排除须先有裁决记录（当前无目录级排除）。
2. 每条排除必须有 `reason`；有守卫的必须挂守卫，守卫由 CI 机检，不靠人记。
3. **排除必须真的不落在任何 glob 内**：若被排除的文件同时被某条 glob 覆盖，那条 glob 照样会 lint 它，排除就成了假豁免。现役两条排除都不在任何 glob 内（`.github/` 与 `.zcode/` 未被任何 glob 覆盖）。
4. 排除项若将来变得可纳入（如生成物修好），走「撤销排除 + 纳入门禁」的正常流程，由 R3 的账量校验提醒同步。

当前两条排除：

| 路径 | `.md` | 违规 | 理由 | 守卫 |
| --- | --- | --- | --- | --- |
| `.github/pull_request_template.md` | 1 | 2 | GitHub PR 模板的刻意结构：首行是 BOM + HTML 注释块（`:1-5`）、第一个标题是 `## 变更描述`（`:7`）、末尾无 LF（`:125`）。MD041 要求首行是顶层标题，而加 H1 会破坏仓内「PR body 保留全部 15 个标题（13 个 `##` + 2 个 `###`）」的既有契约；MD047 修掉后 MD041 仍在，故整文件排除 | `heading_counts`：`##` = 13、`###` = 2 |
| `.zcode/plans` | 1 | 41 | 本地 agent 会话计划产物（唯一提交 `9a43d9fd`，2026-09-12），不是仓库交付文档；是否解除跟踪另行裁决 | 无（理由已写明后续裁决入口） |

## 七、机器校验红线

`scripts/check-markdown-lint-scope.py` 在 `ci.yml` 的 `bash-check` 作业里跑两遍：先 `--self-test`（10 例合成正反例），再真跑。任一红线命中即 exit 1。

| 编号 | 红线 | 堵住的坑 |
| --- | --- | --- |
| R1 | 未登记：tracked `.md` 既未被任何 glob 覆盖，也不在账本里 | 新增文档落在盲区 |
| R2 | 重复归属：同一文件被多条 glob 覆盖，或同时被 glob 覆盖与账本命中 | 口径重叠、账本留旧条目 |
| R3 | 账本漂移：条目 `md_count` 与实测不一致；排除项未命中任何 tracked `.md` | 欠账账目与实际脱节 |
| R4 | 守卫失守：排除项的机器守卫不成立 | 排除变成无人看管的洞 |
| R5 | 空 glob / 不认得的 glob 形态：某条 glob 未命中任何 tracked `.md`，或形态不在契约口径内 | glob 拼错 ⇒ 静默空转（PR #949 同型） |
| R6 | globstar 缺失：`Markdown Lint` 作业里含 `**` 的判空守卫，其所在 shell 块内没有先于守卫的 `shopt -s globstar` | 删掉 `shopt` ⇒ `**` 只匹配一层 ⇒ 判空命中 0 ⇒ 静默空转（PR #949 同型，此前只写在文档里、机器不查） |
| R7 | 守卫与 lint 不同源：同一 shell 块内，判空守卫的 glob 与紧随其后的 `markdownlint` 调用 glob 不一致 | 守卫按 A 判空、lint 按 B 校验 ⇒ A 命中 0 时该目录被静默跳过（else 分支只 warning 不 fail）⇒ 机器全绿而该目录完全不被 lint |

R6 的判定粒度是 **shell 块**（每个 `run:` 键 + 其缩进正文各算一块），不是 step：GitHub Actions 的每个 `run:` 都是独立 shell 进程，`shopt` 不跨块传递；写在守卫之后同样无效。根目录守卫 `*.md` 不含 `**`，单层匹配本就是它的语义，不在 R6 范围内。R6 报红时给出守卫所在行号与缺失事实。

R7 的判定粒度与 R6 同口径 = **shell 块**：守卫与 `markdownlint` 调用必须同属一个 `run:` 块才配对（跨块引用不成立，因为每个 `run:` 都是独立进程）。配对规则是「守卫之后的第一条 `markdownlint` 调用」；块内有守卫却没有任何后续 lint 调用，同样判红。根目录守卫 `*.md` 纳入 R7 判定（它与 `markdownlint '*.md'` 也应一致）。R7 报红时给出守卫所在行号、两处 glob 与 lint 调用的行号。R1/R5 只查 lint glob 自身是否命中 tracked `.md`，**不查守卫与 lint 是否同源**，故需 R7 独立兜住。

## 八、批次顺序

| 批次 | 范围 | `.md` | 违规 | 性质 | 前置与边界 |
| --- | --- | --- | --- | --- | --- |
| 第七批 | `tests` 整目录 | 22 | 37 | 机械 + 1 处生成器格式 | **已完成（2026-12-08）**：37 处清零（MD047×17 / MD032×13 / MD031×6 / MD009×1，18 个文件含违规），2 个生成器的输出格式改源头（`tests/nl2sql-benchmark/run_benchmark.py` 渲染层 `.rstrip()`、`tests/performance/run_benchmark.py` 块引用说明段），`tests/**/*.md` 已纳入门禁（glob 35 → 36）；不改测试逻辑 |
| 第八批 | `releases` 整目录 | 7 | 94 | 内容边界（表格） | 补表头列声明、合并被拆行；不改数据单元格、状态、日期与结论文字 |
| 第九批 | `design/详细设计` | 52 | 450 | 机械 | **BOM 归一已完成（2026-12-08）**：8 个双 BOM 文件剥掉多余的 1 个 BOM（2 → 1，与仓内单 BOM 文件形态一致），一次消掉 311 处误判（1176 → 865）；余 450 处待机械清零 |
| 第十批 | `design/deploy` | 131 | 37 | 机械 | 发布权威副本，改动后与 chart 目录同步核对 |
| 第十一批 | `design/v2.0` | 32 | 198 | 机械 + MD056×49 表判断 | 逐表判断补表头列还是拆数据行 |
| 第十二批 | `design` 其余子目录 + 根级 | 63 | 180 | 机械 | `UI设计` 4/92、根级 6/18、`planned` 6/13、`安全` 10/12、`运维` 8/11、`数据建模` 3/7、`培训` 5/6、`测试` 6/6、`场景模拟` 5/5、`交付` 3/3、`开发规范` 4/4、`接口规范` 2/2、`部署` 1/1 |
| — | `.github/pull_request_template.md` | 1 | 2 | 排除 | 守卫：`##` = 13、`###` = 2 |
| — | `.zcode/plans` | 1 | 41 | 排除 | 是否解除跟踪另行裁决 |

顺序依据：先机械、后语义；先小、后大。`design` 的 4 批合计 278 个 `.md`，清零后 `design` 违规从 865 降到 0，再逐目录纳入门禁。

## 九、变更流程

- **新增 `.md` 落在未覆盖目录** ⇒ R1 红 ⇒ 要么把该目录纳入门禁，要么先在账本登记延期。
- **某延期目录清零** ⇒ 四件事必须同 PR：改 `ci.yml`（加 glob）、改账本（删延期条目）、改本文件（账目与批次表）、三处留痕。缺任一项 ⇒ R2/R3 红或账实不符。
- **排除项变更** ⇒ 改账本 + 本文件；有守卫的同步改守卫值，守卫失守即 R4 红。
- **口径本身变更**（改本文件）⇒ 走分支 + PR，合并前 required contexts 全绿，不直推 main。
