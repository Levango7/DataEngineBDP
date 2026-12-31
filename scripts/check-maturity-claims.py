#!/usr/bin/env python3
"""对外数字口径一致性校验（P0 治理，2026-12-26）。

背景：STATUS.yaml 是唯一事实源，但 README / ROADMAP / 历史盘点里仍手工复制了
`verified = 9`、`verified = 0` 等数字；`gen-status.py --check` 只保护生成物，
`check-completion-claims.py` 只抓文字断言，导致公开入口在 STATUS 变 13 个
verified 之后仍写 9、甚至写 0。

本脚本做两件事：
  1. 扫描固定的对外文档，凡出现 `verified = N` / `partial = N` / `skeleton = N`
     / `dormant = N` / `planned = N` / `verified_components = N` 的当前断言，
     必须与 docs/status.json 的 `counts` 一致；含“历史/归档/废弃/已失效/不再引用”
     等标记的行视为历史说明并跳过。
  2. 在当前对外文档（README / ROADMAP / PROJECT-ROADMAP-DETAILED / DESIGN_SUMMARY）
     中禁止出现已废弃的自评指标：80% 端到端可用、74.1% 功能模块完成、
     100% 本地基础功能；历史归档行（带上述标记）除外。

事实源：docs/status.json（由 gen-status.py 从 STATUS.yaml 生成，先跑 gen-status --check）。
退出码：0=通过；1=出现漂移/废弃指标；2=输入缺失或无法解析。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
STATUS_JSON = REPO_ROOT / "docs" / "status.json"

# 当前对外文档（会被人先读到、被引用、被复制）。历史归档不在数字检查范围。
NUMERIC_TARGETS = [
    "README.md",
    "ROADMAP.md",
    "DESIGN_SUMMARY.md",
    "docs/component-maturity.md",
    "docs/PROJECT-ROADMAP-DETAILED.md",
    "docs/COMPLETION-CRITERIA.md",
    "docs/环境验证状态.md",
]
# 自评指标只在前台文档禁止；component-maturity.md 是明确的历史盘点，允许保留。
LEGACY_TARGETS = [
    "README.md",
    "ROADMAP.md",
    "DESIGN_SUMMARY.md",
    "docs/PROJECT-ROADMAP-DETAILED.md",
]

HISTORICAL_MARKERS = ("历史", "归档", "废弃", "已失效", "不再引用", "不再使用", "旧口径", "旧快照", "快照")
NUM_RE = re.compile(r"(?<![A-Za-z0-9_])(verified_components|verified|partial|skeleton|dormant|planned)\s*=\s*(\d+)(?![0-9])")
KEY_MAP = {
    "verified_components": "verified",
    "verified": "verified",
    "partial": "partial",
    "skeleton": "skeleton",
    "dormant": "dormant",
    "planned": "planned",
}
LEGACY_RE = re.compile(r"80\s*%\s*端到端可用|74\.1\s*%\s*功能模块完成|100\s*%\s*本地基础功能")
FENCE = re.compile(r"^\s*(```|~~~)")


def main() -> int:
    if not STATUS_JSON.is_file():
        print(f"ERROR: 缺少 {STATUS_JSON}", file=sys.stderr)
        return 2
    try:
        counts = json.loads(STATUS_JSON.read_text(encoding="utf-8"))["counts"]
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: 无法读取 docs/status.json 的 counts：{exc}", file=sys.stderr)
        return 2

    findings: list[str] = []
    scanned = 0

    def iter_lines(rel: str):
        path = REPO_ROOT / rel
        if not path.is_file():
            return
        in_fence = False
        for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if FENCE.match(raw):
                in_fence = not in_fence
                continue
            yield lineno, raw, in_fence

    for rel in NUMERIC_TARGETS:
        path = REPO_ROOT / rel
        if not path.is_file():
            continue
        scanned += 1
        for lineno, raw, in_fence in iter_lines(rel):
            if in_fence or any(marker in raw for marker in HISTORICAL_MARKERS):
                continue
            for match in NUM_RE.finditer(raw):
                key, raw_num = match.group(1), match.group(2)
                expected_key = KEY_MAP[key]
                expected = counts.get(expected_key)
                if expected is None:
                    findings.append(f"{rel}:{lineno} 无法在 status.json 找到 {expected_key} 计数")
                elif int(raw_num) != int(expected):
                    findings.append(
                        f"{rel}:{lineno} 写 `{key} = {raw_num}`，但 STATUS 派生 {expected_key} = {expected}"
                    )

    for rel in LEGACY_TARGETS:
        for lineno, raw, in_fence in iter_lines(rel):
            if in_fence or any(marker in raw for marker in HISTORICAL_MARKERS):
                continue
            match = LEGACY_RE.search(raw)
            if match:
                findings.append(
                    f"{rel}:{lineno} 出现已废弃的自评指标 `{match.group(0)}`；请删除或移入历史归档"
                )

    if findings:
        for line in findings:
            print("FAIL: " + line, file=sys.stderr)
        return 1

    summary = ", ".join(f"{k}={counts[k]}" for k in ("verified", "partial", "skeleton", "dormant", "planned"))
    print(f"OK: 对外数字口径与 STATUS 派生一致（{scanned} 份文档；{summary}）；前台无废弃自评指标")
    return 0


if __name__ == "__main__":
    sys.exit(main())
