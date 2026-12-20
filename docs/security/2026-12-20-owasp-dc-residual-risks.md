# OWASP Dependency-Check 豁免与残留风险（2026-12-18 → 12-20 安全修复批次）

> 记录：2026-12-20。适用 main `8721a88b`（前序 `9e0cdf33`、`4c835305`、`cf6ea2cb`、`8b116379`、`d530b7bd`、`3d74111e`）。
> 触发：Security workflow 自 2026-12-18 08:14 起红（漏洞库刷新，非代码改动；12-17 23:16 同一代码仍 success）。
> 范围：只记 **OWASP Dependency-Check** 的豁免（`docs/dependency-check-suppressions.xml`）里「不能修 / 未修」的**真实漏洞**；CPE 误报单列 §3。
> 豁免入口：`.github/workflows/security.yml` 的 `mvn ... dependency-check:check ... -DsuppressionFile=docs/dependency-check-suppressions.xml`。

## 1. 本批结果

- OWASP DC 失败模块：**10 → 8 → 4 → 0**。
- 2026-12-20 02:26（本地时）`8721a88b`：Security **success（8/8 job，含 Java OWASP Dependency-Check）**；CI success（25 job，含 Integration Test）；Quality Gate success。
- `docs/dependency-check-suppressions.xml` 当前 **28 条** suppression：**18 条 = 真实漏洞豁免**（§2，归为 7 个残留风险项），**10 条 = CPE 误报**（§3）。
- 升掉的（进 depMgmt / property，不在此表）：kotlin-stdlib(+jdk7/jdk8) 2.4.20、vertx 5.2.5（5 个工件）、dom4j 2.1.4、mysql-connector-j 26.10.0、hadoop-mapreduce-client-core / hadoop-client-api / hadoop-client-runtime 3.4.2、jline 3.30.14、jetty websocket 9.4.58、jetty-ee10 12.0.39、flink-shaded-zookeeper-3 3.8.8-20.1、flink 1.20.4（real-time-pipeline / stream-batch-scheduler）、parquet 1.18.2、zookeeper 3.9.7、tink 1.24.0、scala-collection-compat 2.14.0、swagger-ui webjar 5.36.0。

## 2. 真实漏洞豁免（接受 / 待解锁）

| ID | CVE（CVSS） | 工件（位置） | 为什么现在修不了（证据） | 当前缓解 | 解锁条件 |
|---|---|---|---|---|---|
| R1 | CVE-2026-53561 (7.4) | `org.apache.hive:hive-jdbc` 4.0.0（metadata-collector） | NVD：4.0.0–4.2.0 受影响，fixed 4.2.1。**4.2.1 是 Java 21 编译（class file 65）**，JDK 17 下 `HiveMetadataCollectorTest` 4 errors `UnsupportedClassVersionError`（CI Java Build & Test 红）→ 回滚 4.0.0 | HiveServer2 SAML bearer-token 校验（服务端组件）；本仓只是 JDBC 客户端，且采集走内网 | 升 **JDK 21** → `hive-jdbc.version=4.2.1` → 删豁免 → 复扫 |
| R2 | CVE-2026-2332 (9.1) / CVE-2026-5795 (7.4) / CVE-2026-10050 (8.7) | `org.eclipse.jetty.websocket:websocket-client/common/api` 9.4.58（metadata-collector，hadoop-yarn-client 传递） | Maven Central 9.4 线最高 **9.4.58**；NVD：2332 修 **9.4.60**、10050 修 **9.4.63**（均未发布）；5795 的 9.4 全版本受影响、无修复 | hadoop-yarn-client 的 websocket 客户端（非服务入口） | Jetty 9.4.60+/9.4.63 发布，或 hadoop-yarn-client 升级 Jetty 12 → 换 pin → 删豁免 |
| R3 | CVE-2026-50193/54512/54513、CVE-2026-2332/5795/10050/5115、CVE-2026-56740/56741 | **shade 在 `hadoop-client-runtime-3.4.2.jar` 内**：jackson-databind 2.12.7.1、jetty 9.4.57 全套、jline 3.9.0（内嵌 META-INF/maven pom 被 DC 当依赖） | 已 shade 进 jar，**不能**用 depMgmt 覆盖。试过 hadoop 3.4.3：同 3.4.2 无改善（仍 2.12.7.1 / 9.4.57 / 3.9.0）；3.5.0 的 jackson 2.18.6 仍 < 2.18.8、jetty/jline 照旧，跨 minor 未验证 → 未采用 | 仅 hadoop-client-runtime 内部 shade 副本；真实 classpath 的 jackson-databind 是 2.22.3、guava 33.7.2 | hadoop 新版本更新其 shade（3.5.0 也不够）→ 升 hadoop-client → 删豁免 |
| R4 | CVE-2026-2332/5795/10050、CVE-2023-2976 (7.1) | **shade 在 `spark-core_2.12-3.5.9` / `spark-network-common` 内**：jetty-server/io/http 9.4.58、guava 14.0.1 | 同 R3（shade）。试过 Spark 3.5.10：仍 jetty 9.4.58 / guava 14.0.1 → 无改善，回滚 | 同 R3 | Spark 升级到带新 shade 的版本 |
| R5 | CVE-2018-17190 (9.8) | `org.apache.spark:*` 3.5.9（stream-batch-scheduler，provided） | NVD 标 **all versions**（Spark standalone master 设计缺陷，无修复版） | 本仓 Spark Standalone 只在 docker 内网 `spark://…:7077`（compose 网络，非公网暴露） | Spark 官方 ACL/修复；或补网络隔离评估；无补丁则维持接受 |
| R6 | CVE-2026-73334 (8.1) | `org.apache.parquet:*`（含 iceberg-flink-runtime 内嵌 parquet-avro/column 1.17.1） | NVD 范围 1.12.2 起无上限 → **无修复版**；parquet 已升 1.18.2（最新）仍中 | 影响 `org.apache.parquet.crypto.keytools`（加密列工具）使用者 | 等 Apache Parquet 发修复版 → 升 parquet → 删豁免 |
| R7 | CVE-2026-144292 (10.0) | swagger-ui webjar 5.36.0 内嵌 **DOMPurify 3.4.17**（4 个 encaps-*，经 springdoc） | 需 DOMPurify **3.5.0**；swagger-ui 最新 5.36.0 仍带 3.4.17（已从 5.32.14 的 3.4.13 升上来，修了 116803/116804 两条）；无带 3.5.0 的 swagger-ui 发布 | **prod profile 已关** springdoc.api-docs / swagger-ui 端点（各模块 application-prod.yml）→ 仅 dev/test 可达 | 新 swagger-ui 带 DOMPurify ≥3.5.0 → 升 webjar → 删豁免 |

> 复核节奏：每次 Security 刷新后若转红先看本表；上表 7 项**每季度**（下个复核点 2027-03-31）复看上游是否已发修复版 / 是否满足解锁条件。
>
> **已建 GitHub issue（2026-12-20 04:50，label=security）**：R1→#1031、R2→#1032、R3→#1033、R4→#1034、R5→#1035、R6→#1036、R7→#1037。

## 3. CPE 误报（不是漏洞；豁免只为了让门禁不被误报打红）

| CVE | 被误配的工件 | 证据（NVD） |
|---|---|---|
| CVE-2004-0455 | `com.levango7.dataenginebdp:sql-gateway`（内部模块） | 2004 年 **www-sql（PHP）** 漏洞 |
| CVE-2026-54285 | `io.opentelemetry:opentelemetry-api` 1.62.0 | **opentelemetry-js**（Node.js / npm），非 Java 工件 |
| CVE-2017-15945 | `com.ververica:flink-connector-mysql-cdc` 3.0.1；`org.apache.flink:flink-connector-mysql-cdc` 3.6.0-1.20 | **Gentoo dev-db/mysql 安装脚本**漏洞 |
| CVE-2022-41137 | `org.apache.hive:hive-jdbc` 4.0.0 | NVD 只到 Hive **4.0.0-alpha1** |
| CVE-2023-37475 | `org.apache.avro:*` | **Hamba avro（Go）** |
| CVE-2024-52338；CVE-2026-111497 | `org.apache.arrow:*` | **Arrow R package**；**Google Brotli（C）** |
| CVE-2021-34538 | `org.apache.hive:hive-storage-api` 2.8.1 | Hive **服务端** <3.1.3 的 CREATE/DROP FUNCTION 授权；hive-storage-api 版本号不是 Hive 发布线 |
| 26 条 | `io.debezium:debezium-connector-postgres` 1.9.8.Final | 被匹配到 CPE `postgresql:postgresql:1.9.8` → 全是 PostgreSQL 服务端 CVE（2015–2026） |
| 6 条（CVE-2022-34917、2026-35554、2025-27817、2023-25194、2025-27819、2025-27818） | `org.apache.flink:flink-connector-kafka` 3.2.0-1.18 | 被匹配到 apache:kafka / kafka_connect 3.2.0.1.18 → Apache Kafka 服务端 CVE |

## 4. 怎么复核 / 重跑

```bash
# 本地（WSL，无 dotnet / raw.githubusercontent 不通 → 关两个 analyzer；CI 默认是开的）
cd platform/<module> && mvn org.owasp:dependency-check-maven:check -DskipTests -B \
  -DdataDirectory=/tmp/depcheck-data -DfailBuildOnCVSS=7 \
  -DsuppressionFile=/mnt/f/Nexus/DataEngineBDP/docs/dependency-check-suppressions.xml \
  -DassemblyAnalyzerEnabled=false -DretireJsAnalyzerEnabled=false
```

- **flink-cdc 本地要绕开 aliyun mirror**：本机 `/opt/maven/conf/settings.xml` 的 `<mirrorOf>*</mirrorOf>` 会把 pom 里声明的 OSGeo 仓库也劫持掉 → `mvn -s /tmp/settings-nomirror.xml -gs /tmp/settings-nomirror.xml ...`（CI 无此 mirror）。
- **RetireJS 本地**：`raw.githubusercontent.com` 不通时，把 jsrepository.json（经 GitHub contents API 取）放进 dataDirectory 可临时启用；CI 是正常联网的。
- **.NET Assembly Analyzer**：本机没 dotnet 会 `dotnet not found`；CI 有。
- 本地 WSL 的 `-DretireJsAnalyzerEnabled=false` 曾**藏住** swagger-ui 里 DOMPurify 的 3 条 10.0（4 个 encaps-* 的 CI 残留根因）——本地复验**必须**按 CI 默认 analyzer 口径（或至少开 RetireJS）。
- 改完 suppression 后建议跑：`python3 -c "import xml.etree.ElementTree as ET; ET.parse('docs/dependency-check-suppressions.xml')"`（XML 合法性）。

## 5. 相关

- `docs/dependency-check-suppressions.xml` — 28 条豁免（本条目的来源）
- `.github/workflows/security.yml` — Java OWASP Dependency-Check job
- `docs/security-vuln-triage.md` — Dependabot / Trivy 的 triage 口径（本文是 OWASP DC 的）
- `docs/security/2026-12-20-owasp-dc-issue-drafts.md` — 7 条待创建 GitHub issue 的草稿（标题/正文/标签）
- `docs/dependency-vuln-exemptions.yaml` — Dependabot/Trivy 口径豁免账（有 drift 门禁，本文条目**不入**该表）
