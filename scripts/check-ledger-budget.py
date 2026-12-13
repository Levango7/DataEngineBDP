#!/usr/bin/env python3
"""台账预算校验（B1）：blocking.md 只允许 ≤20 项，每项 ≤500 字符。

背景：原 docs/KNOWN-FAILURES.md 长到 1.34 MB / 772 行，单条登记上万字，
导致"今天到底哪几件事在阻塞交付"不可读。B1 把它拆成
  docs/ledger/blocking.md（本脚本校验）
  docs/ledger/archive/…（只读历史正文）
  docs/KNOWN-FAILURES.md（索引）

校验规则：
  1. blocking.md 的表格数据行数 ≤ MAX_ITEMS（默认 20）；
  2. 每个数据行的可见字符数 ≤ MAX_ITEM_CHARS（默认 500）；
  3. 索引文件与归档文件都存在，且索引指向它们；
  4. 不允许出现「本段不改既有正文」式的追加订正段（历史正文只读）。

用法：
    python3 scripts/check-ledger-budget.py            # 校验
    python3 scripts/check-ledger-budget.py --report   # 打印每项长度，便于压缩

退出码：0=通过；1=超预算；2=文件缺失。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
LEDGER = REPO_ROOT / "docs" / "ledger" / "blocking.md"
INDEX = REPO_ROOT / "docs" / "KNOWN-FAILURES.md"
ARCHIVE = REPO_ROOT / "docs" / "ledger" / "archive"

MAX_ITEMS = 20
MAX_ITEM_CHARS = 500

ROW = re.compile(r"^\|\s*(B-\d+)\s*\|")
FORBIDDEN = "本段不改既有正文"


def visible_len(text: str) -> int:
    """按字符计（中文字符也计 1），不含表格分隔符与空白。"""
    stripped = re.sub(r"[|\s]+", " ", text).strip()
    return len(stripped)


def main() -> int:
    parser = argparse.ArgumentParser(description="台账预算校验")
    parser.add_argument("--report", action="store_true", help="打印每项字符数")
    args = parser.parse_args()

    if not LEDGER.is_file():
        print(f"ERROR: 缺少 {LEDGER}", file=sys.stderr)
        return 2
    if not INDEX.is_file():
        print(f"ERROR: 缺少索引 {INDEX}", file=sys.stderr)
        return 2
    if not ARCHIVE.is_dir() or not any(ARCHIVE.glob("*.md")):
        print(f"ERROR: 归档目录为空 {ARCHIVE}", file=sys.stderr)
        return 2

    rows = []
    for lineno, line in enumerate(LEDGER.read_text(encoding="utf-8").splitlines(), start=1):
        if ROW.match(line):
            rows.append((lineno, line))

    problems: list[str] = []
    if len(rows) > MAX_ITEMS:
        problems.append(f"阻塞项 {len(rows)} 条 > 预算 {MAX_ITEMS} 条")
    if FORBIDDEN in LEDGER.read_text(encoding="utf-8"):
        problems.append(f"blocking.md 出现「{FORBIDDEN}」式追加订正段 —— 历史正文只读，新事实写新行")

    if args.report:
        print(f"{'line':>5} {'chars':>6}  id")
        for lineno, line in rows:
            print(f"{lineno:>5} {visible_len(line):>6}  {ROW.match(line).group(1)}")

    for lineno, line in rows:
        length = visible_len(line)
        if length > MAX_ITEM_CHARS:
            problems.append(f"blocking.md:{lineno} 单项 {length} 字符 > {MAX_ITEM_CHARS}")

    index_text = INDEX.read_text(encoding="utf-8")
    for needle, label in (("ledger/blocking.md", "阻塞层"), ("ledger/archive/", "归档层")):
        if needle not in index_text:
            problems.append(f"索引未指向{label}（缺少 {needle}）")

    if problems:
        for p in problems:
            print("FAIL: " + p, file=sys.stderr)
        return 1

    print(f"OK: 阻塞项 {len(rows)}/{MAX_ITEMS} 条，单项均 ≤{MAX_ITEM_CHARS} 字符，索引与归档齐备")
    return 0


if __name__ == "__main__":
    sys.exit(main())