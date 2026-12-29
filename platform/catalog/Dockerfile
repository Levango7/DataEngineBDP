# syntax=docker/dockerfile:1.6

# 基础镜像仓库 ARG，便于在内网/国内切换镜像源
ARG BASE_REGISTRY=docker.m.daocloud.io
# BuildKit 自动提供 BUILDPLATFORM；默认值只用于没有 buildx 的 legacy local builder（只能本机平台）。
ARG BUILDPLATFORM=linux/amd64

# ============ 构建阶段 ============
# B-28：多架构构建时 arm64 builder 在 QEMU 下执行 go mod download 会超过 600s 挂起
# （amd64 builder 仅 ~60s）。Go 构建在 CGO_ENABLED=0 下无需目标平台模拟：在
# host amd64 的原生 golang 里交叉编译到 TARGETOS/TARGETARCH，runtime 仍是目标平台。
FROM --platform=${BUILDPLATFORM} ${BASE_REGISTRY}/library/golang:1.26-alpine AS builder
ARG TARGETOS
ARG TARGETARCH

WORKDIR /build

# 先复制依赖描述文件，利用层缓存加速依赖下载。
COPY go.mod ./
# 注意：本项目暂无 go.sum，使用 GOPROXY 拉取 gin。
ENV GOPROXY=https://goproxy.cn,direct

# 复制源码。
COPY . .

# mod下载在 QEMU 下比在 host 慢得多，go mod tidy 也会联网校验，故使用 download（安全且稳态）
RUN go mod download

# 静态编译，禁用 cgo 以适配 alpine 运行时。
RUN CGO_ENABLED=0 GOOS=${TARGETOS} GOARCH=${TARGETARCH} go build -trimpath -ldflags="-s -w" -o /out/catalog .

# ============ 运行阶段 ============
FROM ${BASE_REGISTRY}/library/alpine:3.20 AS runtime

# brotli-libs 基座为 1.2.0-r1（CVE-2026-111497），Alpine 仓库已有修复版 1.2.1-r0；
# libexpat 的豁免记的是 2.8.5-r0→2.9.0-r0，2026-11-02 新拉基座已随上游重建到
# 2.9.0-r0，但 CI 可能复用旧层，故一并列入升级。docs/trivy-image-ignore.yaml 的
# 豁免按 CVE 号全局生效，出货镜像仍须构建期自证修复（与已兜底的 8 个文件同口径）。
# musl/musl-utils（2026-11-06 补）：CVE-2026-107891（HIGH，1.2.5-r3→1.2.5-r4），
# alpine:3.20 基座引用被 Trivy Image Scan 命中；出货镜像构建期自升，基座引用那一面
# 记限期豁免（同族口径）。
RUN apk upgrade --no-cache libexpat brotli-libs musl musl-utils busybox busybox-binsh ssl_client

# 安装最小运行时依赖（ca-certificates 用于 HTTPS 调用，curl 用于 docker-compose healthcheck）。
RUN apk add --no-cache ca-certificates tzdata curl

# 创建非 root 用户。
RUN addgroup -S app && adduser -S -G app app

WORKDIR /app
COPY --from=builder /out/catalog /app/catalog

# 确保 app 用户对 /app 可写（SQLite 文件 catalog.db 需要落盘）。
RUN chown -R app:app /app

# 切换非 root 用户运行。
USER app

EXPOSE 8082

# 健康检查（容器层）。
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD wget -qO- http://127.0.0.1:8082/api/v1/health || exit 1

ENTRYPOINT ["/app/catalog"]
