#!/usr/bin/env python3
"""Markdown lint 门禁范围契约校验（台账 #104 续）。

三件套分工：

- 覆盖事实源：.github/workflows/ci.yml 的 Markdown Lint 作业里每条 ``markdownlint '<glob>'`` 调用
- 账本：scripts/markdown-lint-scope.json（延期 / 排除条目 + 理由 + 账量 + 下一批）
- 口径：docs/MARKDOWN-LINT-SCOPE.md

红线（任一命中 ⇒ exit 1）：

- R1 未登记：tracked .md 既未被任何 glob 覆盖，也不在账本里
- R2 重复归属：同一文件被多条 glob 覆盖，或同时被 glob 覆盖与账本命中
- R3 账本漂移：条目 md_count 与实测不一致；排除项未命中任何 tracked .md
- R4 守卫失守：排除项的机器守卫（PR 模板 15 标题）不成立
- R5 空 glob：ci.yml 的某条 glob 未命中任何 tracked .md（拼错即静默空转）

用法：

- python3 scripts/check-markdown-lint-scope.py --self-test
- python3 scripts/check-markdown-lint-scope.py
- python3 scripts/check-markdown-lint-scope.py --report
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CI_YML = os.path.join(REPO_ROOT, ".github", "workflows", "ci.yml")
LEDGER = os.path.join(REPO_ROOT, "scripts", "markdown-lint-scope.json")

GLOB_RE = re.compile(r"markdownlint '([^']+)'")
JOB_KEY_RE = re.compile(r"^  [A-Za-z0-9_-]+:\s*$")
HEADING_RE = re.compile(r"^(#{1,6})\s")


def list_tracked_md(repo_root: str) -> list[str]:
    """tracked 的 .md 清单。

    必须用 ``-z``（NUL 分隔）：文本模式在 core.quotePath 下会把中文路径转义加引号，
    endswith('.md') 失配 ⇒ 实测漏算 164 个中文路径文件。
    """
    proc = subprocess.run(
        ["git", "-C", repo_root, "ls-tree", "-r", "--name-only", "-z", "HEAD"],
        capture_output=True,
        check=True,
    )
    paths = proc.stdout.split(b"\x00")
    return sorted(p.decode("utf-8") for p in paths if p.endswith(b".md"))


def parse_globs(ci_text: str) -> list[str]:
    """取出 Markdown Lint 作业里的 markdownlint 调用 glob。"""
    globs: list[str] = []
    in_job = False
    for line in ci_text.split("\n"):
        if JOB_KEY_RE.match(line):
            in_job = line.strip() == "markdown-lint:"
            continue
        if not in_job:
            continue
        globs.extend(GLOB_RE.findall(line))
    return globs


def scope_of(glob: str) -> str | None:
    """把 glob 归一到「范围前缀」：根目录为 ''，其余为目录前缀。

    返回 None 表示契约不认得的 glob 形态 ⇒ 判红（避免口径被静默改写）。
    """
    if glob == "*.md":
        return ""
    suffix = "/**/*.md"
    if glob.endswith(suffix):
        return glob[: -len(suffix)]
    return None


def under(path: str, scope: str) -> bool:
    if scope == "":
        return "/" not in path
    return path == scope or path.startswith(scope + "/")


def read_text(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return None


def heading_counts(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for line in text.split("\n"):
        matched = HEADING_RE.match(line)
        if matched:
            prefix = matched.group(1)
            counts[prefix] = counts.get(prefix, 0) + 1
    return counts


def evaluate(
    md_paths: list[str], scopes: list[tuple[str, str]], ledger: dict, text_reader
) -> list[tuple[str, str, str]]:
    """纯函数：给定 .md 清单 / glob 范围 / 账本，返回问题清单。

    text_reader(path) -> str | None，供守卫读文件内容（自测时注入假内容）。
    """
    problems: list[tuple[str, str, str]] = []

    scope_hits: dict[str, list[str]] = {}
    for glob, scope in scopes:
        matched = [p for p in md_paths if under(p, scope)]
        if not matched:
            problems.append(("R5_SCOPE_EMPTY", glob, "该 glob 未命中任何 tracked .md（拼写错误 ⇒ 静默空转）"))
        for path in matched:
            scope_hits.setdefault(path, []).append(glob)

    deferred = ledger.get("deferred") or []
    excluded = ledger.get("excluded") or []
    entries = [("deferred", e) for e in deferred] + [("excluded", e) for e in excluded]

    for kind, entry in entries:
        path = entry.get("path") or ""
        if not path:
            problems.append(("R3_ENTRY_INVALID", "(空 path)", "登记条目缺 path"))
            continue
        if not entry.get("reason"):
            problems.append(("R3_ENTRY_INVALID", path, "登记条目缺 reason"))
        if kind == "deferred" and not entry.get("next"):
            problems.append(("R3_ENTRY_INVALID", path, "延期条目缺 next（下一批）"))
        counted = entry.get("md_count")
        matched = [p for p in md_paths if under(p, path)]
        if not isinstance(counted, int):
            problems.append(("R3_ENTRY_INVALID", path, "登记条目缺 md_count（整数）"))
        elif counted != len(matched):
            problems.append(("R3_COUNT_DRIFT", path, "登记 md_count=%d，实测 %d" % (counted, len(matched))))
        if kind == "excluded" and not matched:
            problems.append(("R3_EXCLUDE_MISSING", path, "排除项未命中任何 tracked .md（路径已失效）"))

    entry_hits: dict[str, list[tuple[str, str]]] = {}
    for kind, entry in entries:
        path = entry.get("path") or ""
        if not path:
            continue
        for md in md_paths:
            if under(md, path):
                entry_hits.setdefault(md, []).append((kind, path))

    for md in md_paths:
        hits = scope_hits.get(md, [])
        entry_hit = entry_hits.get(md, [])
        if len(hits) > 1:
            problems.append(("R2_SCOPE_OVERLAP", md, "被多条 glob 覆盖：%s" % "、".join(hits)))
        if len(entry_hit) > 1:
            joined = "、".join("%s:%s" % (kind, p) for kind, p in entry_hit)
            problems.append(("R2_REGISTRY_OVERLAP", md, "命中多条登记：%s" % joined))
        if hits and entry_hit:
            problems.append(
                ("R2_STALE_REGISTRY", md, "已被 glob 覆盖却仍在账本里：%s" % "、".join(p for _, p in entry_hit))
            )
        if not hits and not entry_hit:
            problems.append(
                ("R1_UNREGISTERED", md, "既未被 glob 覆盖，也未登记在册（新增 .md 必须落在已纳入范围内或先登记）")
            )

    for kind, entry in entries:
        if kind != "excluded":
            continue
        guard = entry.get("guard") or {}
        wanted = guard.get("heading_counts") or {}
        path = entry.get("path") or ""
        if not wanted or not path:
            continue
        for md in md_paths:
            if not under(md, path):
                continue
            text = text_reader(md)
            if text is None:
                problems.append(("R4_GUARD_UNREADABLE", md, "守卫校验无法读取文件"))
                continue
            actual = heading_counts(text)
            for prefix, expect in wanted.items():
                got = actual.get(prefix, 0)
                if got != expect:
                    problems.append(
                        ("R4_GUARD_FAIL", md, "守卫 heading_counts[%s] 期望 %s，实测 %s" % (prefix, expect, got))
                    )
    return problems


def load_scopes(ci_text: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """返回 (可用范围列表, 不认得的 glob 列表)。"""
    scopes: list[tuple[str, str]] = []
    unknown: list[tuple[str, str]] = []
    for glob in parse_globs(ci_text):
        scope = scope_of(glob)
        if scope is None:
            unknown.append((glob, "契约只认 '*.md' 与 '<目录>/**/*.md' 两种 glob 形态"))
        else:
            scopes.append((glob, scope))
    return scopes, unknown


def check_real(repo_root: str, report: bool) -> int:
    md_paths = list_tracked_md(repo_root)
    with open(CI_YML, encoding="utf-8") as handle:
        ci_text = handle.read()
    with open(LEDGER, encoding="utf-8") as handle:
        ledger = json.load(handle)

    scopes, unknown = load_scopes(ci_text)
    problems: list[tuple[str, str, str]] = []
    for glob, why in unknown:
        problems.append(("R5_GLOB_SHAPE", glob, why))

    def text_reader(path: str) -> str | None:
        return read_text(os.path.join(repo_root, path.replace("/", os.sep)))

    problems.extend(evaluate(md_paths, scopes, ledger, text_reader))

    covered = sum(1 for p in md_paths if any(under(p, scope) for _, scope in scopes))
    deferred_paths = [e.get("path") or "" for e in (ledger.get("deferred") or [])]
    excluded_paths = [e.get("path") or "" for e in (ledger.get("excluded") or [])]
    deferred = sum(1 for p in md_paths if any(under(p, path) for path in deferred_paths))
    excluded = sum(1 for p in md_paths if any(under(p, path) for path in excluded_paths))

    if report:
        print("Markdown lint 范围账目（%s）" % repo_root)
        print("  tracked .md      : %d" % len(md_paths))
        print("  ci.yml glob 数   : %d" % len(scopes))
        print("  已纳入（覆盖）   : %d" % covered)
        print("  延期             : %d（条目 %d）" % (deferred, len(deferred_paths)))
        print("  排除             : %d（条目 %d）" % (excluded, len(excluded_paths)))
        print("  未登记（应恒为 0）: %d" % (len(md_paths) - covered - deferred - excluded))
        for entry in ledger.get("deferred") or []:
            print(
                "  [延期] %-12s md_count=%s violations=%s"
                % (entry.get("path"), entry.get("md_count"), entry.get("violations"))
            )
        for entry in ledger.get("excluded") or []:
            print(
                "  [排除] %-12s md_count=%s violations=%s"
                % (entry.get("path"), entry.get("md_count"), entry.get("violations"))
            )

    if problems:
        print("范围契约校验失败：%d 项" % len(problems))
        for code, where, why in problems:
            print("  [%s] %s —— %s" % (code, where, why))
        return 1
    print(
        "范围契约校验通过：tracked .md %d / glob %d / 已纳入 %d / 延期 %d / 排除 %d / 未登记 0"
        % (len(md_paths), len(scopes), covered, deferred, excluded)
    )
    return 0


def _ledger(md_count: int, **extra) -> dict:
    entry = {"path": extra.pop("path"), "md_count": md_count, "reason": "自测夹具"}
    entry.update(extra)
    return entry


def run_self_test() -> int:
    """合成正反例：证明红线抓得住、正常态不误报。

    夹具遵守一条刻意口径：**排除项必须落在所有 glob 之外**（否则排除就是假豁免，
    R2 会当场判重）——所以排除项的夹具文件放在 other/ 下，不在根目录与 docs/ 下。
    """
    files = {
        "README.md": "# 根文档\n",
        "docs/a.md": "# 文档\n",
        "docs/sub/b.md": "# 子文档\n",
        "design/c.md": "# 设计\n",
        "other/tmpl.md": "## 标题一\n## 标题二\n",
    }
    base_scopes = [("*.md", ""), ("docs/**/*.md", "docs")]
    base_ledger = {
        "deferred": [_ledger(1, path="design", next="下一批")],
        "excluded": [],
    }
    cases: list[tuple[str, set[str], list[tuple[str, str, str]]]] = []

    def run(md_paths, scopes, ledger):
        return evaluate(md_paths, scopes, ledger, lambda p: files.get(p))

    def codes(problems):
        return {p[0] for p in problems}

    problems = run(["README.md", "docs/a.md", "design/c.md"], base_scopes, base_ledger)
    cases.append(("正例：全部在册", set(), problems))

    # 落在「既没被 glob 覆盖、也没登记」的目录 ⇒ R1
    problems = run(["README.md", "docs/a.md", "design/c.md", "other/x.md"], base_scopes, base_ledger)
    cases.append(("反例 R1：新增 .md 未登记", {"R1_UNREGISTERED"}, problems))

    scopes = base_scopes + [("docs/sub/**/*.md", "docs/sub")]
    problems = run(["README.md", "docs/a.md", "docs/sub/b.md", "design/c.md"], scopes, base_ledger)
    cases.append(("反例 R2：glob 重叠", {"R2_SCOPE_OVERLAP"}, problems))

    ledger = {
        "deferred": [_ledger(1, path="design", next="下一批"), _ledger(1, path="docs", next="下一批")],
        "excluded": [],
    }
    problems = run(["README.md", "docs/a.md", "design/c.md"], base_scopes, ledger)
    cases.append(("反例 R2：已覆盖却在账本里", {"R2_STALE_REGISTRY"}, problems))

    ledger = {
        "deferred": [_ledger(7, path="design", next="下一批")],
        "excluded": [],
    }
    problems = run(["README.md", "docs/a.md", "design/c.md"], base_scopes, ledger)
    cases.append(("反例 R3：md_count 漂移", {"R3_COUNT_DRIFT"}, problems))

    ledger = {
        "deferred": [_ledger(1, path="design", next="下一批")],
        "excluded": [_ledger(1, path="other/tmpl.md", guard={"heading_counts": {"##": 13, "###": 2}})],
    }
    problems = run(["README.md", "docs/a.md", "design/c.md", "other/tmpl.md"], base_scopes, ledger)
    cases.append(("反例 R4：守卫失守", {"R4_GUARD_FAIL"}, problems))

    ledger = {
        "deferred": [_ledger(1, path="design", next="下一批")],
        "excluded": [_ledger(0, path="nope/x.md")],
    }
    problems = run(["README.md", "docs/a.md", "design/c.md"], base_scopes, ledger)
    cases.append(("反例 R3：排除项路径失效", {"R3_EXCLUDE_MISSING"}, problems))

    scopes = base_scopes + [("empty/**/*.md", "empty")]
    problems = run(["README.md", "docs/a.md", "design/c.md"], scopes, base_ledger)
    cases.append(("反例 R5：空 glob", {"R5_SCOPE_EMPTY"}, problems))

    failures = 0
    for name, expected, got in cases:
        actual = codes(got)
        ok = actual == expected
        print(
            "  %s %s（期望 %s，实得 %s）"
            % ("PASS" if ok else "FAIL", name, sorted(expected) or "无", sorted(actual) or "无")
        )
        if not ok:
            failures += 1
            for item in got:
                print("        %s %s %s" % item)
    if failures:
        print("自测失败：%d 例" % failures)
        return 1
    print("自测全绿：%d 例" % len(cases))
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Markdown lint 门禁范围契约校验")
    parser.add_argument("--self-test", action="store_true", help="跑合成正反例自测")
    parser.add_argument("--report", action="store_true", help="打印范围账目分布")
    args = parser.parse_args(argv)
    if args.self_test:
        return run_self_test()
    return check_real(REPO_ROOT, args.report)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
