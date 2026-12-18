"""审计日志路由.

端点：
    GET  /audit-logs                列出审计日志
    GET  /audit-logs/{id}           获取审计日志详情
    GET  /audit-logs/integrity      审计日志完整性校验
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from asset_exchange.api.jwt_auth import AuthContext, getAuthContext
from asset_exchange.api.routers.deps import get_registry
from asset_exchange.models.audit import (
    AuditIntegrityReport,
    AuditLog,
    AuditLogFilter,
)
from asset_exchange.models.base import AuditAction
from asset_exchange.services.registry import ServiceRegistry

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get(
    "",
    response_model=list[AuditLog],
    summary="列出审计日志",
)
async def list_audit_logs(
    assetId: str | None = Query(default=None, description="按资产过滤"),
    action: AuditAction | None = Query(default=None, description="按动作过滤"),
    actorId: str | None = Query(default=None, description="按操作者过滤"),
    tenantId: str | None = Query(default=None, description="按租户过滤（仅限本人租户，admin 可指定任意租户）"),
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> list[AuditLog]:
    """列出审计日志（按时间升序）."""
    if tenantId is not None and ctx.role != "admin" and tenantId != ctx.tenantId:
        raise HTTPException(status_code=403, detail=f"tenantId {tenantId} 与当前身份不一致")
    # 2026-12-16（Mimosa 深扫分诊，台账 #83 第四轮同族）：非 admin **未显式指定** tenantId 时
    # 默认收窄到 token 声明租户。此前 tenantId=None 会把租户过滤整体跳过（list 返回全租户
    # 审计日志）——与「仅限本人租户」的接口契约相矛盾，属跨租户信息泄露。
    if ctx.role != "admin":
        if not ctx.tenantId:
            raise HTTPException(status_code=401, detail="缺少租户上下文")
        tenantId = ctx.tenantId
    filter_ = AuditLogFilter(
        assetId=assetId,
        action=action,
        actorId=actorId,
        tenantId=tenantId,
        limit=limit,
        offset=offset,
    )
    return await registry.auditService.list(filter_)


@router.get(
    "/integrity",
    response_model=AuditIntegrityReport,
    summary="审计日志完整性校验",
)
async def verify_integrity(
    registry: ServiceRegistry = Depends(get_registry),
) -> AuditIntegrityReport:
    """校验审计日志哈希链完整性.

    Returns:
        完整性校验报告。
    """
    return await registry.auditService.verify_integrity()


@router.get(
    "/{log_id}",
    response_model=AuditLog,
    summary="审计日志详情",
)
async def get_audit_log(
    log_id: str,
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> AuditLog:
    """获取审计日志详情（非 admin 仅限本租户）."""
    try:
        log = await registry.auditService.get(log_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    # 2026-12-16（Mimosa 深扫分诊，台账 #83 第四轮同族）：对象级授权——此前任何持合法
    # JWT 的租户只要知道 log_id 就能读别家租户的审计日志（IDOR）。
    if ctx.role != "admin":
        if not ctx.tenantId:
            raise HTTPException(status_code=401, detail="缺少租户上下文")
        if log.tenantId != ctx.tenantId:
            raise HTTPException(status_code=403, detail="无权查看此审计日志")
    return log
