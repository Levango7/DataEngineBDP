#!/usr/bin/env python3
"""B2-c 通用残留清理：移除组件迁出后仍指向它的常见功能性引用。

用法：
    python3 scripts/repo/b2c-residual-cleanup.py <component>
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

ROOT = Path("/mnt/f/Nexus/DataEngineBDP")
B2C = ROOT / "design/planned/b2c"


def patch_file(path: Path, old: str, new: str, note: str) -> bool:
    if not path.exists():
        return False
    text = path.read_text(encoding="utf-8")
    if old not in text:
        print(f"  MISS {note}")
        return False
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"  OK   {note}")
    return True


def main() -> int:
    if len(sys.argv) < 2:
        print("用法: b2c-residual-cleanup.py <component>")
        return 2
    c = sys.argv[1]
    B2C.mkdir(parents=True, exist_ok=True)

    # 1. dependabot：pip 条目（directory: /platform/<c>）
    patch_file(ROOT / ".github/dependabot.yml",
               f"  - package-ecosystem: pip\n    directory: /platform/{c}\n    schedule:\n      interval: weekly\n",
               "", f"dependabot pip {c}")

    # 2. k3s 构建脚本：移除 Name="<c>" 行
    for fn in ("build_all.ps1", "build_parallel.ps1", "build_remaining.ps1", "generate_manifests.ps1"):
        p = ROOT / f"deploy/k3s/{fn}"
        if not p.exists():
            continue
        lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
        kept, removed = [], 0
        for ln in lines:
            if re.search(rf'Name="{re.escape(c)}";', ln):
                removed += 1
                continue
            kept.append(ln)
        if removed:
            p.write_text("".join(kept), encoding="utf-8")
            print(f"  OK   k3s {fn} 移除 {removed} 行")

    # 3. k3s manifest 移入归档
    mf = ROOT / f"deploy/k3s/manifests/{c}.yaml"
    if mf.exists():
        shutil.move(str(mf), str(B2C / f"deploy-k3s-{c}.yaml"))
        print(f"  OK   k3s manifests/{c}.yaml 移入归档")

    # 4. _generate_charts.py：移除含组件名的注册表行（多行条目逐行删）
    gc = ROOT / "design/deploy/charts/_generate_charts.py"
    if gc.exists():
        lines = gc.read_text(encoding="utf-8").splitlines(keepends=True)
        # 注册表条目以 ("<name>", 开头，跨多行；找到起始行后删到下一个 (" 开头
        kept, removed = [], 0
        i = 0
        while i < len(lines):
            m = re.match(r'^\s*\("%s",' % re.escape(c), lines[i])
            if m:
                removed += 1
                i += 1
                # 跳过该条目的续行（以空格开头且非下一个条目）
                while i < len(lines) and not re.match(r'^\s*\("', lines[i]) and lines[i].strip():
                    i += 1
                continue
            kept.append(lines[i])
            i += 1
        if removed:
            gc.write_text("".join(kept), encoding="utf-8")
            print(f"  OK   _generate_charts.py 移除 {removed} 个 {c} 条目")

    # 5. sync-waves.yaml 注释
    patch_file(ROOT / "design/deploy/argocd/sync-policies/sync-waves.yaml",
               f"#            │ {c}, ", "#            │ ", f"sync-waves 注释 {c}")

    # 6. build-images.yaml：移除 - sq-<c> 行
    bi = ROOT / "design/deploy/ci/build-images.yaml"
    if bi.exists():
        text = bi.read_text(encoding="utf-8")
        n = len(re.findall(rf"^\s*-\s*sq-{re.escape(c)}\s*$\n", text, re.M))
        if n:
            bi.write_text(re.sub(rf"^\s*-\s*sq-{re.escape(c)}\s*$\n", "", text, flags=re.M), encoding="utf-8")
            print(f"  OK   build-images.yaml 移除 {n} 行")

    # 7. values-base.yaml：移除顶层块
    vb = ROOT / "design/deploy/values-base.yaml"
    if vb.exists():
        lines = vb.read_text(encoding="utf-8").splitlines(keepends=True)
        start = None
        for i, ln in enumerate(lines):
            if re.match(rf"^{re.escape(c)}:\s*$", ln):
                start = i
                break
        if start is not None:
            end = start + 1
            while end < len(lines):
                s = lines[end]
                if s.strip() == "":
                    end += 1
                    continue
                if s[0] not in (" ", "\t"):
                    break
                end += 1
            del lines[start:end]
            vb.write_text("".join(lines), encoding="utf-8")
            print(f"  OK   values-base.yaml 移除 {c} 块")

    return 0


if __name__ == "__main__":
    sys.exit(main())
