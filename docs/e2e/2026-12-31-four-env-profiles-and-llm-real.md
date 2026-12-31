# 四环境 Profile 部署验证 4/4 收口 + B-21 LLM 真实链路刷新（2026-12-31）

> 基线：main `0f1532e2` ｜ 环境：WSL2 Ubuntu-24.04 docker 内 k3s v1.30.8+k3s1（单节点）
> 结论：**四环境（xinchuang / onprem / publiccloud / privatecloud）的核心服务 Profile 部署 + 健康冒烟全部通过（配置验证 4/4）**；B-21 的 llm-gateway 真实上游链路在 Windows 原生直连下 3 passed。
> 边界：本机 k3s 为 x86_64 单节点——**「配置部署验证 4/4」不等同「真机 4/4」**（信创真机需鲲鹏/国产 OS/国密 TLCP；公有云/私有云需真实云资源）。真机轴口径仍按 `docs/环境验证状态.md` / B-22。

## 1. 四环境部署与冒烟矩阵（2026-12-18 与 2026-12-31 两轮合并）

| 环境 Profile | 日期 | 部署 | Pod 就绪 | 健康冒烟 |
|---|---|---|---|---|
| staging-xinchuang | 2026-12-18 | 4 chart（catalog/sql-gateway/rule-engine/encaps-layer）+ PG | 8/8（2/2×4） | `/api/v1/health` 或 `/actuator/health` 全 200（见 `2026-12-18-k3s-staging-xinchuang-deploy.md`） |
| onprem（本地数据中心） | 2026-12-26 之前 | kind（CI Kind Smoke Test） | 6/6 | smoke-test.sh 全 PASS（CI run 51793647482 / 52624690630） |
| staging-publiccloud | 2026-12-31 | 4 chart + PG（postgres:16，4 schema） | 9/9（catalog 2 + 三 Java 服务各 2 + PG 1） | **4/4 PASS**（catalog 8082 `/api/v1/health`、sql-gateway 8081 `/actuator/health`、rule-engine 8083 `/api/v1/health`、encaps-layer 8080 `/actuator/health`） |
| staging-privatecloud | 2026-12-31 | 4 chart + PG | 9/9（首轮 3 Pod 因单节点内存不足 Pending，拆掉 publiccloud 释放后全部调度成功） | **4/4 PASS**（同上端口矩阵；首轮 sql-gateway/rule-engine 两个 FAIL 为端口未就绪瞬态，复验全过） |

> publiccloud/privatecloud 的 PG 均为 ns 内 postgres:16（凭据 Secret + 4 schema 初始化 ConfigMap，与 xinchuang 轮同配方）；Java 服务 `DB_URL` 指向 `postgresql:5432` + `currentSchema`，PG 就绪后自愈。

## 2. 本轮（12-31）环境处置记录（非产品缺陷）

| # | 现象 | 处置 |
|---|---|---|
| 1 | staging-publiccloud 三个 Java 服务 CrashLoop（`UnknownHostException: postgresql`） | PG 未部署——预期依赖，按 12-18 配方部署后自愈 |
| 2 | k3s containerd 对 docker.io 超时（postgres:16 拉不到） | k3s registries.yaml 增 docker.io→daocloud 镜像源后重启，PG 正常拉取 |
| 3 | staging-privatecloud 3 Pod `FailedScheduling: Insufficient memory`（单节点装不下两套环境） | 顺序执行：publiccloud 验证完成并留档后拆 ns，内存释放后 privatecloud 全部调度 |
| 4 | 健康冒烟脚本首轮端口假设错误（Service 端口是 chart 定义 8081/8082/8083，非统一 8080） | 按 `kubectl get svc` 实际端口复验，4/4 PASS |

## 3. B-21：llm-gateway 真实上游链路刷新（当前 main）

- 环境：Windows 原生（当前 main `0f1532e2` 交叉编译 `llm-gateway.exe` v0.2.0，`LLM_GATEWAY_MOCK_MODE=false`，上游=宿主 magpie OpenAI 兼容网关 `127.0.0.1:3425`，免 WSL 转发）。
- 结果：`tests/integration/test_llm_gateway_real.py` **3 passed in 43.29s**：
  - `/health` 显示 qianwen 真实上游 UP；
  - 无 Bearer 401（鉴权在位）；
  - 真实 chat 往返 `status=200 finish=stop total_tokens=70 content='pong'`。
- 口径不变：**本地真实上游证据（刷新到当前 main），非 CI 证据**——B0 c2_real_dep 需要 GitHub Actions Secret 或自托管 runner，B-21 维持 open（本报告使其「本地证据」从 2026-12-25 刷新至 2026-12-31）。

## 4. 对 B-22 台账项的影响

B-22 出口原文要求「其余三环境各提交**真机**报告」。本轮提供的是**配置部署验证**（同一套 k3s 上按各环境 Profile values 部署），满足「一套主代码、四环境 Profile 零改动渲染+部署」的配置层验证；真机轴（信创硬件/公有云/私有云资源）仍待外部。B-22 建议更新为区分两层：配置层 4/4（本报告），真机层 1/4 待资源。

## 5. 证据可复核性与复现命令（2026-12-31 补记）

> 说明：本轮原始命令输出（`kubectl` / `curl` / `pytest` 完整 stdout）为本地执行记录，**未入库**；以下为可按原样复跑的复核命令，供读者独立验证。CI 证据（可外部核对）：`gh run view 51793647482`、`gh run view 52624690630`（均为 `Local E2E (kind + Karmada Multi-cluster)`，completed/success）。

- 部署结果复核（WSL2 k3s 节点）：`kubectl get pods -A -o wide`（publiccloud / privatecloud 两个 namespace 各 9/9 Running）。
- 健康冒烟（端口按 `kubectl get svc` 实际端口）：`curl -fsS http://<node>:8082/api/v1/health`、`curl -fsS http://<node>:8081/actuator/health`、`curl -fsS http://<node>:8083/api/v1/health`、`curl -fsS http://<node>:8080/actuator/health`。
- Profile 渲染：按 `design/deploy/values/env/staging-publiccloud/` 与 `design/deploy/values/env/staging-privatecloud/` 渲染 4 chart + PG（postgres:16）。
- B-21 本地真实链路：`LLM_GATEWAY_MOCK_MODE=false`（上游 `127.0.0.1:3425`）下 `pytest tests/integration/test_llm_gateway_real.py -q` ⇒ 3 passed。
