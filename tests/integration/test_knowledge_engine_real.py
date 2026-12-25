"""Knowledge Engine（platform/knowledge-engine）集成测试 —— 真 NebulaGraph 存储链路.

被测组件：platform/knowledge-engine（FastAPI，宿主 18108 → 容器 8080）
依赖：compose 的 nebula-metad / nebula-storaged / nebula-graphd（vesoft 3.6.0）。
compose 里 KE_STORE_TYPE=nebula（真图数据库，不是内存 mock）；KE_EXTRACTOR_TYPE=mock
（LLM 抽取器依赖尚未按 B0 验过的 llm-gateway，本泳道显式声明降级）。
`docker compose up --wait` 时 knowledge-engine 的 entrypoint 先运行
nebula_register_hosts.py 做 ADD HOSTS，否则 v3.6 的 storaged 一直 OFFLINE。

旧文件 test_knowledge_engine.py 继续由 conftest 的自动启动 fixture（按 mock 启动、8092
端口）驱动，覆盖 CRUD/抽取抽象；本文件只打 compose 的真 NebulaGraph 服务，二者不冲突。
"""
from __future__ import annotations

import time
import uuid

import httpx
import jwt

DEFAULT_TIMEOUT = 120.0

# compose 里 AUTH_MODE=jwt（自带 jwt_auth 的服务必须钉 jwt）。
JWT_SECRET = "it-test-jwt-secret-at-least-32-bytes-long"


def _make_token(role: str = "admin") -> str:
    return jwt.encode(
        {
            "sub": "it-tester",
            "tenantId": "it-test-tenant",
            "role": role,
            "iat": int(time.time()),
            "exp": int(time.time()) + 3600,
        },
        JWT_SECRET,
        algorithm="HS256",
    )


AUTH = {"Authorization": f"Bearer {_make_token()}"}

# 真 NebulaGraph 是强 Schema 的：属性必须在创建 space 时显式声明，否则 INSERT VERTEX
# 的 name 属性会得到 "Unknown column `name' in schema"。旧 mock 用例的
# {"name": "Company"} 形状只够 mock 用，这里给出真实可写的最小 Schema。
# 注意字段名是 edgeTypes（不是旧用例误用的 edgeLabels，那个会被 pydantic 忽略）。
SCHEMA = {
    "vertexLabels": [
        {"name": "Company", "properties": {"name": "string"}},
        {"name": "Person", "properties": {"name": "string"}},
    ],
    "edgeTypes": [
        {"name": "located_in", "srcLabel": "Company", "dstLabel": "Company"},
        {"name": "founder_of", "srcLabel": "Person", "dstLabel": "Company"},
    ],
}


def _space_name() -> str:
    return f"it_ke_real_{uuid.uuid4().hex[:8]}"


def _create_space(client: httpx.Client, name: str) -> httpx.Response:
    # Cloud 上首次 CREATE SPACE + TAG/EDGE 要等 DDL 在 meta/storaged/graphd 间传播，
    # 服务端会轮询到可用才返回（实测 ~5s，CI 偶发 leader 选举更久，所以超时给足）。
    return client.post(
        "/api/v1/spaces",
        headers=AUTH,
        json={"name": name, "schema": SCHEMA},
        timeout=DEFAULT_TIMEOUT,
    )


def test_health_reports_real_nebula_store(knowledge_engine_compose_url):
    """compose 实例确实配置为 NebulaGraph 存储（不是 mock），抽取器显式 mock。"""
    with httpx.Client(base_url=knowledge_engine_compose_url, timeout=DEFAULT_TIMEOUT) as client:
        resp = client.get("/health")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "ok"
    assert body["store"] == "nebula"
    assert body["extractor"] == "mock"


def test_business_routes_require_jwt(knowledge_engine_compose_url):
    """AUTH_MODE=jwt：无 token 的 /api/v1 业务路由必须 401，带 token 才 200。"""
    with httpx.Client(base_url=knowledge_engine_compose_url, timeout=DEFAULT_TIMEOUT) as client:
        assert client.get("/api/v1/spaces").status_code == 401
        assert client.get("/api/v1/spaces", headers=AUTH).status_code == 200


def test_real_nebula_roundtrip(knowledge_engine_compose_url):
    """真 NebulaGraph 闭环：建 space → 写实体/关系 → 查询 → 删除 space."""
    name = _space_name()
    with httpx.Client(base_url=knowledge_engine_compose_url, timeout=DEFAULT_TIMEOUT) as client:
        created = _create_space(client, name)
        assert created.status_code == 201, created.text
        assert created.json()["name"] == name

        try:
            entities = client.post(
                f"/api/v1/spaces/{name}/entities",
                headers=AUTH,
                json={
                    "entities": [
                        {"id": "c1", "name": "华为", "type": "Company"},
                        {"id": "p1", "name": "任正非", "type": "Person"},
                    ]
                },
            )
            assert entities.status_code == 200, entities.text
            assert entities.json()["inserted"] == 2

            # 通过原生 nGQL 读回：只有真存储接住 INSERT 才会有顶点/边。
            query = client.post(
                f"/api/v1/spaces/{name}/query",
                headers=AUTH,
                json={"nql": "MATCH (n) RETURN n LIMIT 10"},
            )
            assert query.status_code == 200, query.text
            result = query.json()
            assert result["columns"] == ["n"], result
            assert len(result["rows"]) >= 2, result

            vertex = client.get(f"/api/v1/spaces/{name}/vertices/c1", headers=AUTH)
            assert vertex.status_code == 200, vertex.text
            assert vertex.json()["id"] == "c1"

            edge = client.post(
                f"/api/v1/spaces/{name}/edges",
                headers=AUTH,
                json={"edges": [{"srcId": "p1", "dstId": "c1", "type": "founder_of"}]},
            )
            assert edge.status_code == 200, edge.text
            assert edge.json()["inserted"] == 1

            neighbors = client.get(
                f"/api/v1/spaces/{name}/vertices/p1/neighbors", headers=AUTH
            )
            assert neighbors.status_code == 200, neighbors.text
            assert any(v["id"] == "c1" for v in neighbors.json()), neighbors.text

            listed = client.get("/api/v1/spaces", headers=AUTH)
            assert listed.status_code == 200, listed.text
            assert name in listed.json()
        finally:
            deleted = client.delete(f"/api/v1/spaces/{name}", headers=AUTH)
            assert deleted.status_code in (200, 204), deleted.text

        # DROP SPACE 之后列表里不再有它（也证明不是内存 mock 的假状态）。
        after = client.get("/api/v1/spaces", headers=AUTH)
        assert after.status_code == 200, after.text
        assert name not in after.json()
