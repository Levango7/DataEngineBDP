#!/usr/bin/env python3
"""B6：从现有 jacoco.xml 直接读出各模块的**行覆盖与分支覆盖**。

为什么需要：docs/coverage-baseline/*.json 只存行覆盖，分支门禁（18→35）的影响面
无从判断。jacoco.xml 里有 counter type="LINE" 与 "BRANCH"，可直接算。

口径与 ci.yml 一致：取 report 根节点下的 LINE/BRANCH counter（各模块聚合值）。
"""
from __future__ import annotations

import sys
# 核实依据：只解析本地 jacoco.xml（CI 构建产物，路径由 ROOT.glob 在仓库内固定），非外部输入。
# nosemgrep: python.lang.security.use-defused-xml.use-defused-xml
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path("/mnt/f/Nexus/DataEngineBDP")


def counters(report: Path) -> dict[str, tuple[int, int]]:
    """返回 {TYPE: (covered, missed)}，取自 report 根级 counter。"""
    # 核实依据：report 由 CI 构建生成（本地 target/site/jacoco/jacoco.xml），非外部输入；不解析外部实体。
    # nosemgrep: python.lang.security.use-defused-xml-parse.use-defused-xml-parse
    root = ET.parse(report).getroot()
    out: dict[str, tuple[int, int]] = {}
    for c in root.findall("counter"):
        t = c.get("type")
        if t:
            out[t] = (int(c.get("covered", 0)), int(c.get("missed", 0)))
    return out


def pct(covered: int, missed: int) -> float:
    total = covered + missed
    return (covered / total * 100) if total else 0.0


def main() -> int:
    reports = sorted(ROOT.glob("platform/**/target/site/jacoco/jacoco.xml"))
    if not reports:
        print("未找到 jacoco.xml —— 需先跑测试生成报告", file=sys.stderr)
        return 2

    print(f"{'模块':34} {'行覆盖':>8} {'分支覆盖':>10}   行(覆盖/总)      分支(覆盖/总)")
    print("-" * 96)
    rows = []
    for r in reports:
        comp = r.relative_to(ROOT).as_posix().split("/target/")[0].replace("platform/", "")
        try:
            cs = counters(r)
        except Exception as e:
            print(f"{comp:34} 解析失败: {type(e).__name__}")
            continue
        lc, lm = cs.get("LINE", (0, 0))
        bc, bm = cs.get("BRANCH", (0, 0))
        if lc + lm == 0:
            continue
        lp, bp = pct(lc, lm), pct(bc, bm)
        rows.append((comp, lp, bp))
        print(f"{comp:34} {lp:7.1f}% {bp:9.1f}%   {lc:6}/{lc+lm:<8}    {bc:5}/{bc+bm:<6}")

    print("-" * 96)
    if rows:
        low_line = min(rows, key=lambda x: x[1])
        low_branch = min(rows, key=lambda x: x[2])
        print(f"行覆盖最低:   {low_line[0]} = {low_line[1]:.1f}%")
        print(f"分支覆盖最低: {low_branch[0]} = {low_branch[2]:.1f}%")

        for tgt in (45, 50):
            bad = [c for c, lp, _ in rows if lp < tgt]
            print(f"\n行覆盖门禁提至 {tgt}%：{len(bad)} 个模块会红"
                  + (f" → {', '.join(bad)}" if bad else "（全部通过）"))
        for tgt in (22, 28, 35):
            bad = [c for c, _, bp in rows if bp < tgt]
            print(f"分支门禁提至 {tgt}%：{len(bad)} 个模块会红"
                  + (f" → {', '.join(bad)}" if bad else "（全部通过）"))

    print("\n注：本表只覆盖**已有 jacoco.xml 的模块**；未覆盖的需先跑测试生成报告。")
    return 0


if __name__ == "__main__":
    sys.exit(main())