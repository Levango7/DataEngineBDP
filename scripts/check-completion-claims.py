#!/usr/bin/env python3
"""校验全仓"完成度宣称"是否有证据支撑（B0 判据 §2.1）。

背景：此前 README / component-maturity / ROADMAP 里出现大量
「已验证」「已交付」「真实可部署」「RC 就绪」等断言，但没有一条指向
可核对的证据，导致读者（含审查方/招标方）系统性高估完成度。

本脚本采用 **棘轮（ratchet）** 策略而不是一次性清零：
  1. 扫描固定文档清单里的断言行；
  2. 与 docs/ledger/claims-baseline.json 比对 —— 违规数**只允许下降**；
  3. 新增一条无证据断言即 CI 红。

用法：
    python3 scripts/check-completion-claims.py                # 报告（不阻断）
    python3 scripts/check-completion-claims.py --ratchet      # 阻断：违规数不得高于基线，且不得有新违规
    python3 scripts/check-completion-claims.py --update-baseline   # 收紧基线（清理后执行）

退出码：0=通过；1=棘轮不通过；2=用法/文件错误。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BASELINE = REPO_ROOT / "docs" / "ledger" / "claims-baseline.json"

# 被扫描的对外文档（特性表、路线图、完成度陈述都在这几处）
SCAN_TARGETS = [
    "README.md",
    "ROADMAP.md",
    "DESIGN_SUMMARY.md",
    "docs/component-maturity.md",
    "docs/环境验证状态.md",
    "docs/模块数口径定义.md",
]

# 断言词：出现即要求有证据或显式"自评/未验证"限定
CLAIM_PATTERNS = [
    r"已验证",
    r"已交付",
    r"已通过",
    r"真实可部署",
    r"RC 就绪",
    r"端到端.{0,6}跑通",
    r"生产可用",
    r"GA 就绪",
]

# 限定词：同行出现即视为"已自我限定"，不计违规
QUALIFIERS = [
    "未验证",
    "待验证",
    "待执行",
    "自评",
    "规划",
    "未落地",
    "不计入",
    "无法核验",
    "需真实",
    "仅",
    "骨架",
    "历史",
    "已订正",
    "勘误",
    "STATUS.yaml",
    "TODO",
    "⏳",
    "△",
]

FENCE = re.compile(r"^\s*(```|~~~)")


def fingerprint(rel: str, line: str) -> str:
    norm = re.sub(r"\s+", " ", line.strip())
    # 核实依据：sha1 只作「完成度宣称」文本行的去重指纹（与 baseline.fingerprints 对齐），不用于签名/口令等安全用途；
    # 换算法会作废已存 baseline（棘轮对比），故沿用并就地豁免。
    # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1
    return hashlib.sha1(f"{rel}::{norm}".encode("utf-8")).hexdigest()[:16]


def scan() -> list[dict]:
    findings: list[dict] = []
    for rel in SCAN_TARGETS:
        path = REPO_ROOT / rel
        if not path.is_file():
            continue
        in_fence = False
        for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if FENCE.match(raw):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            line = raw.strip()
            if not line or line.startswith(">"):
                # 引用块本身通常是历史/限定说明，不判
                continue
            if not any(re.search(p, line) for p in CLAIM_PATTERNS):
                continue
            if any(q in line for q in QUALIFIERS):
                continue
            findings.append(
                {
                    "file": rel,
                    "line": lineno,
                    "text": line[:180],
                    "fp": fingerprint(rel, line),
                }
            )
    return findings


def load_baseline() -> dict:
    if not BASELINE.is_file():
        return {"count": 0, "fingerprints": []}
    return json.loads(BASELINE.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="完成度宣称棘轮校验")
    parser.add_argument("--ratchet", action="store_true", help="阻断模式：违规数不得高于基线")
    parser.add_argument("--update-baseline", action="store_true", help="用当前扫描结果重写基线")
    args = parser.parse_args()

    findings = scan()
    baseline = load_baseline()
    known = set(baseline.get("fingerprints") or [])
    new = [f for f in findings if f["fp"] not in known]

    if args.update_baseline:
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        BASELINE.write_text(
            json.dumps(
                {
                    "updated_at": "auto",
                    "count": len(findings),
                    "fingerprints": sorted(f["fp"] for f in findings),
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"基线已更新：{len(findings)} 条（{BASELINE.relative_to(REPO_ROOT)}）")
        return 0

    print(f"扫描 {len(SCAN_TARGETS)} 份对外文档：违规 {len(findings)} 条（基线 {baseline.get('count', 0)} 条）")
    for f in findings[:20]:
        print(f"  {f['file']}:{f['line']}  {f['text']}")
    if len(findings) > 20:
        print(f"  ... 其余 {len(findings) - 20} 条略")
    if new:
        print(f"\n新增无证据断言 {len(new)} 条（基线之外，必须清理或补证据）：", file=sys.stderr)
        for f in new:
            print(f"  {f['file']}:{f['line']}  {f['text']}", file=sys.stderr)

    if not args.ratchet:
        return 0

    if len(findings) > int(baseline.get("count", 0)):
        print("FAIL: 违规数高于基线（只允许下降）", file=sys.stderr)
        return 1
    if new:
        print("FAIL: 存在基线之外的新增违规", file=sys.stderr)
        return 1
    print("OK: 棘轮通过（未新增无证据断言）")
    return 0


if __name__ == "__main__":
    sys.exit(main())