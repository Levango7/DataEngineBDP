# staging-xinchuang 真机部署记录（k3s / WSL2，B-2 部分进展）

> 日期：2026-12-18 ｜ 集群：WSL2 Ubuntu-24.04 内 k3s v1.37.2+k3s1（单节点 vanguardlea，Ready 35d）
> 命名空间：`dataengine-staging` ｜ 使用 `design/deploy/values/env/staging-xinchuang/`（本次新建）
> 结论：**部分成功** —— 4 个核心服务真实部署到 k3s，1 个（catalog）2/2 Ready；其余 3 个在启动链路上
> 暴露了 3 类真实缺陷（已修 2 类半），尚未 Ready。**不等同**「信创真机」验证：本机为 x86_64 WSL2、
> 无鲲鹏/飞腾/海光硬件、无 openEuler/麒麟/统信、无国密证书/TLCP —— 只是把信创 values 放到自建 K8s 上跑。

## 1. 本次落地的东西

| 项 | 内容 |
|---|---|
| 三个 staging-* 目录 | `values/env/staging-{xinchuang,publiccloud,privatecloud}/` 各 15 个 `*-values.yaml`（从 staging 继承）+ `ENV-PROFILE.yaml`（对齐 `profiles/*.yaml` 的差异维度：国密/TLCP/对象存储/架构/OS）|
| `env-profile-consistency-check.sh audit` | 之前 3 条 `PROMISE-BROKEN` → 现在 **EXIT 0 全部阶段通过**（阶段1-3 GATE 0 / AUDIT 0；阶段4 三套 dev/staging/prod 渲染 10/13 chart 通过，0 失败）|

## 2. 真实部署（staging-xinchuang → k3s）

```
helm upgrade --install catalog      charts/catalog      -n dataengine-staging -f values/env/staging-xinchuang/catalog-values.yaml
helm upgrade --install sql-gateway  charts/sql-gateway  -n dataengine-staging -f values/env/staging-xinchuang/sql-gateway-values.yaml
helm upgrade --install rule-engine  charts/rule-engine  -n dataengine-staging -f values/env/staging-xinchuang/rule-engine-values.yaml
helm upgrade --install encaps-layer charts/encaps-layer -n dataengine-staging -f values/env/staging-xinchuang/encaps-layer-values.yaml
```

### 最终状态（截至记录时）

| 服务 | 就绪 | 说明 |
|---|---|---|
| catalog | **2/2 Running（Ready）** | 一次成功，镜像 `ghcr.io/levango7/sq-catalog:latest` 从 ghcr 拉取成功 |
| rule-engine | **2/2 Running（Ready）** | 修复服务链接撞名 / tmp / data / JWT Secret 后经探针就绪 |
| sql-gateway | 0/2（1 个 Running 缓慢启动，liveness 连接被拒重启中） | 能起 Spring 上下文，启动 >60s 探针周期先到 |
| encaps-layer | 0/2（CrashLoop 后重启反复） | 启动链路已走到 JPA repository 扫描；仍被探针重启 |

## 3. 部署暴露并已修的真实缺陷

| # | 现象 | 根因 | 处置 |
|---|---|---|---|
| 1 | rule-engine 启动失败 `Invalid value '${RULE_ENGINE_PORT:8083}' for configuration property 'server.port'` | k8s 服务链接注入：同命名空间 Service 名 `rule-engine` 会注入 `RULE_ENGINE_PORT=tcp://IP:PORT` 环境变量，与 `application.yml` 的 `server.port: ${RULE_ENGINE_PORT:8083}` 撞名 | 11 个使用 `<X>_PORT` 占位符且缺该开关的 chart 模板加 `enableServiceLinks: false`（catalog 等已先修过，同型先例） |
| 2 | encaps-layer `FileNotFoundException logs/encaps-layer.log (Read-only file system)` | `readOnlyRootFilesystem: true` 下 logback 写 `logs/` 失败（chart 支持 `logs.enabled` 但 staging values 未开） | 4 套 env values（staging + 3 staging-*）的 encaps-layer 补 `logs.enabled: true` |
| 3 | rule-engine `Unable to create tempDir. /tmp is Read-only` | 同上，Tomcat 需 `/tmp` 可写（chart 支持 `tmp.enabled` 未开） | 3 个 Java chart（rule-engine/sql-gateway/encaps-layer）× 4 套 env values 补 `tmp.enabled: true` |
| 4 | sql-gateway / rule-engine `H2 FilePathDisk.open ... Read-only` | `data.enabled` 未开，H2 文件库写 `/app/data` 失败 | 同上补 `data.enabled: true` |
| 5 | rule-engine/sql-gateway/encaps-layer `No qualifying bean JwtAuthFilter` / `Could not resolve placeholder 'JWT_SECRET'` | chart 的 `auth.jwtSecretName` 为空 → 不注入 `JWT_SECRET` | 4 套 env values 的 3 个 chart 补 `auth.jwtSecretName: dataengine-jwt-secret`（键 `jwt-secret`）；集群内新建该 Secret（测试值） |

## 4. 未完成 / 待跟进

- **3 个 Java 服务仍未 Ready**：启动约 60s+，探针在就绪前重启（readiness/liveness 的 initialDelay 与资源约束需调）；需要继续排查是否还有 DB 依赖（staging values 的 `application.conf` 指向 `pg-*.staging.svc` 的 PostgreSQL，本次未部署）。
- **信创真机未验证**：无鲲鹏/海光/飞腾 + openEuler/麒麟/统信 + 国密证书/TLCP。
- `env-deploy-smoke-test.sh` 未跑通：它硬编码 dev/staging/pre-prod/prod 轴（context `kind-dataengine-dev` 等 + `*.dataengine.internal` 域名），与四环境交付轴不是一套口径。
