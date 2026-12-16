#!/usr/bin/env python3
"""B2-c 排序：按「功能性引用」数量给骨架组件排序。

功能性文件 = 会真正影响构建/部署/路由的文件；文档类引用不计（留作历史）。
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path("/mnt/f/Nexus/DataEngineBDP")

FUNCTIONAL_GLOBS = [
    ".github/workflows/*.yml",
    ".github/*.yml",
    "tests/integration/docker-compose.yml",
    "tests/integration/conftest.py",
    "tests/integration/e2e/*.py",
    "tests/integration/perf/*.py",
    "design/deploy/charts/dataenginebdp-umbrella/*.yaml",
    "design/deploy/charts/dataenginebdp-umbrella/Chart.lock",
    "design/deploy/charts/apisix/templates/configmap-routes.yaml",
    "design/deploy/charts/_generate_charts.py",
    "deploy/k3s/manifests/*.yaml",
    "deploy/k3s/*.ps1",
    "deploy/local/*.yaml",
    "design/deploy/argocd/sync-policies/*.yaml",
    ".github/dependabot.yml",
]

COMPS = [
    "ml-platform", "llmops", "llm-gateway", "vector-engine",
    "master-data", "data-standard", "operations-api",
    "knowledge-engine", "industry-templates",
]

def load(pattern: str) -> list[str]:
    return [p.as_posix() for p in ROOT.glob(pattern) if p.is_file()]

files = []
for pat in FUNCTIONAL_GLOBS:
    files.extend(load(pat))
files = sorted(set(files))

texts = {}
for f in files:
    try:
        texts[f] = Path(ROOT, f).read_text(encoding="utf-8", errors="ignore")
    except Exception:
        texts[f] = ""

print(f"功能性文件 {len(files)} 个")
ranking = []
for c in COMPS:
    hits = []
    for f, t in texts.items():
        rel = f
        # 排除组件自身目录
        if rel.startswith(f"platform/{c}/") or rel.startswith(f"design/deploy/charts/{c}/"):
            continue
        n = t.count(c)
        if n:
            hits.append((rel, n))
    total = sum(n for _, n in hits)
    ranking.append((total, c, hits))

ranking.sort()
for total, c, hits in ranking:
    print(f"\n{c}: 功能性引用 {total} 处")
    for rel, n in hits:
        print(f"    {rel} ({n})")
