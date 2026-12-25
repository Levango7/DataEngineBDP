# llm-gateway 本地真实上游验收记录（2026-12-25）

> 被测组件：`platform/llm-gateway`（Go/Gin）+ `platform/llm-gateway/evaluation`（Python/FastAPI 子组件）
> 验收类型：**本地真实上游**（非 CI 证据）。`STATUS.yaml` 仍保持 `skeleton`，不升 `verified`。

## 1. 结论

- 恢复 `llm-gateway` 及 `evaluation` 的资产与全部接线后，用本机 DSH 已配置的
  OpenAI 兼容模型网关（magpie，`http://127.0.0.1:3425/v1`）作为真实上游，经
  `llm-gateway` 的 `/v1/chat/completions` 完成了真实 chat 往返。
- 真实模型返回 `content='pong'`，`finish_reason=stop`，usage 为
  `prompt_tokens=18 / completion_tokens=84 / total_tokens=102`（一次真实调用）。
- 自动化命令：**3 passed in 30.50s**（`tests/integration/test_llm_gateway_real.py`）。
- 本地服务级回归（原生进程、非 Docker）：`test_multimodal_gateway.py` **27 passed**、
  `test_model_evaluation.py` **30 passed**（均开启 JWT 鉴权；evaluation 通过共享
  `JWT_SECRET` 签发短期服务 JWT 调网关）。
- **不升 `verified`**：B0 c2 要求真实依赖测试在最近一次 CI 中执行；GitHub-hosted CI
  没有真实上游凭据，且本机 magpie 网关只监听本机/宿主口，GitHub runner 不可达。
  当前 c2 仍为 `false`，因此保持 `skeleton`（并保留网关侧 ip-restriction 暴露限制）。

## 2. 真实上游与运行方式

- 会话/本机模型路由：DSH profile 内的 magpie 网关
  `http://127.0.0.1:3425/v1`，OpenAI 兼容 `/v1/models` 可读（实测 HTTP 200，44 个模型）。
- Windows 宿主机只允许本机访问 magpie；WSL 通过一个仅绑定宿主/WSL 私网地址
  的临时 TCP 转发（`172.23.48.1:3426 → 127.0.0.1:3425`）访问，不对外网开放。
- 原生 Go 网关：从恢复后的 `platform/llm-gateway` 构建
  （Go 1.26.10，`/tmp/llm-gateway-linux`），监听 `127.0.0.1:18085`。
- 关键环境（仅测试值，凭据未写入仓库）：
  - `LLM_GATEWAY_MOCK_MODE=false`
  - `LLM_GATEWAY_PROVIDERS=qianwen`
  - `QIANWEN_ENDPOINT=http://172.23.48.1:3426/v1`
  - `JWT_DEV_MODE=false`
  - `JWT_SIGNING_KEY=it-test-jwt-secret-at-least-32-bytes-long`（测试栈固定值）
  - `JWT_ISSUER=shuqing-bigdata`
  - `QIANWEN_API_KEY` 通过环境变量注入本机 magpie 网关凭据，不落盘、不进日志。
- 使用的上游模型：`openrouter/liquid/lfm-3-1.7b:free`（经 magpie 路由到
  OpenRouter 免费模型）。未使用 `group/free`：该路由在本次实测中落到一个
  上游凭据失效的 Provider，返回 `upstream status 401` 并被网关如实转成 HTTP 502
  （证明真实上游错误会透传，不会伪造成功）。

## 3. 自动化测试与实测输出

测试文件：`tests/integration/test_llm_gateway_real.py`。默认 skip（只有设置
`LLM_GATEWAY_REAL_URL` 才执行），因此不会让没有真实上游的 CI 误报绿/红。

执行命令（WSL，Python 3.12，含 `requests`/`PyJWT`/`httpx`）：

```bash
LLM_GATEWAY_REAL_URL=http://127.0.0.1:18085 \
LLM_GATEWAY_REAL_MODEL=openrouter/liquid/lfm-3-1.7b:free \
LLM_GATEWAY_REAL_MAX_TOKENS=256 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  /tmp/ke-venv/bin/python -m pytest -q -s tests/integration/test_llm_gateway_real.py
```

实测输出（2026-12-25T15:09Z 左右）：

```text
..LLM_GATEWAY_REAL_CHAT status=200 model=openrouter/liquid/lfm-3-1.7b:free finish=stop prompt_tokens=18 completion_tokens=84 total_tokens=102 content='pong'
.
3 passed in 30.50s
```

三个用例分别验证：

| 用例 | 断言 | 实测 |
|---|---|---|
| `test_health_reports_real_upstream_up` | `/health` 200、component=llm-gateway、status=UP、providers 含 qianwen | UP |
| `test_auth_required_without_bearer` | 无 Bearer 调用 `/v1/chat/completions` 返回 401 | 401 |
| `test_real_chat_roundtrip_through_gateway` | 200、choice.content 非空、usage.total_tokens > 0、`finish_reason` 为 stop/length | `pong` / 102 tokens |

真实上游响应（经网关返回，不含凭据；一次手工调用与随后 pytest 调用同路径）：
`object=chat.completion`、`provider=qianwen`、`route_reason=default fallback`、
`choices[0].message.content='pong'`、`finish_reason=stop`。

## 4. 真实上游验收暴露并修复的问题

**Provider 健康检查路径拼接错误（qianwen / wenxin / zhipu）**：

- 现象：网关 `/health` 返回 HTTP 200 但 `status: DEGRADED`、`unhealthy.qianwen={}`；
  聊天请求可通。
- 原因：`qianwen.go` / `wenxin.go` / `zhipu.go` 的 `HealthCheck` 走
  `baseConfig.healthCheck()`，向 `endpoint + "/v1/models"` 发 GET；而这三家的默认
  endpoint 已带版本前缀（`.../compatible-mode/v1`、`.../v2`、`.../api/paas/v4`），
  实际请求被拼成 `.../v1/v1/models` 等错误地址，上游返回 404。
- 修复：三个 Provider 的 `HealthCheck` 改为 `doJSON(GET, "/models", ...)`；OpenAI
  Provider 的 endpoint 默认不含 `/v1`，保持不变。
- 修复后 `/health` 实测：`{"component":"llm-gateway","providers":["qianwen"],"status":"UP","version":"0.2.0"}`。

**网关鉴权收紧**：

- compose/测试环境关闭 `JWT_DEV_MODE`（false），Go 网关用 `JWT_SIGNING_KEY` 验签；
  `evaluation` 的 Python `jwt_auth` 显式 `AUTH_MODE=jwt` + `JWT_SECRET`，
  `EVAL_DEV_MODE=false`。集成测试的 `api_client` 已带 JWT；新增
  `gateway_api_client`（顶层 `role=admin` claim，Go 网关识别）供 llm-gateway
  治理端点测试使用。无 token 的业务请求返回 401。
- `evaluation` 调网关时改用共享 `JWT_SECRET` 签发 15 分钟有效期的服务 JWT
  （`app/core/llm_client.py`，纯标准库 HMAC-SHA256，无新依赖）；`LLM_GATEWAY_API_KEY`
  仍保留为未配置 JWT secret 时的兼容路径。本地 `test_model_evaluation.py` 的 30 个
  用例全部通过，证明 evaluation → gateway 的服务间 JWT 链路可用。

## 4.1 本地服务级回归（原生进程）

使用编译出的原生二进制以 mock 模式监听 `127.0.0.1:18085`，`JWT_DEV_MODE=false` +
`JWT_SIGNING_KEY=it-test-jwt-secret-at-least-32-bytes-long`；`evaluation` 以
`AUTH_MODE=jwt`、`EVAL_DEV_MODE=false`、共享 `JWT_SECRET` 监听 `127.0.0.1:18086`。

```text
27 passed in 84.13s   # tests/integration/docker/test_multimodal_gateway.py
30 passed in 80.60s   # tests/integration/docker/test_model_evaluation.py（含 5 个 HTTP API 用例）
```

`docker compose config -q` 通过，compose 服务列表包含 `llm-gateway` 与 `evaluation`。
本机 Docker 镜像构建在 `apk add` 下载阶段长时间停滞（网络问题），因此未在本机完成
`compose up`；镜像构建由 CI Integration job 验证。此限制记入 [6. 待办 / 阻塞](#6-待办--阻塞)。

## 5. 恢复的接线（与本次提交一起）

- `platform/llm-gateway`（含 `evaluation` 子组件）从 `design/planned/b2c/` 迁回。
- `design/deploy/charts/llm-gateway`、`design/deploy/charts/evaluation`、
  `deploy/k3s/manifests/llm-gateway.yaml`、umbrella Chart/Chart.lock/values/
  requirements、build-images、sync-waves、build scripts、CI、Dependabot、APISIX 路由
  与 API 契约文档恢复/重生成。
- `tests/integration/docker-compose.yml` 重新登记 `llm-gateway`（18085→8084）与
  `evaluation`（18086→8086），默认 `LLM_GATEWAY_MOCK_MODE=true`，真实上游凭据只从
  环境变量注入。
- Python/Go 覆盖率基线补回：`llm-gateway/evaluation=80`（105 passed）、
  `llm-gateway=56.6`（`go test ./...` 实测）。

## 6. 待办 / 阻塞

- c2 仍未满足：需要 GitHub Actions Secret 注入真实上游（或自托管 runner 访问本地
  网关），并让 CI 的集成 job 执行 `test_llm_gateway_real.py`；在此之前
  `llm-gateway` 不能升 `verified`。
- 本机 Docker 镜像构建在 `apk add --no-cache ca-certificates tzdata curl` 阶段因本机
  网络停滞超过 1 小时未完成，未在本机执行 `compose up`；`docker compose config -q`
  已通过，服务级用例已用原生进程跑通（27 + 30 passed）。容器构建交由 CI
  Integration job 验证。
- 免费路由组 `group/free` 可能分配到失效的上游 Provider；真实调用建议显式指定
  可用模型，生产应配置自有/付费 Provider 与告警。
