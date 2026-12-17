# syntax=docker/dockerfile:1
# 多阶段构建：构建阶段
ARG BASE_REGISTRY=docker.m.daocloud.io

FROM ${BASE_REGISTRY}/library/golang:1.26-alpine AS builder
ARG TARGETARCH

WORKDIR /build

# 先拷贝 go.mod 以利用 Docker 层缓存加速依赖下载。
COPY go.mod ./
RUN go mod download

# 拷贝源码并构建静态二进制。
COPY . .
RUN CGO_ENABLED=0 GOOS=linux GOARCH=${TARGETARCH} go build -ldflags="-s -w" -o dqctl .

# 运行阶段：最小化镜像
FROM ${BASE_REGISTRY}/library/alpine:3.20

# brotli-libs 基座为 1.2.0-r1（CVE-2026-111497），Alpine 仓库已有修复版 1.2.1-r0；
# libexpat 的豁免记的是 2.8.5-r0→2.9.0-r0，2026-11-02 新拉基座已随上游重建到
# 2.9.0-r0，但 CI 可能复用旧层，故一并列入升级。docs/trivy-image-ignore.yaml 的
# 豁免按 CVE 号全局生效，出货镜像仍须构建期自证修复（与已兜底的 8 个文件同口径）。
# musl/musl-utils（2026-11-06 补）：CVE-2026-107891（HIGH，1.2.5-r3→1.2.5-r4），
# alpine:3.20 基座引用被 Trivy Image Scan 命中；出货镜像构建期自升，基座引用那一面
# 记限期豁免（同族口径）。
RUN apk upgrade --no-cache libexpat brotli-libs musl musl-utils busybox busybox-binsh ssl_client

# 创建非 root 用户。
RUN addgroup -S app && adduser -S -G app app

WORKDIR /app

# 从构建阶段拷贝二进制。
COPY --from=builder --chown=app:app /build/dqctl /usr/local/bin/dqctl

# 确保 app 用户对工作目录可写。
RUN chown -R app:app /app

# 切换非 root 用户运行。
USER app

ENTRYPOINT ["dqctl"]