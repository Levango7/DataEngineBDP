#!/usr/bin/env python3
"""生产就绪门禁（PR-1，B-26，2026-12-28）。

B0 `verified` 只是证据门槛，不是生产就绪。本脚本校验独立的生产就绪记录与前台表述：

  1. docs/production-readiness.json 结构合法：schema / criteria_version / definition / production_ready 列表；
  2. production_ready 中每个组件都必须在 STATUS.yaml 中存在且 state=verified，不重复；
  3. 每个条目必须有 owner、since（YYYY-MM-DD）、且 evidence 覆盖 7 项硬门槛
     （scope_owner / slo_load / ha_restore / migration_rollback / security /
       observability_runbook / config_release），每项都是存在的仓库内路径；
  4. 前台文档（README.md、docs/README.md）不得出现没有否定/定义限定的
     “生产可用 / 可承载生产负载 / 生产就绪”肯定表述。

`production_ready` 为空是当前唯一正确状态；门禁不做“到期豁免”，未达门槛就只能不声称。
退出码：0=通过；1=违规；2=输入缺失/不可解析。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("ERROR: 需要 PyYAML（pip install pyyaml）", file=sys.stderr)
    sys.exit(2)

REPO_ROOT = Path(__file__).resolve().parents[1]
PR_REL = "docs/production-readiness.json"
DEFINITION_REL = "docs/PRODUCTION-READINESS.md"
STATUS_REL = "STATUS.yaml"
EVIDENCE_KEYS = (
    "scope_owner",
    "slo_load",
    "ha_restore",
    "migration_rollback",
    "security",
    "observability_runbook",
    "config_release",
)
FRONT_DOCS = ("README.md", "docs/README.md")
POSITIVE_RE = re.compile(r"生产可用|可承载生产负载|生产就绪")
# 同一行出现任一标记即视为否定句/定义句/历史句，不当作肯定宣称。
NEGATION_MARKERS = ("不等于", "不是", "未", "不", "非", "≠", "无", "禁", "门槛", "定义", "规范", "历史", "归档", "规划", "没有")


def _check_entry(root: Path, entry: object, components: dict, problems: list[str], seen: set[str]) -> None:
    if not isinstance(entry, dict):
        problems.append("production_ready 条目必须是对象")
        return
    comp = entry.get("component")
    if not isinstance(comp, str) or not comp:
        problems.append("production_ready 条目缺少 component")
        return
    if comp in seen:
        problems.append(f"{comp}: production_ready 重复条目")
    seen.add(comp)
    meta = components.get(comp)
    if not isinstance(meta, dict):
        problems.append(f"{comp}: 不在 STATUS.yaml components 中")
    elif meta.get("state") != "verified":
        problems.append(f"{comp}: state={meta.get('state')!r} 不是 verified，不能登记 production_ready")
    owner = entry.get("owner")
    if not isinstance(owner, str) or not owner.strip():
        problems.append(f"{comp}: 缺少 owner")
    since = entry.get("since")
    try:
        datetime.strptime(str(since), "%Y-%m-%d")
    except ValueError:
        problems.append(f"{comp}: since 不是 YYYY-MM-DD：{since!r}")
    evidence = entry.get("evidence")
    if not isinstance(evidence, dict):
        problems.append(f"{comp}: evidence 必须是对象")
        return
    for key in EVIDENCE_KEYS:
        value = evidence.get(key)
        if not isinstance(value, str) or not value.strip():
            problems.append(f"{comp}: evidence.{key} 缺失或为空")
            continue
        rel = value.strip()
        if rel.startswith(("/", "\\")) or ".." in Path(rel).parts:
            problems.append(f"{comp}: evidence.{key} 必须是仓库内相对路径：{rel}")
            continue
        if not (root / rel).is_file():
            problems.append(f"{comp}: evidence.{key} 路径不存在：{rel}")


def main() -> int:
    parser = argparse.ArgumentParser(description="生产就绪（PR-1）定义、证据与前台表述门禁")
    parser.add_argument("--root", default=str(REPO_ROOT), help="仓库根（默认本仓库）")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    problems: list[str] = []

    pr_path = root / PR_REL
    definition_path = root / DEFINITION_REL
    status_path = root / STATUS_REL
    if not pr_path.is_file():
        print(f"ERROR: 缺少 {PR_REL}", file=sys.stderr)
        return 2
    if not definition_path.is_file():
        problems.append(f"缺少生产就绪定义文件 {DEFINITION_REL}")
    try:
        doc = json.loads(pr_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"ERROR: 无法解析 {PR_REL}: {exc}", file=sys.stderr)
        return 2
    if not isinstance(doc, dict):
        problems.append(f"{PR_REL} 顶层必须是对象")
        doc = {}
    if doc.get("schema") != 1:
        problems.append(f"{PR_REL} schema 必须是 1")
    if doc.get("criteria_version") != "PR-1":
        problems.append(f"{PR_REL} criteria_version 必须是 PR-1：{doc.get('criteria_version')!r}")
    if doc.get("definition") != DEFINITION_REL:
        problems.append(f"{PR_REL} definition 必须是 {DEFINITION_REL}")
    ready = doc.get("production_ready")
    if not isinstance(ready, list):
        problems.append(f"{PR_REL} production_ready 必须是数组")
        ready = []
    try:
        status_doc = yaml.safe_load(status_path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        print(f"ERROR: 无法读取 {STATUS_REL}: {exc}", file=sys.stderr)
        return 2
    components = status_doc.get("components") or {}
    seen: set[str] = set()
    for entry in ready:
        _check_entry(root, entry, components, problems, seen)

    for rel in FRONT_DOCS:
        path = root / rel
        if not path.is_file():
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if POSITIVE_RE.search(line) and not any(marker in line for marker in NEGATION_MARKERS):
                problems.append(
                    f"{rel}:{lineno} 出现未限定的生产就绪肯定表述：{line.strip()[:120]}"
                    "（未列入 production_ready 的组件只能写“B0 证据通过，不等于生产就绪”）"
                )

    if problems:
        for problem in problems:
            print("FAIL: " + problem, file=sys.stderr)
        return 1
    print(
        f"OK: PR-1 生产就绪门禁通过（production_ready={len(ready)}；"
        f"未列入组件无未限定“生产可用/可承载生产负载/生产就绪”前台表述）"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
