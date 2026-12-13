#!/usr/bin/env python3
"""校验 APISIX 插件声明与绑定是否可信（B1）。

背景（台账 B-8）：
  design/deploy/charts/apisix/values.yaml 声明了 5 个插件
  （keycloak-oidc / limit-req / circuit-breaker / prometheus / audit-log），
  但 203 条路由里 `"plugins"` 出现 0 次 —— 声明了、一个都没绑。
  更麻烦的是 `keycloak-oidc` **不是 APISIX 官方插件名**（官方为 `openid-connect`）：
  若镜像里没有这个插件而 config.yaml 又启用它，APISIX 可能直接启动失败。

本脚本做两件事：
  1. 插件名 ⊆ 官方 3.x 内置插件白名单（内置集合见 OFFICIAL_PLUGINS）；
  2. 任何不在白名单里的名字（如 keycloak-oidc）必须在 docs/ledger/blocking.md 有登记，
     否则视为"未验证的运行时假设"，退出 1 —— 不许沉默地依赖一个可能不存在的插件。

用法：
    python3 scripts/check-apisix-plugins.py
    python3 scripts/check-apisix-plugins.py --report   # 打印每个插件名的来源与判定

退出码：0=全部可信；1=存在未验证插件；2=文件缺失。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("ERROR: 需要 PyYAML", file=sys.stderr)
    sys.exit(2)

REPO_ROOT = Path(__file__).resolve().parents[1]
APISIX_VALUES = REPO_ROOT / "design" / "deploy" / "charts" / "apisix" / "values.yaml"
ROUTES_FILE = REPO_ROOT / "design" / "deploy" / "charts" / "apisix" / "templates" / "configmap-routes.yaml"
LEDGER = REPO_ROOT / "docs" / "ledger" / "blocking.md"

# APISIX 3.x 官方内置插件（常用子集；不在此集合即需人工验证 + 台账登记）
OFFICIAL_PLUGINS = {
    "ai", "api-breaker", "authz-casbin", "authz-casdoor", "authz-keycloak",
    "aws-lambda", "azure-functions", "basic-auth", "batch-requests",
    "chaitin-waf", "clickhouse-logger", "client-control", "consumer-restriction",
    "cors", "csrf", "datadog", "degrapg", "dubbo-proxy", "echo", "error-log-logger",
    "ext-plugin-post-req", "ext-plugin-post-resp", "ext-plugin-pre-req",
    "fault-injection", "file-logger", "forward-auth", "google-cloud-logging",
    "graphql-proxy-cache-advanced", "graphql-limit-req", "grpc-transcode",
    "grpc-web", "hmac-auth", "http-logger", "ip-restriction", "jwe-decrypt",
    "jwt-auth", "kafka-logger", "kafka-proxy", "key-auth", "ldap-auth",
    "limit-conn", "limit-count", "limit-req", "loggly", "log-rotate",
    "loki-logger", "mocking", "multi-auth", "node-status", "oauth2-proxy",
    "openid-connect", "opentelemetry", "openwhisk", "opentracing",
    "prometheus", "proxy-cache", "proxy-control", "proxy-mirror",
    "proxy-rewrite", "public-api", "real-ip", "redirect", "referer-restriction",
    "request-id", "request-validation", "response-rewrite", "rocketmq-logger",
    "server-info", "serverless-post-function", "serverless-pre-function",
    "skywalking", "skywalking-logger", "sls-logger", "splunk-hec-logging",
    "syslog", "tcp-logger", "tencent-cloud-cls", "traffic-split", "ua-restriction",
    "udp-logger", "uri-blocker", "wolf-rbac", "workflow", "zipkin",
}


def _walk_plugin_lists(node, source: str, out: list[tuple[str, str]], depth: int = 0) -> None:
    """递归找 {plugins: {enabled: [...]}}。values.yaml 里该块嵌在 `apisix:` 之下，
    写死路径会在结构调整时静默漏读（本脚本首版就漏了 5 个声明插件）。"""
    if depth > 6 or not isinstance(node, dict):
        return
    plugins = node.get("plugins")
    if isinstance(plugins, dict) and isinstance(plugins.get("enabled"), list):
        for name in plugins["enabled"]:
            out.append((str(name), f"{source}:plugins.enabled"))
    for key, value in node.items():
        if key == "plugins":
            continue
        _walk_plugin_lists(value, source, out, depth + 1)


def declared_plugins() -> list[tuple[str, str]]:
    """返回 [(插件名, 来源)]；来源用于报告。"""
    out: list[tuple[str, str]] = []
    if APISIX_VALUES.is_file():
        values = yaml.safe_load(APISIX_VALUES.read_text(encoding="utf-8")) or {}
        _walk_plugin_lists(values, "values.yaml", out)
    if ROUTES_FILE.is_file():
        doc = yaml.safe_load(ROUTES_FILE.read_text(encoding="utf-8")) or {}
        try:
            routes = yaml.safe_load(doc["data"]["routes.json"])["routes"]
        except (KeyError, TypeError):
            routes = []
        seen = set()
        for route in routes:
            for name in (route.get("plugins") or {}):
                if name not in seen:
                    seen.add(name)
                    out.append((name, "configmap-routes.yaml:route.plugins"))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="APISIX 插件可信度校验")
    parser.add_argument("--report", action="store_true", help="打印每个插件名的判定")
    args = parser.parse_args()

    if not APISIX_VALUES.is_file():
        print(f"ERROR: 缺少 {APISIX_VALUES}", file=sys.stderr)
        return 2

    ledger_text = LEDGER.read_text(encoding="utf-8") if LEDGER.is_file() else ""
    entries = declared_plugins()
    if not entries:
        print("WARN: 未发现任何插件声明（values.yaml 与路由均无）", file=sys.stderr)
        return 0

    unknown: list[tuple[str, str]] = []
    for name, source in entries:
        official = name in OFFICIAL_PLUGINS
        logged = name in ledger_text
        if args.report:
            verdict = "官方内置" if official else ("台账已登记（未验证）" if logged else "未验证且未登记")
            print(f"{name:<24} {source:<38} {verdict}")
        if not official and not logged:
            unknown.append((name, source))

    # 绑定态统计：声明 vs 实际挂到路由
    document = yaml.safe_load(ROUTES_FILE.read_text(encoding="utf-8")) if ROUTES_FILE.is_file() else {}
    try:
        routes = yaml.safe_load(document["data"]["routes.json"])["routes"]
    except (KeyError, TypeError):
        routes = []
    bound_names = {n for r in routes for n in (r.get("plugins") or {})}
    declared_names = {n for n, _ in entries if n in OFFICIAL_PLUGINS}

    if unknown:
        print("\nFAIL: 以下插件名不在 APISIX 官方内置集合，且台账未登记，属未验证的运行时假设：", file=sys.stderr)
        for name, source in unknown:
            print(f"  {name}（来自 {source}）", file=sys.stderr)
        print("  处置：① 在目标镜像里实测 `apisix version` + 插件列表；② 确认存在后登记"
              " docs/ledger/blocking.md；③ 不存在则从 values.yaml 删除。", file=sys.stderr)
        return 1

    never_bound = sorted(declared_names - bound_names)
    if never_bound:
        print(f"WARN: 声明未绑定的官方插件：{', '.join(never_bound)}（B3 负责接线）")

    print(f"OK: 插件名全部可信（声明 {len(entries)} 项，路由实际绑定 {len(bound_names)} 项）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
