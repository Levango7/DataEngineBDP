#!/usr/bin/env bash
# B-27：干净环境重建 llm-gateway + evaluation 的 compose 构建复现脚本。
#
# 用法：
#   bash scripts/repro-llm-stack-build.sh
#   BUILD_TIMEOUT=1200 bash scripts/repro-llm-stack-build.sh
#
# 边界：本脚本只负责这两个服务的镜像构建；不会 up 服务，也不修改环境。
# Dockerfile 内置镜像源回退：默认先用国内镜像（阿里云），限时失败自动回退官方源；
# 也可用环境变量覆盖（ALPINE_MIRROR / DEBIAN_MIRROR / PIP_INDEX_URL 等），脚本会把
# 提供的覆盖值作为 --build-arg 传入。
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT/tests/integration"
export BASE_REGISTRY="${BASE_REGISTRY:-docker.m.daocloud.io}"

build_args=()
for name in \
    ALPINE_MIRROR ALPINE_FALLBACK_MIRROR \
    DEBIAN_MIRROR DEBIAN_SECURITY_MIRROR DEBIAN_FALLBACK_MIRROR DEBIAN_FALLBACK_SECURITY_MIRROR \
    PIP_INDEX_URL PIP_FALLBACK_INDEX_URL; do
    if [[ -n "${!name:-}" ]]; then
        build_args+=(--build-arg "${name}=${!name}")
    fi
done

echo "==> BASE_REGISTRY=${BASE_REGISTRY}"
echo "==> 复现 llm-gateway + evaluation 的干净环境构建（timeout ${BUILD_TIMEOUT:-900}s）"
timeout "${BUILD_TIMEOUT:-900}" docker compose build "${build_args[@]}" llm-gateway evaluation

echo "==> 构建完成，校验镜像存在："
docker image inspect shuqing/llm-gateway:0.2.0 --format '{{index .RepoTags 0}} {{.Id}}' | head -1
docker image inspect shuqing/evaluation:0.1.0 --format '{{index .RepoTags 0}} {{.Id}}' | head -1
echo "OK: llm-gateway + evaluation compose build 完成（B-27 复现脚本）"
