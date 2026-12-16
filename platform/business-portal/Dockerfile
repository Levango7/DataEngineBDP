# syntax=docker/dockerfile:1.6
# Business Portal Dockerfile
# 数据引擎大数据平台 L5.4 业务门户 - 多租户业务门户

ARG BASE_REGISTRY=docker.m.daocloud.io

FROM ${BASE_REGISTRY}/library/python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

WORKDIR /app

# 系统依赖（curl 用于健康检查）+ 定向补包（2026-11-08：基座 zlib1g 1:1.3.dfsg+really1.3.1-1+b1
# 漂入 CVE-2026-76844/85091，修复版 1+deb13u1 在 trixie-security 仓；门禁扫 FROM 基座引用
# 看不见构建期升级 ⇒ 出货镜像自升，基座引用那一面由 docs/trivy-image-ignore.yaml 限期豁免覆盖）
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

# 安装依赖
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip wheel setuptools \
    && pip install --no-cache-dir -r requirements.txt

# 创建非 root 运行用户（安装阶段保持 root，仅运行时降权）
RUN groupadd --system app && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app

# 拷贝源码
COPY --chown=app:app . .

# 安装包（editable 模式，使 main.py 能 import business_portal 包）
RUN pip install --no-cache-dir -e .

# 健康检查
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS http://localhost:8088/api/v1/health || exit 1

EXPOSE 8088

# 默认 SQLite 模式；生产通过环境变量切换到 mock
ENV BP_HOST=0.0.0.0 \
    BP_PORT=8088 \
    BP_LOG_LEVEL=info \
    BP_STORE_TYPE=sqlite \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# 确保 app 用户对 /app 可写（SQLite 数据文件需落盘），随后切换非 root 运行
RUN chown -R app:app /app
USER app

CMD ["python", "main.py"]