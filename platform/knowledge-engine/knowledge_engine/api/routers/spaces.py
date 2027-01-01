"""知识空间路由 - 实体/关系/抽取/构建/查询/邻居/最短路径.

端点总览：
    POST   /spaces                              创建知识空间
    GET    /spaces                              列出知识空间
    DELETE /spaces/{name}                       删除知识空间
    POST   /spaces/{name}/entities              插入实体
    POST   /spaces/{name}/edges                 插入关系
    POST   /spaces/{name}/extract               从文本抽取知识（不写入）
    POST   /spaces/{name}/build                 从文本构建知识图谱（抽取+写入）
    GET    /spaces/{name}/vertices/{vid}        查询顶点
    GET    /spaces/{name}/vertices/{vid}/neighbors  查询邻居
    POST   /spaces/{name}/query                 原生图查询
    POST   /spaces/{name}/shortest-path         最短路径查询
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from knowledge_engine.api.jwt_auth import AuthContext, getAuthContext, loadAuthSettings
from knowledge_engine.api.routers.deps import get_registry, status_for_error
from knowledge_engine.models.entity import Entity
from knowledge_engine.models.graph import (
    GraphSchema,
    QueryResult,
    Vertex,
)
from knowledge_engine.models.relation import Relation
from knowledge_engine.repositories import KnowledgeEngineError
from knowledge_engine.services.registry import ServiceRegistry

router = APIRouter(prefix="/spaces", tags=["spaces"])


def _require_space_owner(registry: ServiceRegistry, space_name: str, ctx: AuthContext) -> None:
    """对象级授权：校验 ctx 对 space_name 有操作权限.

    admin 或空间所属租户可操作；其他返回 403。
    未记录归属的空间仅 admin 可操作（向后兼容：旧空间无归属记录）。

    Raises:
        HTTPException: 403 无权操作。
    """
    if ctx.role == "admin":
        return
    space_tenant = registry.knowledgeService.get_space_tenant(space_name)
    if space_tenant is None or space_tenant != ctx.tenantId:
        raise HTTPException(status_code=403, detail="无权操作此知识空间")


# ---------- 请求/响应模型 ----------


class CreateSpaceRequest(BaseModel):
    """创建知识空间请求."""

    name: str = Field(..., min_length=1, max_length=64, description="空间名")
    schema_: GraphSchema = Field(default_factory=GraphSchema, alias="schema", description="图模式")

    model_config = {"populate_by_name": True}


class InsertEntitiesRequest(BaseModel):
    """插入实体请求."""

    entities: list[Entity] = Field(..., min_length=1)


class InsertEdgesRequest(BaseModel):
    """插入关系请求."""

    edges: list[Relation] = Field(..., min_length=1)


class ExtractRequest(BaseModel):
    """抽取请求."""

    text: str = Field(..., min_length=1, description="输入文本")
    entityTypes: list[str] | None = Field(default=None, description="限定实体类型")


class BuildRequest(BaseModel):
    """构建请求（抽取 + 写入）."""

    text: str = Field(..., min_length=1, description="输入文本")
    entityTypes: list[str] | None = Field(default=None, description="限定实体类型")


class QueryRequest(BaseModel):
    """图查询请求."""

    nql: str = Field(..., min_length=1, max_length=16384, description="nGQL/GQL 查询语句（仅单条只读语句）")


class ShortestPathRequest(BaseModel):
    """最短路径请求."""

    srcId: str = Field(..., description="起点顶点 ID")
    dstId: str = Field(..., description="终点顶点 ID")


class ExtractResponse(BaseModel):
    """抽取响应."""

    entities: list[Entity]
    relations: list[Relation]


class BuildResponse(BaseModel):
    """构建响应."""

    space: str
    insertedVertices: int
    insertedEdges: int
    entities: list[Entity]
    relations: list[Relation]


class InsertSummaryResponse(BaseModel):
    """写入计数响应."""

    inserted: int


# ---------- 路由 ----------


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="创建知识空间",
)
async def create_space(
    req: CreateSpaceRequest,
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> dict:
    """创建一个知识空间（图空间）.

    租户隔离：空间归属当前请求租户 ctx.tenantId。
    """
    try:
        await registry.knowledgeService.create_space(req.name, req.schema_, tenant_id=ctx.tenantId)
        return {"name": req.name, "status": "created"}
    except KnowledgeEngineError as exc:
        raise HTTPException(status_code=status_for_error(exc), detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get(
    "",
    response_model=list[str],
    summary="列出知识空间",
)
async def list_spaces(
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> list[str]:
    """列出知识空间（按租户隔离：普通用户仅见本租户空间，admin 可见全部）."""
    return await registry.knowledgeService.list_spaces_for_tenant(ctx.tenantId, ctx.role)


@router.delete(
    "/{name}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="删除知识空间",
)
async def drop_space(
    name: str,
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> None:
    """删除知识空间.

    租户隔离：仅空间归属租户或 admin 可删除。
    """
    _require_space_owner(registry, name, ctx)
    try:
        await registry.knowledgeService.drop_space(name)
    except KnowledgeEngineError as exc:
        raise HTTPException(status_code=status_for_error(exc), detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post(
    "/{name}/entities",
    response_model=InsertSummaryResponse,
    summary="插入实体",
)
async def insert_entities(
    name: str,
    req: InsertEntitiesRequest,
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> InsertSummaryResponse:
    """直接插入实体（跳过抽取）.

    租户隔离：仅空间归属租户或 admin 可操作。
    """
    _require_space_owner(registry, name, ctx)
    try:
        count = await registry.knowledgeService.insert_entities(name, req.entities)
        return InsertSummaryResponse(inserted=count)
    except KnowledgeEngineError as exc:
        raise HTTPException(status_code=status_for_error(exc), detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post(
    "/{name}/edges",
    response_model=InsertSummaryResponse,
    summary="插入关系",
)
async def insert_edges(
    name: str,
    req: InsertEdgesRequest,
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> InsertSummaryResponse:
    """直接插入关系（跳过抽取）.

    租户隔离：仅空间归属租户或 admin 可操作。
    """
    _require_space_owner(registry, name, ctx)
    try:
        count = await registry.knowledgeService.insert_relations(name, req.edges)
        return InsertSummaryResponse(inserted=count)
    except KnowledgeEngineError as exc:
        raise HTTPException(status_code=status_for_error(exc), detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post(
    "/{name}/extract",
    response_model=ExtractResponse,
    summary="从文本抽取知识",
)
async def extract(
    name: str,
    req: ExtractRequest,
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> ExtractResponse:
    """从文本抽取实体与关系（不写入图存储）.

    租户隔离：仅空间归属租户或 admin 可操作。
    """
    _require_space_owner(registry, name, ctx)
    try:
        result = await registry.knowledgeService.extract(name, req.text, req.entityTypes)
        return ExtractResponse(entities=result.entities, relations=result.relations)
    except KnowledgeEngineError as exc:
        raise HTTPException(status_code=status_for_error(exc), detail=str(exc))


@router.post(
    "/{name}/build",
    response_model=BuildResponse,
    summary="构建知识图谱",
)
async def build(
    name: str,
    req: BuildRequest,
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> BuildResponse:
    """从文本构建知识图谱：抽取 + 写入图存储.

    租户隔离：仅空间归属租户或 admin 可操作。
    """
    _require_space_owner(registry, name, ctx)
    try:
        result = await registry.knowledgeService.build(name, req.text, req.entityTypes)
        return BuildResponse(
            space=result.space,
            insertedVertices=result.insertedVertices,
            insertedEdges=result.insertedEdges,
            entities=result.entities,
            relations=result.relations,
        )
    except KnowledgeEngineError as exc:
        raise HTTPException(status_code=status_for_error(exc), detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get(
    "/{name}/vertices/{vid}",
    response_model=Vertex,
    summary="查询顶点",
)
async def get_vertex(
    name: str,
    vid: str,
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> Vertex:
    """根据 ID 查询顶点.

    租户隔离：仅空间归属租户或 admin 可查询。
    """
    _require_space_owner(registry, name, ctx)
    try:
        return await registry.queryService.get_vertex(name, vid)
    except KnowledgeEngineError as exc:
        raise HTTPException(status_code=status_for_error(exc), detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get(
    "/{name}/vertices/{vid}/neighbors",
    response_model=list[Vertex],
    summary="查询邻居",
)
async def get_neighbors(
    name: str,
    vid: str,
    edgeType: list[str] | None = Query(default=None, description="限定边类型（可多次传）"),
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> list[Vertex]:
    """查询顶点的邻居.

    租户隔离：仅空间归属租户或 admin 可查询。
    """
    _require_space_owner(registry, name, ctx)
    try:
        return await registry.queryService.get_neighbors(name, vid, edgeType)
    except KnowledgeEngineError as exc:
        raise HTTPException(status_code=status_for_error(exc), detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post(
    "/{name}/query",
    response_model=QueryResult,
    summary="图查询",
)
async def query(
    name: str,
    req: QueryRequest,
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> QueryResult:
    """执行原生图查询（nGQL/GQL）.

    仅接受单条只读语句（判据见 services/ngql_readonly.py）：下面的租户隔离只校验了路径参数
    name 的归属，而 nGQL 的分号可串联语句、DROP SPACE 是不依赖 USE 的全局语句——
    不限定只读单语句时，已认证租户能经自己有权的空间越权读写其它租户的空间。
    AUTH_MODE=none（匿名放行）时直接 403 拒绝。

    租户隔离：仅空间归属租户或 admin 可查询。
    """
    mode, _, _ = loadAuthSettings()
    if mode == "none":
        raise HTTPException(status_code=403, detail="匿名模式禁止执行原生 nGQL 查询")
    _require_space_owner(registry, name, ctx)
    try:
        return await registry.queryService.query(name, req.nql)
    except KnowledgeEngineError as exc:
        raise HTTPException(status_code=status_for_error(exc), detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post(
    "/{name}/shortest-path",
    response_model=list[Vertex],
    summary="最短路径查询",
)
async def shortest_path(
    name: str,
    req: ShortestPathRequest,
    registry: ServiceRegistry = Depends(get_registry),
    ctx: AuthContext = Depends(getAuthContext),
) -> list[Vertex]:
    """最短路径查询（BFS）.

    租户隔离：仅空间归属租户或 admin 可查询。
    """
    _require_space_owner(registry, name, ctx)
    try:
        return await registry.queryService.shortest_path(name, req.srcId, req.dstId)
    except KnowledgeEngineError as exc:
        raise HTTPException(status_code=status_for_error(exc), detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
