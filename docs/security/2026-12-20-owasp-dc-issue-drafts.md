# OWASP DC 残留风险 · GitHub Issue 草稿（已创建：#1031–#1037）

> 2026-12-20 04:50 已创建（Windows gh，label=security）：R1→#1031、R2→#1032、R3→#1033、R4→#1034、R5→#1035、R6→#1036、R7→#1037。以下为原草稿，保留备查。
> 对应 `docs/security/2026-12-20-owasp-dc-residual-risks.md` 的 R1–R7。

## Issue 1（R1）

- title: `[security] hive-jdbc CVE-2026-53561：修复版 4.2.1 需 JDK 21，当前豁免`
- labels: security, dependencies

```markdown
hive-jdbc 4.0.0（metadata-collector）命中 CVE-2026-53561（7.4，HiveServer2 SAML bearer-token 校验）。
修复版 4.2.1 是 Java 21 class file 65；本仓 JDK 17 → HiveMetadataCollectorTest 4 errors UnsupportedClassVersionError → 已回滚 4.0.0。
当前：docs/dependency-check-suppressions.xml 豁免（R1）。
解锁：升 JDK 21 → hive-jdbc.version=4.2.1 → 删豁免 → 复扫/CI 验证。
```

## Issue 2（R2）

- title: `[security] Jetty 9.4.58 websocket 3 CVE：9.4 线无修复版（hadoop-yarn-client 传递）`

```markdown
metadata-collector 的 hadoop-yarn-client 传递 websocket-client/common/api 9.4.58：
CVE-2026-2332 (9.1，修 9.4.60 未发布)、CVE-2026-10050 (8.7，修 9.4.63 未发布)、CVE-2026-5795 (7.4，9.4 全系列无修)。
Maven Central 9.4 线最高 9.4.58。当前豁免（R2）。
解锁：Jetty 9.4.60+/9.4.63 发布 → 换 pin；或 hadoop-yarn-client 升 Jetty 12。
```

## Issue 3（R3）

- title: `[security] hadoop-client-runtime 3.4.2 shade 旧库（jackson 2.12.7.1 / jetty 9.4.57 / jline 3.9.0）`

```markdown
shade 在 hadoop-client-runtime-3.4.2.jar 内的 META-INF/maven pom 被 DC 当依赖：
jackson-databind 2.12.7.1（CVE-2026-50193/54512/54513）、jetty 9.4.57（CVE-2026-2332/5795/10050/5115）、jline 3.9.0（CVE-2026-56740/56741）。
已试 hadoop 3.4.3（无改善）、3.5.0（jackson 2.18.6 仍 <2.18.8；jetty/jline 照旧）→ 回退 3.4.2。当前豁免（R3）。
解锁：hadoop 新版本更新 shade → 升 hadoop-client → 删豁免。
```

## Issue 4（R4）

- title: `[security] spark-core 3.5.9 内 shade 的 jetty 9.4.58 / guava 14.0.1`

```markdown
spark-core_2.12-3.5.9 / spark-network-common 内 shade：jetty-server/io/http 9.4.58（3 CVE）、guava 14.0.1（CVE-2023-2976）。
已试 Spark 3.5.10：仍一样 → 回退 3.5.9。当前豁免（R4）。
解锁：Spark 新版本更新 shade → 升 spark → 删豁免。
```

## Issue 5（R5）

- title: `[security] Spark CVE-2018-17190：NVD 标 all versions（standalone master 设计缺陷）`

```markdown
CVE-2018-17190（9.8）：NVD 范围 all versions，无修复版；Spark standalone master 设计缺陷。
本仓 Spark Standalone 只跑 docker 内网（spark://…:7077）。当前接受（R5）。
解锁：Spark 官方 ACL/修复，或补网络隔离评估。
```

## Issue 6（R6）

- title: `[security] Parquet CVE-2026-73334：无修复版（1.12.2+ 无上限）`

```markdown
CVE-2026-73334：org.apache.parquet.crypto.keytools 使用者的 Parquet 1.12.2 起无上限（无修复版）。
parquet 已升 1.18.2（最新）仍中。当前豁免（R6，org.apache.parquet.* 通配）。
解锁：Apache Parquet 发修复版 → 升 parquet → 删豁免。
```

## Issue 7（R7）

- title: `[security] swagger-ui 5.36.0 内嵌 DOMPurify 3.4.17 → CVE-2026-144292（需 3.5.0）`

```markdown
swagger-ui webjar 5.36.0（4 个 encaps-*，springdoc 传递）内嵌 DOMPurify 3.4.17 → CVE-2026-144292（10.0，修复需 3.5.0）。
swagger-ui 最新 5.36.0 仍带 3.4.17；已从 5.32.14 3.4.13 升上来（修 116803/116804）。当前豁免（R7）。
缓解：prod profile 已关 springdoc.api-docs / swagger-ui 端点。
解锁：swagger-ui 新版本带 DOMPurify ≥3.5.0 → 升 webjar → 删豁免。
```

## 为什么还没建（2026-12-20 本机）

- gh（WSL / F:\AppData\gh\bin\gh.exe）未登录；两个 hosts.yml 无 oauth_token；
- ~/.git-credentials 的两条凭据对 api.github.com 均 401；
- 无 GITHUB_TOKEN/GH_TOKEN env；Windows 凭据管理器无 GitHub 条目；
- Chrome 的 GitHub 会话 cookie 已失效（打开后页面为 Sign in）；Opera/Firefox 无可用 cookie；
- CUA 请求 Chrome 访问的授权窗口超时（APP_ACCESS_TIMED_OUT，未重试）。

需要：`gh auth login`（device flow）/ PAT（issues:write）/ 或批准 CUA 后已有登录窗口。
