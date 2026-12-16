#!/usr/bin/env python3
"""B6：清理覆盖率基线里已迁走（B2-b/B2-c）的组件条目。

为什么必须做：基线是「绝对阈值 + 趋势门」的对照表。组件迁走但条目留着，
会让趋势门去比对一个不存在的模块（要么静默跳过、要么报错），
也让「提门槛影响面」被高估——我先前算出的 10 个 Java 不合规里就有几个是
已迁走的 llm-gateway/llmops/ml-platform/knowledge-engine。

本脚本只删条目，不改数值；被删清单打印出来供核对。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path("/mnt/f/Nexus/DataEngineBDP")
BASE = ROOT / "docs" / "coverage-baseline"

# B2-b / B2-c 已迁出 platform/ 的组件（含路径形态）
MOVED = {
    "karmada", "karmada/karmada-api", "karmada/failover/failover-api",
    "karmada/failover/failover-engine", "karmada/federated-query", "federated-query",
    "llmops", "ml-platform", "llm-gateway", "llm-gateway/evaluation", "evaluation",
    "vector-engine", "knowledge-engine", "operations-api", "model-finetuning",
    "registry",
}


def main() -> int:
    total = 0
    for name in ("java", "go", "python"):
        p = BASE / f"{name}.json"
        if not p.is_file():
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        removed = []
        for key in list(data):
            if key.startswith("_"):
                continue
            if key in MOVED:
                removed.append(key)
                del data[key]
        if removed:
            # 头部注释里记一笔，避免后来者以为条目是"漏了"
            note = data.get("_comment", "")
            data["_comment"] = (
                note.rstrip() +
                f" [B6 清理：已移除 B2-b/B2-c 迁出的组件条目 {', '.join(sorted(removed))}]"
            ).strip()
            p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
            print(f"{name}.json: 移除 {len(removed)} 条 → {', '.join(sorted(removed))}")
            total += len(removed)
        else:
            print(f"{name}.json: 无迁出组件条目")
    print(f"\n合计移除 {total} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())