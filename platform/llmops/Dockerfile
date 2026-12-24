# syntax=docker/dockerfile:1.6
# LLMOps Platform Dockerfile
# 数据引擎大数据平台 L4.5.3 智能数据层 - LLMOps 运营平台

ARG BASE_REGISTRY=docker.m.daocloud.io

FROM ${BASE_REGISTRY}/library/python:3.12-slim AS builder

# 默认 0：生产 llmops 镜像只装 mlflow-skinny 客户端（避免 matplotlib→pillow 闭包）。
# 集成测试的 mlflow tracking server 服务以 INSTALL_MLFLOW_SERVER=1 构建，装完整
# mlflow==3.18.0（tracking server 需要 Flask/gunicorn/alembic/sqlalchemy 等依赖）。
ARG INSTALL_MLFLOW_SERVER=0

WORKDIR /build

# 系统依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml setup.py ./
COPY llmops/ llmops/

# 安装依赖到虚拟环境
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
RUN pip install --no-cache-dir --upgrade pip wheel setuptools \
    && if [ "$INSTALL_MLFLOW_SERVER" = "1" ]; then \
         pip install --no-cache-dir "." "mlflow==3.18.0"; \
       else \
         pip install --no-cache-dir ".[mlflow]"; \
       fi

# ---------- runtime ----------
FROM ${BASE_REGISTRY}/library/python:3.12-slim AS runtime

LABEL org.opencontainers.image.title="sq-llmops" \
      org.opencontainers.image.description="Shuqing Big Data Platform - LLMOps (L4.5.3)" \
      org.opencontainers.image.version="0.1.0" \
      org.opencontainers.image.source="https://github.com/shuqing/sq-llmops"

# 系统依赖（curl 用于健康检查；本服务此前未装——见下方 HEALTHCHECK 注释）
# + 定向补包（2026-11-08：基座 zlib1g CVE-2026-76844/85091，修复版在 trixie-security 仓；
# 门禁扫 FROM 基座引用看不见构建期升级 ⇒ 出货镜像自升，基座那一面由限期豁免覆盖）
# 同族补包（2026-11-26：基座 libzstd1 1.5.7+dfsg-1 漂入 CVE-2026-124851（HIGH），修复版
# 1.5.7+dfsg-1+deb13u1 在 trixie-security 仓）⇒ 与 zlib1g 并列进同一条 --only-upgrade。
# glibc 定向升级（2026-12-09，CVE-2026-136270，HIGH）：基座 libc-bin/libc6 2.41-12+deb13u5，
#    修复版 2.41-12+deb13u6 在 trixie-security 仓（基座 apt 候选实测）；门禁扫 FROM 基座引用
#    看不见构建期升级 ⇒ 出货镜像自升，基座引用那一面由同一豁免账按 CVE id 限期覆盖。
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && apt-get install -y --no-install-recommends --only-upgrade zlib1g libzstd1 \
    libc6 libc-bin \
    && rm -rf /var/lib/apt/lists/*

# 拷贝虚拟环境
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# 创建非 root 运行用户（构建/安装阶段保持 root，仅运行时降权）
# 固定数字 UID/GID（10001，避开系统范围）：chart 以 runAsNonRoot=true 部署时，kubelet
# 从镜像的 USER 字段校验非 root，而**用户名形式无法校验**（真集群实测报
# CreateContainerConfigError: "image has non-numeric user (app), cannot verify user
# is non-root"）⇒ 必须 USER 数字 UID，令镜像自证非 root。
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app
COPY --from=builder --chown=app:app /build/llmops/ ./llmops/
COPY --chown=app:app main.py ./

# 健康检查
# 路径为 /health：本服务健康路由未挂 API 前缀（llmops/api/app.py: include_router(health.router)）。
# 此前两处缺陷叠加——镜像未装 curl + 探不存在的 /api/v1/health——使容器无论应用是否正常
# 都不可能 healthy（2026-10-11 实测：宿主 curl /api/v1/health 得 404、容器内无 curl 可执行）。
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS http://localhost:8080/health || exit 1

EXPOSE 8080

# ⚠️ LLMOPS_STORE_TYPE 必须由部署环境通过 -e 或 docker-compose 注入
# 不设默认值：未配置时应用应 fail-fast 而非静默降级为 mock
ENV LLMOPS_HOST=0.0.0.0 \
    LLMOPS_PORT=8080 \
    LLMOPS_LOG_LEVEL=info

# 确保 app 用户对 /app 可写，切换非 root 运行
RUN chown -R app:app /app
USER 10001:10001

CMD ["python", "main.py"]