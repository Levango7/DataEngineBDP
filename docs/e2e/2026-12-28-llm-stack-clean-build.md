# llm-gateway + evaluation 干净环境 compose 构建复现（2026-12-28，B-27）

> 时间：2026-12-28 21:28–21:34（Asia/Shanghai）
> 环境：WSL2 Ubuntu-24.04，Docker 29.1.3，`BASE_REGISTRY=docker.m.daocloud.io`
> 范围：只重建并启动 `llm-gateway`、`evaluation` 两个服务；不声明其它 compose 服务在本机全部可构建。

## 修复前现象

`docker compose build llm-gateway evaluation` 在本机干净环境曾停滞：

- `llm-gateway` runtime 的 `RUN apk add --no-cache ca-certificates tzdata curl` 长时间无输出；
- `evaluation` 的 `apt-get update` 在下载 `deb.debian.org` 的 `trixie/main Packages`（9.6 MB）时等待 >4 分钟并被超时终止。

根因是构建时默认的 Alpine/Debian 包源在本机网络不可用/极慢，镜像本身和环境并非源码错误。

## 修复

- `platform/llm-gateway/Dockerfile`：runtime 阶段增加 `ALPINE_MIRROR`（默认 `https://mirrors.aliyun.com/alpine`）与 `ALPINE_FALLBACK_MIRROR`（默认 `https://dl-cdn.alpinelinux.org/alpine`）；按 `/etc/alpine-release` 的 vX.Y 重写 `/etc/apk/repositories`，每个 `apk` 操作 120s 超时，失败自动切换回退源，两个源都失败才构建失败。
- `platform/llm-gateway/evaluation/Dockerfile`：增加 Debian 主/安全源及 pip 索引镜像构建参数（默认阿里云，失败回退 `deb.debian.org` / `pypi.org`）；`apt-get update/install` 与 `pip install` 均有超时和回退，保持 Debian 包签名校验不变。
- 新增 `scripts/repro-llm-stack-build.sh`：一键复现这两个服务的 compose 构建，支持 `BASE_REGISTRY`、`BUILD_TIMEOUT` 与镜像源环境变量覆盖，并在成功后用 `docker image inspect` 校验镜像存在。

## 实测

```text
docker compose build llm-gateway evaluation   # 2026-12-28 21:28:26 → 21:33:53，rc=0（5m27s）
docker compose up -d --wait llm-gateway evaluation   # rc=0
llm-gateway health: {"component":"llm-gateway","providers":["mock"],"status":"UP","version":"0.2.0"} [200]
evaluation health: {"status":"UP","service":"llm-evaluation","version":"0.1.0"} [200]
docker compose down --remove-orphans          # rc=0
bash scripts/repro-llm-stack-build.sh          # rc=0（cached rebuild）
shuqing/llm-gateway:0.2.0 sha256:ceaab028e7bbef27b1384de5b821881c578f744cbcefa94c5ca333cd158c5889
shuqing/evaluation:0.1.0 sha256:299de2fa25a2be0e1062b9e88bd104117af305e597a798a6cfc12d3a59fd0d5f
```

## 边界

- 本次只验证了 `llm-gateway` + `evaluation` 的构建与启动/健康/停止；不证明整个 compose 栈（其它 30 个服务）在任意干净网络均可成功构建，整个栈仍以 CI Integration Test / Build 为权威。
- 默认使用阿里云镜像 + 官方源回退；镜像源可用性仍受网络影响，失败时日志会明确区分源与阶段。没有把这一项写成“生产就绪”。
