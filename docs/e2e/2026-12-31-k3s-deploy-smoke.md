# k3s 真实集群部署 + 冒烟记录（rc-checklist 6.4 / 6.5 收口，2026-12-31）

> 基线：main `3617850f` ｜ 环境：WSL2 Ubuntu-24.04 docker 内 k3s v1.30.8+k3s1（单节点，用户 2026-12-11 裁定「最多只能 docker 跑」）
> 结论：**核心 6 服务 6/6 Pod 1/1 Running，`scripts/smoke-test.sh` 全部 PASS**；四环境 kubeconform 复验 4×19 资源 Valid 0 Invalid 0 Errors。

## 1. 部署形态

| 项 | 值 |
|----|----|
| 集群 | rancher/k3s:v1.30.8-k3s1（docker `--privileged`，节点 `88ae87381390` Ready） |
| 部署方式 | `helm upgrade --install dataengine dataenginebdp-umbrella -n dataengine -f deploy/local/values-local-core.yaml`（复刻 CI kind-smoke 语义，仅省去本地构建镜像） |
| 镜像 | `ghcr.io/levango7/sq-{encaps-layer,sql-gateway,catalog,rule-engine,nl2sql,open-api-catalog}:latest`（GHCR build.yml 主分支产物，匿名 manifest 实测全部 200） |
| 就绪 | 6/6 Pod 1/1 Running，0 重启（删除卡住的 Pod 用本地导入镜像重建后 ~60s 全就绪） |

## 2. 冒烟结果（scripts/smoke-test.sh，退出码 0）

| 检查 | 结果 |
|------|------|
| encaps-layer / sql-gateway `/actuator/health` | PASS |
| catalog / rule-engine / open-api-catalog `/api/v1/health` | PASS |
| 容器非 root（runAsUser 65532/1000/1001） | PASS（无 WARN） |
| 镜像来源 GHCR 自研 | PASS（无 WARN） |
| catalog JWT 密钥注入（≥32 字符） | PASS（48 字符） |
| 四环境 Profile 渲染（xinchuang/onprem/publiccloud/privatecloud） | PASS |

## 3. 部署过程暴露的环境问题（非产品缺陷，处置留档）

| # | 现象 | 根因 | 处置 |
|---|------|------|------|
| 1 | Pod 全部卡 ContainerCreating（15 分钟 helm --wait 超时） | k3s 内 containerd 访问 `registry-1.docker.io` i/o timeout，**连沙箱镜像 `rancher/mirrored-pause:3.6` 都拉不到**（本机对 docker.io 直连受限） | 用带镜像加速的 docker daemon 拉全部 7 镜像（pause + 6 服务）→ `docker save` → `docker cp` → `ctr -n k8s.io images import` 导入 k3s → 删 Pod 重建 |
| 2 | WSL 侧 `wsl` 调用间歇 `WSAETIMETOUT` | WSL VM 在重负载下连接超时（既有环境特征） | 长命令一律写脚本文件后台跑；必要时 `wsl --shutdown` 重启（k3s 容器与部署状态无损，`docker start` 后集群/Release 均在） |
| 3 | registries.yaml 的 ghcr.io→ghcr.nju.edu.cn 镜像未生效 | docker.io 沙箱镜像先挡住，Pod 未走到业务镜像拉取 | 同 #1（镜像全量导入本地，绕开两类外网依赖） |

## 4. kubeconform 四环境复验（6.4）

- 本机直连 `raw.githubusercontent.com` 仍被重置（wsarecv，与 2026-12-26 记录一致）⇒ 走**本地 schema 镜像**：经镜像代理下载 `deployment/service/configmap/secret` 四类 schema（本渲染子集只含这 4 个 kind），`python -m http.server` 起本地源。
- 结果：xinchuang / onprem / publiccloud / privatecloud 各 **19 资源 Valid 19 / Invalid 0 / Errors 0**。
- CI 侧证据：Local E2E「Profile Render Check」（helm template 四环境 + kubeconform -strict）在 RC tag 提交 `6e8856a6`（run 51793647482）与 main `2fd218e1`（run 52624690630）均 success。

## 5. 6.5 的三条证据线

1. **本报告**：k3s 部署 + 6/6 Pod Running + smoke 全 PASS（独立于 CI 的本机复现）。
2. **CI kind-smoke（RC tag `6e8856a6`）**：run 51793647482 success——Profile Render + Kind Smoke Test 双 success（kind 集群 + CI 内构建 6 镜像 + 部署 + smoke）。
3. **CI kind-smoke（main `2fd218e1`）**：run 52624690630 success（push 触发）。

## 6. 边界（如实写明）

- 本机 k3s 为 x86_64 单节点，**不等同**信创/公有云/私有云真机（四环境交付轴口径不变：真机验证仍按 `docs/环境验证状态.md`）。
- nl2sql 已部署（1/1 Running）但不在 smoke-test.sh 的 5 服务清单内（与 CI kind-smoke 同口径）。
- 重型基础设施（Doris/Flink/Spark/Trino/Kafka）未部署（与 local-up.sh 核心子集口径一致）。
