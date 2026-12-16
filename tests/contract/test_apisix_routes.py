from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
GENERATOR = REPO / "scripts" / "gen-apisix-routes.py"
CONFIGMAP = REPO / "design" / "deploy" / "charts" / "apisix" / "templates" / "configmap-routes.yaml"
CHART_VALUES = REPO / "design" / "deploy" / "charts" / "apisix" / "values.yaml"


@pytest.fixture(scope="module")
def generator():
    spec = importlib.util.spec_from_file_location("gen_apisix_routes", GENERATOR)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _route_nodes(routes: list[dict]) -> dict[str, dict]:
    by_uri = {route["uri"]: route for route in routes}
    assert len(by_uri) == len(routes), "APISIX 路由 URI 不得重复"
    return by_uri


def test_normal_and_fixup_prefixes_emit_exact_and_wildcard_routes(generator) -> None:
    # B2-b 方案一：karmada 域已退役，原 /api/v1/clusters/health → failover-api 的
    # 直连裁决已移除；本用例改用仍在册的 finops 直连裁决（/api/v1/pricing）。
    routes, unmapped, conflicts, _ = generator.build_routes(
        {
            "/api/v1/widgets": ["widgets"],
            "/api/v1/pricing": ["finops/cost-model"],
        },
        {"widgets": 8080, "cost-model": 8090},
    )

    by_uri = _route_nodes(routes)
    assert by_uri["/api/v1/widgets"]["upstream"]["nodes"] == {"widgets:8080": 1}
    assert by_uri["/api/v1/widgets/**"]["upstream"] == by_uri["/api/v1/widgets"]["upstream"]
    assert by_uri["/api/v1/pricing"]["upstream"]["nodes"] == {"cost-model:8090": 1}
    assert by_uri["/api/v1/pricing/**"]["upstream"] == by_uri["/api/v1/pricing"]["upstream"]
    assert not unmapped
    assert not conflicts


def test_exact_route_does_not_take_over_parent(generator) -> None:
    """精确基线路径与其父级通配必须各自独立，互不抢占（radixtree 优先级）。"""
    routes, _, conflicts, _ = generator.build_routes(
        {
            "/api/v1/clusters": ["infra-orchestrator"],
            "/api/v1/clusters/health": ["health-svc"],
        },
        {"infra-orchestrator": 8080, "health-svc": 8094},
    )

    by_uri = _route_nodes(routes)
    assert by_uri["/api/v1/clusters"]["upstream"]["nodes"] == {"infra-orchestrator:8080": 1}
    assert by_uri["/api/v1/clusters/**"]["upstream"]["nodes"] == {"infra-orchestrator:8080": 1}
    assert by_uri["/api/v1/clusters/health"]["upstream"]["nodes"] == {"health-svc:8094": 1}
    assert by_uri["/api/v1/clusters/health/**"]["upstream"]["nodes"] == {"health-svc:8094": 1}
    assert not conflicts


def test_excluded_and_conflicting_prefixes_do_not_emit_prefix_routes(generator) -> None:
    routes, unmapped, conflicts, _ = generator.build_routes(
        {
            "/api/v10": ["first", "second"],
            "/api/v1/health": ["first"],
        },
        {"first": 8080, "second": 8081, "failover-api": 8094},
    )

    assert [route["uri"] for route in routes] == list(generator.EXPLICIT_ROUTES)
    assert conflicts == ["/api/v10 为粗前缀，被 first, second 共享 —— 需按二级路径细化后再路由"]
    assert not unmapped


def test_explicit_radixtree_route_is_emitted(generator) -> None:
    """EXPLICIT_ROUTES 单段通配机制：karmada 退役后常量为空，机制本身仍需覆盖。"""
    assert generator.EXPLICIT_ROUTES == {}, "karmada 域已退役，显式通配路由应已清空"

    saved = generator.EXPLICIT_ROUTES
    generator.EXPLICIT_ROUTES = {"/api/v1/clusters/*/health": "health-svc"}
    try:
        routes, unmapped, conflicts, _ = generator.build_routes(
            {"/api/v1/clusters": ["infra-orchestrator"]},
            {"infra-orchestrator": 8080, "health-svc": 8094},
        )
    finally:
        generator.EXPLICIT_ROUTES = saved

    by_uri = _route_nodes(routes)
    assert by_uri["/api/v1/clusters/*/health"]["upstream"]["nodes"] == {"health-svc:8094": 1}
    assert by_uri["/api/v1/clusters"]["upstream"]["nodes"] == {"infra-orchestrator:8080": 1}
    assert not unmapped
    assert not conflicts


def test_production_generator_and_configmap_cover_every_exact_prefix(generator) -> None:
    contract = generator.load_contract_module()
    prefixes = generator.collect_prefixes(contract)
    routes, unmapped, conflicts, accepted = generator.build_routes(prefixes, generator.collect_chart_ports())

    assert not conflicts
    assert unmapped == ["/api/v1/propagation-policies", "/api/v1/failover-policies",
                        "/api/v1/clusters/health", "/api/v1/failover-events",
                        "/api/finops/v1/billing", "/api/v1/replica-plans",
                        "/api/v1/mcp/servers", "/api/v1/vector", "/api/v1/audit"]
    assert accepted == [
        f"{prefix} —— {generator.ACCEPTED_SHARED_PREFIXES[prefix]}"
        for prefix in sorted(generator.ACCEPTED_SHARED_PREFIXES)
    ]
    by_uri = _route_nodes(routes)
    wildcards = [route for route in routes if route["uri"].endswith("/**")]
    exacts = [
        route for route in routes if not route["uri"].endswith("/**") and route["uri"] not in generator.EXPLICIT_ROUTES
    ]
    assert wildcards and exacts
    for route in wildcards:
        exact_uri = route["uri"][:-3]
        assert exact_uri in by_uri, f"缺少精确基线路径：{exact_uri}"
        assert by_uri[exact_uri]["upstream"] == route["upstream"]
    for route in exacts:
        wildcard_uri = f"{route['uri']}/**"
        assert wildcard_uri in by_uri, f"精确基线路径缺少子路径伴随项：{route['uri']}"
        assert by_uri[wildcard_uri]["upstream"] == route["upstream"]

    forbidden = (
        set(unmapped) | set(generator.ACCEPTED_SHARED_PREFIXES) | (generator.EXCLUDED_PREFIXES & prefixes.keys())
    )
    for prefix in forbidden:
        assert prefix not in by_uri, f"未映射或已排除前缀不应生成精确路由：{prefix}"
        assert f"{prefix}/**" not in by_uri, f"未映射或已排除前缀不应生成通配路由：{prefix}"

    chart_ports = generator.collect_chart_ports()
    for uri, target in generator.EXPLICIT_ROUTES.items():
        assert by_uri[uri]["upstream"]["nodes"] == {f"{target}:{chart_ports[target]}": 1}

    # B2-b 方案一：karmada/failover 前缀已随域退役落入 unmapped，不再生成路由。
    document = yaml.safe_load(CONFIGMAP.read_text(encoding="utf-8"))
    assert yaml.safe_load(document["data"]["routes.json"]) == {"routes": routes}


def test_chart_uses_runtime_validated_apisix_debian_image() -> None:
    values = yaml.safe_load(CHART_VALUES.read_text(encoding="utf-8"))

    assert values["image"]["repository"] == "apache/apisix"
    assert values["image"]["tag"] == "3.11.0-debian"


def test_restricted_states_are_not_publicly_exposed(generator) -> None:
    """B1 止血：skeleton/planned/dormant 的 chart 必须绑 ip-restriction；其余不得绑。

    此前 203 条路由 `"plugins"` 出现 0 次 —— 网关只转发、无任何准入，
    骨架组件（含已裁「不装」的 karmada 与伪造 endpoint 的 registry）对公网直连。
    本用例把 STATUS.yaml 的 exposure 策略钉进契约，防止策略被静默改掉。
    """
    assert generator.RESTRICTED_CHARTS, "STATUS.yaml 暴露策略为空 —— 策略未生效"

    # 受限 chart 必须带白名单；且白名单不能是 0.0.0.0/0（那等于没限制）
    for chart in sorted(generator.RESTRICTED_CHARTS):
        plugins = generator.route_plugins(chart)
        assert plugins, f"{chart} 属 skeleton/planned/dormant，路由未绑插件"
        whitelist = plugins["ip-restriction"]["whitelist"]
        assert whitelist, f"{chart} 白名单为空"
        assert "0.0.0.0/0" not in whitelist, f"{chart} 白名单含 0.0.0.0/0，等于未限制"

    # 非受限 chart 不得被加上限制（否则会把已验证服务误挡在公网外）
    assert not generator.route_plugins("sql-gateway"), "partial 组件不应被 ip-restriction 限制"
    assert not generator.route_plugins("__unknown_chart__"), "未知 chart 不应被静默限制"


def test_production_configmap_binds_plugins_for_restricted_charts_only(generator) -> None:
    """生产生成物里，插件绑定必须与 STATUS.yaml 策略逐条一致（防手工改回）。"""
    document = yaml.safe_load(CONFIGMAP.read_text(encoding="utf-8"))
    routes = yaml.safe_load(document["data"]["routes.json"])["routes"]

    bound, unbound = [], []
    for route in routes:
        chart = route["upstream"]["nodes"].popitem()[0].rsplit(":", 1)[0]
        (bound if route.get("plugins") else unbound).append(chart)

    assert bound, "生产路由一条插件都没绑 —— B1 暴露策略未落到生成物"
    assert set(bound) <= generator.RESTRICTED_CHARTS, (
        f"有非受限 chart 被绑了插件：{sorted(set(bound) - generator.RESTRICTED_CHARTS)}"
    )
    assert set(unbound) & generator.RESTRICTED_CHARTS == set(), (
        f"有受限 chart 未绑插件：{sorted(set(unbound) & generator.RESTRICTED_CHARTS)}"
    )
