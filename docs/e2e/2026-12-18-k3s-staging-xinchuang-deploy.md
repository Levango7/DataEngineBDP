# staging-xinchuang 真机部署记录（k3s / WSL2，B-2 部分进展）

> 日期：2026-12-18 ｜ 集群：WSL2 Ubuntu-24.04 内 k3s v1.37.2+k3s1（单节点 vanguardlea，Ready 35d）
> 命名空间：`dataengine-staging` ｜ 使用 `design/deploy/values/env/staging-xinchuang/`（本次新建）
> 结论：**4 个核心服务全部 2/2 Ready（8 Pod）** 且 `/api/v1/health` 均 200 status UP。
> 部署过程中暴露并修复 6 类真实缺陷（见 §3）。**不等同**「信创真机」验证：本机为 x86_64 WSL2、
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
| catalog | **2/2 Ready** | 一次成功，镜像 `ghcr.io/levango7/sq-catalog:latest` 从 ghcr 拉取成功；`/api/v1/health` → 200 `{"status":"UP","component":"catalog","version":"0.1.0"}` |
| rule-engine | **2/2 Ready** | 修复服务链接撞名 / tmp / data / JWT Secret 后经探针就绪；`/api/v1/health` → 200 `{"version":"0.1.0","component":"rule-engine","status":"UP"}` |
| sql-gateway | **2/2 Ready** | 启动 ~60s+，重启若干次后探针通过；`/api/v1/health` → 200 `{"status":"UP","component":"sql-gateway","version":"0.1.0"}` |
| encaps-layer | **2/2 Ready** | 启动 ~62s，被 liveness 掐死 → 开 startupProbe 后稳定 Ready；`/api/v1/health` → 200 `{"code":0,"message":"OK","data":{"status":"UP","component":"encaps-layer",...}}` |

> 健康验证方式：`kubectl port-forward -n dataengine-staging svc/<name>` 后 `curl /api/v1/health`（2026-12-18）。

## 3. 部署暴露并已修的真实缺陷

| # | 现象 | 根因 | 处置 |
|---|---|---|---|
| 1 | rule-engine 启动失败 `Invalid value '${RULE_ENGINE_PORT:8083}' for configuration property 'server.port'` | k8s 服务链接注入：同命名空间 Service 名 `rule-engine` 会注入 `RULE_ENGINE_PORT=tcp://IP:PORT` 环境变量，与 `application.yml` 的 `server.port: ${RULE_ENGINE_PORT:8083}` 撞名 | 11 个使用 `<X>_PORT` 占位符且缺该开关的 chart 模板加 `enableServiceLinks: false`（catalog 等已先修过，同型先例） |
| 2 | encaps-layer `FileNotFoundException logs/encaps-layer.log (Read-only file system)` | `readOnlyRootFilesystem: true` 下 logback 写 `logs/` 失败（chart 支持 `logs.enabled` 但 staging values 未开） | 4 套 env values（staging + 3 staging-*）的 encaps-layer 补 `logs.enabled: true` |
| 3 | rule-engine `Unable to create tempDir. /tmp is Read-only` | 同上，Tomcat 需 `/tmp` 可写（chart 支持 `tmp.enabled` 未开） | 3 个 Java chart（rule-engine/sql-gateway/encaps-layer）× 4 套 env values 补 `tmp.enabled: true` |
| 4 | sql-gateway / rule-engine `H2 FilePathDisk.open ... Read-only` | `data.enabled` 未开，H2 文件库写 `/app/data` 失败 | 同上补 `data.enabled: true` |
| 5 | rule-engine/sql-gateway/encaps-layer `No qualifying bean JwtAuthFilter` / `Could not resolve placeholder 'JWT_SECRET'` | chart 的 `auth.jwtSecretName` 为空 → 不注入 `JWT_SECRET` | 4 套 env values 的 3 个 chart 补 `auth.jwtSecretName: dataengine-jwt-secret`（键 `jwt-secret`）；集群内新建该 Secret（测试值） |
| 6 | encaps-layer 启动成功（`Started EncapsLayerApplication in 62.2s`）后仍被 liveness 掐死 | liveness `initialDelaySeconds: 30` + `periodSeconds: 10` × `failureThreshold: 3` ≈ 60s 判死，早于 62s 启动完成 | 4 套 env values 的 encaps-layer 开 `probes.startup.enabled: true`（chart 自带 startupProbe：10s × 30 = 300s 启动上限，通过后 liveness/readiness 才接管）→ 两个 Pod 稳定 1/1 Ready，0 重启 |

## 4. 未完成 / 待跟进

- **信创真机未验证**：无鲲鹏/海光/飞腾 + openEuler/麒麟/统信 + 国密证书/TLCP（本次仅 x86_64 WSL2 k3s）。
- `env-deploy-smoke-test.sh` 未跑通：它硬编码 dev/staging/pre-prod/prod 轴（context `kind-dataengine-dev` 等 + `*.dataengine.internal` 域名），与四环境交付轴不是一套口径。
- PG 链路**已验证**：集群内部署 postgres:16，4 服务切到各自 schema，`/api/v1/health` 全 200，写租户 201→读回 200→PG 直查行在位（见 `2026-12-18-k3s-pg-chain-verify.md`）；PG 用 emptyDir，未验证持久化可靠性。
- 其余 8 个有 values 的 chart（cost-model/dashboard/doris/flink/kafka/spark/superset/trino）本次未部署。
