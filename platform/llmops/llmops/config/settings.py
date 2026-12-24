"""应用配置（环境变量驱动，前缀 LLMOPS_）.

支持配置项：
    LLMOPS_HOST              监听地址（默认 0.0.0.0）
    LLMOPS_PORT              监听端口（默认 8080）
    LLMOPS_LOG_LEVEL         日志级别（默认 info）
    LLMOPS_RELOAD            开发模式热重载（默认 false）
    LLMOPS_STORE_TYPE        存储类型: mock / mlflow（默认 mlflow）
    LLMOPS_MLFLOW_URI        MLflow Tracking URI
    LLMOPS_MLFLOW_REGISTRY_URI  MLflow Registry URI（默认同 TRACKING_URI）
    LLMOPS_FRONTEND_STORE    前端视图存储: memory / postgresql（默认 memory）
    LLMOPS_FRONTEND_DATABASE_URL  PostgreSQL DSN（postgresql 模式必填）
    LLMOPS_ENV               运行环境: development / test / production
    LLMOPS_INFERENCE_ORCHESTRATOR  推理编排: contract / kubernetes（默认 contract；
                             production 必须 kubernetes——禁止契约级假编排）
    LLMOPS_INFERENCE_NAMESPACE 推理服务命名空间（默认 llmops-inference）
    LLMOPS_INFERENCE_IMAGE     推理运行时镜像（kubernetes 模式必填，如 llama.cpp server）
    LLMOPS_INFERENCE_MODEL_URL 推理模型 artifact URL（kubernetes 模式必填；
                             initContainer 下载 GGUF；仅 http/https，操作者配置信任边界）
    LLMOPS_INFERENCE_KUBECONFIG  kubeconfig 路径（空则 in-cluster ServiceAccount）
    LLMOPS_INFERENCE_SYNC_INTERVAL_SEC  集群实况对账周期秒（默认 15）
    LLMOPS_ARTIFACT_S3_ENDPOINT_URL  S3 兼容端点（G 线 s3:// presign；空=不支持 s3://）
    LLMOPS_ARTIFACT_S3_REGION / _PATH_STYLE / _PRESIGN_TTL_SEC / _ALLOWED_BUCKETS
                             SigV4 参数（region 默认 us-east-1；path-style 默认 true；
                             TTL 默认 3600 限 1800–604800；bucket 白名单空=不限）
    LLMOPS_ARTIFACT_S3_ACCESS_KEY_ID / _SECRET_ACCESS_KEY
                             S3 凭据（只从 Secret env 注入，无默认字面量；成对出现；
                             为空时 s3:// artifactUri 保持回退兜底契约）
    LLMOPS_API_PREFIX        API 路由前缀（默认 /api/v1）

    # ---- AI 模式统一开关（P-02）----
    AI_MODE                  全局 AI 模式: mock / real（默认 mock）
                             mock: 使用内存 Mock 仓储，零外部依赖
                             real: 使用 MLflow 真实后端（需 MLflow 服务就绪）
                             设置 AI_MODE=real 时，storeType 自动覆盖为 mlflow
                             设置 AI_MODE=mock 时，storeType 自动覆盖为 mock
                             优先级: AI_MODE > LLMOPS_STORE_TYPE
"""

from __future__ import annotations

from functools import lru_cache
import os
from typing import Literal
from urllib.parse import urlparse

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """LLMOps 应用配置."""

    model_config = SettingsConfigDict(
        env_prefix="LLMOPS_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ---- server ----
    host: str = Field(default="0.0.0.0", description="监听地址")
    port: int = Field(default=8080, ge=1, le=65535, description="监听端口")
    # 驼峰字段必须显式写含前缀的 validation_alias：pydantic-settings 只把「字段名（或别名）」
    # 大写后拼 env_prefix，驼峰字段名 logLevel → 期望变量 LLMOPS_LOGLEVEL，与实际部署所用的
    # LLMOPS_LOG_LEVEL 不匹配 ⇒ 环境变量被静默忽略（容器内 pydantic-settings 2.15.0 实测）。
    logLevel: str = Field(
        default="info", validation_alias=AliasChoices("LLMOPS_LOG_LEVEL", "logLevel"), description="日志级别"
    )
    reload: bool = Field(default=False, description="开发模式热重载")

    # ---- store ----
    # P-02: AI_MODE 全局开关优先于 LLMOPS_STORE_TYPE
    #   AI_MODE=mock  → storeType=mock（内存 Mock，零依赖）
    #   AI_MODE=real  → storeType=mlflow（真实 MLflow 后端）
    #   AI_MODE 未设置 → 使用 LLMOPS_STORE_TYPE 显式配置
    storeType: Literal["mock", "mlflow"] = Field(
        default="mlflow",
        validation_alias=AliasChoices("LLMOPS_STORE_TYPE", "storeType"),
        description="存储类型: mock / mlflow",
    )

    # ---- frontend view persistence ----
    frontendStore: Literal["memory", "postgresql"] = Field(
        default="memory",
        validation_alias=AliasChoices("LLMOPS_FRONTEND_STORE", "frontendStore"),
        description="评估指标/微调视图/推理服务存储: memory / postgresql",
    )
    frontendDatabaseUrl: str = Field(
        default="",
        validation_alias=AliasChoices("LLMOPS_FRONTEND_DATABASE_URL", "frontendDatabaseUrl"),
        description="PostgreSQL DSN（frontendStore=postgresql 时必填）",
    )
    environment: Literal["development", "test", "production"] = Field(
        default="development",
        validation_alias=AliasChoices("LLMOPS_ENV", "environment"),
        description="运行环境；production 禁止内存回退",
    )

    # ---- inference orchestration（B 线真推理编排） ----
    inferenceOrchestrator: Literal["contract", "kubernetes"] = Field(
        default="contract",
        validation_alias=AliasChoices("LLMOPS_INFERENCE_ORCHESTRATOR", "inferenceOrchestrator"),
        description="推理编排: contract（契约级状态机）/ kubernetes（真集群编排）",
    )
    inferenceNamespace: str = Field(
        default="llmops-inference",
        validation_alias=AliasChoices("LLMOPS_INFERENCE_NAMESPACE", "inferenceNamespace"),
        description="推理服务命名空间",
    )
    inferenceImage: str = Field(
        default="",
        validation_alias=AliasChoices("LLMOPS_INFERENCE_IMAGE", "inferenceImage"),
        description="推理运行时镜像（kubernetes 模式必填）",
    )
    inferenceModelUrl: str = Field(
        default="",
        validation_alias=AliasChoices("LLMOPS_INFERENCE_MODEL_URL", "inferenceModelUrl"),
        description="模型 artifact URL（kubernetes 模式必填；initContainer 下载）",
    )
    inferenceInitImage: str = Field(
        default="curlimages/curl:8.11.1",
        validation_alias=AliasChoices("LLMOPS_INFERENCE_INIT_IMAGE", "inferenceInitImage"),
        description="initContainer 镜像（下载模型 artifact）",
    )
    inferenceKubeconfig: str = Field(
        default="",
        validation_alias=AliasChoices("LLMOPS_INFERENCE_KUBECONFIG", "inferenceKubeconfig"),
        description="kubeconfig 路径（空则 in-cluster）",
    )
    inferenceInvokeBaseUrl: str = Field(
        default="",
        validation_alias=AliasChoices("LLMOPS_INFERENCE_INVOKE_BASE_URL", "inferenceInvokeBaseUrl"),
        description="invoke 转发地址覆盖（集群外开发调试用，如 port-forward 地址；生产留空走集群 DNS）",
    )
    inferenceSyncIntervalSec: int = Field(
        default=15,
        ge=2,
        le=600,
        validation_alias=AliasChoices("LLMOPS_INFERENCE_SYNC_INTERVAL_SEC", "inferenceSyncIntervalSec"),
        description="集群实况对账周期秒",
    )

    # ---- S3 artifact presign（G 线：自训练模型存对象存储时直接可部署）----
    # 凭据字段（accessKey/secretKey）只从 env/Secret 注入，默认空且不写默认字面量；
    # 为空时 s3:// artifactUri 保持既有回退兜底契约（不 fail-fast，不阻断部署）。
    # 注意：这组配置不按 orchestrator 类型门控——resolver 在 contract/kubernetes
    # 两种编排模式下都会执行（路由层无差别调用），条件错位会导致开发环境静默回退。
    artifactS3EndpointUrl: str = Field(
        default="",
        validation_alias=AliasChoices("LLMOPS_ARTIFACT_S3_ENDPOINT_URL", "artifactS3EndpointUrl"),
        description="S3 兼容端点（如 http://rustfs.shuqing-storage:9000；空=不支持 s3:// 解析）",
    )
    artifactS3Region: str = Field(
        default="us-east-1",
        validation_alias=AliasChoices("LLMOPS_ARTIFACT_S3_REGION", "artifactS3Region"),
        description="SigV4 region（须与对象存储实际 region 一致，MinIO 默认 us-east-1）",
    )
    artifactS3PathStyle: bool = Field(
        default=True,
        validation_alias=AliasChoices("LLMOPS_ARTIFACT_S3_PATH_STYLE", "artifactS3PathStyle"),
        description="path-style 寻址（MinIO/RustFS 必须 True；AWS 原生为 virtual-host）",
    )
    artifactS3PresignTtlSec: int = Field(
        default=3600,
        ge=1800,
        le=604800,
        validation_alias=AliasChoices("LLMOPS_ARTIFACT_S3_PRESIGN_TTL_SEC", "artifactS3PresignTtlSec"),
        description="presigned URL 有效期秒（协议上限 604800；下限 1800 = initContainer 下载总预算 900s 的 2 倍，防下载中途过期）",
    )
    artifactS3AccessKeyId: str = Field(
        default="",
        validation_alias=AliasChoices("LLMOPS_ARTIFACT_S3_ACCESS_KEY_ID", "artifactS3AccessKeyId"),
        description="S3 access key（凭据：只从 Secret env 注入，无默认字面量）",
    )
    artifactS3SecretAccessKey: str = Field(
        default="",
        validation_alias=AliasChoices("LLMOPS_ARTIFACT_S3_SECRET_ACCESS_KEY", "artifactS3SecretAccessKey"),
        description="S3 secret key（凭据：只从 Secret env 注入，无默认字面量）",
    )
    artifactS3AllowedBuckets: str = Field(
        default="",
        validation_alias=AliasChoices("LLMOPS_ARTIFACT_S3_ALLOWED_BUCKETS", "artifactS3AllowedBuckets"),
        description="bucket 白名单（逗号分隔；空=不限制。凭据有宽权限时是应用层最小化补充）",
    )
    artifactS3Tenants: str = Field(
        default="",
        validation_alias=AliasChoices("LLMOPS_ARTIFACT_S3_TENANTS", "artifactS3Tenants"),
        description="每租户 S3 配置（JSON：tenant→{endpoint_url,region,access_key_id,secret_access_key,"
        "ttl_sec,path_style,allowed_buckets}；空=回退全局单值。凭据只从 Secret env 注入，无默认字面量）",
    )

    # ---- mlflow ----
    mlflowUri: str = Field(
        default="http://localhost:5000",
        validation_alias=AliasChoices("LLMOPS_MLFLOW_URI", "mlflowUri"),
        description="MLflow Tracking URI",
    )
    mlflowRegistryUri: str = Field(
        default="",
        validation_alias=AliasChoices("LLMOPS_MLFLOW_REGISTRY_URI", "mlflowRegistryUri"),
        description="MLflow Registry URI（空则同 tracking uri）",
    )

    # ---- api ----
    apiPrefix: str = Field(
        default="/api/v1", validation_alias=AliasChoices("LLMOPS_API_PREFIX", "apiPrefix"), description="API 路由前缀"
    )

    @field_validator("logLevel")
    @classmethod
    def _validate_log_level(cls, v: str) -> str:
        allowed = {"debug", "info", "warning", "error", "critical"}
        lv = v.lower()
        if lv not in allowed:
            raise ValueError(f"logLevel 必须为 {allowed} 之一，得到 {v}")
        return lv

    @model_validator(mode="after")
    def _apply_ai_mode(self) -> "Settings":
        """P-02: AI_MODE 全局开关覆盖 storeType.

        AI_MODE=mock  → storeType=mock
        AI_MODE=real  → storeType=mlflow
        AI_MODE 未设置 → 不覆盖（使用显式 LLMOPS_STORE_TYPE）
        """
        ai_mode = os.getenv("AI_MODE", "").lower().strip()
        if ai_mode == "mock":
            self.storeType = "mock"
        elif ai_mode == "real":
            self.storeType = "mlflow"
        return self

    @model_validator(mode="after")
    def _validate_frontend_persistence(self) -> "Settings":
        """生产持久层 fail-fast：禁止无 DSN 或隐式内存回退。"""
        if self.environment == "production" and self.frontendStore != "postgresql":
            raise ValueError("LLMOPS_ENV=production 时 LLMOPS_FRONTEND_STORE 必须为 postgresql，禁止内存回退")
        if self.frontendStore == "postgresql" and not self.frontendDatabaseUrl.strip():
            raise ValueError("LLMOPS_FRONTEND_STORE=postgresql 时必须配置 LLMOPS_FRONTEND_DATABASE_URL")
        # 真推理编排 fail-fast：production 禁止契约级假编排（deploy 直接写 RUNNING
        # 而不接触集群 = 对用户撒谎）；kubernetes 模式必须显式给运行时镜像与模型 URL。
        if self.environment == "production" and self.inferenceOrchestrator != "kubernetes":
            raise ValueError(
                "LLMOPS_ENV=production 时 LLMOPS_INFERENCE_ORCHESTRATOR 必须为 kubernetes，禁止契约级假编排"
            )
        if self.inferenceOrchestrator == "kubernetes":
            if not self.inferenceImage.strip():
                raise ValueError("LLMOPS_INFERENCE_ORCHESTRATOR=kubernetes 时必须配置 LLMOPS_INFERENCE_IMAGE")
            if not self.inferenceModelUrl.strip():
                raise ValueError("LLMOPS_INFERENCE_ORCHESTRATOR=kubernetes 时必须配置 LLMOPS_INFERENCE_MODEL_URL")
            # 模型 URL 仅允许 http/https（SSRF 白名单）；host 属操作者配置信任边界
            # （生产模型仓在集群内网，私有地址是合法部署形态，不做拒绝）。
            if not self.inferenceModelUrl.lower().startswith(("http://", "https://")):
                raise ValueError("LLMOPS_INFERENCE_MODEL_URL 仅允许 http/https")
        # S3 artifact presign（G 线）：endpoint host 逐字节进入签名，任何多余路径/尾斜杠
        # 都会让签名 host 与 initContainer curl 实发 Host 分叉 ⇒ 配置层 fail-fast。
        # 凭据不写默认字面量：endpoint 配了但凭据为空 ⇒ 运行期按回退兜底契约（不在此拦）。
        s3_ep = self.artifactS3EndpointUrl.strip()
        if s3_ep:
            if not s3_ep.lower().startswith(("http://", "https://")):
                raise ValueError("LLMOPS_ARTIFACT_S3_ENDPOINT_URL 仅允许 http/https")
            parsed_ep = urlparse(s3_ep)
            if parsed_ep.path not in ("", "/"):
                raise ValueError("LLMOPS_ARTIFACT_S3_ENDPOINT_URL 不允许携带路径后缀（签名 host 一致性）")
            if parsed_ep.query or parsed_ep.fragment:
                raise ValueError("LLMOPS_ARTIFACT_S3_ENDPOINT_URL 不允许携带 query/fragment（签名 URL 会被破坏）")
            if s3_ep.endswith("/"):
                raise ValueError("LLMOPS_ARTIFACT_S3_ENDPOINT_URL 不允许尾部斜杠")
            has_ak = bool(self.artifactS3AccessKeyId.strip())
            has_sk = bool(self.artifactS3SecretAccessKey.strip())
            if has_ak != has_sk:
                raise ValueError("LLMOPS_ARTIFACT_S3_ACCESS_KEY_ID 与 SECRET_ACCESS_KEY 必须成对配置")
            if not self.artifactS3Region.strip():
                raise ValueError("LLMOPS_ARTIFACT_S3_REGION 不能为空（须与对象存储实际 region 一致）")
        return self

    @model_validator(mode="after")
    def _validate_artifact_s3_tenants(self) -> "Settings":
        """每租户 S3 配置（D3）启动结构校验：非法 JSON/非法 entry 启动 fail-fast，
        错误消息不回显原始 JSON 或凭据值（tenant id 为配置 key，仅用于定位 entry）。"""
        raw = self.artifactS3Tenants.strip()
        if not raw:
            return self  # 未配置 = legacy 全局单值（渐进兼容）
        import json

        try:
            parsed = json.loads(raw)
        except Exception:
            raise ValueError("LLMOPS_ARTIFACT_S3_TENANTS 不是合法 JSON（不回显原文）") from None
        if not isinstance(parsed, dict):
            raise ValueError("LLMOPS_ARTIFACT_S3_TENANTS 必须是 tenant→配置 的 JSON 对象") from None
        for tenant, entry in parsed.items():
            if not isinstance(entry, dict):
                raise ValueError(f"LLMOPS_ARTIFACT_S3_TENANTS 的租户 {tenant!r} 配置必须是对象") from None
            ep = str(entry.get("endpoint_url", "")).strip()
            if not ep.lower().startswith(("http://", "https://")):
                raise ValueError(f"租户 {tenant!r} 的 endpoint_url 仅允许 http/https") from None
            p = urlparse(ep)
            if p.path not in ("", "/") or p.query or p.fragment or ep.endswith("/"):
                raise ValueError(f"租户 {tenant!r} 的 endpoint_url 不允许路径后缀/query/fragment/尾斜杠") from None
            has_ak = bool(str(entry.get("access_key_id", "")).strip())
            has_sk = bool(str(entry.get("secret_access_key", "")).strip())
            if has_ak != has_sk:
                raise ValueError(f"租户 {tenant!r} 的 access_key_id 与 secret_access_key 必须成对配置") from None
            if not str(entry.get("region", "")).strip():
                raise ValueError(f"租户 {tenant!r} 的 region 不能为空") from None
        return self

    @property
    def effectiveRegistryUri(self) -> str:
        """实际使用的 Registry URI（空则回退到 tracking uri）."""
        return self.mlflowRegistryUri or self.mlflowUri

    @property
    def isMock(self) -> bool:
        """是否 Mock 模式."""
        return self.storeType == "mock"

    @property
    def isMlflow(self) -> bool:
        """是否 MLflow 模式."""
        return self.storeType == "mlflow"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """获取全局配置单例（带缓存）."""
    return Settings()


def reset_settings() -> None:
    """重置配置缓存（测试用）."""
    get_settings.cache_clear()
