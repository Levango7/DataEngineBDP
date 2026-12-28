#!/usr/bin/env python3
"""维护模式边界门禁（B-25，2026-12-28）。

维护模式（README 顶部）：「冻结发版，允许纵深修」。本脚本把边界落成两个可执行检查：

  1. 表面积预算：status_components / status_planned / charts / compose_services /
     workflows 五个计数相对 docs/surface-budget.json 只降不升。增长必须登记
     surface_exceptions（ADR 文件存在 + approved_max + expires >= 今天 + reason）；
     baseline 文件自身被提高时（相对 git base 提交），同样必须有有效 ADR 例外。
  2. feat 归类：当提供 base..head 提交范围时，每个 conventional `feat` 提交必须包含
     维护模式 §2.2 的归类标记：
         按《维护模式口径说明》§2.2 归类为能力缺口修补
     没有 base 时不猜范围（例如本地直接跑、schedule/workflow_dispatch），只校验表面积；
     CI 的 push/pull_request 会传入 base/head。

边界（不夸大机器能力）：
  - 本脚本不能证明一个 feat 提交「真的」只是能力缺口修补；它只能要求声明，
    并阻止表面积在没有 ADR 例外的情况下增长。语义审查仍由 PR reviewer 负责。
  - `fix` / `docs` 等类型但实质新增能力的情况不在 feat 归类检查内，仍由表面预算
    与 reviewer 约束；不能把本门禁当作语义审查替代。

用法：
    python3 scripts/check-maintenance-boundary.py
    python3 scripts/check-maintenance-boundary.py --print
    python3 scripts/check-maintenance-boundary.py --base-sha <sha> --head-sha HEAD
    python3 scripts/check-maintenance-boundary.py --today 2027-01-01   # 本地验到期规则
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("ERROR: 需要 PyYAML（pip install pyyaml）", file=sys.stderr)
    sys.exit(2)

REPO_ROOT = Path(__file__).resolve().parents[1]
BASELINE_REL = "docs/surface-budget.json"
MARKER = "按《维护模式口径说明》§2.2 归类为能力缺口修补"
SURFACES = ("status_components", "status_planned", "charts", "compose_services", "workflows")
FEAT_RE = re.compile(r"^feat(?:\([^)\n]+\))?!?\s*[:：]")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=root, text=True, capture_output=True, encoding="utf-8", errors="replace"
    )


def count_surfaces(root: Path) -> dict[str, int]:
    """按固定口径从仓库事实源计算表面积，不信任手写计数。"""
    status_path = root / "STATUS.yaml"
    if not status_path.is_file():
        raise FileNotFoundError(f"缺少 {status_path}")
    doc = yaml.safe_load(status_path.read_text(encoding="utf-8")) or {}
    components = doc.get("components") or {}
    planned = doc.get("planned") or {}
    if not isinstance(components, dict) or not isinstance(planned, dict):
        raise ValueError("STATUS.yaml 的 components/planned 必须是 mapping")

    charts_dir = root / "design" / "deploy" / "charts"
    charts = sum(1 for p in charts_dir.glob("*/Chart.yaml") if p.is_file())

    compose_path = root / "tests" / "integration" / "docker-compose.yml"
    compose = yaml.safe_load(compose_path.read_text(encoding="utf-8")) or {}
    compose_services = len(compose.get("services") or {})

    wf_dir = root / ".github" / "workflows"
    workflows = len(
        {p.name for p in wf_dir.glob("*.yml") if p.is_file()}
        | {p.name for p in wf_dir.glob("*.yaml") if p.is_file()}
    )
    return {
        "status_components": len(components),
        "status_planned": len(planned),
        "charts": charts,
        "compose_services": compose_services,
        "workflows": workflows,
    }


def _parse_date(value: object) -> date | None:
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _load_baseline(root: Path, today: date, problems: list[str]) -> tuple[dict, list[dict]]:
    path = root / BASELINE_REL
    if not path.is_file():
        problems.append(f"缺少 {BASELINE_REL}")
        return {}, []
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        problems.append(f"无法解析 {BASELINE_REL}: {exc}")
        return {}, []
    baseline = doc.get("surfaces")
    if not isinstance(baseline, dict):
        problems.append(f"{BASELINE_REL} 缺少 surfaces mapping")
        baseline = {}
    else:
        for key in SURFACES:
            value = baseline.get(key)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                problems.append(f"{BASELINE_REL} surfaces.{key} 必须是非负整数，实际 {value!r}")
    exceptions = doc.get("surface_exceptions") or []
    if not isinstance(exceptions, list):
        problems.append(f"{BASELINE_REL} surface_exceptions 必须是数组")
        exceptions = []
    valid: list[dict] = []
    for index, exc in enumerate(exceptions):
        label = f"surface_exceptions[{index}]"
        if not isinstance(exc, dict):
            problems.append(f"{label} 必须是对象")
            continue
        surface = exc.get("surface")
        if surface not in SURFACES:
            problems.append(f"{label}.surface 非法：{surface!r}")
            continue
        approved_max = exc.get("approved_max")
        if not isinstance(approved_max, int) or isinstance(approved_max, bool):
            problems.append(f"{label}.approved_max 必须是整数")
            continue
        adr = exc.get("adr")
        adr_ok = isinstance(adr, str) and adr.startswith("docs/") and adr.endswith(".md") and (root / adr).is_file()
        if not adr_ok:
            problems.append(f"{label}.adr 必须是存在的 docs/**/*.md 文件（ADR），实际 {adr!r}")
        expires = _parse_date(exc.get("expires"))
        if expires is None:
            problems.append(f"{label}.expires 不是 YYYY-MM-DD：{exc.get('expires')!r}")
        elif expires < today:
            problems.append(f"{label} 已于 {exc.get('expires')} 过期（今天 {today.isoformat()}）→ 续期需重新评审或删除例外")
        if not isinstance(exc.get("reason"), str) or not exc["reason"].strip():
            problems.append(f"{label}.reason 不能为空")
        if adr_ok and expires is not None and expires >= today and isinstance(approved_max, int):
            valid.append(exc)
    return baseline, valid


def check_surfaces(
    root: Path, baseline: dict, valid_exceptions: list[dict], current: dict[str, int], problems: list[str]
) -> list[str]:
    notes: list[str] = []
    for key in SURFACES:
        base = baseline.get(key)
        if not isinstance(base, int) or isinstance(base, bool):
            continue
        actual = current[key]
        if actual > base:
            allowed = max([base] + [e["approved_max"] for e in valid_exceptions if e["surface"] == key])
            if actual > allowed:
                problems.append(
                    f"表面积 {key} 实际 {actual} > 预算 {base} 且无有效 ADR 例外覆盖到 {actual}（当前允许 max={allowed}）"
                )
            else:
                notes.append(
                    f"表面积 {key} 实际 {actual} > 基线 {base}，由 ADR 例外覆盖（approved_max={allowed}）"
                )
        elif actual < base:
            notes.append(f"表面积 {key} 实际 {actual} < 基线 {base}（只降不升：可随后收紧 baseline）")
    return notes


def check_baseline_raise_from_git(
    root: Path, base_sha: str, baseline: dict, valid_exceptions: list[dict], problems: list[str]
) -> list[str]:
    """防止直接改 baseline 绕过：相对 base 提交的 baseline 若变高，必须有有效 ADR 例外。"""
    notes: list[str] = []
    if not base_sha or set(base_sha) <= {"0"}:
        return notes
    if _git(root, "cat-file", "-e", f"{base_sha}^{{commit}}").returncode != 0:
        return notes
    res = _git(root, "show", f"{base_sha}:{BASELINE_REL}")
    if res.returncode != 0:
        notes.append("baseline 在 base 提交中不存在（首次引入），跳过 baseline 增幅校验")
        return notes
    try:
        old_surfaces = (json.loads(res.stdout) or {}).get("surfaces") or {}
    except ValueError:
        notes.append("base 提交中的 baseline 无法解析，跳过 baseline 增幅校验")
        return notes
    for key in SURFACES:
        old = old_surfaces.get(key)
        new = baseline.get(key)
        if isinstance(old, int) and isinstance(new, int) and new > old:
            covers = any(e["surface"] == key and e["approved_max"] >= new for e in valid_exceptions)
            if not covers:
                problems.append(
                    f"baseline.{key} 从 {old} 提高到 {new}，但没有有效 ADR 例外覆盖到 {new}（不能只改基线绕过）"
                )
            else:
                notes.append(f"baseline.{key} 从 {old} 提高到 {new}，由有效 ADR 例外覆盖")
    return notes


def check_feat_commits(
    root: Path, base_sha: str, head_sha: str, event_name: str, problems: list[str]
) -> list[str]:
    notes: list[str] = []
    if os.environ.get("GITHUB_REF_TYPE", "") == "tag":
        notes.append("tag push：不检查 feat 归类（tag 可能重指旧历史），仍检查表面积预算")
        return notes
    if not base_sha:
        notes.append("未提供 base（本地/定时/手动运行），跳过 commit 归类检查；CI 的 push/PR 会传入 base")
        return notes
    if set(base_sha) <= {"0"}:
        notes.append("base 为全零（新分支首发），跳过 commit 归类检查")
        return notes
    if _git(root, "cat-file", "-e", f"{base_sha}^{{commit}}").returncode != 0:
        problems.append(f"base commit 不可用：{base_sha}（无法做 feat 归类检查；应 fetch-depth: 0）")
        return notes
    if _git(root, "cat-file", "-e", f"{head_sha}^{{commit}}").returncode != 0:
        problems.append(f"head commit 不可用：{head_sha}")
        return notes
    res = _git(root, "rev-list", f"{base_sha}..{head_sha}")
    if res.returncode != 0:
        problems.append(f"git rev-list {base_sha[:12]}..{head_sha[:12]} 失败：{res.stderr.strip()[:200]}")
        return notes
    commits = [line for line in res.stdout.splitlines() if line.strip()]
    for sha in commits:
        show = _git(root, "show", "-s", "--format=%B", sha)
        if show.returncode != 0:
            problems.append(f"无法读取提交 {sha[:12]} 的消息")
            continue
        message = show.stdout
        subject = message.splitlines()[0] if message.splitlines() else ""
        if FEAT_RE.match(subject) and MARKER not in message:
            problems.append(
                f"提交 {sha[:12]} 是 feat 但缺少维护模式归类标记：{subject[:100]}；"
                f"如需归类为能力缺口修补，提交信息必须包含『{MARKER}』"
            )
    notes.append(f"feat 归类检查：{len(commits)} 个提交（base={base_sha[:12]}, head={head_sha[:12]}, event={event_name or 'local'}）")
    return notes


def main() -> int:
    parser = argparse.ArgumentParser(description="维护模式边界：表面积预算 + feat 归类")
    parser.add_argument("--root", default=str(REPO_ROOT), help="仓库根（默认本仓库）")
    parser.add_argument("--base-sha", default=None, help="比较基线提交（默认读 MAINTENANCE_BASE_SHA）")
    parser.add_argument("--head-sha", default=None, help="比较头提交（默认读 MAINTENANCE_HEAD_SHA 或 HEAD）")
    parser.add_argument("--today", default=None, help="YYYY-MM-DD，本地验证例外到期规则")
    parser.add_argument("--print", dest="print_only", action="store_true", help="打印当前表面积计数")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    try:
        today = date.today() if args.today is None else date.fromisoformat(args.today)
    except ValueError:
        print(f"ERROR: --today 非法：{args.today!r}", file=sys.stderr)
        return 2
    base_sha = args.base_sha if args.base_sha is not None else os.environ.get("MAINTENANCE_BASE_SHA", "")
    head_sha = (
        args.head_sha
        if args.head_sha is not None
        else os.environ.get("MAINTENANCE_HEAD_SHA") or os.environ.get("GITHUB_SHA") or "HEAD"
    )
    event_name = os.environ.get("GITHUB_EVENT_NAME", "")

    problems: list[str] = []
    notes: list[str] = []
    try:
        current = count_surfaces(root)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        print(f"ERROR: 无法计算表面积：{exc}", file=sys.stderr)
        return 2
    if args.print_only:
        print(json.dumps(current, ensure_ascii=False, sort_keys=True))
        return 0

    baseline, valid_exceptions = _load_baseline(root, today, problems)
    notes += check_surfaces(root, baseline, valid_exceptions, current, problems)
    notes += check_baseline_raise_from_git(root, base_sha, baseline, valid_exceptions, problems)
    notes += check_feat_commits(root, base_sha, head_sha, event_name, problems)

    if problems:
        for problem in problems:
            print("FAIL: " + problem, file=sys.stderr)
        return 1
    for note in notes:
        print("NOTE: " + note)
    print(
        "OK: 维护边界通过（"
        + ", ".join(f"{k}={v}" for k, v in current.items())
        + "）；无未授权表面积增长，feat 归类检查通过"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
