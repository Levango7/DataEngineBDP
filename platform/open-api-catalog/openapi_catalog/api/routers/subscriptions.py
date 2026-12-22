"""订阅管理路由.

对应详细设计 §7 接口契约：
    POST /api/l5/v1/apis/{apiId}/subscribe { purpose, quotaExpect } → subscriptionId
    POST /api/l5/v1/subscriptions/{subId}/approve { approve, reason } → { ak, sk }
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from openapi_catalog.api.jwt_auth import AuthContext, getAuthContext
from openapi_catalog.api.routers.deps import get_registry, status_for_error
from openapi_catalog.models import (
    APISubscription,
    ApproveRequest,
    SubscribeRequest,
    SubscriptionFilter,
    SubscriptionPublic,
    SubscriptionStatus,
)
from openapi_catalog.repositories import CatalogError
from openapi_catalog.services.registry import ServiceRegistry

router = APIRouter(prefix="/apis", tags=["subscriptions"])


async def _require_subscription_manager(
    registry: ServiceRegistry,
    subscription_id: str,
    ctx: AuthContext,
) -> APISubscription:
    """订阅管理面对象级授权（2026-12-21，Mimosa business-logic 二轮复核）.

    审批 / 暂停 / 恢复 / 吊销只允许订阅所属 API 的提供方租户或 admin。
    此前这些 handler 不接收 AuthContext、也不校验角色，任何持合法 JWT 的租户
    都能审批（并拿到响应里的 AK/SK）或停用他人的订阅。
    """
    sub = await registry.subscriptionService.get_subscription(subscription_id)
    api = await registry.apiRegistryService.get_api(sub.apiId)
    if ctx.role != "admin" and api.providerTenantId != ctx.tenantId:
        raise HTTPException(status_code=403, detail="无权管理此订阅")
    return sub


def _assert_subscription_visible(ctx: AuthContext, sub: APISubscription) -> None:
    """订阅读取的对象级授权（2026-12-22）：admin / 订阅方租户 / 提供方租户可见."""
    if ctx.role == "admin":
        return
    if not ctx.tenantId or ctx.tenantId not in (sub.subscriberTenantId, sub.providerTenantId):
        raise HTTPException(status_code=403, detail="无权访问此订阅")


def _assert_provider_or_admin(ctx: AuthContext, api) -> None:
    """管理面读取：仅 API 提供方租户或 admin 可看订阅者名册."""
    if ctx.role != "admin" and api.providerTenantId != ctx.tenantId:
        raise HTTPException(status_code=403, detail="无权查看此 API 的订阅者")


@router.post(
    "/{api_id}/subscribe",
    response_model=APISubscription,
    status_code=status.HTTP_201_CREATED,
    summary="申请订阅",
)
async def subscribe_api(
    api_id: str,
    req: SubscribeRequest,
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> APISubscription:
    """申请订阅 API.

    消费者浏览目录 → 选中 API → 提交订阅申请(含用途/配额期望)
    → 提供方审批 → 经 Keycloak 发放 AK/SK(范围限定该 API)

    2026-12-22：非 admin 的 `subscriberTenantId` 必须等于 JWT 租户（防冒用他租户名义申请）；
    admin 仍可代任意租户提交（测试/运维）。
    """
    try:
        if ctx.role != "admin":
            if not ctx.tenantId:
                raise HTTPException(status_code=401, detail="缺少租户上下文")
            if req.subscriberTenantId != ctx.tenantId:
                raise HTTPException(status_code=403, detail="subscriberTenantId 与当前身份不一致")
        # 获取 API 以填充 providerTenantId
        api = await registry.apiRegistryService.get_api(api_id)
        sub = APISubscription(
            id="",
            apiId=api_id,
            subscriberId=req.subscriberId,
            subscriberTenantId=req.subscriberTenantId,
            providerTenantId=api.providerTenantId,
            purpose=req.purpose,
            quotaExpect=req.quotaExpect,
        )
        return await registry.subscriptionService.apply_subscription(api_id, sub)
    except CatalogError as exc:
        raise HTTPException(status_code=status_for_error(exc), detail=str(exc))


@router.get(
    "/{api_id}/subscribers",
    response_model=list[SubscriptionPublic],
    summary="订阅者列表",
)
async def list_subscribers(
    api_id: str,
    status_: SubscriptionStatus | None = Query(default=None, alias="status", description="状态过滤"),
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> list[SubscriptionPublic]:
    """列出某 API 的所有订阅者（仅 API 提供方租户或 admin）."""
    try:
        api = await registry.apiRegistryService.get_api(api_id)
        _assert_provider_or_admin(ctx, api)
        if status_ is not None:
            filter_ = SubscriptionFilter(apiId=api_id, status=status_, limit=1000)
            return await registry.subscriptionService.list_subscriptions(filter_)
        return await registry.subscriptionService.list_subscribers(api_id)
    except CatalogError as exc:
        raise HTTPException(status_code=status_for_error(exc), detail=str(exc))


# ---------- 订阅审批与管理 ----------

subscriptions_router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])


@subscriptions_router.get(
    "/{subscription_id}",
    response_model=SubscriptionPublic,
    summary="获取订阅详情",
)
async def get_subscription(
    subscription_id: str,
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> SubscriptionPublic:
    """获取订阅详情（仅订阅方租户、API 提供方租户或 admin）."""
    try:
        sub = await registry.subscriptionService.get_subscription(subscription_id)
        _assert_subscription_visible(ctx, sub)
        return sub
    except CatalogError as exc:
        raise HTTPException(status_code=status_for_error(exc), detail=str(exc))


@subscriptions_router.get(
    "",
    response_model=list[SubscriptionPublic],
    summary="列出订阅",
)
async def list_subscriptions(
    apiId: str | None = Query(default=None),
    subscriberId: str | None = Query(default=None),
    subscriberTenantId: str | None = Query(default=None),
    status_: SubscriptionStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> list[SubscriptionPublic]:
    """按条件列出订阅（非 admin 强制只看本租户订阅）.

    2026-12-22：按 asset-exchange `list_subscriptions` 同口径收口；提供方查看某 API
    的订阅者名册走 `/apis/{api_id}/subscribers`（提供方租户或 admin）。
    """
    if ctx.role != "admin":
        if not ctx.tenantId:
            raise HTTPException(status_code=401, detail="缺少租户上下文")
        if subscriberTenantId is not None and subscriberTenantId != ctx.tenantId:
            raise HTTPException(status_code=403, detail=f"subscriberTenantId {subscriberTenantId} 与当前身份不一致")
        subscriberTenantId = ctx.tenantId
    filter_ = SubscriptionFilter(
        apiId=apiId,
        subscriberId=subscriberId,
        subscriberTenantId=subscriberTenantId,
        status=status_,
        limit=limit,
        offset=offset,
    )
    return await registry.subscriptionService.list_subscriptions(filter_)


@subscriptions_router.post(
    "/{subscription_id}/approve",
    response_model=APISubscription,
    summary="审批订阅",
)
async def approve_subscription(
    subscription_id: str,
    req: ApproveRequest,
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> APISubscription:
    """审批订阅申请（通过则发放 AK/SK）；仅 API 提供方租户或 admin."""
    try:
        await _require_subscription_manager(registry, subscription_id, ctx)
        sub = await registry.subscriptionService.approve_subscription(subscription_id, req)
        # 配置订阅级限流
        if sub.grantedQuota > 0:
            registry.rateLimiter.configure_subscription(sub.id, sub.grantedQuota)
        return sub
    except CatalogError as exc:
        raise HTTPException(status_code=status_for_error(exc), detail=str(exc))


@subscriptions_router.post(
    "/{subscription_id}/suspend",
    response_model=APISubscription,
    summary="暂停订阅",
)
async def suspend_subscription(
    subscription_id: str,
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> APISubscription:
    """暂停订阅（仅 API 提供方租户或 admin）."""
    try:
        await _require_subscription_manager(registry, subscription_id, ctx)
        return await registry.subscriptionService.suspend_subscription(subscription_id)
    except CatalogError as exc:
        raise HTTPException(status_code=status_for_error(exc), detail=str(exc))


@subscriptions_router.post(
    "/{subscription_id}/resume",
    response_model=APISubscription,
    summary="恢复订阅",
)
async def resume_subscription(
    subscription_id: str,
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> APISubscription:
    """恢复订阅（仅 API 提供方租户或 admin）."""
    try:
        await _require_subscription_manager(registry, subscription_id, ctx)
        return await registry.subscriptionService.resume_subscription(subscription_id)
    except CatalogError as exc:
        raise HTTPException(status_code=status_for_error(exc), detail=str(exc))


@subscriptions_router.post(
    "/{subscription_id}/revoke",
    response_model=APISubscription,
    summary="吊销订阅",
)
async def revoke_subscription(
    subscription_id: str,
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> APISubscription:
    """吊销订阅（清空 AK/SK）；仅 API 提供方租户或 admin."""
    try:
        await _require_subscription_manager(registry, subscription_id, ctx)
        return await registry.subscriptionService.revoke_subscription(subscription_id)
    except CatalogError as exc:
        raise HTTPException(status_code=status_for_error(exc), detail=str(exc))
