# Knowledge Engine × 真 NebulaGraph 试点验证（2026-12-25）

> 触发：2026-12-25 B2-c 反向恢复 knowledge-engine（迁回 platform/knowledge-engine，接线 + STATUS + compose 一并还原）后，按 B0 判据补「完善」：此前它是 skeleton（c2_real_dep/c4_recent_run=false）。
> 结果：**链路打通** —— knowledge-engine 以 `KE_STORE_TYPE=nebula` 连真实 NebulaGraph 3.6.0（metad + storaged + graphd）→ 建 space → 写顶点/边 → 读顶点/邻居/原生 nGQL → 删 space，全链路走真图数据库，不是内存 mock。

## 栈

| 项 | 值 |
|---|---|
| 被测 | `platform/knowledge-engine`（FastAPI，宿主 18108 → 容器 8080） |
| 真实依赖 | NebulaGraph 3.6.0：`vesoft/nebula-metad:v3.6.0` + `vesoft/nebula-storaged:v3.6.0` + `vesoft/nebula-graphd:v3.6.0`（与仓库 `design/deploy/charts/nebula-graph`、`docker-compose.infra.yml` 同版本） |
| compose 存储配置 | `KE_STORE_TYPE=nebula`、`KE_NEBULA_HOST=nebula-graphd`、`KE_NEBULA_PORT=9669`、`KE_NEBULA_USER=root`、`KE_NEBULA_PASSWORD=nebula`（不是内存 Mock） |
| 抽取器 | `KE_EXTRACTOR_TYPE=mock`（**显式降级**：LLM 抽取依赖 `llm-gateway`，尚未按 B0 判据验证；本次只验证图存储真实依赖） |
| 鉴权 | `AUTH_MODE=jwt` + `JWT_SECRET`（it-auth-mode 棘轮门禁）；业务路由不带 Bearer token → 401，admin token → 200 |
| 健康检查 | `GET /health` → `{"status":"ok","store":"nebula","extractor":"mock","version":"0.1.0"}`（health router 不带 `/api/v1` 前缀） |
| 镜像 | `platform/knowledge-engine/Dockerfile`：`pip install ".[nebula]"`（`nebula3-python==3.4.0`）、healthcheck 改为真实 `/health` 且不再依赖运行镜像里没有的 `curl` |
| 引导 | `tests/integration/nebula_register_hosts.py`：NebulaGraph 3.x 的 storaged 需先 `ADD HOSTS` 注册，否则一直报 `Heartbeat failed, status:Machine not existed!` / OFFLINE；该脚本由 compose 的 knowledge-engine entrypoint 在 `python main.py` 前执行（幂等，会等待 ONLINE） |

## 实测结果（2026-12-25 07:53–07:59 Asia/Shanghai，本地 WSL Ubuntu 24.04 / Docker 29.1.3）

- 镜像构建：`BASE_REGISTRY=docker.m.daocloud.io docker compose build knowledge-engine` → **成功**（build rc=0，`shuqing/knowledge-engine:0.1.0`，含 `nebula3-python==3.4.0`）。
- `docker compose up -d --wait knowledge-engine` → **rc=0**；4 个容器均 healthy：
  - `it-nebula-metad`（`localhost:19559/status`）
  - `it-nebula-graphd`（`localhost:19669/status`）
  - `it-nebula-storaged`（ADD HOSTS 后 `localhost:19779/status`）
  - `it-knowledge-engine`（`http://localhost:18108/health`）
- 单测（`platform/knowledge-engine`，WSL venv Python 3.12）：`python -m pytest -q tests` → **120 passed**（3.31s）。
- 旧 mock 集成（自动启动 8092，走 `KE_STORE_TYPE=mock`）：`pytest test_knowledge_engine.py -q` → **7 passed**（31.80s）。
- 真 NebulaGraph 集成（compose 18108）：`pytest test_knowledge_engine_real.py -q` → **3 passed**（34.24s）：
  1. `test_health_reports_real_nebula_store`：`/health` 报 `store=nebula`、`extractor=mock`；
  2. `test_business_routes_require_jwt`：`/api/v1/spaces` 无 token 401，带 admin token 200；
  3. `test_real_nebula_roundtrip`：`POST /api/v1/spaces` 201（声明强 Schema）→ `POST /entities` 写 2 个顶点 → `POST /query` 用 `MATCH (n) RETURN n LIMIT 10` 读回 ≥2 行 → `GET /vertices/c1` 200 → `POST /edges` 写 `founder_of` → `GET /vertices/p1/neighbors` 返回 `c1` → `DELETE /spaces/{name}` 204 → 列表不再包含该 space。
- 回滚：`docker compose down --remove-orphans` → **rc=0**，`it-knowledge-engine` / `it-nebula-{metad,storaged,graphd}` 及 `integration_it-net` 均已移除（`docker ps -a` 中无 `it-` 容器）。
- 真依赖反证：如果 NebulaGraph 不可用/未注册 storage host，compose 的 health 检查无法全绿，且建 space/写顶点会得到 `SpaceNotFound` / `TagNotFound` / `Not the leader` / `No schema found` 等错误，测试会失败（不会像 mock 那样蒙混通过）。

## 踩到的坑（已确认/已修）

1. **Dockerfile 没装 Nebula SDK**：`pyproject.toml` 把 `nebula3-python` 放在 `[nebula]` extra，原 `pip install .` 默认不装 → 生产/集成镜像启动即 `ModuleNotFoundError`（fail-fast）；已改为 `pip install --no-cache-dir ".[nebula]"`。
2. **Dockerfile healthcheck 路径错**：原为 `curl -fsS /api/v1/health`，健康端点实际是 `/health`（无前缀），且运行镜像没有 `curl`；已改为与 ml-platform/llmops 相同的 python urllib 探 `/health`。
3. **NebulaGraph 3.x 需要 `ADD HOSTS`**：storage 容器自身没有 console 可执行文件，镜像也不自动注册 host；未注册时 storaged 日志为 `Heartbeat failed, status:Machine not existed!` 且处于 OFFLINE。集成栈通过 `nebula_register_hosts.py` 用 nebula3-python 连接 graphd 执行 `ADD HOSTS "nebula-storaged":9779`，再等 `SHOW HOSTS` 出现 ONLINE。
4. **`CREATE SPACE` 是异步 DDL**：`USE space; CREATE TAG ...` 在 space 刚建好时实测会失败 `SpaceNotFound`，随后还会经历 `TagNotFound` → `Not the leader of N. Please retry later.` → `No schema found` → `Storage Error: Space not found.` 等瞬态错误。原实现只在 `create_space` 里直接发 DDL；现在 `NebulaGraphStore.create_space` 用真正触达存储的只读探针（`FETCH PROP ON <tag>` / `GO 1 STEPS ... OVER <edge>`）轮询到成功，超时由 `KE_NEBULA_DDL_TIMEOUT_SECS`（compose 设 90）控制。只做 `DESCRIBE TAG` 不够——它在 storaged 还没拿到新 schema 时也会成功。
5. **DDL 拼出非法前导逗号**：`props = ", ".join(...)` 后原代码又 `cols = f", {props}"`，生成 `CREATE TAG Company(, name STRING)`；已改为 `cols = props`（tag/edge 两处）。
6. **nebula3-python 3.4 API 用 camelCase**：`Value.get_s_val()` 不存在（正确为 `get_sVal()`）；`ResultSet.keys()` 返回列名字符串列表，不是带 `.get_name()` 的 ColumnDef；`get_neighbors` 无 edge_types 时拼出的 `OVER ::` 非法，已改 `OVER *`。这三处在真 Nebula 上分别导致 500 / 400 / 400。
7. **真存储是强 Schema**：旧 mock 用例的 `{"name":"Company"}`（无属性）和 `edgeLabels` 字段在真 Nebula 下不可用——字段名应为 `edgeTypes`（`edgeLabels` 被 pydantic 忽略），实体 `name` 属性需在 space schema 的 `properties: {"name":"string"}` 中声明，否则写顶点会报 `Unknown column 'name' in schema`。真 Nebula 回归用例按真实 Schema 声明。

## 已知限制（不在 B0 判据内，但如实记录）

- 抽取器本次显式 `mock`：未验证 `KE_EXTRACTOR_TYPE=llm` 与 `llm-gateway` 的真实通路；不把「图存储已验」外推为「LLM 抽取已验」。
- `NebulaGraphStore.get_vertex` 仅返回 `id` + `label="_unknown"` + 空 properties（未解析 ResultSet 顶点槽位）；`shortest_path` 恒返回 `[]`、`get_schema` 返回空 Schema；`query` 的列值目前是 `str(Value(...))`。这些是原骨架的解析缺口，本次未扩 scope；B0 判据的核心「真依赖可写可读可删」链路已真实跑通。

## 复现

```bash
cd tests/integration
BASE_REGISTRY=docker.m.daocloud.io docker compose build knowledge-engine
docker compose up -d --wait knowledge-engine
python3 -m pytest test_knowledge_engine_real.py -q
python3 -m pytest test_knowledge_engine.py -q
docker compose down
```

> 说明：`docker compose up -d --wait knowledge-engine` 只会拉起 knowledge-engine 及其 depends_on 的 NebulaGraph 三件套（graphd、storaged、metad），不会构建/启动其它集成服务；`up --wait` 在数据库未注册、未 ONLINE 或有任一 healthcheck 不通过时会返回非零。
