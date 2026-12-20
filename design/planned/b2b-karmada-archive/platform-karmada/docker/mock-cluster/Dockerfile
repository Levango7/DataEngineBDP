# Mock 成员集群 Dockerfile
# ============================================================================
# 轻量：基于 python:3.12-slim 运行 mock 集群服务
# 用途：集成测试中模拟 Karmada 成员集群
# ============================================================================

ARG BASE_REGISTRY=docker.m.daocloud.io

FROM ${BASE_REGISTRY}/library/python:3.12-slim@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b

# 安装 wget（用于 healthcheck）。
RUN apt-get update && apt-get install -y --no-install-recommends wget \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 创建非 root 运行用户（安装阶段保持 root，仅运行时降权）。
RUN groupadd --system app && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app

# 拷贝 mock 集群服务。
COPY --chown=app:app server.py .

# 暴露端口。
EXPOSE 8090

# 确保工作目录归属 app 用户，切换非 root 运行。
RUN chown -R app:app /app
USER app

# 运行。
CMD ["python3", "server.py"]