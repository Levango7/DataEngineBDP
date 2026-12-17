#!/usr/bin/env python3
"""生成 / 校验 APISIX 生产路由（前缀 → 上游 service:port）。

背景：仓库里 APISIX 只配了 4 条路由（tenants/sql/catalog/rules），而前端实际调用
45 个前缀、后端声明 64 个前缀 —— 其余服务在生产网关后面根本不可达（本地 dev 靠
vite 代理所以看不出来）。手工维护 routes.json 必然会再次漂移，因此本脚本从
**代码里的路由前缀** 推导路由，并在 CI 校验生成物与仓内文件一致。

数据来源：
  1. 前缀清单：复用 scripts/gen-api-contract.py（Java @RequestMapping / Python APIRouter
     / Go router + 显式注册表），保证与契约文档同源
  2. 上游清单：design/deploy/charts/<chart>/values.yaml 的 service.port

用法：
    python scripts/gen-apisix-routes.py            # 生成（覆盖 chart 的 files/apisix.yaml）
    python scripts/gen-apisix-routes.py --check    # 只校验，不一致则退出 1
    python scripts/gen-apisix-routes.py --report   # 打印前缀覆盖报告（含未映射前缀）

退出码：0=一致/已生成；1=校验失败或存在无法解析的冲突；2=用法/文件错误。
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("ERROR: 需要 PyYAML（pip install pyyaml）", file=sys.stderr)
    sys.exit(2)

REPO_ROOT = Path(__file__).resolve().parents[1]
PLATFORM = REPO_ROOT / "platform"
CHARTS_DIR = REPO_ROOT / "design" / "deploy" / "charts"
STANDALONE = CHARTS_DIR / "apisix" / "files" / "apisix.yaml"
STATUS_FILE = REPO_ROOT / "STATUS.yaml"

# 网关暴露策略的兜底白名单（当 STATUS.yaml 缺失时使用，保持与 STATUS.yaml 默认值一致）。
DEFAULT_EXPOSURE_WHITELIST = [
    "10.0.0.0/8",
    "172.16.0.0/12",
    "192.168.0.0/16",
    "127.0.0.1",
]


def load_exposure_policy() -> tuple[set[str], list[str]]:
    """从 STATUS.yaml 读取暴露策略，返回 (需限制的 chart 集合, ip 白名单)。

    B1 止血：skeleton / planned / dormant 的组件不得对公网暴露。此前 203 条路由
    一条插件都没绑（configmap-routes.yaml 里 `"plugins"` 出现 0 次），等于网关只做
    转发、不做任何准入；本函数把策略前移到**生成期**，避免手工改 200 条 JSON 再漂移。

    读不到 STATUS.yaml 时返回空集（不改变既有行为），但 main() 会打出警告。
    """
    if not STATUS_FILE.is_file():
        return set(), list(DEFAULT_EXPOSURE_WHITELIST)
    doc = yaml.safe_load(STATUS_FILE.read_text(encoding="utf-8")) or {}
    exposure = doc.get("exposure") or {}
    restricted_states = set(exposure.get("restricted_states") or [])
    whitelist = list(exposure.get("whitelist") or DEFAULT_EXPOSURE_WHITELIST)

    entries: dict[str, dict] = dict(doc.get("components") or {})
    for name, entry in (doc.get("planned") or {}).items():
        merged = dict(entry)
        merged.setdefault("state", "planned")
        entries[name] = merged

    restricted: set[str] = set()
    for entry in entries.values():
        if entry.get("state") not in restricted_states:
            continue
        chart = entry.get("chart")
        if isinstance(chart, str):
            restricted.add(chart)
        elif chart:
            restricted.update(chart)
    return restricted, whitelist


RESTRICTED_CHARTS, EXPOSURE_WHITELIST = load_exposure_policy()

# B3：网关限流参数（可按需调整；契约测试会断言每条非受限路由都带上）。
LIMIT_RATE = 100      # 每秒允许请求数
LIMIT_BURST = 50      # 允许的突发余量

# 多服务声明同一前缀时的显式裁决（必须写明理由，否则脚本报冲突并退出）
# key = 前缀，value = 承接该前缀的 chart 名
#
# 以下各条按"前端实际要调哪些端点 + 哪一侧真的实现了它们"取证，不按服务名猜测。
# 这类冲突的根因是同一业务域被两个服务各自实现，已作为架构债登记
# （docs/KNOWN-FAILURES.md §6）。
# 粗前缀 /api/v1 的处置结论：按二级段细化【不做】。取证如下：
#   ① 细化后新增可路由的段（catalog / collections / chat / embeddings / providers /
#      metrics / eval）在 frontend/src/api/** 里一个调用都没有（如 catalog 的
#      platform/catalog/main.go:105,110 与 handler/catalog.go:29-42，前端无 /catalog 调用），
#      即细化对前端可用能力零收益；
#   ② 反而新造 3 个冲突：auth（encaps-layer AuthController.java:53 × baremetal
#      health_handler.go:38,41）、clusters（orchestrator ClusterController.java:62 ×
#      baremetal cluster_handler.go:37-42 × karmada api/main.go:133-136）、
#      models（再拉进 llm-gateway handler.go:56 成三方）；karmada 各段仍因
#      CHART_FALLBACK_DENY 不可路由。
# 结论：保持 /api/v1 报冲突不路由（当前无任何前端调用依赖它），要解的是"缺 chart"
# 与"后端未实现"两类真缺口（见 docs/KNOWN-FAILURES.md #1/#2 与 /api/v1/registry）。
PREFIX_OWNER_OVERRIDES: dict[str, str] = {
    # encaps-layer 与 encaps-tenant 都声明 /api/v1/tenants：
    # 前端租户管理页同时使用 /api/v1/invites、/api/v1/registrations（仅 encaps-layer 提供），
    # 故生产网关把租户管理 API 统一指向 encaps-layer；encaps-tenant 仅供集群内直连。
    "/api/v1/tenants": "encaps-layer",
    # 审计 #117 追加（2026-11-07）：/api/v1/standards 被 data-standard 与
    # encaps-layer 同时声明（两模块各有 StandardController）。取证：前端
    # standard.ts 只调 CRUD + /summary，而 /summary 与 /compliance **只有
    # encaps-layer 侧实现**（其 :160/:213；data-standard 侧只有 CRUD）⇒
    # 对外前缀归 encaps-layer（覆盖面完整）；data-standard 的
    # standard-categories 前缀独立路由（:28 类级路径不冲突）。
    "/api/v1/standards": "encaps-layer",
    # 审计 #117 P0-4（2026-11-06）：/api/v1/clusters 被 infra-orchestrator 与
    # karmada-api 同时声明。取证：前端 infra.ts 打的 /{env}/{id}、/{env}/{id}/scale、
    # /providers、/environments、/profiles、/network、/storage、/nodes 等**全部**
    # 由 infra-orchestrator ClusterController.java:62 起实现了（15+ 端点，
    # :96/:138/:159/:180/:200/:219/:234/:252/:325/:368…）；karmada-api 的
    # /api/v1/clusters 是联邦集群平行语义（main.go:133-136，仅 4 端点、集群内消费）。
    # 裁决：对外前缀归 infra-orchestrator；karmada-api 侧保持集群内直连
    # （与 /api/v1/tenants 同型处置）。
    "/api/v1/clusters": "infra-orchestrator",
    # 台账 #1b Q1（2026-10-10）：/api/v1/llmops 权威 = **llmops 服务**——
    # encaps-layer 的 LLMOps 门面已退场，llmops 服务端契约由 PR #421 补齐
    # （9 端点 + 形状对齐 llmops.ts，含 /inference-services）。
    "/api/v1/llmops": "llmops",
    # template.ts 要 /{id}/deploy、/{id}/preview、/{id}/deployments、/categories ——
    # 只有 industry-templates 全实现（encaps-layer 的 TemplateController 仅 list/get/create）。
    "/api/v1/templates": "industry-templates",
    # dev-ml.ts 注释明写"模型仓库端点对齐 ml-platform（/api/v1/models*）"。
    "/api/v1/models": "ml-platform",
    # finops 与 business-portal 都声明 /api/v1/dashboards，按载荷契约裁定给 business-portal：
    # 前端 analyze.ts:85-120 要 PagedResult{list,total,page,pageSize}（types.ts:25-34）与
    # realtime{key,label,value,unit,latencySec}（analyze.ts:65-76，Analyze.vue:79/84 直接取键）；
    # finops 侧 BiDashboardController.java:63/74 用 size 参数与 size 键、无 keyword、id 为 Long(:82)，
    # 且 RealtimeMetricsService.java:45-51 返回 name/value/unit/timestamp 的随机数 —— 四项都不匹配；
    # business-portal 的 dashboards.py:1-7 显式声明"对齐 analyze.ts 契约"，:72-74 收 page/pageSize/keyword，
    # :82-101 逐字段映射 key/label/value/unit/latencySec。
    "/api/v1/dashboards": "business-portal",
    # encaps-layer 与 encaps-tenant 都声明 /api/v1/projects（两个 ProjectController 同名同路径）：
    # 前端 project.ts:93 要 `get<PagedResult<Project>>('/projects', params)` —— 需要 **list** 端点 + PagedResult
    # {list,total,page,size} 契约；encaps-layer 版只有 /{id}* 系列、**无 list**（ProjectController.java 全 120 行），
    # encaps-tenant 版显式声明"list 返回前端 PagedResult 契约"并实现该类端点（217 行，ROADMAP 前后端接线）。
    # 故裁决给 encaps-tenant（= 租户/项目/账户/工作空间/配额域的拆分承接方；其 chart 部署时显式关闭
    # encaps-layer 侧租户域控制器 ENCAPS_LAYER_TENANT_CONTROLLER_ENABLED=false）。
    # 注：当前该前缀未路由（生产不可达）；本裁决使其在 encaps-tenant 部署后可路由。若集群只跑
    # encaps-layer 单体拓扑，该前缀在拆分实施前仍不可达——与 /tenants 裁决（指向 encaps-layer）并不矛盾，
    # 二者依据不同：/tenants 因 /invites、/registrations 仅 encaps-layer 提供。
    "/api/v1/projects": "encaps-tenant",
    # encaps-layer 与 encaps-data 都声明 /api/v1/search（两模块 classpath 同根包、各有一个 SearchController）：
    # 前端 types/search.ts 的 SearchResponse 契约要求 `tookMs`、`hasMore`、`suggestions`（无限滚动 + 会话追踪），
    # 三个键**只有 encaps-data 版返回**（640 行，ES 检索 + LIKE 回退，另含 /export/{taskId}+cancel 异步导出）；
    # encaps-layer 版是 101 行桩（只返回 list/total/page/pageSize/format/url，无 tookMs/hasMore/suggestions）。
    # 故裁决给 encaps-data。
    "/api/v1/search": "encaps-data",
    # encaps-gateway 与 open-api-catalog 都声明 /api/v1/apis：
    # 前端 apiCatalog.ts（BASE='/apis'）用到完整 API 生命周期 —— /{id}/submit-review、/approve、/reject、
    # /publish、/deprecate；这些端点**只有 open-api-catalog 实现**
    # （openapi_catalog/api/routers/apis.py），encaps-gateway 的 ApiCatalogController 只有 /{id} 的 GET/PUT/DELETE。
    # 另：vite 代理本就把它指向 open-api-catalog（VITE_API_CATALOG_TARGET 默认 :8090）。
    # 故裁决给 open-api-catalog。
    "/api/v1/apis": "open-api-catalog",
}

# 已裁决的共享前缀：经取证确认"保持共享、不路由"（不再计入待裁决冲突；
# --check 对其余未裁决冲突仍会 fail，见 is_coarse_prefix 与 main()）。
ACCEPTED_SHARED_PREFIXES: dict[str, str] = {
    # 由上方长注释的 T1 取证（2026-09-29）固化：细化零收益且新造 3 个冲突，
    # 保持"报冲突不路由"，待"缺 chart / 后端未实现"两类真缺口解决后再议。
    "/api/v1": "T1 裁决：不细化、不路由（细化零前端收益且新造 3 冲突）",
}


def is_coarse_prefix(prefix: str) -> bool:
    """版本根级粗前缀（如 /api/v1）：有效路径段 ≤2，其下级路径由多服务各自实现，
    不能作为单条路由。KNOWN-FAILURES #44③：旧条件 count('/') < 2 对 /api/v1 恒假，
    该分支与其提示文案从未生效。"""
    segs = [p for p in prefix.strip("/").split("/") if p]
    return len(segs) <= 2

# 不对外经网关暴露的前缀（各服务都有，无区分度）
EXCLUDED_PREFIXES: set[str] = {
    "/api/v1/health",   # 健康检查：由 K8s 探针与集群内监控直接访问
    "/actuator",        # Spring Boot 管理端点：仅集群内
}

# 组件目录名 → chart 名（目录名与 chart 名不一致时列出）
#
# 注意：多级目录组件（finops/*、karmada/*）的 module 名在第一级目录就截断了
# （gen-api-contract.py 的既有口径），因此下面的 finops/* / karmada/* 条目当前
# 不会命中；真正生效的是"同名 chart"回退。已确认会误配的 chart 见 CHART_FALLBACK_DENY。
MODULE_CHART_OVERRIDES: dict[str, str] = {
    "governance/metadata-collector": "metadata-collector",
    "governance/lineage-analyzer": "lineage-analyzer",
    "governance/real-time-pipeline": "real-time-pipeline",
    # 多级目录组件只认显式映射（见下方 129/196 行注释）：finops/cost-model 的 chart 名取目录 basename。
    # finops/dashboard 的 chart 名取目录 basename（dashboard）。注意：/api/v1/dashboards 已按载荷契约裁决给 business-portal（见上方 T1 详注），本映射只为让 finops/dashboard 的其余前缀（/allocation、/suggestions 等）在 chart 就位后可路由。
    "finops/dashboard": "dashboard",
    "finops/cost-model": "cost-model",
    # Python 组件的 contract module 名是两级目录形式（<组件目录>/<包名>）；Go 部分
    # 则是 <目录>/<文件>.go（gen-api-contract.py 的 module 名取前两段路径）。带 "/" 的
    # module 一律只认本显式映射，于是这些前缀即使 chart 明明就位也曾整体进 unmapped。
    # 下列每条均已核实：chart values.yaml 存在且含 service.port；chart 镜像目录名
    # （下划线→连字符）与 module 首段目录一致；该 module 就是该 chart 部署的服务。
    "asset-exchange/asset_exchange": "asset-exchange",  # charts/asset-exchange/values.yaml service.port 8080；镜像 ghcr.io/levango7/sq-asset-exchange = platform/asset-exchange/Dockerfile 所在目录名
    "business-portal/business_portal": "business-portal",  # .../business-portal/values.yaml service.port 8080；sq-business-portal = platform/business-portal/Dockerfile 目录名；/api/v1/dashboards 的归属裁决（business-portal）此前因本模块不可解析而未生效
    "ml-platform/ml_platform": "ml-platform",  # .../ml-platform/values.yaml service.port 8080；sq-ml-platform = platform/ml-platform/Dockerfile 目录名
    "open-api-catalog/openapi_catalog": "open-api-catalog",  # .../open-api-catalog/values.yaml service.port 8080；sq-open-api-catalog = platform/open-api-catalog/Dockerfile 目录名；/api/v1/apis 归属裁决（open-api-catalog）同理落到实现方
    "llmops/llmops": "llmops",  # .../llmops/values.yaml service.port 8080；sq-llmops = platform/llmops/Dockerfile 目录名；/api/v1/llmops 权威裁决（见上方 PREFIX_OWNER_OVERRIDES）同样是 llmops
    "industry-templates/industry_templates": "industry-templates",  # .../industry-templates/values.yaml service.port 8080；sq-industry-templates = platform/industry-templates/Dockerfile 目录名；/api/v1/templates 归属裁决（template.ts 要 /{id}/deploy 等）指向本 chart
    "knowledge-engine/knowledge_engine": "knowledge-engine",  # .../knowledge-engine/values.yaml service.port 8080；sq-knowledge-engine = platform/knowledge-engine/Dockerfile 目录名
    # llm-gateway 子服务 evaluation：platform/llm-gateway/evaluation/Dockerfile（目录名 evaluation）
    # 是独立 FastAPI 进程（app/main.py 默认 8086，经 LLM_GATEWAY_URL 回访网关，而非被网关托管），
    # 其 routes.py 自身声明 /api/v1/eval/**（KNOWN-FAILURES #44② 的合成前缀即由此而来）；
    # charts/evaluation/values.yaml service.port 8086、镜像 sq-evaluation 正是该目录的部署单元。
    "llm-gateway/evaluation": "evaluation",
    # llm-gateway/internal 与 llm-gateway 同一 go module、同一二进制（Dockerfile 在
    # platform/llm-gateway/ 根）；multimodal_handler.go:76 的 /v1 组（OpenAI 兼容端点）
    # 属该服务，charts/llm-gateway/values.yaml service.port 8084。
    "llm-gateway/internal": "llm-gateway",
    # Go 服务的 module 名形如 <目录>/<文件>.go：platform/catalog/main.go:105-111 在
    # /api/v1 下挂 catalogGroup，serviceName=catalog、defaultPort=8082；
    # charts/catalog/values.yaml service.port 8082、镜像 sq-catalog 为其部署单元。
    "catalog/main.go": "catalog",
    # observability/query-api：原目标 "observability-query-api" 在本仓根本无此 chart
    # （charts/ 下只有 query-api 与 observability 门面骨架）⇒ 该映射恒返回 None，
    # /api/v1/ops、/api/v1/cluster、/platform、/tenant 整体不可达。修正为真实部署单元
    # query-api：charts/query-api/values.yaml service.port 8090、镜像 sq-query-api
    # （= platform/observability/query-api/Dockerfile 目录名），chart 头注自述"dashboard/
    # cluster-overview 等页面的数据源（/api/v1/ops/**、/api/v1/cluster/** 后端）"；
    # KNOWN-FAILURES #65 亦裁 observability 门面 chart 的目标模块 chart 即 query-api。
    "observability/query-api": "query-api",
    # operations-api 合同管理：platform/operations-api/operations_api 为 FastAPI 服务
    # （routers/contracts.py:35 APIRouter(prefix="/api/v1/contracts")）。两级 module 只认
    # 本显式映射，否则 /api/v1/contracts 整体进 unmapped（2026-11-10 审计基线：未映射 3
    # 条含 contracts）。chart 就位（v2.0.0、service.port 8081）后该前缀即生产可达。
    "operations-api/operations_api": "operations-api",  # .../operations-api/values.yaml service.port 8081；镜像 sq-operations-api = platform/operations-api/Dockerfile 目录名
    # batch-pipeline 批处理 API（2026-11-10，板面 21:46 CLAIM）：platform/batch-pipeline/
    # batch_pipeline/api/app.py 为 FastAPI 服务（「数据质量与批处理服务（data-quality 实体）」
    # 自述），routers/batches.py router 自带 prefix="/batches"（同批精确化，4 端点：
    # POST/GET /batches、GET /batches/{id}、GET /batches/{id}/quality）。
    # 部署单元为 data-quality chart（app.py 自述 + charts/data-quality/values.yaml
    # service.port 8080；镜像 sq-data-quality = platform/batch-pipeline/Dockerfile 目录名）。
    "batch-pipeline/batch_pipeline": "data-quality",
}

# 前缀 → (截断后的 module 名, chart 名) 的直连裁决。
#
# 为什么需要它：gen-api-contract.py 的既有口径把多级目录组件截到第一级
# （platform/finops/dashboard 与 platform/finops/cost-model 都只报 module "finops"），
# 于是上面 "finops/dashboard"/"finops/cost-model" 两条 override 永不命中，
# finops 全家族按"同名 chart 回退"落到 charts/finops —— 那个镜像
# harbor.shuqing.io/shuqing/finops 本仓产不出（platform/ 下无 finops/Dockerfile）、
# 且在 umbrella 里 enabled: false 的重复骨架上（台账 #65 已裁"留着不改语义"）。
# 结果是 /api/v1/dashboard|allocation|suggestions|bill/export|cost|pricing|finops/*
# 这些**确有实现**的前缀在生产网关上指向一个不被部署、也不提供这些接口的 Service。
# 逐条给出实现坐标（改这些前缀的归属前先核这几行）：
#
# 注：已按 gen-api-contract.py 新口径（module 名取前两段目录）重校准 root：
# finops/dashboard、finops/cost-model、karmada/failover、karmada/karmada-api、
# karmada/federated-query 等直接命中 MODULE_CHART_OVERRIDes，不再需要 PREFIX_CHART_FIXUPS；
# 仅保留 needless 兼容条目以防旧口径残留。
PREFIX_CHART_FIXUPS: dict[str, tuple[str, str]] = {
    # platform/finops/dashboard（chart dashboard，service.port 8085）
    "/api/v1/dashboard": ("finops/dashboard", "dashboard"),  # .../dashboard/controller/DashboardController.java:39
    "/api/v1/dashboard/billing": ("finops/dashboard", "dashboard"),  # .../dashboard/controller/BillingController.java:31
    "/api/v1/allocation": ("finops/dashboard", "dashboard"),  # .../dashboard/controller/AllocationController.java:54
    "/api/v1/suggestions": ("finops/dashboard", "dashboard"),  # .../dashboard/controller/SuggestionController.java:35
    "/api/v1/bill/export": ("finops/dashboard", "dashboard"),  # .../dashboard/controller/BillExportController.java:47
    # platform/finops/cost-model（chart cost-model，service.port 8084）
    "/api/v1/cost": ("finops/cost-model", "cost-model"),  # .../finops/controller/CostController.java:39
    "/api/v1/pricing": ("finops/cost-model", "cost-model"),  # .../finops/controller/PricingController.java:39
    "/api/v1/finops/billing": ("finops/cost-model", "cost-model"),  # .../finops/controller/BillingController.java:32
    "/api/v1/finops/metering": ("finops/cost-model", "cost-model"),  # .../finops/controller/MeteringController.java:40
}

# 静态前缀生成器无法表达路径参数；显式保留后端既有 API 的 radixtree 单段通配。
# B2-b 方案一：karmada 域已退役，原 /api/v1/clusters/*/health → failover-api 的显式路由一并移除。
EXPLICIT_ROUTES: dict[str, str] = {}

# B1 收口（2026-12-17）：AK/SK 认证的显式路由。
#
# 为什么需要这一条：open-api-catalog 的 invoke.py:29 的
# `POST /apis/{api_id}/call` 走 X-API-Key + X-API-Secret（应用层鉴权），
# 与 /api/v1/apis/** 上的管理端点（JWT）共用同一前缀。若对 /api/v1/apis/**
# 整体开 jwt-auth，AK/SK 调用方会被网关 401 —— 这正是 B-1 之前「jwt 强制打不开」
# 的根因。给它加一条更具体的显式路由（不带 jwt-auth）覆盖宽前缀即可。
# 同型先例：/api/v1/apis/generate 已如此覆盖 /api/v1/apis/**。
AKSK_AUTH_ROUTES: dict[str, str] = {
    "/api/v1/apis/*/call": "open-api-catalog",
}

# 禁止作为路由上游的 chart：这些 chart 部署的是第三方/基础设施组件，
# 其 Service 并不提供平台 REST 前缀（把平台前缀指过去必然 404/错误响应）。
# B2-b 方案一：上游 Karmada 控制面 chart（karmada-controlplane）已随 karmada 域一并退役，
# 本集合的 karmada 条目移除。
CHART_FALLBACK_DENY: set[str] = set()


def load_contract_module():
    """加载 scripts/gen-api-contract.py（文件名含连字符，需按路径导入）。"""
    path = REPO_ROOT / "scripts" / "gen-api-contract.py"
    spec = importlib.util.spec_from_file_location("gen_api_contract", path)
    if spec is None or spec.loader is None:
        print(f"ERROR: 无法加载 {path}", file=sys.stderr)
        sys.exit(2)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def collect_chart_ports() -> dict[str, int]:
    """chart 名 → Service 端口（取 values.yaml 的 service.port）。"""
    ports: dict[str, int] = {}
    for chart_dir in sorted(p for p in CHARTS_DIR.iterdir() if p.is_dir()):
        values = chart_dir / "values.yaml"
        if not values.is_file():
            continue
        try:
            doc = yaml.safe_load(values.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError:
            continue
        port = (doc.get("service") or {}).get("port")
        if isinstance(port, int):
            ports[chart_dir.name] = port
    return ports


def collect_prefixes(contract) -> dict[str, list[str]]:
    """前缀 → 声明该前缀的组件列表（Java/Python/Go 合并）。"""
    merged: dict[str, list[str]] = {}
    for collector in (
        contract.collect_java_prefixes(),
        contract.collect_python_prefixes(),
        contract.collect_go_prefixes(),
    ):
        for prefix, modules in collector.items():
            bucket = merged.setdefault(prefix, [])
            for module in modules:
                if module not in bucket:
                    bucket.append(module)
    return merged


def resolve_chart(module: str, chart_ports: dict[str, int]) -> str | None:
    """组件目录名 → chart 名（存在且有 Service 端口才返回）。

    多级目录组件（finops/*、karmada/*、governance/* 等）**只认显式映射**：
    父目录对应的 chart 往往只跑其中一个服务，回退到父 chart 会把路由指到错误上游。
    """
    if module in MODULE_CHART_OVERRIDES:
        chart = MODULE_CHART_OVERRIDES[module]
        return chart if chart in chart_ports else None
    if "/" in module or module in CHART_FALLBACK_DENY:
        # 2026-11-06 审计 #117 P0-4：Java contract 的 module 名带源码根后缀
        # （encaps-layer/src、rule-engine/src 等 17 个），chart 名不带 ⇒ 这些前缀
        # 系统性不可解析、生产不可达（chart 明明就位）。剥掉 `/src` 后缀重试一次：
        # 纯归一化（同一组件的 chart 名），不跨服务重归属，override/冲突裁决逻辑不变。
        if module.endswith("/src"):
            base = module[: -len("/src")]
            if base not in CHART_FALLBACK_DENY:
                return base if base in chart_ports else None
        return None
    return module if module in chart_ports else None


def load_gateway_auth_policy() -> dict:
    """读 STATUS.yaml 的 gateway.auth（B3 开关）。

    enforce_jwt=False 时路由只绑 limit-req；True 时再加 jwt-auth。
    默认 False 是**有据的保守**：平台 token 目前没有 key claim，打开即全量 401，
    详见 STATUS.yaml 该段注释与台账 B-1。
    """
    default = {"enforce_jwt": False, "consumer_key": "platform",
               "consumer_username": "platform_user"}
    if not STATUS_FILE.is_file():
        return default
    doc = yaml.safe_load(STATUS_FILE.read_text(encoding="utf-8")) or {}
    cfg = ((doc.get("gateway") or {}).get("auth") or {})
    merged = dict(default)
    merged.update({k: v for k, v in cfg.items() if v is not None})
    return merged


GATEWAY_AUTH = load_gateway_auth_policy()
ENFORCE_JWT = bool(GATEWAY_AUTH.get("enforce_jwt"))
CONSUMER_KEY = str(GATEWAY_AUTH.get("consumer_key") or "platform")
CONSUMER_USERNAME = str(GATEWAY_AUTH.get("consumer_username") or "platform_user")


def route_plugins(chart: str) -> dict:
    """返回该上游需要的 APISIX 插件。

    B1 止血：skeleton / planned / dormant 的 chart 只要 ip-restriction（不进公网）。
    B3 统一接入：其余（真实暴露的）chart 加 limit-req；jwt-auth 由开关控制。
    两条策略互斥：受限组件连认证都不该被调用，先拦住来源比验 token 更早生效。
    """
    if chart in RESTRICTED_CHARTS:
        return {"ip-restriction": {"whitelist": EXPOSURE_WHITELIST}}
    plugins: dict = {
        "limit-req": {
            "rate": LIMIT_RATE,
            "burst": LIMIT_BURST,
            "key": "remote_addr",
            "key_type": "var",
            "rejected_code": 429,
            "rejected_msg": "rate limit exceeded",
        },
    }
    if ENFORCE_JWT:
        # 空对象 = 用 consumer 上登记的 key/secret 校验（见文件尾部 consumers 段）
        plugins["jwt-auth"] = {}
    return plugins


def make_route(uri: str, target: str, chart_ports: dict[str, int]) -> dict:
    node = f"{target}:{chart_ports[target]}"
    route: dict = {"uri": uri, "upstream": {"type": "roundrobin", "nodes": {node: 1}}}
    plugins = route_plugins_for(uri, target)
    if plugins:
        route["plugins"] = plugins
    return route


def route_plugins_for(uri: str, chart: str) -> dict:
    """给定 URI 的插件集合。

    AK/SK 认证的显式路由（AKSK_AUTH_ROUTES）只挂 limit-req、不挂 jwt-auth
    —— 它的鉴权在应用层（X-API-Key/X-API-Secret），网关再叠一层 JWT 会把
    AK/SK 调用方挡死。其余按 STATUS.yaml 的 gateway.auth 开关与暴露策略决定。
    """
    if uri in AKSK_AUTH_ROUTES:
        return {
            "limit-req": {
                "rate": LIMIT_RATE,
                "burst": LIMIT_BURST,
                "key": "remote_addr",
                "key_type": "var",
                "rejected_code": 429,
                "rejected_msg": "rate limit exceeded",
            },
        }
    return route_plugins(chart)


def prefix_routes(prefix: str, target: str, chart_ports: dict[str, int]) -> list[dict]:
    """同时覆盖无尾斜杠的精确基线路径与其子路径。"""
    return [
        make_route(prefix, target, chart_ports),
        make_route(f"{prefix}/**", target, chart_ports),
    ]


def build_routes(prefixes: dict[str, list[str]], chart_ports: dict[str, int]):
    """构造 APISIX routes。

    返回 (routes, unmapped, conflicts, accepted)。冲突不静默裁决：
    多服务声明同一前缀且无显式归属时跳过该前缀并列入 conflicts，由人工决定；
    已取证裁决"保持共享、不路由"的前缀列入 accepted（不计冲突，也不生成路由）。
    """
    routes: list[dict] = []
    unmapped: list[str] = []
    conflicts: list[str] = []
    accepted: list[str] = []

    # 确定性排序便于审阅；APISIX radixtree 以完全匹配和更深前缀决定优先级。
    for prefix in sorted(prefixes, key=lambda p: (-len(p), p)):
        if prefix in EXCLUDED_PREFIXES or prefix.rstrip("/") in EXCLUDED_PREFIXES:
            continue

        modules = prefixes[prefix]
        charts = sorted({c for m in modules if (c := resolve_chart(m, chart_ports))})

        # 已裁决共享前缀：记录在案、不路由、不计冲突（依据见 ACCEPTED_SHARED_PREFIXES）
        if prefix.rstrip("/") in ACCEPTED_SHARED_PREFIXES:
            accepted.append(
                f"{prefix} —— {ACCEPTED_SHARED_PREFIXES[prefix.rstrip('/')]}")
            continue

        # 前缀直连裁决（成因见 PREFIX_CHART_FIXUPS 上方说明）：module 名被截断时
        # "同名 chart 回退"会把这些前缀指到不部署的骨架 chart，故在此显式改指实现方。
        # 两个失效条件都判红而非静默放行：声明方变了（归属需重核）、或目标 chart 没了端口。
        fixup = PREFIX_CHART_FIXUPS.get(prefix)
        if fixup is not None:
            root, chart = fixup
            if set(modules) != {root}:
                conflicts.append(
                    f"{prefix} 的直连裁决已失效：声明方为 {sorted(set(modules))}，"
                    f"不再是单一 [{root}] —— 需重新核对 PREFIX_CHART_FIXUPS，不能沿用旧归属")
                continue
            if chart not in chart_ports:
                conflicts.append(
                    f"{prefix} 直连 chart {chart}，但该 chart 没有 Service 端口 —— 先补 chart 或改归属")
                continue
            routes.extend(prefix_routes(prefix, chart, chart_ports))
            continue

        # 粗前缀（如 /api/v1）：多个服务把子路径直接挂在版本号下，
        # 需要按各服务的二级路径细化，不能作为单条路由，否则互相抢占
        if is_coarse_prefix(prefix) and len(charts) > 1:
            conflicts.append(
                f"{prefix} 为粗前缀，被 {', '.join(charts)} 共享 —— 需按二级路径细化后再路由")
            continue

        if not charts:
            unmapped.append(prefix)
            continue

        if len(charts) > 1:
            owner = PREFIX_OWNER_OVERRIDES.get(prefix)
            if owner is None or owner not in charts:
                conflicts.append(
                    f"{prefix} 被多个服务声明（{', '.join(charts)}），"
                    f"需在 PREFIX_OWNER_OVERRIDES 中裁决承接方")
                continue
            target = owner
        else:
            target = charts[0]

        routes.extend(prefix_routes(prefix, target, chart_ports))

    for uri, target in EXPLICIT_ROUTES.items():
        if target not in chart_ports:
            conflicts.append(f"{uri} 显式路由目标 chart {target} 没有 Service 端口")
            continue
        routes.append(make_route(uri, target, chart_ports))

    # B1：AK/SK 认证的显式路由（比宽前缀更具体，radixtree 会优先匹配它）
    for uri, target in AKSK_AUTH_ROUTES.items():
        if target not in chart_ports:
            conflicts.append(f"{uri} 显式路由目标 chart {target} 没有 Service 端口")
            continue
        routes.append(make_route(uri, target, chart_ports))

    routes.sort(key=lambda r: r["uri"])
    return routes, unmapped, conflicts, accepted


def route_segment(uri: str) -> str:
    """取路由 uri 的业务首段（去掉 api/v1 版本前缀），如 /api/v1/vector/** → /vector。"""
    parts = [p for p in uri.split("/**")[0].strip("/").split("/") if p]
    if parts[:2] == ["api", "v1"]:
        parts = parts[2:]
    return "/" + parts[0] if parts else ""


def _render_plugins(plugins: dict) -> list[str]:
    """把插件字典渲染为 YAML 行（保持确定性顺序）。

    缩进基准：ConfigMap 的 block scalar 占 4 格，routes 占 4，条目 "- uri" 占 6，
    "plugins:" 占 8 ⇒ 插件名 10、插件字段 12。
    """
    lines: list[str] = []
    for name in sorted(plugins):
        cfg = plugins[name]
        if not cfg:
            lines.append(f"          {name}: {{}}")
            continue
        lines.append(f"          {name}:")
        for key in sorted(cfg):
            val = cfg[key]
            if isinstance(val, str):
                lines.append(f"            {key}: {json.dumps(val, ensure_ascii=False)}")
            elif isinstance(val, list):
                lines.append(f"            {key}:")
                for item in val:
                    lines.append(f'              - "{item}"')
            else:
                lines.append(f"            {key}: {val}")
    return lines


def render_configmap(routes: list[dict]) -> str:
    """渲染 APISIX **standalone** 配置正文（纯 YAML，写到 chart 的 files/apisix.yaml）。

    B3 关键订正（两条都是实测出来的）：
      ① 原产物的 data 键是 `routes.json`，而 APISIX standalone 只读 conf/apisix.yaml
         的 YAML（顶层 routes/consumers + 末尾 #END）；
      ② 更严重的是该 ConfigMap **从未被 Deployment 挂载** ⇒ 160 条路由在生产网关上
         0 条生效，B1 的 ip-restriction 与 B3 的插件绑定也一并空转。
    故此处产出可直接挂载的正文，由 configmap-routes.yaml 以 .Files.Get 读入并注入密钥。

    密钥不进生成物：consumer.secret 写 `__B3_JWT_SECRET__` 标记，渲染期替换成
    chart 的 required auth.jwtSigningKey。这样本文件始终是**合法 YAML**，静态门禁、
    编辑器与 CI 都能直接解析；同时仍是 fail-closed（未设密钥则 chart 渲染失败）。
    """
    lines: list[str] = []
    lines.append("# 由 scripts/gen-apisix-routes.py 从代码路由前缀生成，勿手工编辑；")
    lines.append("# 新增服务后运行：python scripts/gen-apisix-routes.py")
    lines.append("#")
    lines.append("# B3：APISIX standalone 配置正文（由 chart 挂到容器 conf/apisix.yaml）。")
    lines.append("#   - 非受限组件：limit-req（已生效）；jwt-auth 由 STATUS.yaml")
    lines.append("#     gateway.auth.enforce_jwt 控制（当前 "
                 + ("**开启**" if ENFORCE_JWT else "**关闭**，需先给 token 加 key claim")
                 + "）")
    lines.append("#   - skeleton/planned/dormant：ip-restriction（私网白名单）")
    lines.append("# 末尾 #END 是 standalone 模式的必需终止符，缺少会让 APISIX 拒绝加载。")
    lines.append("routes:")

    for route in routes:
        uri = route["uri"]
        upstream = route["upstream"]
        nodes: dict = upstream["nodes"]
        lines.append(f'  - uri: "{uri}"')
        lines.append("    upstream:")
        lines.append(f'      type: "{upstream.get("type", "roundrobin")}"')
        lines.append("      nodes:")
        for node, weight in nodes.items():
            lines.append(f'        "{node}": {weight}')
        plugins = route.get("plugins") or {}
        if plugins:
            lines.append("    plugins:")
            lines.extend(_render_plugins(plugins))

    lines.append("consumers:")
    # B3 实测两点，静态检查抓不到、只有真 APISIX 会报：
    #  ① consumer.username 必须匹配 ^[a-zA-Z0-9_]+$（连字符会被 config_yaml 拒绝）
    #  ② jwt-auth 的 `key` 是**标识符**（须等于 token 里 key claim），HMAC 密钥在
    #     `secret` 字段（容器内 plugins/jwt-auth.lua 的 get_secret() 只读 conf.secret）
    lines.append(f"  - username: {CONSUMER_USERNAME}")
    lines.append("    plugins:")
    lines.append("      jwt-auth:")
    lines.append(f'        key: "{CONSUMER_KEY}"')
    lines.append('        secret: "__B3_JWT_SECRET__"')
    lines.append("        algorithm: HS256")
    lines.append("#END")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="生成/校验 APISIX 生产路由")
    parser.add_argument("--check", action="store_true", help="只校验，不写文件")
    parser.add_argument("--report", action="store_true", help="打印覆盖报告")
    args = parser.parse_args()

    contract = load_contract_module()
    chart_ports = collect_chart_ports()
    if not chart_ports:
        print(f"ERROR: 未从 {CHARTS_DIR} 解析到任何 Service 端口", file=sys.stderr)
        return 2

    prefixes = collect_prefixes(contract)
    routes, unmapped, conflicts, accepted = build_routes(prefixes, chart_ports)
    rendered = render_configmap(routes)

    # collect_frontend_calls() 返回 {api 模块文件名: [调用路径]}，需展平取路径
    frontend_paths = [p for paths in contract.collect_frontend_calls().values() for p in paths]
    frontend_segments = sorted({contract.first_seg(p) for p in frontend_paths})
    covered = {route_segment(r["uri"]) for r in routes}
    uncovered = [s for s in frontend_segments if s and s not in covered]

    if args.report:
        print(f"前缀总数: {len(prefixes)}；已生成路由: {len(routes)}；未映射: {len(unmapped)}；"
              f"待裁决冲突: {len(conflicts)}；已裁决共享（不路由）: {len(accepted)}")
        if conflicts:
            print("待裁决（多服务同前缀，需人工定归属；未裁决期间该前缀生产不可达）:")
            for c in conflicts:
                print(f"  - {c}")
        if accepted:
            print("已裁决共享（保持不路由，依据在册；不计冲突）:")
            for a in accepted:
                print(f"  - {a}")
        if unmapped:
            print("未映射前缀（该组件无 chart/Service，生产不可达，需补 chart 或确认非对外服务）:")
            for p in unmapped:
                print(f"  - {p}  ← {', '.join(prefixes[p])}")
        print(f"前端使用首段: {len(frontend_segments)}；路由未覆盖: {len(uncovered)}")
        for s in uncovered:
            print(f"  - {('/api/v1/' + s.lstrip('/'))}")
        return 0

    if args.check:
        # KNOWN-FAILURES #44③：--check 不仅比对字节，还必须拦住"有未裁决冲突"——
        # 否则新增/变更导致的新冲突会随渲染结果一起提交，门禁形同虚设。
        if conflicts:
            print(f"FAIL: 存在 {len(conflicts)} 条未裁决前缀冲突，--check 不通过：")
            for c in conflicts:
                print(f"  - {c}")
            print("      裁决后写入 PREFIX_OWNER_OVERRIDES（归属）或 ACCEPTED_SHARED_PREFIXES（不路由），"
                  "并运行 python scripts/gen-apisix-routes.py 重新生成")
            return 1
        current = STANDALONE.read_text(encoding="utf-8") if STANDALONE.is_file() else ""
        if current != rendered:
            print(f"FAIL: {STANDALONE.relative_to(REPO_ROOT)} 与代码前缀不一致")
            print("      运行 python scripts/gen-apisix-routes.py 重新生成并提交")
            return 1
        print(f"OK: APISIX 路由与代码前缀一致（{len(routes)} 条；无未裁决冲突）")
        return 0

    STANDALONE.parent.mkdir(parents=True, exist_ok=True)
    STANDALONE.write_bytes(rendered.encode("utf-8"))
    print(f"已生成 {STANDALONE.relative_to(REPO_ROOT)}：{len(routes)} 条路由")
    if unmapped:
        print(f"提示：{len(unmapped)} 个前缀未映射到 chart（--report 查看明细）")
    if uncovered:
        print(f"警告：{len(uncovered)} 个前端前缀未被路由覆盖（--report 查看明细）", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
