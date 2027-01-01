"""nGQL 注入防护测试：标识符白名单、字面量转义、会话串行化、路由 400 映射."""

from __future__ import annotations

import threading
import time

from fastapi.testclient import TestClient
import pytest

from knowledge_engine.models.graph import QueryResult
from knowledge_engine.repositories.mock import MockGraphStore
from knowledge_engine.repositories.nebula.graph_store import NebulaGraphStore
from knowledge_engine.services.ngql_readonly import assert_readonly_nql
from knowledge_engine.services.query_service import QueryService


def bare_store() -> NebulaGraphStore:
    """绕过 __init__（跳过 SDK 连接）构造仅含校验/执行所需属性的实例."""
    store = NebulaGraphStore.__new__(NebulaGraphStore)
    store._session = None
    store._executeLock = threading.Lock()
    return store


class TestIdentifierValidation:
    @pytest.mark.parametrize("value", ["kg1", "_space", "a.b-c_d", "A9", "x" * 128])
    def test_accepts_valid(self, value: str) -> None:
        assert NebulaGraphStore._validate_identifier(value) == value

    @pytest.mark.parametrize(
        "value",
        [
            "",
            "kg1; DROP SPACE kg2",
            "`kg`;",
            'kg" ',
            "has space",
            "-leading",
            ".leading",
            "中文",
            "x" * 129,
            None,
            123,
        ],
    )
    def test_rejects_invalid(self, value) -> None:
        with pytest.raises(ValueError):
            NebulaGraphStore._validate_identifier(value)

    @pytest.mark.asyncio
    async def test_insert_vertex_rejects_injection_vid(self) -> None:
        store = bare_store()
        with pytest.raises(ValueError):
            await store.insert_vertex("kg", "Person", 'v1"); DROP SPACE kg; #', {})

    @pytest.mark.asyncio
    async def test_insert_edge_rejects_injection_space(self) -> None:
        store = bare_store()
        with pytest.raises(ValueError):
            await store.insert_edge("kg`; DROP SPACE kg2", "r", "a", "b", {})

    @pytest.mark.asyncio
    async def test_drop_space_rejects_injection_name(self) -> None:
        store = bare_store()
        with pytest.raises(ValueError):
            await store.drop_space("kg1; USE `kg2`")

    @pytest.mark.asyncio
    async def test_validation_precedes_execution_without_session(self) -> None:
        store = bare_store()
        assert store._session is None
        with pytest.raises(ValueError):
            await store.get_vertex("bad space", "v1")


class TestValueEscaping:
    def test_escapes_double_quote(self) -> None:
        assert NebulaGraphStore._nebula_value('say "hi"') == '"say \\"hi\\""'

    def test_escapes_backslash_before_quote(self) -> None:
        assert NebulaGraphStore._nebula_value('a\\"') == '"a\\\\\\""'

    def test_escapes_trailing_backslash(self) -> None:
        assert NebulaGraphStore._nebula_value("a\\") == '"a\\\\"'

    def test_quote_injection_neutralized(self) -> None:
        payload = 'v1"; INSERT VERTEX `P`(name) VALUES "pwned":("x"); #'
        rendered = NebulaGraphStore._nebula_value(payload)
        assert rendered.startswith('"v1\\";')
        assert '\\"' in rendered

    def test_non_string_value_escaped(self) -> None:
        rendered = NebulaGraphStore._nebula_value(('x"y'))
        assert rendered == '"x\\"y"'


class _OverlappingSession:
    """记录最大并发 execute 重叠数的假 session."""

    def __init__(self) -> None:
        self._counter_lock = threading.Lock()
        self.active = 0
        self.maxActive = 0
        self.calls = 0

    def execute(self, nql: str):
        with self._counter_lock:
            self.active += 1
            self.maxActive = max(self.maxActive, self.active)
            self.calls += 1
        time.sleep(0.002)
        with self._counter_lock:
            self.active -= 1

        class _Resp:
            def is_succeeded(self) -> bool:
                return True

        return _Resp()


class TestSessionSerialization:
    def test_concurrent_execute_fully_serialized(self) -> None:
        store = bare_store()
        session = _OverlappingSession()
        store._session = session

        def worker(i: int) -> None:
            for _ in range(5):
                store._execute(f'USE `sp{i}`; INSERT VERTEX `_t`() VALUES "{i}":();')

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert session.calls == 30
        assert session.maxActive == 1


class TestRouteErrorMapping:
    def test_store_value_error_maps_to_400_on_get_vertex(self, client: TestClient, registry, monkeypatch) -> None:
        async def boom(space: str, vid: str):
            raise ValueError("非法图标识符")

        monkeypatch.setattr(registry.queryService.store, "get_vertex", boom)
        resp = client.get("/api/v1/spaces/kg1/vertices/bad%20vid")
        assert resp.status_code == 400

    def test_raw_query_invalid_space_maps_to_400(self, app, client: TestClient, registry, monkeypatch) -> None:
        from test_jwt_auth import auth_headers, make_token

        monkeypatch.setenv("AUTH_MODE", "jwt")
        monkeypatch.setenv("JWT_SECRET", "ke-unit-test-secret-key-32b!!")

        async def boom(space: str, nql: str):
            raise ValueError("非法图标识符")

        monkeypatch.setattr(registry.queryService.store, "query", boom)
        # 使用 admin 角色跳过租户隔离校验，让 query 执行后返回 400
        headers = auth_headers(make_token(role="admin"))
        resp = client.post("/api/v1/spaces/bad%20space/query", json={"nql": "MATCH (v) RETURN v"}, headers=headers)
        assert resp.status_code == 400


_READONLY_NQL = [
    "MATCH (v) RETURN v",
    "MATCH (n) RETURN n LIMIT 10",
    "  MATCH (v) RETURN v  ",
    "MATCH (v) WITH v LIMIT 1 RETURN v",
    'go 1 steps from "a" over * yield dst(edge)',
    'GO 1 STEPS FROM "a" OVER e YIELD dst(edge) AS d | ORDER BY d | LIMIT 3',
    'FETCH PROP ON * "a" YIELD vertex AS v',
    "LOOKUP ON t YIELD id(vertex) AS id",
    'FIND SHORTEST PATH FROM "a" TO "b" OVER * YIELD path AS p',
    'FIND ALL PATH FROM "a" TO "b" OVER e YIELD path AS p',
    'FIND NOLOOP PATH FROM "a" TO "b" OVER e YIELD path AS p',
    'GET SUBGRAPH 1 STEPS FROM "a" YIELD VERTICES AS nodes',
    "SHOW TAGS",
    "DESCRIBE TAG t",
    "DESC EDGE e",
    "// 行注释里的 DROP 不算语句\nMATCH (v) RETURN v",
    "# 井号注释里的 USE 也不算\nMATCH (v) RETURN v",
    "/* DROP SPACE x */ MATCH (v) RETURN v",
    "MATCH (v) RETURN v /* 未闭合块注释吞到结尾",
    # 字符串与反引号标识符里的关键字在剥除阶段已抹掉
    'MATCH (v) WHERE v.name == "DROP SPACE x" RETURN v',
    "MATCH (v:`set`) RETURN v",
    # 双引号字符串内仍认反斜杠转义（与 Nebula 一致）
    'MATCH (v) WHERE v.x == "a\\\\" RETURN v',
    # 单引号字符串不含反斜杠时照常放行
    "MATCH (v) WHERE v.x == 'plain' RETURN v",
]

_REJECTED_NQL = [
    # 空输入 / 只有非语句内容
    "",
    "   ",
    "// 只有注释",
    '"未闭合字符串吞到结尾',
    # 写入 / DDL / 管理语句本体
    "DROP SPACE kg2",
    "drop space kg2",
    'INSERT VERTEX P(name) VALUES "x":("y")',
    'UPDATE VERTEX ON P "x" SET name = "y"',
    'UPSERT VERTEX ON P "x" SET name = "y"',
    'DELETE VERTEX "x"',
    'DELETE EDGE e "a" -> "b"',
    "CREATE SPACE kg2(vid_type=FIXED_STRING(64))",
    "CREATE TAG IF NOT EXISTS t(name string)",
    "ALTER TAG t ADD (age int)",
    "DROP TAG t",
    "SUBMIT JOB STATS",
    "ADMIN SHOW JOBS",
    "REBUILD TAG INDEX i",
    "BALANCE LEADER",
    "KILL QUERY (session=1, plan=1)",
    'CHANGE PASSWORD a FROM "x" TO "y"',
    "GRANT ROLE GOD ON space kg2 TO user u",
    # 切空间与串联语句
    "USE kg2",
    "  USE `kg2`",
    "MATCH (v) RETURN v; DROP SPACE kg2",
    "MATCH (v) RETURN v;",
    'MATCH (v) RETURN v; USE `kg2`; DELETE VERTEX "x"',
    # 串联的第二条不含任何禁词（ADD LISTENER 是管理语句）——钉的是「分号即拒」这道独立防线
    "MATCH (v) RETURN v; ADD LISTENER binlog",
    'MATCH (v) WHERE v.name == "a;b" RETURN v',
    # MATCH 的写子句
    'MATCH (v) SET v.name = "pwn" RETURN v',
    "MATCH (v)-[e]->() DELETE e RETURN count(e)",
    "MATCH (v) REMOVE v.name RETURN v",
    # 实例级元数据（空间名 / 主机 / 账号 / 任务）
    "SHOW SPACES",
    "SHOW HOSTS",
    "SHOW USERS",
    "SHOW ROLES IN kg2",
    "SHOW JOBS",
    "SHOW SNAPSHOTS",
    "SHOW SESSIONS",
    "SHOW CREATE SPACE kg2",
    # DESCRIBE 只放行 schema 级目标：账号属实例级元数据；NODE 未在官方文档确认为 schema 级，不放
    "DESCRIBE USER root",
    "DESC SPACE",
    "DESCRIBE NODE 1",
    # 子命令不在白名单
    'FIND PATH FROM "a" TO "b" OVER e YIELD path',
    "GET VERTICES",
    "YIELD 1",
    "RETURN 1",
    # 与关键字同名的属性 / 标签（须写成反引号标识符）
    "MATCH (v) WHERE v.set == 1 RETURN v",
    "MATCH (v:update) RETURN v",
    # 词法对齐（独立审查 I-1）：单引号 / 反引号内不认反斜杠转义，
    # 护栏不得把其后的写子句当成字面量吞掉
    "MATCH (v) WHERE v.x == 'a\\' SET v.x = 1 RETURN v #'",
    "MATCH (v) WHERE v.`x\\` == 1 SET v.x = 1 RETURN v #",
    # 管道 / 复合查询右侧的写入
    'GO 1 STEP FROM "a" OVER e YIELD 1 AS x | INSERT VERTEX t() VALUES "x":()',
    "MATCH (v) RETURN v UNION MATCH (v) DELETE v",
    # 非白名单语句头：EXPLAIN / PROFILE 包裹的写入同样进不来
    "EXPLAIN DROP SPACE kg2",
    'PROFILE DELETE VERTEX "x"',
    # Unicode：全角关键字、关键字里夹零宽字符——护栏不把它们认成关键字，也不放行
    "ＵＳＥ ｋｇ２",
    "U\u200bSE kg2",
    "MA\u200bTCH (v) RETURN v",
    # 注释变体：嵌套块注释只吞到第一个闭合符；可执行注释方言直接拒
    "/* /* */ DROP SPACE kg2 */",
    "/*! DROP SPACE kg2 */ MATCH (v) RETURN v",
    # 空间指定语法与 SIGN IN
    'WITH GRAPH "kg2" MATCH (v) RETURN v',
    "SIGNIN STORAGED (127.0.0.1:9779)",
    # 超长正文（上限 16 KiB）
    "MATCH (v) RETURN v " + "x" * 20000,
    # 第二轮审查：护栏「提前闭合」后会回到初始态，可紧接着再开一个未闭合字面量，把 Nebula 眼里的
    # 代码吞掉——所以单引号 / 反引号内出现反斜杠、字面量内出现裸换行，一律直接拒。
    # 下面两条只在 Nebula「认转义」的前提下成立，上面 I-1 那两条只在「不认」的前提下成立；两组都要拒。
    'MATCH (v) WHERE v.`x\\`" SET v.x = 1 RETURN v ` == 1 SET v.x = 1 RETURN v',
    "MATCH (v) WHERE v.x == 'a\\'\" == 1 SET v.x = 1 RETURN v' == 1 SET v.x = 1 RETURN v",
    # 同一规则的已知代价：这几类字面量里不能含字面反斜杠 / 换行，哪怕是只读语句
    "MATCH (v) WHERE v.x == 'a\\b' RETURN v",
    "MATCH (v:`a\\b`) RETURN v",
    'MATCH (v) WHERE v.x == "a\nb" RETURN v',
    "MATCH (v) WHERE v.x == 'a\nb' RETURN v",
]


class TestRawQueryReadOnly:
    """原生 nGQL 只读护栏：租户经 /query 不能写入、切空间、看实例级元数据."""

    @pytest.mark.parametrize("nql", _READONLY_NQL)
    def test_readonly_passes_through_unchanged(self, nql: str) -> None:
        assert assert_readonly_nql(nql) == nql

    @pytest.mark.parametrize("nql", _REJECTED_NQL)
    def test_rejected(self, nql: str) -> None:
        with pytest.raises(ValueError):
            assert_readonly_nql(nql)

    @pytest.mark.parametrize("bad", [None, 123, b"MATCH (v) RETURN v", ["MATCH (v) RETURN v"]])
    def test_non_string_rejected(self, bad) -> None:
        with pytest.raises(ValueError):
            assert_readonly_nql(bad)

    def test_every_forbidden_word_is_actively_rejected(self) -> None:
        """禁词表里的每个词都必须真被拒——防「从词表里删掉一个词」这类退化无人察觉."""
        from knowledge_engine.services.ngql_readonly import _FORBIDDEN_WORDS

        assert len(_FORBIDDEN_WORDS) >= 24  # 防词表被清空后下面的循环空过
        for word in sorted(_FORBIDDEN_WORDS):
            with pytest.raises(ValueError):
                assert_readonly_nql(f"MATCH (v) {word} 1 RETURN v")
        assert _FORBIDDEN_WORDS == {
            "USE",
            "INSERT",
            "UPDATE",
            "UPSERT",
            "DELETE",
            "CREATE",
            "DROP",
            "ALTER",
            "SET",
            "REMOVE",
            "MERGE",
            "ADMIN",
            "SUBMIT",
            "REBUILD",
            "KILL",
            "BALANCE",
            "DOWNLOAD",
            "INGEST",
            "SIGNIN",
            "SIGNOUT",
            "GRAPH",
            "GRANT",
            "REVOKE",
            "CHANGE",
        }

    def test_allow_and_deny_lists_match_reviewed_sets(self) -> None:
        """四个只读侧清单、长度上限与评审过的值逐字相等（禁词表钉在上一条测试里）.

        逐词参数化若直接引用实现里的词表，词表被改坏时它会跟着测错词而空过（变异电池实测存活）。
        这里用测试自持的独立清单钉死——改动任一清单都必须同步改这里，即必须经过评审。
        这类测试是 tripwire 而非正确性证明：清单本身来自两轮独立安全审查，不是从实现抄的。
        """
        from knowledge_engine.services.ngql_readonly import (
            _DESCRIBE_TARGETS,
            _FIND_KINDS,
            _MAX_LEN,
            _READ_HEADS,
            _SHOW_TARGETS,
        )

        assert _READ_HEADS == {"GO", "FETCH", "LOOKUP", "MATCH", "FIND", "GET", "SHOW", "DESCRIBE", "DESC"}
        assert _MAX_LEN == 16 * 1024
        assert _FIND_KINDS == {"SHORTEST", "ALL", "NOLOOP"}
        assert _SHOW_TARGETS == {
            "TAGS",
            "EDGES",
            "TAG",
            "EDGE",
            "STATS",
            "INDEXES",
            "INDEX",
            "PARTS",
            "PART",
            "CHARSET",
            "COLLATION",
        }
        assert _DESCRIBE_TARGETS == {"TAG", "EDGE", "INDEX"}

    @pytest.mark.asyncio
    async def test_service_blocks_before_store(self, mock_store: MockGraphStore) -> None:
        reached: list[str] = []

        async def spy(space: str, nql: str) -> QueryResult:
            reached.append(nql)
            return QueryResult()

        mock_store.query = spy
        svc = QueryService(mock_store)
        with pytest.raises(ValueError):
            await svc.query("kg1", "MATCH (v) RETURN v; DROP SPACE kg1")
        assert reached == []
        assert await svc.query("kg1", "MATCH (v) RETURN v") == QueryResult()
        assert reached == ["MATCH (v) RETURN v"]


class TestRawQueryReadOnlyRoute:
    """路由层：已认证租户提交越权 nql 得 400，且根本到不了存储层."""

    def test_cross_tenant_nql_gets_400_and_never_reaches_store(self, app, registry, monkeypatch) -> None:
        from test_jwt_auth import auth_headers, jwt_client, make_token

        c = jwt_client(monkeypatch, app)
        headers = auth_headers(make_token(role="admin"))
        assert c.post("/api/v1/spaces", json={"name": "kg1", "schema": {}}, headers=headers).status_code == 201
        reached: list[str] = []

        async def spy(space: str, nql: str) -> QueryResult:
            reached.append(nql)
            return QueryResult()

        monkeypatch.setattr(registry.queryService.store, "query", spy)
        attack = 'MATCH (v) RETURN v; USE `victim`; DELETE VERTEX "all"'
        resp = c.post("/api/v1/spaces/kg1/query", json={"nql": attack}, headers=headers)
        assert resp.status_code == 400
        assert "victim" not in resp.text  # 错误消息统一，不回显正文
        assert reached == []

    def test_readonly_nql_still_reaches_store(self, app, registry, monkeypatch) -> None:
        from test_jwt_auth import auth_headers, jwt_client, make_token

        c = jwt_client(monkeypatch, app)
        headers = auth_headers(make_token(role="admin"))
        assert c.post("/api/v1/spaces", json={"name": "kg1", "schema": {}}, headers=headers).status_code == 201
        reached: list[str] = []

        async def spy(space: str, nql: str) -> QueryResult:
            reached.append(nql)
            return QueryResult()

        monkeypatch.setattr(registry.queryService.store, "query", spy)
        resp = c.post("/api/v1/spaces/kg1/query", json={"nql": "MATCH (v) RETURN v"}, headers=headers)
        assert resp.status_code == 200
        assert reached == ["MATCH (v) RETURN v"]

    def test_oversized_nql_rejected_by_schema_before_service(self, app, registry, monkeypatch) -> None:
        from test_jwt_auth import auth_headers, jwt_client, make_token

        c = jwt_client(monkeypatch, app)
        headers = auth_headers(make_token(role="admin"))
        assert c.post("/api/v1/spaces", json={"name": "kg1", "schema": {}}, headers=headers).status_code == 201
        reached: list[str] = []

        async def spy(space: str, nql: str) -> QueryResult:
            reached.append(nql)
            return QueryResult()

        monkeypatch.setattr(registry.queryService.store, "query", spy)
        resp = c.post("/api/v1/spaces/kg1/query", json={"nql": "M" * 20000}, headers=headers)
        assert resp.status_code == 422
        assert reached == []


class TestMockStoreUnaffected:
    @pytest.mark.asyncio
    async def test_existing_mock_flows_pass(self, mock_store: MockGraphStore) -> None:
        from knowledge_engine.models.graph import GraphSchema

        await mock_store.create_space("kg", GraphSchema())
        await mock_store.insert_vertex("kg", "P", "a", {"name": "x"})
        v = await mock_store.get_vertex("kg", "a")
        assert v.id == "a"
