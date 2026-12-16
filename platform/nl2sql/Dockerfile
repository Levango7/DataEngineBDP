# syntax=docker/dockerfile:1.6
# NL2SQL Core Engine Dockerfile
# 数据引擎大数据平台 · L4.5.4 NL2SQL 核心引擎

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

# 健康检查
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS http://localhost:8093/api/v1/health || exit 1

EXPOSE 8093

# 运行时默认与代码一致（llmMode=langchain，经 llm-gateway OpenAI 兼容协议）；
# 本地降级由部署环境显式注入 NL2SQL_LLM_MODE=mock，
# 不在镜像内烘焙 mock——防止生产拿到假实现而无感知。
ENV NL2SQL_HOST=0.0.0.0 \
    NL2SQL_PORT=8093 \
    NL2SQL_LOG_LEVEL=info \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# 确保 app 用户对 /app 可写，随后切换非 root 运行
# 运行期数据目录
# 应用以相对路径 'data' 访问（WORKDIR=/app解析为 /app/data），
# 且 store.py 用 path.parent.mkdir(parents=True) 自动建目录 —— 但 /app 归主后
# 非 root 用户无权在 /app 下新建目录，mkdir 直接抛
# PermissionError: [Errno 13] Permission denied: 'data'。
# 预先创建并 chown，避免依赖运行期 mkdir。
RUN mkdir -p /app/data \
    && chown -R app:app /app
USER app

CMD ["python", "-m", "uvicorn", "app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8093"]