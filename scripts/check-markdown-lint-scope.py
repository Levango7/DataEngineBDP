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
- R6 globstar 缺失：Markdown Lint 作业里含 ``**`` 的判空守卫，其所在 step 的 shell 块内
  未先 ``shopt -s globstar``（globstar 关闭时 ``**`` 只匹配一层 ⇒ 判空可能命中 0 ⇒ 静默空转，
  PR #949 同型；此前这条只写在文档里，机器不查）
- R7 守卫与 lint 不同源：同一 shell 块内，判空守卫的 glob 与紧随其后的 ``markdownlint`` 调用
  的 glob 不一致（守卫判空按 A、实际 lint 按 B ⇒ A 命中 0 时该目录被静默跳过）
- R8 台账编号不唯一：台账 docs/KNOWN-FAILURES.md 的 §六 区间内，同一行编号出现于多行
  （编号必须唯一 ⇒ 续段应并入同一行，不得复制整行；此前无任何机器红线覆盖此约束）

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
KNOWN_FAILURES = os.path.join(REPO_ROOT, "docs", "KNOWN-FAILURES.md")
# 2026-12-18：B1 批次把 KNOWN_FAILURES 降级为索引（没有 §六 编号表），
# 历史正文保留在归档；R8 在索引中找不到 §六 时回退读这一份。
KNOWN_FAILURES_ARCHIVE = os.path.join(
    REPO_ROOT, "docs", "ledger", "archive", "2026-12-KNOWN-FAILURES-full.md"
)

GLOB_RE = re.compile(r"markdownlint '([^']+)'")
JOB_KEY_RE = re.compile(r"^  [A-Za-z0-9_-]+:\s*$")
HEADING_RE = re.compile(r"^(#{1,6})\s")
STEP_KEY_RE = re.compile(r"^      - ")
GLOBSTAR_RE = re.compile(r"^\s*shopt\s+-s\s+globstar\b")
RUN_KEY_RE = re.compile(r"^\s*run:")
GUARD_RE = re.compile(r"if\s+compgen\s+-G\s+\"([^\"]+)\"")

# R8：台账 §六 的区间与数据行首格编号。
# 区间＝「## 六、」标题行到下一个「## 」标题行之前；数据行首格取「竖线 + 可选空白 +
# 数字 + 可选小写字母 + 可选空白 + 竖线」。
# 这里用宽容（\s*）而非严格单空格：双空格形态真实发生过（§六 第 74 行曾多一个空格，
# 致台账自带复算命令少算 1 行），严格口径会把这类行整个漏掉 ⇒ 重复编号可从缝隙逃逸。
LEDGER_SECTION_HEADING = "## 六、"
SECTION6_ROW_RE = re.compile(r"^\|\s*([0-9]+[a-z]?)\s*\|")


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


def _markdown_lint_blocks(ci_text: str) -> list[list[tuple[int, str]]]:
    """取出 Markdown Lint 作业内的全部 shell 块（每个 ``run:`` 键 + 其缩进正文各算一块）。

    R6 / R7 共用同一口径：GitHub Actions 的每个 ``run:`` 都是独立 shell 进程。
    """
    lines = ci_text.split("\n")
    job_lines: list[tuple[int, str]] = []
    in_job = False
    for index, line in enumerate(lines):
        if JOB_KEY_RE.match(line):
            in_job = line.strip() == "markdown-lint:"
            continue
        if in_job:
            job_lines.append((index + 1, line))

    steps: list[list[tuple[int, str]]] = []
    current: list[tuple[int, str]] | None = None
    for item in job_lines:
        if STEP_KEY_RE.match(item[1]):
            current = [item]
            steps.append(current)
        elif current is not None:
            current.append(item)

    blocks: list[list[tuple[int, str]]] = []
    for step in steps:
        blocks.extend(_shell_blocks(step))
    return blocks


def find_globstar_violations(ci_text: str) -> list[tuple[str, str, str]]:
    """R6：Markdown Lint 作业内含 ``**`` 的判空守卫，其所在 shell 块必须先开 globstar。

    GitHub Actions 的每个 ``run:`` 都是独立 shell 进程 ⇒ 上一 ``run:`` 块（或上一 step）
    的 ``shopt -s globstar`` 不会传递 ⇒ globstar 必须与守卫同属一个 ``run:`` 块、
    且出现在守卫之前。缺任一条件 ⇒ ``**`` 只匹配一层 ⇒ 判空可能命中 0
    ⇒ 恒走 else 分支空转（PR #949 同型失效）。

    根目录守卫 ``*.md`` 不含 ``**`` ⇒ 不在本红线范围内（单层匹配本就是它的语义）。
    """
    violations: list[tuple[str, str, str]] = []
    for block in _markdown_lint_blocks(ci_text):
        globstar_at: int | None = None
        for line_no, line in block:
            if GLOBSTAR_RE.match(line):
                if globstar_at is None:
                    globstar_at = line_no
                continue
            matched = GUARD_RE.search(line)
            if not matched:
                continue
            glob = matched.group(1)
            if "**" not in glob:
                continue
            # globstar_at 只记录本块内、守卫之前出现过的 shopt 行 ⇒
            # 为 None 即表示守卫之前没开 globstar（写在守卫之后同样无效）。
            if globstar_at is None:
                violations.append(
                    (
                        "R6_GLOBSTAR_MISSING",
                        "ci.yml:%d" % line_no,
                        "判空守卫 glob=%s 所在 shell 块未先执行 shopt -s globstar"
                        "（globstar 关闭时 ** 只匹配一层 ⇒ 判空可能命中 0 ⇒ 静默空转）" % glob,
                    )
                )
    return violations


def find_guard_lint_mismatches(ci_text: str) -> list[tuple[str, str, str]]:
    """R7：判空守卫的 glob 必须与同块紧随其后的 ``markdownlint`` 调用一致。

    守卫与 lint 不同源时：守卫按 A 判空、实际 lint 按 B ⇒ A 命中 0 时该步恒走 else 分支
    （只 ``echo "::warning::…跳过"``，不 fail）⇒ 目录被静默跳过，机器却全绿。

    判定粒度与 R6 同口径 = shell 块：守卫与 lint 调用必须同属一个 ``run:`` 块才配对
    （GitHub Actions 每个 ``run:`` 都是独立进程，跨块引用不成立）。
    """
    violations: list[tuple[str, str, str]] = []
    for block in _markdown_lint_blocks(ci_text):
        guards: list[tuple[int, str]] = []
        lints: list[tuple[int, str]] = []
        for line_no, line in block:
            matched = GUARD_RE.search(line)
            if matched:
                guards.append((line_no, matched.group(1)))
            for glob in GLOB_RE.findall(line):
                lints.append((line_no, glob))
        for guard_no, guard_glob in guards:
            after = [item for item in lints if item[0] > guard_no]
            if not after:
                violations.append(
                    (
                        "R7_GUARD_LINT_MISMATCH",
                        "ci.yml:%d" % guard_no,
                        "判空守卫 glob=%s 所在 shell 块内没有紧随其后的 markdownlint 调用"
                        "（守卫与 lint 不同源 ⇒ 该目录可能被静默跳过）" % guard_glob,
                    )
                )
                continue
            lint_no, lint_glob = after[0]
            if guard_glob != lint_glob:
                violations.append(
                    (
                        "R7_GUARD_LINT_MISMATCH",
                        "ci.yml:%d" % guard_no,
                        "判空守卫 glob=%s 与同块 markdownlint 调用 glob=%s（ci.yml:%d）不一致"
                        "（守卫按前者判空、lint 按后者校验 ⇒ 前者命中 0 时该目录被静默跳过）"
                        % (guard_glob, lint_glob, lint_no),
                    )
                )
    return violations


def find_ledger_duplicate_numbers(known_failures_text: str | None) -> list[tuple[str, str, str]]:
    """R8：台账 §六 的行编号必须唯一。

    台账 docs/KNOWN-FAILURES.md 的 §六 是「生产化待决项」表，每行首格是编号。
    历批以「复制整行 + 平行续段」的方式留痕 ⇒ 同一编号出现在多行（实测曾有 3 行同号 104）
    ⇒ 编号失去唯一标识，指向具体条目的 live 指针无法判定落点。此前 R1–R7 全不覆盖此约束。

    §六 区间＝``## 六、`` 标题行到下一个 ``## `` 标题行之前；数据行首格取
    ``^\\|\\s*([0-9]+[a-z]?)\\s*\\|``（宽容单/多空格，见 SECTION6_ROW_RE 的说明）。

    §六 区间不存在、或区间内没有任何带编号的数据行 ⇒ 同样判红（否则「无编号可校验」
    会被读成「无重复」，等于把红线自己关掉）。
    """
    if known_failures_text is None:
        return [
            (
                "R8_LEDGER_UNREADABLE",
                "docs/KNOWN-FAILURES.md",
                "台账不可读：无法校验 §六 编号唯一性",
            )
        ]

    lines = known_failures_text.split("\n")
    start = None
    for index, line in enumerate(lines):
        if line.startswith(LEDGER_SECTION_HEADING):
            start = index
            break
    if start is None:
        return [
            (
                "R8_LEDGER_SECTION_MISSING",
                "docs/KNOWN-FAILURES.md",
                "台账缺少 §六 区间（标题 %s 不存在）⇒ 无法校验编号唯一性" % LEDGER_SECTION_HEADING,
            )
        ]

    end = len(lines)
    for index in range(start + 1, len(lines)):
        if lines[index].startswith("## "):
            end = index
            break

    rows: list[tuple[int, str, str]] = []
    for index in range(start + 1, end):
        matched = SECTION6_ROW_RE.match(lines[index])
        if matched:
            rows.append((index + 1, matched.group(1), lines[index]))
    if not rows:
        return [
            (
                "R8_LEDGER_NO_NUMBERED_ROWS",
                "docs/KNOWN-FAILURES.md",
                "台账 §六 区间内没有任何带编号的数据行 ⇒ 无法校验编号唯一性",
            )
        ]

    grouped: dict[str, list[tuple[int, str]]] = {}
    for line_no, number, text in rows:
        grouped.setdefault(number, []).append((line_no, text))

    problems: list[tuple[str, str, str]] = []
    for number in sorted(grouped):
        items = grouped[number]
        if len(items) < 2:
            continue
        where = "docs/KNOWN-FAILURES.md:" + ",".join(str(line_no) for line_no, _ in items)
        detail = "；".join("L%d %s" % (line_no, text[:80]) for line_no, text in items)
        problems.append(
            (
                "R8_LEDGER_DUPLICATE_NUMBER",
                where,
                "台账 §六 编号 %s 出现于 %d 行（编号必须唯一 ⇒ 续段应并入同一行，"
                "不得复制整行）：%s" % (number, len(items), detail),
            )
        )
    return problems


def _shell_blocks(step: list[tuple[int, str]]) -> list[list[tuple[int, str]]]:
    """把一个 step 切成若干 shell 块（每个 ``run:`` 键 + 其缩进正文各算一块）。

    GitHub Actions 每个 ``run:`` 都是独立 shell ⇒ globstar 不跨块传递。
    """
    blocks: list[list[tuple[int, str]]] = []
    attr_indent: int | None = None
    for line_no, line in step[1:]:
        stripped = line.strip()
        if not stripped:
            continue
        indent = len(line) - len(line.lstrip(" "))
        if attr_indent is None:
            attr_indent = indent
        if indent < attr_indent:
            continue
        if indent == attr_indent:
            if RUN_KEY_RE.match(line):
                blocks.append([(line_no, line)])
            continue
        if blocks:
            blocks[-1].append((line_no, line))
    return blocks


def evaluate(
    md_paths: list[str],
    scopes: list[tuple[str, str]],
    ledger: dict,
    text_reader,
    ci_text: str,
    known_failures_text: str | None,
) -> list[tuple[str, str, str]]:
    """纯函数：给定 .md 清单 / glob 范围 / 账本 / ci.yml 文本 / 台账文本，返回问题清单。

    text_reader(path) -> str | None，供守卫读文件内容（自测时注入假内容）。
    ci_text 为 ci.yml 全文，供 R6 解析判空守卫（自测时注入假内容）。
    known_failures_text 为台账 docs/KNOWN-FAILURES.md 全文，供 R8 校验 §六 编号唯一性
    （自测时注入假台账）。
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

    problems.extend(find_globstar_violations(ci_text))
    problems.extend(find_guard_lint_mismatches(ci_text))
    problems.extend(find_ledger_duplicate_numbers(known_failures_text))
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
    known_failures_text = read_text(KNOWN_FAILURES)
    # B1 后 docs/KNOWN-FAILURES.md 是索引，§六 编号表在归档里 → 回退读归档。
    if known_failures_text is not None and LEDGER_SECTION_HEADING not in known_failures_text:
        known_failures_text = read_text(KNOWN_FAILURES_ARCHIVE)

    scopes, unknown = load_scopes(ci_text)
    problems: list[tuple[str, str, str]] = []
    for glob, why in unknown:
        problems.append(("R5_GLOB_SHAPE", glob, why))

    def text_reader(path: str) -> str | None:
        return read_text(os.path.join(repo_root, path.replace("/", os.sep)))

    problems.extend(evaluate(md_paths, scopes, ledger, text_reader, ci_text, known_failures_text))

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
    # R6 夹具：ci.yml 片段。base 版每个含 ** 的判空守卫所在 step 都先开了 globstar
    # ⇒ R6 绿；broken 版把 docs/ 那步的 shopt -s globstar 删掉 ⇒ 必须报 R6。
    # 根目录那步的守卫 glob 是 *.md（不含 **）⇒ 按口径不需要 globstar ⇒ 不该报。
    ci_base = (
        "jobs:\n"
        "  markdown-lint:\n"
        "    steps:\n"
        "      - name: 校验 docs/ 下所有 Markdown\n"
        "        run: |\n"
        "          shopt -s globstar\n"
        '          if compgen -G "docs/**/*.md" > /dev/null; then\n'
        "            markdownlint 'docs/**/*.md'\n"
        "          fi\n"
        "      - name: 校验仓库根目录全部 Markdown\n"
        "        run: |\n"
        '          if compgen -G "*.md" > /dev/null; then\n'
        "            markdownlint '*.md'\n"
        "          fi\n"
    )
    ci_broken = ci_base.replace("          shopt -s globstar\n", "")
    # R7 夹具：只改判空守卫的 glob、不改 markdownlint 调用 ⇒ 必须报 R7。
    # R1/R5 只查 lint glob 自身是否命中 tracked .md ⇒ 守卫与 lint 不同源时机器不查（缺口）。
    ci_mismatch = ci_base.replace(
        'if compgen -G "docs/**/*.md" > /dev/null; then',
        'if compgen -G "docsx-nonexistent/**/*.md" > /dev/null; then',
    )
    # R8 夹具：台账 docs/KNOWN-FAILURES.md 的 §六。
    # ledger_ok 的 §六 编号唯一 ⇒ R8 绿；其「变更日志」那行故意把首格写成数字（形如 | 7 | …），
    # 若 §六 区间边界写错（没在下一个「## 」处截断）它会被当成 §六 的编号行 ⇒ 用它守边界。
    ledger_ok = (
        "## 六、生产化待决项\n"
        "| 编号 | 事项 | 说明 |\n"
        "| --- | --- | --- |\n"
        "| 1 | 甲 | 说明 |\n"
        "| 104 | 乙 | 说明 |\n"
        "\n"
        "## 变更日志\n"
        "| 7 | 变更 | 操作人 |\n"
    )
    # ledger_dup：§六 内两行同号 104 ⇒ 必须报 R8_LEDGER_DUPLICATE_NUMBER。
    ledger_dup = (
        "## 六、生产化待决项\n"
        "| 编号 | 事项 | 说明 |\n"
        "| --- | --- | --- |\n"
        "| 1 | 甲 | 说明 |\n"
        "| 104 | 乙 | 说明 |\n"
        "| 104 | 丙 | 说明 |\n"
        "\n"
        "## 变更日志\n"
        "| 7 | 变更 | 操作人 |\n"
    )
    cases: list[tuple[str, set[str], list[tuple[str, str, str]]]] = []

    def run(md_paths, scopes, ledger, ci_text=ci_base, known_failures_text=ledger_ok):
        return evaluate(md_paths, scopes, ledger, lambda p: files.get(p), ci_text, known_failures_text)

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

    # 删掉判空守卫所在 step 的 shopt -s globstar ⇒ R6
    problems = run(["README.md", "docs/a.md", "design/c.md"], base_scopes, base_ledger, ci_broken)
    cases.append(("反例 R6：判空守卫缺 globstar", {"R6_GLOBSTAR_MISSING"}, problems))

    # 只改判空守卫的 glob、不改 markdownlint 调用 ⇒ R7（守卫与 lint 不同源）
    problems = run(["README.md", "docs/a.md", "design/c.md"], base_scopes, base_ledger, ci_mismatch)
    cases.append(("反例 R7：守卫 glob 与 lint glob 不一致", {"R7_GUARD_LINT_MISMATCH"}, problems))

    # R8：台账 §六 内两行同号 ⇒ 必须报 R8_LEDGER_DUPLICATE_NUMBER
    problems = run(["README.md", "docs/a.md", "design/c.md"], base_scopes, base_ledger, ci_base, ledger_dup)
    cases.append(("反例 R8：台账 §六 编号重复", {"R8_LEDGER_DUPLICATE_NUMBER"}, problems))

    # R8 正例：台账 §六 编号唯一 ⇒ 不报 R8
    problems = run(["README.md", "docs/a.md", "design/c.md"], base_scopes, base_ledger, ci_base, ledger_ok)
    cases.append(("正例 R8：台账 §六 编号唯一", set(), problems))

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
