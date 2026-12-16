#!/usr/bin/env python3
"""B6：把覆盖率 baseline 更新为**实跑值**（替换掉系统性低报的旧快照）。

依据：docs/ledger/B6-COVERAGE-PLAN.md 的实测表（2026-12-17 全量测试跑出）。
只更新有实测数据的模块；无实测的保持原值并在 _comment 里注明。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path("/mnt/f/Nexus/DataEngineBDP")
BASE = ROOT / "docs" / "coverage-baseline"

# 实跑值（行覆盖）；分支覆盖另存到 _branch_coverage_measured
MEASURED = {
    "java": {
        "common-security": 67.3,
        "encaps-layer": 62.7,
        "sql-gateway": 73.1,
        "rule-engine": 75.6,
        "tag-engine": 57.7,
        "infra-orchestrator": 66.6,
        "infra-provider-private": 45.6,
    },
    "go": {
        "observability/query-api": 55.7,
    },
    "python": {
        "chunker": 63,
    },
}

BRANCH = {
    "common-security": 58.7,
    "encaps-layer": 56.0,
    "sql-gateway": 64.4,
    "rule-engine": 61.7,
    "tag-engine": 39.7,
    "infra-orchestrator": 47.7,
    "infra-provider-private": 44.6,
}

NOTE = (
    " [B6 2026-12-17：以下条目已替换为**全量测试实跑值**"
    "（scripts/coverage/measure-module.sh，逐模块 install 依赖后在模块目录跑 "
    "test jacoco:report）。旧快照系统性低报，例如 common-security 记 49% 实测 67.3%、"
    "query-api 记 32% 实测 55.7%。分支覆盖实跑值见 _branch_coverage_measured。]"
)

for name, vals in MEASURED.items():
    p = BASE / f"{name}.json"
    if not p.is_file():
        continue
    data = json.loads(p.read_text(encoding="utf-8"))
    changed = []
    for comp, v in vals.items():
        if comp in data:
            old = data[comp]
            data[comp] = v
            changed.append(f"{comp}: {old} → {v}")
        else:
            # 基线里没有就补上（实测有就是有）
            data[comp] = v
            changed.append(f"{comp}: (新增) → {v}")
    if name == "java":
        data["_branch_coverage_measured"] = BRANCH
    data["_comment"] = (data.get("_comment", "") + NOTE).strip()
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{name}.json: {len(changed)} 条更新")
    for c in changed:
        print(f"    {c}")

print("\n完成。")