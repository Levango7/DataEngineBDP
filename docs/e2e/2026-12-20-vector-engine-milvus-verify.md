# vector-engine × 真 Milvus 试点验证（2026-12-20）

> 触发：2026-12-20 决定「把 B2-c 骨架补成真能用」，选 vector-engine 试点（代码最全：真 Milvus 实现已在 `milvus_enabled.go`，Dockerfile 已带 `-tags milvus_enabled`，前端 Vector.vue 也在）。
> 结果：**链路打通** —— 建集合 → 插 3 条向量 → 检索（相似度排序）→ stats。走的是 **真 Milvus**，不是 mock。

## 栈（本地验证用，不进默认 CI）

`tests/integration/docker-compose.vector-milvus.yml`：

| 服务 | 镜像 | 说明 |
|---|---|---|
| etcd | `quay.io/coreos/etcd:v3.5.5` | Milvus 元数据 |
| milvus | `docker.m.daocloud.io/milvusdb/milvus:v2.4.0` | standalone，19530；健康 9091→宿主 19091（9091 被占） |
| S3 | 宿主 `moto_server 5.2.7`（0.0.0.0:9000） | 顶替 MinIO（镜像拉不到，见下）；Milvus 用 `host.docker.internal:9000` |
| vector-engine | 由 `platform/vector-engine/Dockerfile` 构建（`-tags milvus_enabled`） | `STORE_TYPE=milvus`、`MILVUS_HOST=milvus`、宿主 18091→8086 |

## 实测结果（2026-12-20 19:50 本地，WSL Ubuntu 24.04 / Docker 29.1.3）

- `POST /api/v1/collections` → **201** `{"dimension":4,"indexType":"FLAT","metricType":"COSINE","name":"e2e_vec"}`
- `POST /api/v1/collections/e2e_vec/vectors`（3 条）→ **201** `{"inserted":3}`
- `POST /api/v1/collections/e2e_vec/search`（query=[1,0,0,0], topK=3）→ **200**
  `{"results":[{"id":"a","score":1,"metadata":{"label":"alpha"}},{"id":"c","score":0,...},{"id":"b","score":0,...}],"total":3}`
- `GET /api/v1/collections/e2e_vec/stats` → **200** `{"vectorCount":3,...}`

JWT：HS256，`JWT_SIGNING_KEY=it-test-jwt-secret-at-least-32-bytes-long`，`iss=shuqing-bigdata`，claims 需 `tenantId`（**不能用连字符**，Milvus 集合名 = `<tenantId>__<name>`，只允许字母数字下划线）、`sub`、`exp`。

## 踩到的坑（都记了下来）

1. **MinIO 官方镜像拉不到**：docker.io 的 2023 旧 tag `not found`、较新 tag 也 404；daocloud 403；quay 401 → 最终用 **moto_server**（`pip install moto[server]`）当 S3。LocalStack 2026.12 `latest` 要 license（exit 55）→ 弃。
   - 备注：moto 只是本地验证用，**生产仍应使用 Milvus 官方要求的 MinIO/S3**。
2. 宿主 9091 已被占用 → Milvus metrics 映射改 19091。
3. daocloud 拉 `golang:1.26-alpine` 层 500s 只下 3MB → 用本机已有 `golang:1.26-alpine`/`alpine:3.20` **docker tag 成 daocloud 原名**命中缓存后 build 成功。
4. tenantId `it-test-tenant` 带连字符 → Milvus 报 `Invalid collection name: it-test-tenant__e2e_vec`（500）→ 换 `it_test_tenant` 即 201。
5. **insert 后立刻 search → 500**（Milvus 还在 load 段：日志 `load field done` 在 11:50:14）；等 load 完成后同一请求 200。→ 这算已知的「最终一致」窗口，不是实现 bug。
6. vector-engine 的 `writeStoreError` 默认分支只回 `internal_error` 不打日志 —— 排查时靠 Milvus 日志定位。

## 复现

```bash
# WSL，repo 根
pip install --break-system-packages --ignore-installed blinker -i https://pypi.tuna.tsinghua.edu.cn/simple "moto[server]"
moto_server -H 0.0.0.0 -p 9000 &   # 宿主机 S3
docker compose -f tests/integration/docker-compose.vector-milvus.yml up -d --build
curl -s http://127.0.0.1:18091/api/v1/health
# 之后用 HS256 JWT（见上）打上面 4 个 API
```

## 2026-12-20 晚补充：已进 nightly + e2e spec 恢复

- `nightly-e2e.yml` 新增 job **`vector-milvus-e2e`**（非 PR）：moto_server → `docker compose -f docker-compose.vector-milvus.yml up -d --build` → 等 health → `python3 tests/integration/vector_milvus_smoke.py` → always 清理。
- `tests/integration/vector_milvus_smoke.py`：health/401 → 建集合 → 插 3 条 → **轮询 search 到 200** → stats=3，本地实跑 **SMOKE PASS**。
- 恢复 `frontend/tests/e2e/vector.spec.ts`，nightly 扩栈 spec 列表 **14→15**（注释同步）。

## 尚未做（下一步）

- 默认 `tests/integration/docker-compose.yml` 的 vector-engine 仍是 `STORE_TYPE=mock`（CI 基线不动）；真 Milvus 只在 nightly 新 job。
- 生产 chart：`design/deploy/charts/milvus` 是单 Pod，**没有 etcd/minio 依赖**（待评估是否补）；umbrella 里 vector 已恢复（revert）。
- 没做并发/大规模/持久化重启验证；moto 重启数据是否还在未验证。
- nightly 新 job 的首次实跑还在等（push 后看结论）。


## 2026-12-21：生产 chart 补齐（milvus standalone + etcd + S3）

此前 `design/deploy/charts/milvus` 是通用模板骨架（没有 command/env、探针指 19530、replicaCount=2），
在集群里起不来；也没有 etcd / S3 部署。本次把它补成可部署的 standalone：

- `values.yaml`：`replicaCount: 1`；`command: [milvus, run, standalone]`；探针 → **9091** `/healthz` `/readyz`；
  `service.metricsPort: 9091`；新增 `persistence`、`etcd`、`s3` 配置块（默认持久化关 → emptyDir，同 minio chart 口径）。
- `templates/deployment.yaml`：加 command、metrics 端口、`ETCD_ENDPOINTS` / `MINIO_ADDRESS` env、`/var/lib/milvus` 数据卷。
- 新增 `templates/etcd.yaml`（etcd v3.5.5 Deployment+可选 PVC+Service）、
  `templates/s3.yaml`（RustFS 1.0.6 + Secret + 可选 PVC + Service；与 minio chart 同实现）、
  `templates/pvc.yaml`（Milvus 数据 PVC，可选）。
- `vector-engine` chart：deployment 加 `MILVUS_HOST`（默认 `<release>-milvus`）/ `MILVUS_PORT`（19530）。
- 两个 chart 重新 `helm package` 进了 umbrella 的 `charts/*.tgz`。
- 本地验证：`helm lint` milvus / vector-engine 0 failed；
  `helm template` milvus 共 7 个对象（3 Deployment/3 Service/Secret…）；
  umbrella `--set milvus.enabled=true --set vector-engine.enabled=true` 渲染通过，
  渲染出 `ETCD_ENDPOINTS=sq-milvus-etcd:2379`、`MINIO_ADDRESS=sq-milvus-s3:9000`、
  `MILVUS_HOST=sq-milvus`、command `milvus run standalone`、9091 探针。
- 注意：umbrella 默认仍 `milvus.enabled=false` / `vector-engine.enabled=false`（可选试点，跟 12-20 口径一致）；
  本机 kubeconform 因下载 schema 的网络失败没跑，CI 的 chart-render-check 会验证。


## 2026-12-21：并发 / 规模 / 重启持久化验证（本地）

脚本：`tests/integration/vector_milvus_stress.py`（手动跑，不进 CI）。

| 项 | 结果 |
|---|---|
| 200 条向量 / 8 并发插入（每批 25） | 0.1s 全 201，stats vectorCount=200 |
| 检索 topK=3 | top1 = v0，score 0.99999994；再检索 v137 / v67 |
| 16 线程 × 40 次并发检索 | 40/40 → 200（0.1s） |
| `docker compose restart milvus vector-engine` 后 | stats 仍 200，top1 v0（0.99999994）→ **PERSIST OK** |
| `docker compose down`（保留 named volumes）→ `up -d` 后 | 仍 200 / v0 → **PERSIST OK** |

**发现（robustness）**：`docker compose restart` 不遵守 depends_on 的 health 条件 → vector-engine 可能先于 Milvus 就绪启动，
`failed to create milvus store: ... connect fail` → FATAL exit(1)（设计如此：拒绝静默回退 mock）。
用 `docker compose up -d` 会等 milvus healthy 再起 vector-engine（正常）；k8s 里 Pod 会 CrashLoop 重启直到 Milvus 就绪。
本次重启验证时先遇到这个（vector-engine 退出），随后 `compose up -d` 拉起来并通过 verify。
