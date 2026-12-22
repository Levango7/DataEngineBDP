# Mimosa 深扫 125 条候选分诊（2026-12-16）

> 扫描产物：`scan-2026-12-15T02-24-55.451Z-5df5120477b8`，seal `sha256:094ce8d2bb3014bc1f8cb81abc2c9696ca139d09a2c4f150b68c6d763b1945b1`。
> 范围：`depth=deep`，解析 2723 个文件（truncated=false，readFailures=0，parseFailures=0），依赖 904 包（offline advisory 1 命中 / 270 unknown）。
> 覆盖结论：`completeness=partial` / `runStatus=inconclusive`（引擎覆盖边界，非本仓配置）。
> **本文不构成“项目安全”结论**；125 条是候选（`evidenceState=candidate` / `static-finding`），逐条分诊如下。

## 总量

| severity | 数量 |
| --- | --- |
| high | 93 |
| medium | 30 |
| low | 2 |
| 合计 | 125 |

按类别：path-traversal 46、business-logic-risk 26、other-security 26、ssrf 10、template-injection 10、hardcoded-credential 3、insecure-randomness 2、command-injection 1、weak-crypto 1。

## 分诊口径

1. **操作者即信任边界**：`scripts/`、`tools/`、CI 工作流里的路径/URL 来自 argv、环境变量或仓库配置（操作者可控），不是远端用户输入 ⇒ 不构成该工具的安全边界突破。
2. **配置端点**：SSRF 候选的目标 URL 来自 env/配置（GitHub API、OpenLineage、BMC、bench 目标），非请求参数。
3. **引擎识别误差**：如把 Pydantic 模型 `Template` 误判为模板引擎；跨语言污点链把 Python 输入接到 Java JDBC。
4. **服务层门禁**：本仓 FastAPI 服务在 `include_router(..., dependencies=[Depends(getAuthContext)])` 统一鉴权，租户裁决在 service/ctx；扫描器只读 handler 源码时看不到这层。

## 逐类处置

| 类别 | 数量 | 处置 | 依据 |
| --- | --- | --- | --- |
| path-traversal | 46 | 误报 / 接受 | 全部落在 CLI/CI 工具与 `design/planned/` 原型；路径来自 argv/env/配置；产品 API 的资产域另有 `require_asset_owner` 等对象级门禁 |
| ssrf | 10 | 误报 | 目标 URL 为配置/环境值（`scripts/ci-push-converge.py` 的 GitHub API、`openlineage.py` 的 OpenLineage URL、`ipmi_acceptance.py` 的 BMC、bench 目标）；非请求输入 |
| template-injection | 10 | 误报 | `platform/industry-templates/industry_templates/models/template.py` 的 `Template` 是 **Pydantic 模型**，不是模板引擎；`templates/*.py` 为静态构造 |
| business-logic-risk | 26 | **1 类真缺口已修**，其余误报/不结论 | 见下节“真缺口”。settlements 详情已有租户校验（扫描器误报）；business-portal 看板无租户字段（单租户门户，接受）；其余缺失角色门禁的端点由 router 级 `Depends(getAuthContext)` + 网关策略承载（inconclusive） |
| hardcoded-credential | 3 | 误报 | `_MODEL_URL_SECRET_KEY="model-url"` 是 K8s Secret **名称**；nl2sql 的 `openai_api_key` 由 `os.getenv` 读取（命中行是 docstring）；`RestVirtualAdapter` 命中行是 Javadoc 示例 |
| command-injection | 1 | 接受（规划件） | `design/planned/model-finetuning` 原型 `subprocess.Popen(shlex.join(cmd), shell=True)`：参数已 `shlex.join` 引用，且非在产代码 |
| weak-crypto | 1 | 误报 | `JwtKeyRotationService` 使用 `KeyPairGenerator("RSA")` + `RSA_KEY_SIZE=2048` |
| insecure-randomness | 2 | 误报 | benchmark 数据生成用 `random`，非安全上下文 |
| other-security | 26 | 误报 / inconclusive | JDBC 驱动类名反射为配置值；跨语言污点链（Python HTTP → Java JDBC）无真实调用路径；`KUBECONFIG` 等环境路径属操作者输入 |

## 真缺口（已修）

**asset-exchange 审计日志读端点的租户隔离**（`GET /audit-logs`、`GET /audit-logs/{id}`）：

- 修复前：非 admin 未显式传 `tenantId` 时列表过滤为 `None` ⇒ 返回全租户审计日志；详情 handler 不查归属 ⇒ 知道 `log_id` 即可读别家租户日志（IDOR）。
- 修复：非 admin 默认收窄到 token 声明租户（空租户 fail-closed 401）；详情校验 `log.tenantId == ctx.tenantId`（admin 旁路，跨租户详情 403）。
- 测试：新增 `platform/asset-exchange/tests/test_audit_read_tenant_gate.py`（列表默认收窄 / 旁观详情 403 / 本租户 200 / admin 200 / 显式跨租户查询 403），资产域全量 **159 passed**。
- 台账：并入 #83 行「深度检测三 P0：审计写端点跨租户越权」的第四轮同族（读端点）。

## 残余与边界

- 引擎 `completeness=partial`（threatModel/findingDiscovery partial）⇒ 覆盖率本身不完整，**不能据此宣称安全**。
- 26 条 business-logic 候选中，除审计读端点外均为 inconclusive（未解析到 handler/中间件）；本仓网关（APISIX/Keycloak）策略与 router 级鉴权不在扫描器可见面内。
- Mimosa 钩子的已知 vendor bug（项目根外经 Bash 写文件导致 Stop 复审持久化失败）与本次扫描无关，另行记录。

## 二轮复核（2026-12-21）：26 条 business-logic-risk 逐条对照 `origin/main`

> 依据：本文件同一 scanId 的 `findings.json`（26 条 `identity.publicClass=business-logic-risk`），逐条打开 `origin/main`（复核时 `6af03e3a`）源码核对。结论分四类：**真缺口（本批修复）**、**已修/已守卫（误报）**、**接受（单租户设计）**、**规划件（不在产）**。

| # | 位置（扫描快照） | 候选标题 | 二轮结论 |
|---|---|---|---|
| 1 | `design/planned/knative/runtimes/python/app/main.py:135-183` | 租户来自请求 | **规划件**：`design/planned/` 原型，不在 `platform/` 构建/部署面；不适用 |
| 2 | `platform/asset-exchange/.../assets.py:254-274` `publish_asset` | 敏感操作无角色检查 | **误报**：handler 内 `requireAdmin(ctx)`（`assets.py:260`） |
| 3 | `.../assets.py:489-513` `download_asset` | 敏感操作无角色检查 | **误报**：`resolve_tenant(ctx, req.subscriberId)` 强制 subscriber=JWT 租户（非 admin 不一致 403）；service 校验 ACTIVE 订阅，仅 admin 跳过 |
| 4 | `.../assets.py:521-545` `invoke_asset` | 敏感操作无角色检查 | **误报**：同 #3 |
| 5 | `.../assets.py:568-575` `get_asset_billing` | 敏感操作无角色检查 | **误报**：`require_asset_owner`（574） |
| 6 | `platform/asset-exchange/.../audit.py:76-84` `get_audit_log` | 资源无所有权/租户绑定 | **已修**（2026-12-16，PR #1015）：非 admin 强制本租户、详情归属不符 403 |
| 7 | `platform/asset-exchange/.../settlements.py:192-225` `getSettlement` | 资源无所有权/租户绑定 | **误报**：显式租户隔离（198-209：非 admin 且 `settlement.tenantId != tenantId` ⇒ 403） |
| 8 | `.../settlements.py:192-225` `getSettlement` | 敏感操作无角色检查 | **误报**：同 #7；租户内读无需 admin |
| 9 | `platform/asset-exchange/.../subscriptions.py:113-144` `approve_subscription` | 敏感操作无角色检查 | **真缺口（本批修复）**：此前只挂 `getAuthContext`，无 admin/所有权校验；同文件 `deliver`/`charge` 均 `requireAdmin`。任意合法 JWT 可审批/驳回他人资产订阅。修复：取订阅后 `require_asset_owner(registry, sub.assetId, ctx)`（资产所属租户或 admin） |
| 10 | `.../subscriptions.py:236-250` `list_subscription_billing` | 敏感操作无角色检查 | **误报**：`_assert_subscription_access(ctx, sub)`（247） |
| 11 | `platform/business-portal/.../dashboards.py:105-112` `get_dashboard` | 资源无所有权/租户绑定 | **接受（单租户门户）**：`app.py:99` 路由级 `Depends(getAuthContext)` 认证；`BiDashboard` 无 tenant/owner 字段，门户无角色模型；无跨租户数据面。残余：门户内任意已认证用户可读写任意看板（如需多用户隔离另立需求） |
| 12 | `.../dashboards.py:126-134` `update_dashboard` | 资源无所有权/租户绑定 | **接受**：同 #11 |
| 13 | `.../dashboards.py:138-145` `delete_dashboard` | 资源无所有权/租户绑定 | **接受**：同 #11 |
| 14 | `.../dashboards.py:138-145` `delete_dashboard` | 敏感操作无角色检查 | **接受**：同 #11 |
| 15 | `platform/llmops/.../deployments.py:63-77` `get_deployment_status` | 敏感操作无角色检查 | **规划件**：现位于 `design/planned/b2c/platform-llmops`，不在产 |
| 16 | `.../deployments.py:85-99` `undeploy_model` | 敏感操作无角色检查 | **规划件**：同 #15 |
| 17 | `.../frontend.py:136-180` `frontend_register_model_version` | 敏感操作无角色检查 | **规划件**：同 #15 |
| 18 | `.../training.py:60-68` `list_training_jobs` | 敏感操作无角色检查 | **规划件**：同 #15 |
| 19 | `platform/ml-platform/.../models.py:102-132` `listModelVersions` | 敏感操作无角色检查 | **规划件**：现位于 `design/planned/b2c/platform-ml-platform`，不在产 |
| 20 | `platform/open-api-catalog/.../apis.py:196-206` `approve_api` | 敏感操作无角色检查 | **误报**：`requireAdmin(ctx)`（202） |
| 21 | `.../apis.py:232-245` `publish_api` | 敏感操作无角色检查 | **误报**：`requireAdmin(ctx)`（238） |
| 22 | `.../billing.py:266-298` `get_rate_limit` | 资源无所有权/租户绑定 | **误报**：`_assert_subscription_access(ctx, sub)`（278） |
| 23 | `.../billing.py:309-364` `configure_billing` | 敏感操作无角色检查 | **误报**：`requireAdmin(ctx)`（322） |
| 24 | `.../billing.py:372-400` `get_billing` | 敏感操作无角色检查 | **误报**：`_assert_api_access(ctx, api)`（383） |
| 25 | `platform/open-api-catalog/.../subscriptions.py:132-145` `approve_subscription` | 敏感操作无角色检查 | **真缺口（本批修复）**：此前 handler 不接收 AuthContext、无角色/归属校验，任何合法 JWT 可审批任意订阅且审批响应返回 AK/SK；同文件 `suspend`/`resume`/`revoke` 同样无校验。修复：`_require_subscription_manager`（订阅所属 API 的提供方租户或 admin）覆盖 approve/suspend/resume/revoke |
| 26 | `platform/operations-api/.../contracts.py:88-105` `get_contract` | 敏感操作无角色检查 | **误报**：显式租户隔离（100-104：非 admin 且 `contract.tenantId != ctx.tenantId` ⇒ 404） |

### 二轮汇总

- **26 条结论**：真缺口 2 条（#9、#25，其中 #25 同族相邻 suspend/resume/revoke 一并收口）、更早已修 1 条（#6）、误报/已有守卫 13 条（#2/#3/#4/#5/#7/#8/#10/#20/#21/#22/#23/#24/#26）、单租户设计接受 4 条（#11–#14）、规划件不在产 6 条（#1、#15–#19）。
- **本批修复与验证**：
  - asset-exchange `approve_subscription` 加 `require_asset_owner`；新增 `tests/test_subscription_approve_owner_gate.py`（5 例：无 token 401、跨租户 approve/reject 403 且状态不变、提供方租户 200、admin 200）；既有 `test_subscription.py::TestApproverIdentityFromToken` 的审批身份用例改用资产所属租户 `tenant-A` 的普通用户（原用例假设任意租户可审批，与新门禁冲突；仍验证 approverId 取 token 不采信 body）；模块全量 **164 passed**。
  - open-api-catalog `approve_subscription` / `suspend_subscription` / `resume_subscription` / `revoke_subscription` 加 `_require_subscription_manager`；新增 `tests/test_subscription_mgmt_authz.py`（5 例：无 token 401、跨租户 approve 403 且 pending、提供方 200、admin 200、suspend/resume/revoke 跨租户 403 + 提供方 200 全生命周期）；模块全量 **159 passed**。
- **相邻残余（未在本批 26 条内，登记待后续批次）**：open-api-catalog 的 `GET /subscriptions`、`GET /subscriptions/{id}`、`GET /apis/{id}/subscribers` 无租户过滤（`SubscriptionPublic` 已脱敏 secretKey，但仍返回 accessKey 与租户/用途元数据）；`POST /apis/{id}/subscribe` 的 `subscriberTenantId` 来自请求体、未与 JWT 租户绑定（admin 需可指定）。这些属同族管理面读取/主体绑定问题，建议下一批按 asset-exchange 的 `_assert_subscription_access` 口径收口。**（2026-12-22 已收口）**：`GET /subscriptions` 非 admin 强制 `subscriberTenantId=ctx.tenantId`（伪造他租户 403）；`GET /subscriptions/{id}` 仅订阅方租户 / API 提供方租户 / admin（旁观 403）；`GET /apis/{id}/subscribers` 仅 API 提供方租户 / admin；`POST /apis/{id}/subscribe` 非 admin 必须 `subscriberTenantId == ctx.tenantId`（不一致 403，admin 仍可代提交）；`test_subscription_mgmt_authz.py` 扩到 10 例，模块全量 **164 passed**。
- **边界**：Mimosa 引擎覆盖仍为 `partial` / `inconclusive`；二轮复核只覆盖上述 26 条 business-logic-risk 候选，不构成项目安全结论。
