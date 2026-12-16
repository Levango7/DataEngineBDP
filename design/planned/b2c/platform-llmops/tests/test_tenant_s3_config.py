"""D3：每租户 S3 presign 配置选择器测试（唯一裁决入口 + fail-closed）.

覆盖：
- 未配置 LLMOPS_ARTIFACT_S3_TENANTS ⇒ legacy 全局单值（渐进兼容）；
- 租户命中 ⇒ 该租户独立凭据 + 独立 bucket 白名单；
- 租户未命中 ⇒ TenantS3DeniedError（绝不回退全局共享凭据，防跨租户口子）；
- {}（空对象）= 租户模式开启、零租户获准 ⇒ 全部拒绝；
- 租户 id 含 '-'（env 变量名无法无损表达，JSON key 无损）——方案 A 的核心理由；
- settings 启动校验：非法 JSON / 缺凭据成对 / 缺 region ⇒ ValidationError（fail-fast）。

凭据一律运行时生成（uuid），源码零凭据字面量（全局硬约束）。
"""

import json
import uuid

from pydantic import ValidationError
import pytest

from llmops.config.settings import Settings
from llmops.services.artifact_s3_config import TenantS3DeniedError, resolve_s3_presign_config

_AK_GLOBAL = uuid.uuid4().hex
_SK_GLOBAL = uuid.uuid4().hex
_AK_A = uuid.uuid4().hex
_SK_A = uuid.uuid4().hex

_GLOBAL = dict(
    artifactS3EndpointUrl="http://s3.global.example:9000",
    artifactS3Region="us-east-1",
    artifactS3AccessKeyId=_AK_GLOBAL,
    artifactS3SecretAccessKey=_SK_GLOBAL,
    artifactS3AllowedBuckets="shared-bucket",
)


def _settings(tenants: str = "") -> Settings:
    return Settings(storeType="mock", artifactS3Tenants=tenants, **_GLOBAL)


def _entry(**overrides) -> dict:
    e = {
        "endpoint_url": "http://s3.a.example:9000",
        "region": "us-east-1",
        "access_key_id": _AK_A,
        "secret_access_key": _SK_A,
        "allowed_buckets": "bucket-a1,bucket-a2",
    }
    e.update(overrides)
    return e


def test_unconfigured_falls_back_to_global():
    cfg = resolve_s3_presign_config(_settings(""), "tenant-a")
    assert cfg.endpoint_url == "http://s3.global.example:9000"
    assert cfg.access_key_id == _AK_GLOBAL
    assert cfg.allowed_bucket_set == frozenset({"shared-bucket"})


def test_tenant_hit_uses_per_tenant_config():
    tenants = json.dumps({"tenant-a": _entry()})
    cfg = resolve_s3_presign_config(_settings(tenants), "tenant-a")
    assert cfg.endpoint_url == "http://s3.a.example:9000"
    assert cfg.access_key_id == _AK_A
    assert cfg.allowed_bucket_set == frozenset({"bucket-a1", "bucket-a2"})


def test_tenant_miss_fail_closed_no_global_fallback():
    tenants = json.dumps({"tenant-a": _entry()})
    with pytest.raises(TenantS3DeniedError):
        resolve_s3_presign_config(_settings(tenants), "tenant-b")


def test_empty_object_means_zero_tenants_allowed():
    with pytest.raises(TenantS3DeniedError):
        resolve_s3_presign_config(_settings("{}"), "tenant-a")


def test_per_tenant_bucket_whitelist_isolation():
    tenants = json.dumps(
        {
            "tenant-a": _entry(allowed_buckets="bucket-a"),
            "tenant-b": _entry(endpoint_url="http://s3.b.example:9000", allowed_buckets="bucket-b"),
        }
    )
    s = _settings(tenants)
    assert resolve_s3_presign_config(s, "tenant-a").allowed_bucket_set == frozenset({"bucket-a"})
    assert resolve_s3_presign_config(s, "tenant-b").allowed_bucket_set == frozenset({"bucket-b"})


def test_tenant_id_with_dash_is_lossless():
    # env 变量名只允许 [A-Z0-9_]，'platform-admin' 无法无损映射；JSON key 原样作 key。
    tenants = json.dumps({"platform-admin": _entry()})
    cfg = resolve_s3_presign_config(_settings(tenants), "platform-admin")
    assert cfg.access_key_id == _AK_A


def test_invalid_json_fails_startup():
    with pytest.raises(ValidationError):
        _settings("{not json")


def test_missing_credential_pair_fails_startup():
    with pytest.raises(ValidationError):
        _settings(json.dumps({"t": _entry(secret_access_key="")}))


def test_missing_region_fails_startup():
    with pytest.raises(ValidationError):
        _settings(json.dumps({"t": _entry(region="")}))
