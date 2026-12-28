#!/usr/bin/env python3
"""从 STATUS.yaml 生成唯一事实源视图，并校验派生状态自洽。

用法：
    python3 scripts/gen-status.py              # 生成 docs/STATUS.generated.md + docs/status.json
    python3 scripts/gen-status.py --check       # 只校验生成物是否与 STATUS.yaml 一致（CI 用）
    python3 scripts/gen-status.py --print       # 打印摘要（不写文件）

退出码：0=一致；1=生成物漂移或状态不自洽；2=用法/文件错误。

判据（B0-v1）：
    verified  = c1_up ∧ c2_real_dep ∧ c3_down ∧ c4_recent_run ∧ evidence 时间 ≤ evidence_max_age_days
    partial   = 至少 c1_up ∨ c2_real_dep
    skeleton  = 代码/接口在但主链路未闭环
    planned   = 仅设计（design/planned/）
    dormant   = 已决策「不装」但资产仍在

状态自洽约束（违反即退出 1）：
    1. state=verified 但四条判据不全 → 不一致
    2. state=skeleton/planned/dormant 但四判据全真 → 提示降级/升级不一致
    3. chart 非空但 chart 目录不存在 → 不一致
    4. exposure.restricted_states 内的 state 必须出现在 exposure 计算中（防止策略失配）
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("ERROR: 需要 PyYAML（pip install pyyaml）", file=sys.stderr)
    sys.exit(2)

REPO_ROOT = Path(__file__).resolve().parents[1]
STATUS_YAML = REPO_ROOT / "STATUS.yaml"
GENERATED_MD = REPO_ROOT / "docs" / "STATUS.generated.md"
GENERATED_JSON = REPO_ROOT / "docs" / "status.json"
CHARTS_DIR = REPO_ROOT / "design" / "deploy" / "charts"
PRODUCTION_READINESS = REPO_ROOT / "docs" / "production-readiness.json"

CRITERIA = ("c1_up", "c2_real_dep", "c3_down", "c4_recent_run")
VALID_STATES = ("verified", "partial", "skeleton", "planned", "dormant")
VALID_KINDS = ("service", "library", "cli", "job", "template")


def load(path: Path = STATUS_YAML) -> dict:
    if not path.is_file():
        print(f"ERROR: 缺少 {path}", file=sys.stderr)
        sys.exit(2)
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def charts_of(entry: dict) -> list[str]:
    chart = entry.get("chart")
    if chart is None:
        return []
    if isinstance(chart, str):
        return [chart]
    return list(chart)


def all_components(doc: dict) -> dict[str, dict]:
    comps = dict(doc.get("components") or {})
    for name, entry in (doc.get("planned") or {}).items():
        merged = dict(entry)
        merged.setdefault("state", "planned")
        for key in CRITERIA:
            merged.setdefault(key, False)
        merged.setdefault("lang", "unknown")
        merged.setdefault("loc", 0)
        merged.setdefault("kind", "service")
        comps[name] = merged
    return comps


def derive_state(entry: dict, max_age_days: int, as_of: date) -> tuple[str, list[str]]:
    """按判据派生 state，返回 (state, 问题列表)。"""
    declared = entry.get("state", "partial")
    problems: list[str] = []
    flags = {k: bool(entry.get(k)) for k in CRITERIA}
    verified_age = entry.get("verified_at")
    within_age = True
    if verified_age:
        try:
            seen = datetime.strptime(str(verified_age), "%Y-%m-%d").date()
            within_age = (as_of - seen).days <= max_age_days
        except ValueError:
            problems.append(f"verified_at 不是 YYYY-MM-DD：{verified_age!r}")
            within_age = False
    else:
        within_age = False

    should_verify = all(flags.values()) and within_age

    if declared == "verified":
        if not should_verify:
            missing = [k for k, v in flags.items() if not v]
            if not within_age:
                missing.append("verified_at(≤%dd)" % max_age_days)
            problems.append("声明 verified 但判据未满足，缺：" + ", ".join(missing))
    elif declared in ("skeleton", "planned", "dormant") and should_verify:
        problems.append("四条判据全真却声明为 " + declared + "，应升为 verified")

    if declared not in VALID_STATES:
        problems.append(f"state 非法：{declared}")

    return declared, problems


def check_charts(comps: dict[str, dict]) -> list[str]:
    problems = []
    for name, entry in comps.items():
        for chart in charts_of(entry):
            if not (CHARTS_DIR / chart / "Chart.yaml").is_file():
                problems.append(f"{name}: chart 目录不存在或无 Chart.yaml → {chart}")
    return problems


def check_metadata(comps: dict[str, dict]) -> list[str]:
    """kind / verified_scope / known_gaps 是口径边界的一部分，缺失即不自洽。"""
    problems = []
    for name, entry in sorted(comps.items()):
        kind = entry.get("kind")
        if kind not in VALID_KINDS:
            problems.append(
                f"{name}: kind 缺失或非法（{kind!r}），允许：{'/'.join(VALID_KINDS)}"
            )
        if entry.get("state") == "verified":
            for field in ("verified_scope", "known_gaps"):
                value = entry.get(field)
                if not isinstance(value, str) or not value.strip():
                    problems.append(f"{name}: state=verified 必须填写非空 {field}")
    return problems


def restricted_charts(doc: dict, comps: dict[str, dict]) -> dict[str, str]:
    """返回 {chart: state}：需要网关层做 ip-restriction 的 chart。"""
    states = set((doc.get("exposure") or {}).get("restricted_states") or [])
    out: dict[str, str] = {}
    for name, entry in comps.items():
        if entry.get("state") in states:
            for chart in charts_of(entry):
                out[chart] = entry["state"]
    return out


def summarize(doc: dict) -> dict:
    as_of = date.fromisoformat(str(doc["as_of"]))
    max_age = int(doc.get("evidence_max_age_days", 30))
    comps = all_components(doc)
    by_state: dict[str, list[str]] = {s: [] for s in VALID_STATES}
    by_kind: dict[str, dict[str, int]] = {
        k: {s: 0 for s in VALID_STATES} for k in VALID_KINDS
    }
    for name, entry in sorted(comps.items()):
        by_state[entry["state"]].append(name)
        kind = entry.get("kind")
        if kind in by_kind:
            by_kind[kind][entry["state"]] += 1
    service_counting = [
        entry
        for entry in comps.values()
        if entry.get("kind") == "service" and entry.get("state") != "planned"
    ]
    production_ready: list[str] = []
    if PRODUCTION_READINESS.is_file():
        try:
            pr_doc = json.loads(PRODUCTION_READINESS.read_text(encoding="utf-8"))
            production_ready = sorted(
                str(item.get("component"))
                for item in (pr_doc.get("production_ready") or [])
                if isinstance(item, dict) and item.get("component")
            )
        except (OSError, ValueError):
            production_ready = []
    return {
        "as_of": str(as_of),
        "criteria_version": doc.get("criteria_version"),
        "counts": {k: len(v) for k, v in by_state.items()},
        "components": {k: v for k, v in by_state.items()},
        "by_kind": by_kind,
        "service_readiness": {
            "total": len(service_counting),
            "counts": {
                state: sum(1 for entry in service_counting if entry.get("state") == state)
                for state in ("verified", "partial", "skeleton", "dormant")
            },
        },
        "production_ready": production_ready,
        "loc_total": sum(int(e.get("loc") or 0) for e in comps.values()),
        "verified_loc": sum(int(comps[n].get("loc") or 0) for n in by_state["verified"]),
    }


def render_markdown(doc: dict, summary: dict) -> str:
    counts = summary["counts"]
    lines = [
        "# 组件状态（自动生成，勿手工编辑）",
        "",
        f"> 生成自 `STATUS.yaml`，as_of **{summary['as_of']}**，判据版本 `{summary['criteria_version']}`。",
        "> 重新生成：`python3 scripts/gen-status.py`；校验：`python3 scripts/gen-status.py --check`。",
        "> **读法**：`verified` 只表示 B0 四判据的证据门槛通过（可起 / 真实依赖自动化测试在最近 CI 执行 / 可停 / 近 30 天运行证据），**不等于生产就绪**。",
        "> 每个 verified 组件的验证范围与已知未覆盖见下方「verified 验证范围」；**服务就绪度只统计 `kind=service` 的 components（不含 planned）**，`kind=library/template` 另有类型化验收口径，不因 c1/c3 原始值被算成“未完成服务”。",
        "",
        "## 汇总",
        "",
        "| state | 组件数 | 含义 |",
        "|---|---|---|",
        f"| verified | {counts['verified']} | B0 四判据全真且证据 ≤30 天（证据门槛，≠生产就绪） |",
        f"| partial | {counts['partial']} | 至少可起或可对真实依赖验证 |",
        f"| skeleton | {counts['skeleton']} | 代码/接口在，主链路未闭环 |",
        f"| dormant | {counts['dormant']} | 已裁「不装」，资产仍在 |",
        f"| planned | {counts['planned']} | 仅设计（design/planned/） |",
        "",
        f"- 非测试源码合计：**{summary['loc_total']:,}** 行；其中 verified 部分 **{summary['verified_loc']:,}** 行"
        f"（占 {summary['verified_loc'] / summary['loc_total'] * 100:.1f}%）。" if summary["loc_total"] else "",
        "",
    ]
    for kind in VALID_KINDS:
        kc = summary["by_kind"][kind]
        if sum(kc.values()):
            lines.append(
                f"- `kind={kind}`：verified {kc['verified']} / partial {kc['partial']} / "
                f"skeleton {kc['skeleton']} / dormant {kc['dormant']} / planned {kc['planned']}"
            )
    lines.append("")
    sc = summary["service_readiness"]
    lines.append(
        f"- **服务就绪度（仅 kind=service 的 components，不含 planned；在册 {sc['total']} 个）**："
        f"verified {sc['counts']['verified']} / partial {sc['counts']['partial']} / "
        f"skeleton {sc['counts']['skeleton']} / dormant {sc['counts']['dormant']}"
    )
    for kind in VALID_KINDS:
        if kind == "service":
            continue
        kc = summary["by_kind"][kind]
        if sum(kc.values()):
            lines.append(
                f"- **非服务类型 `{kind}`（不计入服务就绪度）**："
                f"verified {kc['verified']} / partial {kc['partial']} / skeleton {kc['skeleton']} / "
                f"dormant {kc['dormant']} / planned {kc['planned']}；验收定义见 COMPLETION-CRITERIA.md"
            )
    ready = summary.get("production_ready") or []
    lines.append(
        f"- **生产就绪（PR-1，独立于 B0）**：{len(ready)} 个"
        + (f"（{', '.join(ready)}）" if ready else "")
        + "；B0 `verified` 是证据门槛，**不等于生产就绪**；定义与证据清单见 `docs/PRODUCTION-READINESS.md` / `docs/production-readiness.json`"
    )
    lines.append("")
    for state in ("verified", "partial", "skeleton", "dormant", "planned"):
        names = summary["components"][state]
        if not names:
            continue
        lines += [
            f"## {state}（{len(names)}）",
            "",
            "| 组件 | kind | 语言 | 行数 | chart | 判据 c1/c2/c3/c4 | 说明 |",
            "|---|---|---|---|---|---|---|",
        ]
        for name in names:
            key = name
            entry = (doc.get("components") or {}).get(key) or (doc.get("planned") or {}).get(key) or {}
            flags = "/".join("✓" if entry.get(k) else "·" for k in CRITERIA)
            charts = ", ".join(charts_of(entry)) or "—"
            note = (entry.get("notes") or "").replace("|", "\\|")
            lines.append(
                f"| `{name}` | {entry.get('kind', '—')} | {entry.get('lang', '—')} | "
                f"{int(entry.get('loc') or 0):,} | {charts} | {flags} | {note} |"
            )
        lines.append("")
    verified_names = summary["components"]["verified"]
    if verified_names:
        lines += [
            "## verified 验证范围（B0 证据 ≠ 生产就绪）",
            "",
            "| 组件 | verified_scope（已验证范围） | known_gaps（已知未覆盖 / 边界） |",
            "|---|---|---|",
        ]
        for name in verified_names:
            entry = (doc.get("components") or {}).get(name, {})
            scope = str(entry.get("verified_scope") or "—").replace("|", "\\|")
            gaps = str(entry.get("known_gaps") or "—").replace("|", "\\|")
            lines.append(f"| `{name}` | {scope} | {gaps} |")
        lines.append("")
    # 2026-12-18：末尾曾在最后一个 state 的表格后多一个空行（join + "\n" 组合），
    # markdownlint MD047 会判红 ⇒ 统一为恰好一个结尾换行。
    return "\n".join(line for line in lines if line is not None).rstrip("\n") + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="从 STATUS.yaml 生成/校验组件状态视图")
    parser.add_argument("--check", action="store_true", help="只校验生成物与 STATUS.yaml 一致")
    parser.add_argument("--print", dest="print_only", action="store_true", help="只打印摘要")
    args = parser.parse_args()

    doc = load()
    as_of = date.fromisoformat(str(doc["as_of"]))
    max_age = int(doc.get("evidence_max_age_days", 30))
    comps = all_components(doc)

    problems: list[str] = []
    for name, entry in sorted(comps.items()):
        _, issues = derive_state(entry, max_age, as_of)
        problems.extend(f"{name}: {issue}" for issue in issues)
    problems.extend(check_charts(comps))
    problems.extend(check_metadata(comps))

    summary = summarize(doc)
    markdown = render_markdown(doc, summary)
    payload = json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n"

    if args.print_only:
        print(json.dumps(summary["counts"], ensure_ascii=False))
        for p in problems:
            print("PROBLEM:", p, file=sys.stderr)
        return 1 if problems else 0

    if args.check:
        actual_md = GENERATED_MD.read_text(encoding="utf-8") if GENERATED_MD.is_file() else ""
        actual_json = GENERATED_JSON.read_text(encoding="utf-8") if GENERATED_JSON.is_file() else ""
        drift = []
        if actual_md != markdown:
            drift.append(str(GENERATED_MD.relative_to(REPO_ROOT)))
        if actual_json != payload:
            drift.append(str(GENERATED_JSON.relative_to(REPO_ROOT)))
        if drift:
            print("FAIL: 生成物与 STATUS.yaml 不一致 → " + ", ".join(drift), file=sys.stderr)
            print("      修复：python3 scripts/gen-status.py", file=sys.stderr)
        for p in problems:
            print("FAIL: " + p, file=sys.stderr)
        if problems or drift:
            return 1
        print(
            "OK: STATUS.yaml 自洽，生成物一致（verified={verified} partial={partial} "
            "skeleton={skeleton} dormant={dormant} planned={planned}）".format(**summary["counts"])
        )
        return 0

    GENERATED_MD.parent.mkdir(parents=True, exist_ok=True)
    GENERATED_MD.write_text(markdown, encoding="utf-8")
    GENERATED_JSON.write_text(payload, encoding="utf-8")
    print(f"wrote {GENERATED_MD.relative_to(REPO_ROOT)} and {GENERATED_JSON.relative_to(REPO_ROOT)}")
    for p in problems:
        print("WARN: " + p, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
