"""每租户 S3 presign 配置选择器（D3：S3 凭据渐进）.

唯一配置裁决入口——路由首发、编排器部署期 host 校验、reconcile 重签共用，
禁止三处各自展开 settings 字段或各自解析 JSON（否则回退/白名单语义漂移）。

三态裁决：
- 未配置 ``LLMOPS_ARTIFACT_S3_TENANTS``（空白）⇒ legacy 全局单值（渐进兼容）；
- 配置 JSON 且 tenant 命中 ⇒ 该租户独立的 ``S3PresignConfig``（独立凭据 + 独立 bucket 白名单）；
- 配置 JSON 但 tenant 未命中 ⇒ ``TenantS3DeniedError``（fail-closed，绝不回退全局共享凭据——
  否则遗漏一个 entry 就给该租户开了共享凭据 + 全局 bucket 面的跨租户口子）。

注意 ``{}``（空 JSON 对象）属「租户模式已开启、零租户获准」，不是未配置 ⇒ 全部拒绝。
"""

from __future__ import annotations

import json

from llmops.services.model_artifact import S3PresignConfig


class TenantS3DeniedError(Exception):
    """租户模式开启但当前租户未登记 ⇒ 拒绝 S3 presign/重签（fail-closed）."""


def _global_cfg(settings) -> S3PresignConfig:
    """legacy 全局单值（与既有 frontend/orchestrator 字段展开逐字节一致）."""
    return S3PresignConfig(
        endpoint_url=settings.artifactS3EndpointUrl.strip(),
        region=settings.artifactS3Region.strip(),
        access_key_id=settings.artifactS3AccessKeyId.strip(),
        secret_access_key=settings.artifactS3SecretAccessKey.strip(),
        ttl_sec=settings.artifactS3PresignTtlSec,
        path_style=settings.artifactS3PathStyle,
        allowed_buckets=settings.artifactS3AllowedBuckets,
    )


def resolve_s3_presign_config(settings, tenant: str) -> S3PresignConfig:
    """按当前租户解析 S3 presign 配置（唯一裁决入口）.

    ``tenant`` 只能来自认证上下文（``ctx.tenantId``）或服务视图（``svc.tenantId``），
    不得来自请求体 payload（防伪造租户身份）。未命中即抛 ``TenantS3DeniedError``，
    由调用方在进入 resolver/签名流程前转为 403 / OrchestratorError——显式拒绝，
    不静默回退全局兜底模型 URL（避免「未授权」被掩盖成「部署成功但用了别的模型」）。
    """
    raw = (settings.artifactS3Tenants or "").strip()
    if not raw:
        return _global_cfg(settings)
    # settings 启动已做结构校验（合法 JSON + 字段齐备），这里按 tenant 取值即可。
    parsed = json.loads(raw)
    entry = parsed.get(tenant)
    if entry is None:
        raise TenantS3DeniedError(f"租户 {tenant!r} 未登记 S3 配置（fail-closed，拒绝共享凭据）")
    return S3PresignConfig(
        endpoint_url=str(entry.get("endpoint_url", "")).strip(),
        region=str(entry.get("region", "")).strip(),
        access_key_id=str(entry.get("access_key_id", "")).strip(),
        secret_access_key=str(entry.get("secret_access_key", "")).strip(),
        ttl_sec=int(entry.get("ttl_sec", settings.artifactS3PresignTtlSec)),
        path_style=bool(entry.get("path_style", settings.artifactS3PathStyle)),
        allowed_buckets=str(entry.get("allowed_buckets", "")),
    )
