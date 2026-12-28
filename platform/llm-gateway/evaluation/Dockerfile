# T031 模型评测平台 Dockerfile
# 数据引擎大数据平台 · 模型评测任务引擎 + A/B 对比报告
#
# 构建：docker build -t shuqing/evaluation:0.1.0 -f platform/llm-gateway/evaluation/Dockerfile platform/llm-gateway/evaluation
# 运行：docker run -p 18086:8086 -e LLM_GATEWAY_URL=http://it-llm-gateway:8084 shuqing/evaluation:0.1.0

ARG BASE_REGISTRY=docker.m.daocloud.io

FROM ${BASE_REGISTRY}/library/python:3.12-slim@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b AS base
ARG DEBIAN_MIRROR=https://mirrors.aliyun.com/debian
ARG DEBIAN_SECURITY_MIRROR=https://mirrors.aliyun.com/debian-security
ARG DEBIAN_FALLBACK_MIRROR=http://deb.debian.org/debian
ARG DEBIAN_FALLBACK_SECURITY_MIRROR=http://deb.debian.org/debian-security
ARG PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple
ARG PIP_FALLBACK_INDEX_URL=https://pypi.org/simple

# 设置工作目录
WORKDIR /app

# 安装系统依赖（datasets 需要）+ 定向补包（2026-11-08：基座 zlib1g CVE-2026-76844/85091，
# 修复版在 trixie-security 仓；门禁扫 FROM 基座引用看不见构建期升级 ⇒ 出货镜像自升）
# 同族补包（2026-11-26：基座 libzstd1 1.5.7+dfsg-1 漂入 CVE-2026-124851（HIGH），修复版
# 1.5.7+dfsg-1+deb13u1 在 trixie-security 仓）⇒ 与 zlib1g 并列进同一条 --only-upgrade。
# glibc 定向升级（2026-12-09，CVE-2026-136270，HIGH）：基座 libc-bin/libc6 2.41-12+deb13u5，
#    修复版 2.41-12+deb13u6 在 trixie-security 仓（基座 apt 候选实测）；门禁扫 FROM 基座引用
#    看不见构建期升级 ⇒ 出货镜像自升，基座引用那一面由同一豁免账按 CVE id 限期覆盖。
# B-27：干净环境构建会卡在 deb.debian.org 的 Packages 下载（本机实测 >4 分钟）；
# 先尝试可覆盖的国内镜像，限时失败回退官方源；apt 包签名校验保持不变。
RUN set -eux; \
    sources=/etc/apt/sources.list.d/debian.sources; \
    ok=0; \
    for combo in "$DEBIAN_MIRROR|$DEBIAN_SECURITY_MIRROR" "$DEBIAN_FALLBACK_MIRROR|$DEBIAN_FALLBACK_SECURITY_MIRROR"; do \
        m=${combo%%|*}; \
        ms=${combo#*|}; \
        sed -i -E "s#^URIs: .*debian-security\$#URIs: ${ms}#; s#^URIs: .*/debian\$#URIs: ${m}#" "$sources"; \
        if timeout 180 apt-get update \
            && timeout 300 apt-get install -y --no-install-recommends build-essential \
            && timeout 300 apt-get install -y --no-install-recommends --only-upgrade zlib1g libzstd1 libc6 libc-bin; then \
            ok=1; break; \
        fi; \
        echo "apt via ${m} failed/timed out; trying fallback"; \
        rm -rf /var/lib/apt/lists/*; \
    done; \
    test "$ok" = 1; \
    rm -rf /var/lib/apt/lists/*

# 先复制依赖文件，利用 Docker 层缓存
COPY requirements.txt ./
RUN set -eux; \
    for idx in "$PIP_INDEX_URL" "$PIP_FALLBACK_INDEX_URL"; do \
        if timeout 600 pip install --no-cache-dir --index-url "$idx" --default-timeout=60 -r requirements.txt; then \
            exit 0; \
        fi; \
        echo "pip via ${idx} failed/timed out; trying fallback"; \
    done; \
    exit 1

# 创建非 root 运行用户（安装阶段保持 root，仅运行时降权）
RUN groupadd --system app && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app

# 复制应用代码
COPY --chown=app:app app/ ./app/

# 暴露端口
EXPOSE 8086

# 健康检查
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8086/health', timeout=3)" || exit 1

# 确保 app 用户对 /app 可写，切换非 root 运行
RUN chown -R app:app /app
USER app

# 启动命令
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8086"]
