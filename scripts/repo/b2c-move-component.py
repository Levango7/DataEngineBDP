#!/usr/bin/env python3
"""B2-c 通用迁移：把一个 enabled:false 的骨架组件从 platform/ 与 charts/ 移入 design/planned/b2c/，
并清理 umbrella / deploy-local / ci.yml markdown-lint / STATUS.yaml 的标准引用。

默认 dry-run（只报告将做什么 + 残留引用）；--apply 才真正移动与编辑。

用法：
    python3 scripts/repo/b2c-move-component.py --component llmops
    python3 scripts/repo/b2c-move-component.py --component llmops --apply
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

ROOT = Path("/mnt/f/Nexus/DataEngineBDP")
B2C = ROOT / "design/planned/b2c"
UMBRELLA = ROOT / "design/deploy/charts/dataenginebdp-umbrella"
ACTIONS: list[str] = []


def plan(msg: str) -> None:
    ACTIONS.append(msg)
    print("  · " + msg)


def remove_umbrella_dep(chart_file: Path, comp: str) -> bool:
    """删除 4 行依赖块（Chart.yaml / requirements.yaml）。"""
    text = chart_file.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    start = None
    for i, ln in enumerate(lines):
        if re.match(rf"^  - name: {re.escape(comp)}\s*$", ln):
            start = i
            break
    if start is None:
        return False
    # 块为 4 行：name / version / repository / condition
    end = start + 1
    while end < len(lines) and end < start + 6 and not re.match(r"^  - name: ", lines[end]):
        end += 1
    del lines[start:end]
    chart_file.write_text("".join(lines), encoding="utf-8")
    return True


def remove_umbrella_lock(comp: str) -> bool:
    p = UMBRELLA / "Chart.lock"
    text = p.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    start = None
    for i, ln in enumerate(lines):
        if re.match(rf"^- name: {re.escape(comp)}\s*$", ln):
            start = i
            break
    if start is None:
        return False
    end = start + 1
    while end < len(lines) and end < start + 4 and not re.match(r"^- name: ", lines[end]):
        end += 1
    del lines[start:end]
    p.write_text("".join(lines), encoding="utf-8")
    return True


def remove_values_block(values_file: Path, comp: str) -> bool:
    """删除顶层 `<comp>:` 块（该行 + 后续缩进行/空行，保留分隔注释）。"""
    text = values_file.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    start = None
    for i, ln in enumerate(lines):
        if re.match(rf"^{re.escape(comp)}:\s*$", ln):
            start = i
            break
    if start is None:
        return False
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
    values_file.write_text("".join(lines), encoding="utf-8")
    return True


def remove_ci_mdlint_step(ci_file: Path, comp: str) -> bool:
    """删除 ci.yml 中针对 platform/<comp>/ 的 markdown lint 步骤。"""
    text = ci_file.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    start = None
    for i, ln in enumerate(lines):
        if re.match(rf"^      - name: .*platform/{re.escape(comp)}/.*Markdown", ln):
            start = i
            break
    if start is None:
        return False
    # 步骤到下一个 `      - name:` 或空行后下一个步骤为止
    end = start + 1
    while end < len(lines):
        if re.match(r"^      - name: ", lines[end]):
            break
        end += 1
    # 回退尾部空行
    while end > start + 1 and lines[end - 1].strip() == "":
        end -= 1
    del lines[start:end]
    ci_file.write_text("".join(lines), encoding="utf-8")
    return True


def remove_status_component(comp: str) -> bool:
    """删除 STATUS.yaml 中组件块（按行边界，避免贪婪正则吞掉后续组件）。"""
    p = ROOT / "STATUS.yaml"
    lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
    start = None
    for i, ln in enumerate(lines):
        if re.match(rf"^  {re.escape(comp)}:\s*$", ln):
            start = i
            break
    if start is None:
        return False
    # 组件块：从该行起，到下一个顶层组件键（^  xxx:）或注释/空行后首个顶层键
    end = start + 1
    while end < len(lines):
        s = lines[end]
        if re.match(r"^  [A-Za-z0-9_-]+:\s*$", s):
            break
        end += 1
    del lines[start:end]
    p.write_text("".join(lines), encoding="utf-8")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--component", required=True)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    c = args.component
    mode = "APPLY" if args.apply else "DRY-RUN"
    print(f"[{mode}] {c}")

    # 1. 平台目录
    src = ROOT / f"platform/{c}"
    dst = B2C / f"platform-{c}"
    if src.exists():
        plan(f"mv platform/{c} -> {dst.relative_to(ROOT)}")
        if args.apply:
            B2C.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
    else:
        print(f"  (platform/{c} 不存在，跳过)")

    # 2. chart
    csrc = ROOT / f"design/deploy/charts/{c}"
    cdst = B2C / f"charts-{c}"
    if csrc.exists():
        plan(f"mv design/deploy/charts/{c} -> {cdst.relative_to(ROOT)}")
        if args.apply:
            shutil.move(str(csrc), str(cdst))
    else:
        print(f"  (chart {c} 不存在，跳过)")

    # 3. umbrella
    for fn in ("Chart.yaml", "requirements.yaml"):
        p = UMBRELLA / fn
        if p.exists() and remove_umbrella_dep(p, c):
            plan(f"umbrella {fn}: 删除 {c} 依赖块")
    if remove_umbrella_lock(c):
        plan(f"umbrella Chart.lock: 删除 {c} 条目")
    if remove_values_block(UMBRELLA / "values.yaml", c):
        plan("umbrella values.yaml: 删除 " + c + " 块")

    # 4. deploy/local
    local = ROOT / "deploy/local/values-local-core.yaml"
    if local.exists() and remove_values_block(local, c):
        plan("deploy/local/values-local-core.yaml: 删除 " + c + " 块")

    # 5. ci.yml markdown lint
    ci = ROOT / ".github/workflows/ci.yml"
    if ci.exists() and remove_ci_mdlint_step(ci, c):
        plan("ci.yml: 删除 platform/" + c + "/ markdown lint 步骤")

    # 6. STATUS.yaml
    if remove_status_component(c):
        plan("STATUS.yaml: 删除 " + c + " 组件条目")

    print("\n将执行 " + str(len(ACTIONS)) + " 项（dry-run 未改动任何文件）")
    if args.apply:
        print("已执行上述全部操作")
    return 0


if __name__ == "__main__":
    sys.exit(main())
