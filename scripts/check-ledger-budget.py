#!/usr/bin/env python3
"""当前未决台账校验（B1 + P0 治理）：blocking.md 只允许 ≤20 项，每项 ≤500 字符。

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
  5. 每行必须是 7 列（# / 阻塞项 / 阻塞什么 / 出口 / Owner / 复核日期 / 状态），
     Owner 与出口非空，复核日期是合法的 YYYY-MM-DD 且不早于今天；
  6. 状态只能是 OPEN / IN_PROGRESS / WAITING-EXTERNAL；DONE 必须移入 archive/，不得留在当前表；
  7. blocking.md 中引用的 archive/*.md 文件必须存在。

用法：
    python3 scripts/check-ledger-budget.py            # 校验
    python3 scripts/check-ledger-budget.py --report   # 打印每项长度，便于压缩

退出码：0=通过；1=超预算；2=文件缺失。
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
LEDGER = REPO_ROOT / "docs" / "ledger" / "blocking.md"
INDEX = REPO_ROOT / "docs" / "KNOWN-FAILURES.md"
ARCHIVE = REPO_ROOT / "docs" / "ledger" / "archive"

MAX_ITEMS = 20
MAX_ITEM_CHARS = 500
ALLOWED_STATUSES = {"OPEN", "IN_PROGRESS", "WAITING-EXTERNAL"}
REVIEW_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ARCHIVE_LINK = re.compile(r"archive/[A-Za-z0-9._-]+\.md")

ROW = re.compile(r"^\|\s*(B-\d+)\s*\|")
FORBIDDEN = "本段不改既有正文"


def visible_len(text: str) -> int:
    """按字符计（中文字符也计 1），不含表格分隔符与空白。"""
    stripped = re.sub(r"[|\s]+", " ", text).strip()
    return len(stripped)


def main() -> int:
    parser = argparse.ArgumentParser(description="台账预算校验")
    parser.add_argument("--report", action="store_true", help="打印每项字符数")
    parser.add_argument("--today", default=None, help="以指定 YYYY-MM-DD 作为今天（本地复测到期规则）")
    args = parser.parse_args()
    today = date.today() if args.today is None else date.fromisoformat(args.today)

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
        print(f"{'line':>5} {'chars':>6}  id  review_date/status")
        for lineno, line in rows:
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            print(
                f"{lineno:>5} {visible_len(line):>6}  {ROW.match(line).group(1)}  "
                f"{cells[5] if len(cells) > 6 else '?'}/{cells[6] if len(cells) > 6 else '?'}"
            )

    seen_ids: set[str] = set()
    for lineno, line in rows:
        item_id = ROW.match(line).group(1)
        if item_id in seen_ids:
            problems.append(f"blocking.md:{lineno} 编号重复：{item_id}")
        seen_ids.add(item_id)
        length = visible_len(line)
        if length > MAX_ITEM_CHARS:
            problems.append(f"blocking.md:{lineno} 单项 {length} 字符 > {MAX_ITEM_CHARS}")
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 7:
            problems.append(f"blocking.md:{lineno} 需要 7 列（#/阻塞项/阻塞什么/出口/Owner/复核日期/状态），实际 {len(cells)} 列")
            continue
        _, title, blocked, exit_criteria, owner, review, status = cells
        if not title or not blocked:
            problems.append(f"blocking.md:{lineno} 阻塞项/阻塞什么不能为空")
        if not exit_criteria:
            problems.append(f"blocking.md:{lineno} 缺少可证伪出口")
        if not owner:
            problems.append(f"blocking.md:{lineno} 缺少 Owner")
        if status == "DONE":
            problems.append(f"blocking.md:{lineno} 出现 DONE：关闭项必须移入 archive/，不得留在当前表")
        elif status not in ALLOWED_STATUSES:
            problems.append(f"blocking.md:{lineno} 状态非法：{status!r}（允许 {'/'.join(sorted(ALLOWED_STATUSES))}）")
        if not REVIEW_DATE.match(review):
            problems.append(f"blocking.md:{lineno} 复核日期不是 YYYY-MM-DD：{review!r}")
        else:
            try:
                review_date = datetime.strptime(review, "%Y-%m-%d").date()
            except ValueError:
                problems.append(f"blocking.md:{lineno} 复核日期非法：{review!r}")
            else:
                if review_date < today:
                    problems.append(
                        f"blocking.md:{lineno} 复核日期 {review} 已过期（今天 {today.isoformat()}）→ 复核或关闭并归档"
                    )

    index_text = INDEX.read_text(encoding="utf-8")
    for needle, label in (("ledger/blocking.md", "阻塞层"), ("ledger/archive/", "归档层")):
        if needle not in index_text:
            problems.append(f"索引未指向{label}（缺少 {needle}）")

    ledger_text = LEDGER.read_text(encoding="utf-8")
    for archive_rel in sorted(set(ARCHIVE_LINK.findall(ledger_text))):
        if not (LEDGER.parent / archive_rel).is_file():
            problems.append(f"blocking.md 引用的归档不存在：{archive_rel}")

    if problems:
        for p in problems:
            print("FAIL: " + p, file=sys.stderr)
        return 1

    print(
        f"OK: 未决阻塞项 {len(rows)}/{MAX_ITEMS} 条，单项均 ≤{MAX_ITEM_CHARS} 字符，"
        f"均有 Owner/可证伪出口/未过期复核日期；索引与归档齐备（DONE 已归档）"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
