# APISIX 网关运行时验证报告（B-1 收口）

> 日期：2026-12-18 ｜ 环境：WSL2 Ubuntu-24.04 + Docker Desktop 29.10.1
> 镜像：`apache/apisix:3.11.0-debian`（与 chart values.yaml 的 image 一致）
> 配置来源：仓库生产生成物 `design/deploy/charts/apisix/files/apisix.yaml`（161 条路由，`enforce_jwt=true`）

## 验证方法

沿用 B3 的运行时验证装置 `scripts/b3-verify/runtime-verify.sh`：

1. 读入**仓库里已生成**的 standalone 配置（不手工改仓库，只在 `/tmp/b3-verify/` 副本上操作）；
2. 渲染期标记 `__B3_JWT_SECRET__` 用确定性测试值替换；
3. 上游统一指向 `b3-stub`（本地 mock 服务，返回 `{"stub": true}` 200）；
4. `limit-req` 的 `rate/burst` 在**被测副本**里压到 `2/1`（生产值仍是 `100/50`），
   因为客户机串行请求速率达不到生产阈值、无法复现 429 —— 这是 B3 既有装置的做法，
   验证的是「插件确实在链路上生效」，不是压测生产阈值；
5. 起真实 `b3-apisix` 容器，用 `scripts/b3-verify/assert.py` 发 HTTP 请求断言。

## 结果总览：10 passed / 0 failed

```
被测路由：jwt-auth=/api/materialized-views, limit-req=/api/materialized-views, ip-restriction=/api/v1/contracts
consumer：username=platform_user key=platform secret_len=16
PASS  /api/materialized-views 基线应 200
PASS  /api/materialized-views 并发洪泛应出现 429（实测 596/600）
PASS  /api/materialized-views 无 token 应 401
PASS  /api/materialized-views 缺 key claim 的 token 应 401
PASS  /api/materialized-views 错签名 应 401
PASS  /api/materialized-views 过期 应 401
PASS  /api/materialized-views 合法 token（含 key claim）应 200
PASS  /api/v1/contracts 白名单来源不应 403（实际 200）
PASS  /api/v1/apis/*/call 不应带 jwt-auth（AK/SK 走应用层鉴权）
PASS  /api/v1/apis/*/call 无 JWT 的 POST 应放行到上游（不是 401）

结果：10 passed / 0 failed
```

## 关键结论（对照 B-1 出口）

| 出口要求 | 实测 |
|---|---|
| 无 token 访问受保护路由 → 401 | ✅ `/api/materialized-views` → 401 |
| 合法 JWT（含 `key` claim）→ 200 | ✅ → 200 |
| 缺 `key` claim / 错签名 / 过期 → 401 | ✅ 均 401 |
| AK/SK 调用端点（POST `/api/v1/apis/{id}/call`）不被 jwt 挡 | ✅ 无 JWT 的 POST → 200（放行到 stub） |
| 洪泛 → 429 | ✅ 并发 600 次实测 596 个 429 |
| 受限路由白名单来源不被误挡 | ✅ `/api/v1/contracts` → 200（非 403） |

## 说明与边界

- **未改生产值**：`rate=2/burst=1` 只存在于 `/tmp/b3-verify/apisix.yaml` 测试副本；仓库生成物仍是 `rate=100/burst=50`。
- **上游是 stub**：本验证证明网关的认证/限流/白名单链路生效，不涉及真实后端业务正确性。
- **`limit-req` 的 count_key 是 `remote_addr`**：并发洪泛从同一来源 IP 打才触发，符合预期。
- 脚本 `scripts/b3-verify/assert.py` 本次新增了 2 条 AK/SK 豁免断言（`post()` 辅助函数），
  使 B-1 的豁免行为进入运行时回归，而不仅停留在契约测试。
