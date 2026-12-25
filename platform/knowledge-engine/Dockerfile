# syntax=docker/dockerfile:1.6
# Knowledge Engineering Engine Dockerfile
# 数据引擎大数据平台 L4.5.2 智能数据层 - 知识工程引擎

ARG BASE_REGISTRY=docker.m.daocloud.io

FROM ${BASE_REGISTRY}/library/python:3.12-slim@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b AS builder

WORKDIR /build

# 系统依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml setup.py ./
COPY knowledge_engine/ knowledge_engine/

# 安装依赖到虚拟环境
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
RUN pip install --no-cache-dir --upgrade pip wheel setuptools \
    && pip install --no-cache-dir ".[nebula]"

# ---------- runtime ----------
FROM ${BASE_REGISTRY}/library/python:3.12-slim@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b AS runtime

LABEL org.opencontainers.image.title="sq-knowledge-engine" \
      org.opencontainers.image.description="Shuqing Big Data Platform - Knowledge Engineering Engine (L4.5.2)" \
      org.opencontainers.image.version="0.1.0" \
      org.opencontainers.image.source="https://github.com/shuqing/sq-knowledge-engine"

# 定向补包（2026-11-08：基座 zlib1g 1:1.3.dfsg+really1.3.1-1+b1 漂入
# CVE-2026-76844/85091，修复版 1+deb13u1 在 trixie-security 仓；门禁扫 FROM 基座引用
# 看不见构建期升级 ⇒ 出货镜像自升，基座那一面由 docs/trivy-image-ignore.yaml 限期豁免覆盖。
# 此前本文件无 apt 段，新增整段；builder 段不随出货镜像发布，不重复。）
# 同族补包（2026-11-26：基座 libzstd1 1.5.7+dfsg-1 漂入 CVE-2026-124851（HIGH），修复版
# 1.5.7+dfsg-1+deb13u1 在 trixie-security 仓）⇒ 与 zlib1g 并列进同一条 --only-upgrade。
# glibc 定向升级（2026-12-09，CVE-2026-136270，HIGH）：基座 libc-bin/libc6 2.41-12+deb13u5，
#    修复版 2.41-12+deb13u6 在 trixie-security 仓（基座 apt 候选实测）；门禁扫 FROM 基座引用
#    看不见构建期升级 ⇒ 出货镜像自升，基座引用那一面由同一豁免账按 CVE id 限期覆盖。
RUN apt-get update && apt-get install -y --no-install-recommends --only-upgrade \
    zlib1g \
    libzstd1 \
    libc6 libc-bin \
    && rm -rf /var/lib/apt/lists/*

# 拷贝虚拟环境
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# 创建非 root 运行用户（构建/安装阶段保持 root，仅运行时降权）
RUN groupadd --system app && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app
COPY --from=builder --chown=app:app /build/knowledge_engine/ ./knowledge_engine/
COPY --chown=app:app main.py ./

# 健康检查
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8080/health').status == 200 else 1)"

EXPOSE 8080

# 运行时默认与代码一致（store=nebula / extractor=llm）；
# 需要本地/测试降级时由部署环境显式注入 KE_STORE_TYPE=mock 等变量，
# 不在镜像内烘焙 mock——防止生产拿到假实现而无感知。
# K8s 内若未配置真实 NebulaGraph 连接，服务将启动失败（fail-fast），
# 属预期行为：生产部署必须提供真实图存储或显式声明降级。
ENV KE_HOST=0.0.0.0 \
    KE_PORT=8080 \
    KE_LOG_LEVEL=info

# 确保 app 用户对 /app 可写，切换非 root 运行
RUN chown -R app:app /app
USER app

CMD ["python", "main.py"]
