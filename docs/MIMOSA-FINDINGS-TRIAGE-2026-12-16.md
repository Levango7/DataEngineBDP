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
