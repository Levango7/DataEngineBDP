#!/usr/bin/env python3
"""B6 分析：把门禁从 40/18/30/55 提到目标值，会红哪些组件？

不猜、不拍脑袋：用仓内基线的真实数值逐组件比对，列出会跌破的清单。
未达标清单是「提门槛前必须先补测试」的工作量，也是分阶段提的依据。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path("/mnt/f/Nexus/DataEngineBDP")
BASE = ROOT / "docs/coverage-baseline"

CURRENT = {"java_line": 40, "java_branch": 18, "go": 30, "python": 55}
TARGET = {"java_line": 50, "java_branch": 35, "go": 35, "python": 65}


def load(name: str) -> dict:
    d = json.loads((BASE / f"{name}.json").read_text(encoding="utf-8"))
    return {k: v for k, v in d.items() if not k.startswith("_")}


def num(v):
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, dict):
        for key in ("line", "lines", "total", "coverage"):
            if key in v and isinstance(v[key], (int, float)):
                return float(v[key])
    return None


print("=" * 78)
print("B-6 门禁提升影响面（基于 docs/coverage-baseline/*.json 的真实数值）")
print("=" * 78)
print(f"当前：Java 行{CURRENT['java_line']}/分支{CURRENT['java_branch']}  "
      f"Go {CURRENT['go']}  Python {CURRENT['python']}")
print(f"目标：Java 行{TARGET['java_line']}/分支{TARGET['java_branch']}  "
      f"Go {TARGET['go']}  Python {TARGET['python']}")
print()

for lang, keys in (("java", ("java_line", "java_branch")), ("go", ("go",)),
                   ("python", ("python",))):
    data = load(lang)
    print(f"\n--- {lang.upper()} ---")
    blocked_now, blocked_target = [], []
    for comp, val in sorted(data.items()):
        n = num(val)
        if n is None:
            print(f"  {comp:34} 值形态未知: {type(val).__name__}")
            continue
        cur = CURRENT[keys[0]]
        tgt = TARGET[keys[0]]
        # Java 分支覆盖率单独处理（基线的值是行覆盖）
        marks = []
        if n < cur:
            blocked_now.append(comp)
            marks.append(f"已低于当前阈值 {cur}")
        elif n < tgt:
            blocked_target.append(comp)
            marks.append(f"提门槛后跌破 {tgt}")
        status = "OK" if not marks else "; ".join(marks)
        print(f"  {comp:34} {n:6.1f}%  {status}")

    print(f"  小计：当前即不合规 {len(blocked_now)} 个；"
          f"提门槛后新增不合规 {len(blocked_target)} 个")
    if blocked_target:
        print(f"  需先补测试：{', '.join(blocked_target)}")

print("\n" + "=" * 78)
print("注意：Java 分支覆盖率未在基线中单列（基线存的是行覆盖），")
print("      分支门禁 18→35 的影响需实跑 jacoco 才能确定，本脚本不下结论。")
print("=" * 78)