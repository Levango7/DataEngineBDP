#!/usr/bin/env python3
"""B2-c 引用盘点：对给定组件，列出仓内所有引用点（排除组件自身目录与归档）。

用法：
    python3 scripts/repo/inventory-refs.py ml-platform llmops ...
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path("/mnt/f/Nexus/DataEngineBDP")
EXCLUDE_DIRS = {
    "node_modules", "__pycache__", ".git", "target", "dist", "test-results",
    "storybook-static", "b2b-karmada-archive", "_trash", ".venv", "vendor",
}
# 不扫描的二进制/大文件类型
SKIP_EXT = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".woff", ".woff2",
            ".ttf", ".zip", ".gz", ".tgz", ".jar", ".class", ".pyc", ".so", ".dll"}

TEXT_EXT = {
    ".py", ".yml", ".yaml", ".json", ".md", ".sh", ".ps1", ".bat", ".toml",
    ".txt", ".cfg", ".ini", ".ts", ".tsx", ".js", ".vue", ".java", ".go",
    ".xml", ".properties", ".tpl", ".tf", ".conf", ".proto", ".sql", ".html",
}

def iter_text_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        # 跳过归档与自身目录
        rel = Path(dirpath).relative_to(ROOT)
        if any(part in EXCLUDE_DIRS for part in rel.parts):
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        for fn in filenames:
            ext = Path(fn).suffix.lower()
            if ext in SKIP_EXT:
                continue
            yield Path(dirpath) / fn

import os  # noqa: E402

def main():
    comps = sys.argv[1:]
    if not comps:
        print("用法: inventory-refs.py <component> ...")
        return 2
    for comp in comps:
        print(f"\n===== {comp} =====")
        hits = []
        for f in iter_text_files():
            try:
                text = f.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            rel = f.relative_to(ROOT).as_posix()
            # 跳过组件自身目录
            if rel.startswith(f"platform/{comp}/") or rel.startswith(f"design/deploy/charts/{comp}/"):
                continue
            for m in re.finditer(re.escape(comp), text):
                line = text[: m.start()].count("\n") + 1
                hits.append((rel, line))
        if not hits:
            print("  (无引用)")
            continue
        # 聚合按文件
        by_file: dict[str, list[int]] = {}
        for rel, line in hits:
            by_file.setdefault(rel, []).append(line)
        for rel, lines in sorted(by_file.items()):
            uniq = sorted(set(lines))
            shown = uniq[:6]
            more = f" (+{len(uniq)-6} 行)" if len(uniq) > 6 else ""
            print(f"  {rel}: 行 {shown}{more}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
